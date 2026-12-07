import re
from datetime import date
from pathlib import Path

from src.date_utils import date_context


def reference_queries(as_of: date) -> dict[str,str]:
    context = date_context(as_of)
    substitutions = {'last_month_start':context['last_month']['start'], 'last_month_end':context['last_month']['end_exclusive'],
                     'quarter_start':context['last_quarter']['start'], 'quarter_end':context['last_quarter']['end_exclusive']}
    for n in (3,6,12):
        period = context['completed_month_periods'][str(n)]
        substitutions[f'months_{n}'] = ','.join(f"(DATE '{value}')" for value in period['month_starts'])
        substitutions[f'months_{n}_start'] = period['start']
        substitutions[f'months_{n}_end'] = period['end_exclusive']
    source = (Path(__file__).parent/'reference_queries.sql').read_text(encoding='utf-8')
    sections = re.split(r'^-- name: (\w+)\s*$',source,flags=re.M)
    queries = {sections[i]:sections[i+1].strip().rstrip(';').format(**substitutions) for i in range(1,len(sections),2)}
    queries['P4'] = queries['Q4'].replace('rank_position<=10','rank_position<=5')
    queries['P7'] = "SELECT CASE WHEN COUNT(*) FILTER(WHERE c.amount_unavailable)>0 THEN NULL ELSE ROUND(AVG(c.claim_amount_sgd),2) END AS average_claim_sgd,COUNT(*) FILTER(WHERE c.amount_unavailable) AS unavailable_amount_count FROM claim c JOIN provider p ON c.provider_id=p.provider_id WHERE c.status<>'voided' AND p.country_code='MY'"
    return queries
