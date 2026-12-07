"""Compile composable analytical plans; never match questions or import gold SQL."""
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .date_utils import month_starts, previous_months, previous_quarter
from .errors import SafeError

Metric = Literal['claims','claim_amount','average_claim','submitted_amount','providers','drugs']
Dimension = Literal['month','country','provider','provider_type','diagnosis','specialty']


class SemanticPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    intent: Literal['analytical','restricted','unsupported','insufficient_information']
    metrics: list[Metric] = Field(max_length=4)
    dimensions: list[Dimension] = Field(max_length=6)
    status: Literal['all','approved','rejected','voided','pending']
    period: Literal['all_time','last_month','last_quarter','last_n_months','this_month','year_to_date','custom']
    months: int | None = Field(ge=1,le=120)
    start_date: date | None
    end_date_exclusive: date | None
    countries: list[Annotated[str,Field(pattern=r'^[A-Z]{2}$')]] = Field(max_length=20)
    limit: int | None = Field(ge=1,le=1000)
    sort_by: Metric | None
    proposed_sql: str | None = Field(max_length=30000)

    @model_validator(mode='after')
    def consistent(self):
        if len(set(self.metrics)) != len(self.metrics) or len(set(self.dimensions)) != len(self.dimensions):
            raise ValueError('Repeated metrics or dimensions.')
        if self.intent == 'analytical' and not (self.metrics or self.proposed_sql):
            raise ValueError('An analytical plan needs metrics or SQL.')
        if self.sort_by and self.sort_by not in self.metrics:
            raise ValueError('Sort metric must be selected.')
        return self


ALIASES = {'claims':'claims','claim_amount':'claim_amount_sgd','average_claim':'average_claim_sgd',
           'submitted_amount':'submitted_amount_sgd','providers':'providers','drugs':'drugs'}
MONEY = {'claim_amount','average_claim','submitted_amount'}


def bounds(plan: SemanticPlan, as_of: date):
    if plan.period == 'all_time':
        return None
    if plan.period == 'last_month':
        return previous_months(as_of,1)
    if plan.period == 'last_n_months' and plan.months:
        return previous_months(as_of,plan.months)
    if plan.period == 'last_quarter':
        return previous_quarter(as_of)
    if plan.period == 'this_month':
        return as_of.replace(day=1),as_of+timedelta(days=1)
    if plan.period == 'year_to_date':
        return date(as_of.year,1,1),as_of+timedelta(days=1)
    if plan.period == 'custom' and plan.start_date and plan.end_date_exclusive and plan.start_date < plan.end_date_exclusive:
        return plan.start_date,plan.end_date_exclusive
    raise SafeError('The analytical plan needs a valid explicit period.', 'model')


def compile_sql(plan: SemanticPlan, as_of: date) -> str:
    if plan.proposed_sql:
        # Unusual analyses may use raw SQL, still through the identical AST guard.
        return plan.proposed_sql
    if not plan.metrics:
        raise SafeError('The analytical plan has no metric.', 'model')
    if plan.metrics == ['drugs'] and not plan.dimensions and not plan.countries and plan.period == 'all_time' and plan.status == 'all':
        return 'SELECT COUNT(*) AS drugs FROM drug'
    if 'drugs' in plan.metrics:
        raise SafeError('Use SQL planning for this drug analysis.', 'model')
    period = bounds(plan,as_of)
    if 'month' in plan.dimensions and period is None:
        raise SafeError('Specify a bounded period for a monthly analysis.', 'model')
    inventory = plan.metrics == ['providers'] and plan.status == 'all' and period is None
    provider_grain = inventory or ('provider' in plan.dimensions and not {'diagnosis','specialty'}.intersection(plan.dimensions))
    if inventory and {'diagnosis','specialty','month'}.intersection(plan.dimensions):
        raise SafeError('Use SQL planning for this provider inventory analysis.', 'model')

    event = {'approved':'approved_on','rejected':'rejected_on','voided':'voided_on'}.get(plan.status,'visit_date')
    claim_filters = ["c.status<>'voided'" if plan.status == 'all' else f"c.status='{plan.status}'"]
    if period:
        start,end = period
        claim_filters += [f"c.{event}>=DATE '{start.isoformat()}'",f"c.{event}<DATE '{end.isoformat()}'"]
    provider_needed = provider_grain or bool({'country','provider_type'}.intersection(plan.dimensions)) or bool(plan.countries)
    if inventory:
        source = 'provider p'
        fields = ['NULL AS _claim_id','p.provider_id AS _provider_id']
        filters = []
    else:
        if provider_grain:
            source = 'provider p LEFT JOIN claim c ON c.provider_id=p.provider_id AND ' + ' AND '.join(claim_filters)
            filters = []
        else:
            source = 'claim c'
            if provider_needed:
                source += ' LEFT JOIN provider p ON c.provider_id=p.provider_id'
            filters = claim_filters
        fields = ['c.claim_id AS _claim_id','c.provider_id AS _provider_id',
                  'c.claim_amount_sgd AS _amount','c.submitted_amount_sgd AS _submitted',
                  'c.amount_unavailable AS _missing','c.submitted_amount_unavailable AS _submitted_missing']
    if 'provider_type' in plan.dimensions:
        source += " LEFT JOIN lookup pt ON pt.type='PROVIDER_TYPE' AND TRY_CAST(pt.value AS BIGINT)=p.type"
    if 'diagnosis' in plan.dimensions:
        source += ' JOIN claim_diagnosis cd ON cd.claim_id=c.claim_id LEFT JOIN ref_icd i ON i.icd_id=cd.icd_id'
    if 'specialty' in plan.dimensions:
        source += " LEFT JOIN doctor d ON d.doctor_id=c.doctor_id LEFT JOIN lookup sp ON sp.type='SPECIALTY' AND sp.value=d.specialty"
    if plan.countries:
        filters.append('p.country_code IN ('+','.join(f"'{country}'" for country in plan.countries)+')')
    expressions = {
        'month':[(f"CAST(DATE_TRUNC('month',c.{event}) AS DATE)",'month')],
        'country':[("COALESCE(p.country_code,'Unknown')",'country')],
        'provider':[('p.provider_id','provider_id'),('p.name','provider')],
        'provider_type':[('p.type','type_code'),("COALESCE(pt.descr,'Unknown')",'provider_type')],
        'diagnosis':[("COALESCE(i.icd_code,'Unknown')",'diagnosis_code'),("COALESCE(i.descr,'Unknown')",'diagnosis')],
        'specialty':[("COALESCE(sp.descr,'Unknown')",'specialty')],
    }
    dimensions = [pair for key in plan.dimensions for pair in expressions[key]]
    names = [alias for _,alias in dimensions]
    fields += [f'{expression} AS {alias}' for expression,alias in dimensions]
    base = 'SELECT DISTINCT '+', '.join(fields)+' FROM '+source
    if filters:
        base += ' WHERE '+' AND '.join(filters)
    aggregates = []
    value_columns = []
    for metric in plan.metrics:
        alias = ALIASES[metric]
        value_columns.append(alias)
        if metric == 'claims':
            expression = 'COUNT(DISTINCT _claim_id)'
        elif metric == 'providers':
            expression = 'COUNT(DISTINCT _provider_id)'
        else:
            column,missing = ('_submitted','_submitted_missing') if metric == 'submitted_amount' else ('_amount','_missing')
            aggregate = 'AVG' if metric == 'average_claim' else 'SUM'
            expression = f'CASE WHEN COUNT(*) FILTER(WHERE {missing})>0 THEN NULL ELSE '
            total = f'ROUND({aggregate}({column}),2)'
            expression += (total if metric == 'average_claim' else f'COALESCE({total},0)')+' END'
        aggregates.append(f'{expression} AS {alias}')
    quality = []
    for missing,alias in (('_missing','unavailable_amount_count'),('_submitted_missing','submitted_unavailable_amount_count')):
        needed = bool({'claim_amount','average_claim'}.intersection(plan.metrics)) if missing == '_missing' else 'submitted_amount' in plan.metrics
        if needed:
            aggregates.append(f'COUNT(*) FILTER(WHERE {missing}) AS {alias}')
            quality.append(alias)
    agg = 'SELECT '+', '.join(names+aggregates)+' FROM base'
    if names:
        agg += ' GROUP BY '+', '.join(names)
    ctes = [f'base AS ({base})',f'agg AS ({agg})']
    selected = names + value_columns + quality
    relation = 'agg'
    if 'month' in names:
        starts = month_starts(*period)
        if len(starts)>120:
            raise SafeError('Monthly reports support at most 120 calendar months.', 'limit')
        ctes.append('months(month) AS (VALUES '+','.join(f"(DATE '{month}')" for month in starts)+')')
        other = [name for name in names if name != 'month']
        grid = 'months m'
        if other:
            if other == ['country'] and plan.countries:
                groups = 'VALUES '+','.join(f"('{country}')" for country in dict.fromkeys(plan.countries))
                ctes.append(f'groups(country) AS ({groups})')
            else:
                ctes.append('groups AS (SELECT DISTINCT '+','.join(other)+' FROM base)')
            grid += ' CROSS JOIN groups g'
        matches = ['a.month=m.month']+[f'(a.{name}=g.{name} OR (a.{name} IS NULL AND g.{name} IS NULL))' for name in other]
        projection = ['m.month AS month']+[f'g.{name} AS {name}' for name in other]
        projection += [f'CASE WHEN a.month IS NULL THEN 0 ELSE a.{name} END AS {name}' for name in value_columns]
        projection += [f'COALESCE(a.{name},0) AS {name}' for name in quality]
        ctes.append('filled AS (SELECT '+', '.join(projection)+' FROM '+grid+' LEFT JOIN agg a ON '+' AND '.join(matches)+')')
        relation = 'filled'
        selected = ['month']+other+value_columns+quality
    metric = ALIASES[plan.sort_by or plan.metrics[0]]
    stable = ', '.join(names)
    ranking_order = metric+' DESC NULLS LAST'+(', '+stable if stable else '')
    if plan.limit and MONEY.intersection(plan.metrics):
        complete = ' AND '.join(f'MAX({name}) OVER ()=0' for name in quality)
        ctes.append(f'ranked AS (SELECT *, ({complete}) AS ranking_available, ROW_NUMBER() OVER(ORDER BY {ranking_order}) AS rank_position FROM {relation})')
        selected.append('ranking_available')
        query = 'SELECT '+', '.join(selected)+f' FROM ranked WHERE ranking_available=FALSE OR rank_position<={plan.limit} ORDER BY '+ranking_order
    else:
        query = 'SELECT '+', '.join(selected)+' FROM '+relation
        if plan.sort_by or plan.limit:
            query += ' ORDER BY '+ranking_order
        elif names:
            query += ' ORDER BY '+', '.join(selected[:len(names)])
        if plan.limit:
            query += f' LIMIT {plan.limit}'
    return 'WITH '+', '.join(ctes)+' '+query
