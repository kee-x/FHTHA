import re
import time
from datetime import date
from typing import Protocol

import yaml
from .config import disable_tracing
disable_tracing()
from langgraph.graph import END, START, StateGraph

from .config import ROOT, database_path
from .database import connect, execute_sql
from .date_utils import date_context
from .errors import SafeError
from .formatter import format_answer, json_value
from .observability import fingerprint, record_event
from .schema import schema_context
from .state import AgentState, QueryPlan

PRIVACY_PATTERN = re.compile(r'\b(notes?|narratives?|free[ -]?text|patient[ _-]?(names?|identit\w*|identifiers?)|diagnosis_note)\b|\b(doctor|physician)\s+names?\b', re.I)
REFUSAL = 'Clinical free text and identifying information are restricted. I can provide aggregated diagnosis counts or claim statistics instead.'
BASE_ASSUMPTIONS = [
    'Latest claim version known by the end of the supplied reference date; future visits excluded.',
    'Net status precedence: voided, rejected, approved, pending; ordinary activity excludes voided claims.',
    'Claim amount means claimable amount, not verified paid amount; visits are distinct-claim proxies.',
    'SGD values assume the stored rate is local units per SGD; exact historical market FX is unverified.',
    'Country is provider geography; unmatched dimensions are Unknown.',
]


class Planner(Protocol):
    def generate(self, payload: dict) -> QueryPlan: ...


def _error(state: dict, error: SafeError) -> None:
    state['errors'].append({'code':error.code, 'message':str(error)})
    state['answer'] = str(error)
    state['status'] = 'restricted' if error.code in ('privacy','policy') else 'error'


def run_agent(question: str, as_of: date, planner: Planner | None = None, started: float | None = None) -> dict:
    started = started if started is not None else time.perf_counter()
    state: AgentState = {
        'question':question, 'as_of':as_of.isoformat(), 'executed_sql':[], 'query_results':{'columns':[], 'rows':[]},
        'retry_count':0, 'llm_calls':0, 'errors':[], 'execution_path':[], 'timing_information':[],
        'status':'pending', 'output_format':'text', 'answer':'', 'feedback':None, 'sql_execution_time_ms':0.0,
        'query_events':[], 'assumptions':BASE_ASSUMPTIONS.copy(),
    }
    step = time.perf_counter()
    try:
        if not question.strip() or len(question) > 6000:
            raise SafeError('Provide a nonempty analytical question of at most 6000 characters.', 'input')
        if not 1901 <= as_of.year <= 9998:
            raise SafeError('The reference year must be between 1901 and 9998.', 'input')
        state['date_context'] = date_context(as_of)
        if PRIVACY_PATTERN.search(question):
            state['status'], state['answer'] = 'restricted', REFUSAL
            record_event(state, 'privacy_preflight', step, 'restricted')
            return _response(state, started)
        database_path()
        # Verify schema and hardening before sending even safe metadata to a model.
        con = connect(as_of)
        con.close()
        state['schema_context'] = schema_context()
        state['business_context'] = yaml.safe_load((ROOT / 'context/business_context.yaml').read_text(encoding='utf-8'))
        record_event(state, 'prepare_context', step, 'ok')
        step = time.perf_counter()
        if planner is None:
            from .llm import ModelClient
            planner = ModelClient()
        record_event(state, 'initialise_planner', step, 'ok')

        def plan_node(current: AgentState) -> AgentState:
            node_started = time.perf_counter()
            try:
                current['llm_calls'] += 1
                payload = {key:current[key] for key in ('question','as_of','date_context','schema_context','business_context')}
                if current.get('feedback'):
                    payload['repair'] = {'previous_sql':current.get('proposed_sql'), 'safe_feedback':current['feedback']}
                plan = planner.generate(payload)
                if not isinstance(plan, QueryPlan):
                    plan = QueryPlan.model_validate(plan)
                current['intent'] = plan.intent
                if plan.intent != 'analytical':
                    current['status'] = plan.intent
                    current['answer'] = REFUSAL if plan.intent == 'restricted' else (
                        'The available schema cannot answer this request. Ask about claims, providers, diagnoses, specialties or drugs.'
                        if plan.intent == 'unsupported' else 'Please specify the analytical metric and scope needed to answer this question.')
                    current['proposed_sql'] = None
                else:
                    current['proposed_sql'] = plan.proposed_sql
                    current['output_format'] = plan.output_format
                    current['status'] = 'planned'
                    current['query_events'].append({'outcome':'proposed', 'fingerprint':fingerprint(plan.proposed_sql)})
                # Model prose is not trusted as factual evidence. Static verified
                # conventions and SQL result columns carry the response instead.
                record_event(current, 'plan', node_started, current['status'])
                if getattr(planner,'compilation_started',None) is not None:
                    record_event(current,'compile_semantic_plan',planner.compilation_started,'ok')
            except SafeError as error:
                _error(current, error)
                record_event(current, 'plan', node_started, 'error')
            except Exception:
                _error(current, SafeError('The model returned an invalid structured plan.', 'model'))
                record_event(current, 'plan', node_started, 'error')
            return current

        def execute_node(current: AgentState) -> AgentState:
            node_started = time.perf_counter()
            try:
                result = execute_sql(current['proposed_sql'], as_of)
                current['executed_sql'].append(result.sql)
                current['sql_execution_time_ms'] += result.execution_ms
                current['query_results'] = {'columns':result.columns, 'rows':result.rows}
                current['answer'], current['output_format'] = format_answer(result.columns, result.rows, current['output_format'])
                current['answer'] += '\n\nScope: latest known claims through ' + as_of.isoformat() + '. Amounts labelled SGD use the stored-rate direction assumption; visits are claim proxies.'
                current['query_events'].append({'outcome':'succeeded', 'sql':result.sql})
                current['status'] = 'ok' if result.rows else 'empty'
                record_event(current, 'validate_execute_format', node_started, current['status'])
            except SafeError as error:
                current['sql_execution_time_ms'] += error.execution_ms
                if error.attempted_sql:
                    current['query_events'].append({'outcome':'completed_result_rejected' if error.completed else 'failed_execution', 'sql':error.attempted_sql, 'code':error.code})
                    if error.completed:
                        current['executed_sql'].append(error.attempted_sql)
                else:
                    current['query_events'].append({'outcome':'rejected', 'fingerprint':fingerprint(current['proposed_sql']), 'code':error.code})
                _error(current, error)
                if error.recoverable and current['retry_count'] < 2:
                    current['retry_count'] += 1
                    current['feedback'] = str(error)
                    current['status'] = 'repair'
                record_event(current, 'validate_execute_format', node_started, current['status'])
            return current

        graph = StateGraph(AgentState)
        graph.add_node('plan', plan_node)
        graph.add_node('execute', execute_node)
        graph.add_edge(START, 'plan')
        graph.add_conditional_edges('plan', lambda s: 'execute' if s['status']=='planned' else END)
        graph.add_conditional_edges('execute', lambda s: 'plan' if s['status']=='repair' else END)
        state = graph.compile().invoke(state, config={'recursion_limit':12})
    except SafeError as error:
        _error(state, error)
        record_event(state, 'initialisation', step, 'error')
    except Exception:
        _error(state, SafeError('The request could not be completed. Check application configuration.', 'internal'))
        record_event(state, 'workflow', step, 'error')
    return _response(state, started)


def _response(state: AgentState, started: float) -> dict:
    result = {'answer':state['answer'], 'sql':state['executed_sql'], 'status':state['status'],
              'output_format':state['output_format'], 'as_of':state['as_of'], 'data':state['query_results'],
              'assumptions':state['assumptions'], 'limitations':[
                  'Financial definitions and FX target/date convention require data owner confirmation.',
                  'Unmatched dimensions, event-date anomalies and ingestion-based history limit attribution.',
                  'Model-generated SQL semantics require evaluation; deterministic policy does not prove analytical correctness.'],
              'execution_path':state['execution_path'], 'timings':state['timing_information'],
              'response_time_ms':round((time.perf_counter()-started)*1000,3),
              'sql_execution_time_ms':round(state['sql_execution_time_ms'],3),
              'llm_calls':state['llm_calls'], 'retry_count':state['retry_count'],
              'errors':state['errors'], 'query_events':state['query_events'], 'chart':None}
    return json_value(result)
