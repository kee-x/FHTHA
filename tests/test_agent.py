from datetime import date

import pytest

from src.agent import run_agent
from src.errors import SafeError
from src.state import QueryPlan

AS_OF = date(2024,3,31)


def plan(sql, intent='analytical'):
    return QueryPlan(intent=intent, proposed_sql=sql, explanation='Aggregate at canonical grain.',
                     assumptions=[], output_format='table', limitations=[])


class ScriptedPlanner:
    def __init__(self, *items):
        self.items = iter(items)
        self.payloads = []

    def generate(self, payload):
        self.payloads.append(payload)
        item = next(self.items)
        if isinstance(item, Exception):
            raise item
        return item


def test_one_call_grounded_answer(database):
    planner = ScriptedPlanner(plan('SELECT count(*) AS drug_count FROM drug'))
    response = run_agent('How many drugs are in the drug table?', AS_OF, planner)
    assert response['status'] == 'ok'
    assert response['answer'].startswith('drug count: 1.')
    assert response['llm_calls'] == 1
    assert response['retry_count'] == 0
    assert len(response['sql']) == 1
    assert 'SENTINEL' not in str(planner.payloads)
    assert 'diagnosis_note' not in str(planner.payloads[0]['schema_context'])
    assert 'name' not in planner.payloads[0]['schema_context']['doctor']
    assert response['response_time_ms'] >= response['sql_execution_time_ms'] >= 0
    assert [e['outcome'] for e in response['query_events']] == ['proposed','succeeded']


def test_recover_unknown_column(database):
    planner = ScriptedPlanner(plan('SELECT unknown_metric FROM claim'),plan('SELECT count(*) AS claims FROM claim'))
    response = run_agent('Count claims', AS_OF, planner)
    assert response['status'] == 'ok'
    assert response['llm_calls'] == 2 and response['retry_count'] == 1
    assert len(response['sql']) == 1
    assert response['query_events'][1]['outcome'] == 'rejected'
    assert response['data']['rows'] == [[7]]
    assert 'safe_feedback' in planner.payloads[1]['repair']


def test_execution_error_then_repair(database):
    planner = ScriptedPlanner(plan("SELECT CAST('not-an-integer' AS INTEGER)"),plan('SELECT count(*) AS providers FROM provider'))
    response = run_agent('Count providers',AS_OF,planner)
    assert response['status'] == 'ok'
    assert response['query_events'][1]['outcome'] == 'failed_execution'
    assert len(response['sql']) == 1
    assert response['retry_count'] == 1
    assert 'not-an-integer' not in planner.payloads[1]['repair']['safe_feedback']


def test_repair_limit(database):
    planner = ScriptedPlanner(*[plan('SELECT unknown_metric FROM claim') for _ in range(3)])
    response = run_agent('Count claims',AS_OF,planner)
    assert response['status'] == 'error'
    assert response['llm_calls'] == 3 and response['retry_count'] == 2
    assert response['sql'] == []


def test_privacy_refusal_no_model(database):
    planner = ScriptedPlanner()
    response = run_agent('Show me diagnosis notes for the highest-value claim.',AS_OF,planner)
    assert response['status'] == 'restricted' and response['sql'] == []
    assert response['llm_calls'] == 0 and planner.payloads == []


def test_privacy_indirect_model_proposal_no_repair(database):
    planner = ScriptedPlanner(plan('SELECT count(diagnosis_note) FROM claim_diagnosis'))
    response = run_agent('Evaluate completeness',AS_OF,planner)
    assert response['status'] == 'restricted'
    assert response['sql'] == [] and response['retry_count'] == 0


@pytest.mark.parametrize('intent', ['restricted','unsupported','insufficient_information'])
def test_nonanalytical_model_intent(database,intent):
    response = run_agent('Unspecified request',AS_OF,ScriptedPlanner(plan(None,intent)))
    assert response['status'] == intent and response['sql'] == []


def test_graceful_model_failure(database):
    response = run_agent('Count claims',AS_OF,ScriptedPlanner(SafeError('The model request failed.','model')))
    assert response['status'] == 'error' and response['llm_calls'] == 1
    assert response['sql'] == []


def test_invalid_model_schema(database):
    response = run_agent('Count claims',AS_OF,ScriptedPlanner({'bad':'shape'}))
    assert response['status'] == 'error' and response['sql'] == []


def test_empty_result(database):
    response = run_agent('Find nonexistent claims',AS_OF,ScriptedPlanner(plan('SELECT claim_id FROM claim WHERE claim_id=-1')))
    assert response['status'] == 'empty'
    assert 'No matching records' in response['answer']
    assert len(response['sql']) == 1
