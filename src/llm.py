import json
import time
from datetime import date

from pydantic import ValidationError

from .config import ROOT, model_config
from .errors import SafeError
from .state import QueryPlan
from .semantic import SemanticPlan, compile_sql


def compact_dates(context: dict) -> dict:
    """Keep every explicit period, but send each calendar month only once."""
    result = {key:value for key,value in context.items() if key != 'completed_month_periods'}
    periods = context['completed_month_periods']
    result['completed_month_periods'] = {
        key:{name:value for name,value in period.items() if name != 'month_starts'}
        for key,period in periods.items()
    }
    result['month_starts'] = periods['24']['month_starts']
    return result


class ModelClient:
    """One HTTP call per planning attempt; no SDK retries or implicit fallbacks."""

    def __init__(self):
        config = model_config()
        from openai import OpenAI
        self.model = config['model']
        self.mode = config['mode']
        self.plan_mode = config['plan_mode']
        self.compilation_started = None
        self.reasoning_effort = config['reasoning_effort']
        self.client = OpenAI(api_key=config['api_key'], base_url=config['base_url'], timeout=config['timeout_seconds'], max_retries=0)
        self.prompt = (ROOT / 'context/sql_generation_prompt.txt').read_text(encoding='utf-8')

    def generate(self, payload: dict) -> QueryPlan:
        self.compilation_started = None
        if self.plan_mode == 'semantic':
            prompt = (ROOT/'context/semantic_planning_prompt.txt').read_text(encoding='utf-8')
            system = (prompt+'\nReference date: '+payload['as_of']
                      +'\nAuthorised table inventory: '+', '.join(sorted(payload['schema_context']))
                      +'\nAuthorised SQL schema for unusual fallback analyses:\n'+json.dumps(payload['schema_context'])
                      +'\nOutput JSON schema:\n'+json.dumps(SemanticPlan.model_json_schema()))
            semantic = self._complete(system,payload,SemanticPlan)
            self.compilation_started = time.perf_counter() if semantic.intent == 'analytical' else None
            sql = compile_sql(semantic,date.fromisoformat(payload['as_of'])) if semantic.intent == 'analytical' else None
            output = 'time_series' if 'month' in semantic.dimensions else ('ranked' if semantic.limit else ('table' if semantic.dimensions else 'scalar'))
            return QueryPlan(intent=semantic.intent,proposed_sql=sql,explanation='Compiled structured business metrics.',
                             assumptions=[],limitations=[],output_format=output)
        # Schema/semantics originate in reviewed application code/configuration,
        # not user input. Keep that authority separate from the untrusted question.
        context = {key:payload[key] for key in ('as_of','date_context','business_context')}
        context['date_context'] = compact_dates(context['date_context'])
        schema = payload['schema_context']
        system = (self.prompt + '\nApplication date and business context:\n' + json.dumps(context)
                  + '\nVerified authorised SQL schema (tables and column types):\n' + json.dumps(schema)
                  + '\nAuthorised table inventory: ' + ', '.join(sorted(schema))
                  + '\nOutput JSON schema:\n' + json.dumps(QueryPlan.model_json_schema()))
        return self._complete(system,payload,QueryPlan)

    def _complete(self, system: str, payload: dict, output_type):
        response_format = None
        if self.mode == 'json_schema':
            response_format = {'type':'json_schema', 'json_schema':{
                'name':'query_plan','strict':True,'schema':output_type.model_json_schema()}}
        elif self.mode == 'json_object':
            response_format = {'type':'json_object'}
        user = {'question':payload['question']}
        if payload.get('repair'):
            user['repair'] = payload['repair']
        kwargs = {'model':self.model, 'messages':[
            {'role':'system', 'content':system},
            {'role':'user', 'content':json.dumps(user)}]}
        if response_format:
            kwargs['response_format'] = response_format
        if self.reasoning_effort:
            kwargs['reasoning_effort'] = self.reasoning_effort
        try:
            response = self.client.chat.completions.create(**kwargs)
            choice = response.choices[0]
            if choice.finish_reason != 'stop' or getattr(choice.message, 'refusal', None):
                raise SafeError('The model did not return a complete analytical plan.', 'model')
            content = choice.message.content
            if not isinstance(content, str) or len(content) > 40000:
                raise SafeError('The model returned an invalid structured plan.', 'model')
            return output_type.model_validate_json(content)
        except SafeError:
            raise
        except ValidationError:
            raise SafeError('The model response did not match the required query-plan schema.', 'model') from None
        except Exception:
            raise SafeError('The model request failed. Check provider configuration, access and availability.', 'model') from None
