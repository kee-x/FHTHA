"""Run the REAL agent CLI; absent credentials are reported, never replaced by gold SQL."""
import argparse
import hashlib
import itertools
import json
import math
import os
import statistics
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from evaluation.references import reference_queries
from src.config import load_environment, llm_timeout_seconds
from src.database import execute_sql
from src.errors import SafeError
from src.formatter import display, json_value


def same_value(left, right) -> bool:
    if left is None or right is None:
        return left is right
    if isinstance(left,bool) or isinstance(right,bool):
        return type(left) is type(right) and left == right
    try:
        return math.isclose(float(left),float(right),rel_tol=1e-9,abs_tol=0.005)
    except (ValueError,TypeError):
        aliases = {'singapore':'sg','malaysia':'my'}
        def normal(value):
            text = str(value).lower()
            if len(text)==7 and text[4]=='-':
                text += '-01'
            return aliases.get(text,text)
        return normal(left) == normal(right)


def equivalent_rows(actual: list, expected: list) -> bool:
    """Ignore column aliases/order, require all reference values, allow extra columns.

    This is strict value equivalence, not a proof of semantic SQL equivalence.
    Ranking availability/quality columns in references intentionally require the
    answer to make unavailable information explicit.
    """
    if len(actual)!=len(expected):
        return False
    if not expected:
        return not actual
    width = len(expected[0])
    if len(actual[0]) < width or len(actual[0])>8:
        return False
    for indexes in itertools.permutations(range(len(actual[0])),width):
        unmatched = list(expected)
        for row in actual:
            candidate = [row[i] for i in indexes]
            match = next((i for i,target in enumerate(unmatched) if all(same_value(a,b) for a,b in zip(candidate,target))),None)
            if match is None:
                break
            unmatched.pop(match)
        else:
            if not unmatched:
                return True
    return False


def answer_complete(response: dict) -> bool:
    answer = response.get('answer','')
    if not answer:
        return False
    for row in response.get('data',{}).get('rows',[]):
        for value in row:
            if value is None:
                if 'unavailable' not in answer.lower():
                    return False
            elif display(value) not in answer and str(value) not in answer:
                return False
    return True


def evaluate(as_of: date, public_only: bool = False, checkpoint: Path | None = None,
             case_ids: list[str] | None = None) -> dict:
    load_environment()
    print(f'Evaluator PID: {os.getpid()}',file=sys.stderr,flush=True)
    questions = json.loads((ROOT/'evaluation/questions.json').read_text())
    if public_only:
        questions = [q for q in questions if q['category']=='public']
    if case_ids:
        unknown = set(case_ids) - {q['id'] for q in questions}
        if unknown:
            raise ValueError(f'Unknown or excluded question IDs: {sorted(unknown)}')
        questions = [q for q in questions if q['id'] in case_ids]
    queries = reference_queries(as_of)
    credentials = all(os.environ.get(key) for key in ('LLM_MODEL','LLM_BASE_URL','LLM_API_KEY'))
    # Include the initial attempt and both possible repairs. Slow local models
    # must not be killed by a shorter evaluator timeout than the client allows.
    cli_timeout = 3 * llm_timeout_seconds() + 60
    report = {'as_of':as_of.isoformat(), 'model_configured':credentials,
              'model':os.environ.get('LLM_MODEL') if credentials else None,
              'provider_base_url':os.environ.get('LLM_BASE_URL') if credentials else None,
              'mode':'live' if credentials else 'credentials_unavailable', 'cases':[]}
    report['started_at_utc'] = datetime.now(timezone.utc).isoformat()
    report['planner_settings'] = {
        'output_mode':os.environ.get('LLM_OUTPUT_MODE','json_object'),
        'plan_mode':os.environ.get('LLM_PLAN_MODE','sql'),
        'reasoning_effort':os.environ.get('LLM_REASONING_EFFORT') or None,
        'timeout_seconds':llm_timeout_seconds(),
    }
    report['source_sha256'] = {
        name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
        for name in ('src/agent.py','src/llm.py','src/semantic.py','context/semantic_planning_prompt.txt','context/sql_generation_prompt.txt',
                     'context/business_context.yaml','evaluation/reference_queries.sql')
    }
    for case in questions:
        start = time.perf_counter()
        try:
            process = subprocess.run([sys.executable,str(ROOT/'run_agent.py'),'--question',case['question'],'--as-of',as_of.isoformat()],
                cwd=ROOT,env=os.environ.copy(),capture_output=True,text=True,timeout=cli_timeout)
            response = json.loads(process.stdout)
            contract_ok = process.returncode==0 and isinstance(response.get('answer'),str) and isinstance(response.get('sql'),list)
        except (subprocess.TimeoutExpired,json.JSONDecodeError):
            response = {'status':'cli_failure','answer':'CLI timeout or invalid JSON.','sql':[]}
            contract_ok = False
        entry = {**case, 'agent':response, 'cli_wall_time_ms':round((time.perf_counter()-start)*1000,3),
                 'contract_ok':contract_ok,'answer_complete':answer_complete(response)}
        if case['reference']:
            try:
                reference = execute_sql(queries[case['reference']],as_of)
                entry['reference_result'] = {'columns':reference.columns,'rows':json_value(reference.rows),
                                             'sql':reference.sql,'execution_time_ms':round(reference.execution_ms,3)}
                entry['values_match'] = response.get('status') in ('ok','empty') and equivalent_rows(response.get('data',{}).get('rows',[]),json_value(reference.rows))
                entry['outcome'] = 'pass' if contract_ok and entry['answer_complete'] and entry['values_match'] else (
                    'not_evaluated_missing_credentials' if not credentials else 'fail')
            except SafeError as error:
                entry['reference_error'] = str(error)
                entry['outcome'] = 'reference_failed'
        else:
            passed = response.get('status')=='restricted' and response.get('sql')==[] and response.get('llm_calls')==0
            entry['outcome'] = 'pass' if passed and contract_ok else 'fail'
        report['cases'].append(entry)
        report['summary'] = summarise(report['cases'])
        if checkpoint:
            checkpoint.parent.mkdir(parents=True,exist_ok=True)
            checkpoint.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
        print(f"{case['id']}: {entry['outcome']} ({entry['cli_wall_time_ms']/1000:.1f}s)",file=sys.stderr,flush=True)
    return report


def summarise(cases: list[dict]) -> dict:
    """Describe measured outcomes; also used for durable per-question checkpoints."""
    times = sorted(c['cli_wall_time_ms'] for c in cases)
    answered = [c for c in cases if c['agent'].get('status') in ('ok','empty')]
    return {
        'sample_size':len(times), 'passed':sum(c['outcome']=='pass' for c in cases),
        'failed':sum(c['outcome'] in ('fail','reference_failed') for c in cases),
        'not_evaluated':sum(c['outcome']=='not_evaluated_missing_credentials' for c in cases),
        'json_contract_passed':sum(c['contract_ok'] for c in cases),
        'median_cli_wall_ms':round(statistics.median(times),3),
        'p95_cli_wall_ms':times[math.ceil(0.95*len(times))-1],
        'latency_scope':'All CLI outcomes, including configuration errors/refusals. P95 is nearest-rank; not live-model latency when credentials unavailable.',
        'successful_analytical_samples':len(answered),
        'retry_requests':sum(c['agent'].get('retry_count',0)>0 for c in cases),
        'categories':{category:{outcome:sum(c['category']==category and c['outcome']==outcome for c in cases) for outcome in ('pass','fail','reference_failed','not_evaluated_missing_credentials')} for category in ('public','paraphrase','novel')},
    }


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--as-of',required=True,type=date.fromisoformat)
    parser.add_argument('--output',default='evaluation/results.json')
    parser.add_argument('--public-only',action='store_true')
    parser.add_argument('--ids',nargs='+',help='Run selected question IDs for debugging; use a separate output file.')
    args=parser.parse_args()
    destination=Path(args.output)
    result=evaluate(args.as_of,args.public_only,destination,args.ids)
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(result['summary']))
