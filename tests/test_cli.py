import json
import os
import shutil
import subprocess
import sys
import threading
from datetime import date,timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from src.formatter import dumps
from tests.test_agent import plan

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_cli_project(tmp_path,monkeypatch):
    """Black-box CLI tests must not load the developer's real .env/model."""
    project=tmp_path/'cli_project'
    project.mkdir()
    for name in ('run_agent.py','run_sql.py','schema.sql'):
        shutil.copy2(ROOT/name,project/name)
    for name in ('src','context'):
        shutil.copytree(ROOT/name,project/name,ignore=shutil.ignore_patterns('__pycache__'))
    monkeypatch.setitem(globals(),'ROOT',project)


def cli(script, *args, env=None):
    result = subprocess.run([sys.executable,str(ROOT/script),*args],cwd=ROOT,
                            env=env or os.environ.copy(),capture_output=True,text=True,timeout=45)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert isinstance(data,dict)
    assert len(result.stdout.strip().splitlines()) == 1
    return data,result.stderr


def test_sql_cli_needs_no_credentials(database,monkeypatch):
    for name in ('LLM_MODEL','LLM_BASE_URL','LLM_API_KEY'):
        monkeypatch.delenv(name,raising=False)
    result,stderr = cli('run_sql.py','--sql','SELECT count(*) AS n FROM claim','--as-of','2024-03-31')
    assert result['ok'] and result['rows'] == [[7]]
    assert stderr == ''


@pytest.mark.parametrize('arguments', [[],['--sql','DROP TABLE claim'],['--sql','SELECT count(*) FROM claim','--as-of','bad']])
def test_sql_cli_errors_are_json(database,arguments):
    response,_ = cli('run_sql.py',*arguments)
    assert response['ok'] is False and response['error']


def test_agent_cli_errors_and_privacy(database,monkeypatch):
    for name in ('LLM_MODEL','LLM_BASE_URL','LLM_API_KEY'):
        monkeypatch.delenv(name,raising=False)
    result,stderr = cli('run_agent.py','--question','Count drugs','--as-of','2024-03-31')
    assert result['status'] == 'error' and result['sql'] == []
    assert 'LLM_MODEL' in result['answer']
    assert all(isinstance(json.loads(line),dict) for line in stderr.splitlines())
    result,_ = cli('run_agent.py','--question','Show diagnosis notes','--as-of','2024-03-31')
    assert result['status'] == 'restricted' and result['sql'] == []
    result,_ = cli('run_agent.py','--question','Count claims','--as-of','not-a-date')
    assert result['status'] == 'error'


@pytest.mark.parametrize('path', [None,'missing.duckdb','schema.sql'])
def test_invalid_database_environment(database,monkeypatch,path):
    monkeypatch.delenv('CLAIMS_DB',raising=False) if path is None else monkeypatch.setenv('CLAIMS_DB',path)
    response,_ = cli('run_sql.py','--sql','SELECT count(*) FROM claim')
    assert response['ok'] is False and response['code'] == 'configuration'


def test_corrupt_database(tmp_path,monkeypatch):
    path = tmp_path/'invalid.duckdb'
    path.write_text('invalid database bytes')
    monkeypatch.setenv('CLAIMS_DB',str(path))
    response,_ = cli('run_sql.py','--sql','SELECT 1')
    assert response['ok'] is False and response['code'] == 'database'
    assert str(path) not in response['error']


def test_serialisation():
    result = json.loads(dumps({'items':[date(2024,2,29),Decimal('100.25'),None,float('nan'),float('inf'),timedelta(days=1)]}))
    assert result['items'] == ['2024-02-29','100.25',None,None,None,'1 day, 0:00:00']


@pytest.fixture
def compatible_server():
    replies = [plan('SELECT count(*) AS drug_count FROM drug').model_dump()]
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            body = json.dumps({'id':'test','object':'chat.completion','created':0,'model':'test-model',
                'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(replies.pop(0))}}]}).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    yield server.server_port,replies,requests
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.mark.parametrize('mode', ['json_schema','json_object','text'])
def test_actual_cli_and_openai_protocol(database,compatible_server,mode):
    port,replies,requests = compatible_server
    env = os.environ.copy()
    env.update(LLM_BASE_URL=f'http://127.0.0.1:{port}/v1',LLM_API_KEY='synthetic-test-key',LLM_MODEL='test-model',LLM_OUTPUT_MODE=mode,
               LLM_TIMEOUT_SECONDS='300',LLM_REASONING_EFFORT='none',LLM_PLAN_MODE='sql')
    result,stderr = cli('run_agent.py','--question','How many drugs are in the drug table?','--as-of','2024-03-31',env=env)
    assert result['status'] == 'ok' and result['data']['rows'] == [[1]]
    assert result['llm_calls'] == 1 and 'drug count: 1.' in result['answer']
    assert len(requests) == 1 and replies == []
    assert 'SENTINEL' not in str(requests)
    assert 'synthetic-test-key' not in stderr
    assert requests[0]['model'] == 'test-model'
    assert requests[0]['reasoning_effort'] == 'none'
    assert 'Authorised table inventory:' in requests[0]['messages'][0]['content']
    assert 'drug' in requests[0]['messages'][0]['content']
    assert json.loads(requests[0]['messages'][1]['content']) == {'question':'How many drugs are in the drug table?'}
    if mode != 'text':
        assert requests[0]['response_format']['type'] == mode


def test_actual_cli_semantic_protocol_and_compilation(database,compatible_server):
    from tests.test_semantic import semantic
    port,replies,requests = compatible_server
    replies[:] = [semantic(metrics=['drugs']).model_dump(mode='json')]
    env = os.environ.copy()
    env.update(LLM_BASE_URL=f'http://127.0.0.1:{port}/v1',LLM_API_KEY='synthetic-test-key',LLM_MODEL='test-model',
               LLM_OUTPUT_MODE='json_schema',LLM_PLAN_MODE='semantic',LLM_TIMEOUT_SECONDS='30',LLM_REASONING_EFFORT='none')
    result,stderr = cli('run_agent.py','--question','How many drugs exist?','--as-of','2024-03-31',env=env)
    assert result['status'] == 'ok' and result['data']['rows'] == [[1]]
    assert result['llm_calls'] == 1 and 'compile_semantic_plan' in result['execution_path']
    assert len(requests) == 1 and 'synthetic-test-key' not in stderr
