from datetime import date

import pytest
from pydantic import ValidationError

from evaluation.evaluate import equivalent_rows
from evaluation.references import reference_queries
from src.database import execute_sql
from src.errors import SafeError
from src.semantic import SemanticPlan, compile_sql


def semantic(**changes):
    values = dict(intent='analytical',metrics=['claims'],dimensions=[],status='all',
                  period='all_time',months=None,start_date=None,end_date_exclusive=None,
                  countries=[],limit=None,sort_by=None,proposed_sql=None)
    return SemanticPlan(**(values | changes))


CASES = [
    ('Q1',dict(status='approved',period='last_month')),
    ('Q2',dict(metrics=['claim_amount'],dimensions=['month'],status='approved',period='last_n_months',months=12)),
    ('Q3',dict(metrics=['average_claim'],dimensions=['country'])),
    ('Q4',dict(metrics=['claim_amount'],dimensions=['provider'],limit=10,sort_by='claim_amount')),
    ('Q5',dict(metrics=['providers'],dimensions=['provider_type'])),
    ('Q6',dict(dimensions=['diagnosis'],limit=10,sort_by='claims')),
    ('Q7',dict(dimensions=['specialty'],limit=1,sort_by='claims')),
    ('Q8',dict(metrics=['claim_amount','claims'],dimensions=['month','country'],countries=['SG','MY'],period='last_n_months',months=6)),
    ('Q9',dict(status='rejected',period='last_quarter')),
    ('N1',dict(dimensions=['provider_type','country'])),
    ('N2',dict(dimensions=['month'],status='rejected',period='last_n_months',months=3)),
    ('N3',dict(metrics=['drugs'])),
    ('P7',dict(metrics=['average_claim'],countries=['MY'])),
]


@pytest.mark.parametrize('reference,options',CASES)
@pytest.mark.parametrize('as_of',[date(2024,2,29),date(2024,3,31),date(2026,11,30)])
def test_composable_plans_match_independent_reference_values(database,reference,options,as_of):
    actual = execute_sql(compile_sql(semantic(**options),as_of),as_of)
    expected = execute_sql(reference_queries(as_of)[reference],as_of)
    assert equivalent_rows(actual.rows,expected.rows), (actual.columns,actual.rows,expected.rows)


def test_semantic_inputs_are_constrained_before_sql_generation():
    with pytest.raises(ValidationError):
        semantic(countries=["SG'); DROP TABLE claim; --"])
    with pytest.raises(ValidationError):
        semantic(months=0)
    with pytest.raises(ValidationError):
        semantic(dimensions=['diagnosis_note'])
    with pytest.raises(ValidationError):
        semantic(metrics=['claims','claims'])
    with pytest.raises(SafeError):
        compile_sql(semantic(dimensions=['month']),date(2024,3,31))


def test_raw_fallback_uses_identical_security_boundary(database):
    with pytest.raises(SafeError):
        execute_sql(compile_sql(semantic(proposed_sql='DROP TABLE claim'),date(2024,3,31)),date(2024,3,31))


def test_absent_country_has_zero_months_and_missing_amount_stays_null(database):
    response = execute_sql(compile_sql(semantic(metrics=['claim_amount','claims'],dimensions=['month','country'],
        countries=['ZZ'],period='last_n_months',months=2),date(2024,3,31)),date(2024,3,31))
    assert response.rows == [(date(2024,1,1),'ZZ',0,0,0),(date(2024,2,1),'ZZ',0,0,0)]
    response = execute_sql(compile_sql(semantic(metrics=['claim_amount'],dimensions=['provider'],limit=1,sort_by='claim_amount'),date(2024,3,31)),date(2024,3,31))
    assert len(response.rows) == 3  # Incomplete candidates prevent a reliable top-one rank.
    assert all(row[-1] is False for row in response.rows)
    assert any(row[2] is None for row in response.rows)
