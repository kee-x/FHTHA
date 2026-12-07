import pytest

from src.config import llm_timeout_seconds
from src.errors import SafeError
from src.llm import ModelClient
from src.llm import compact_dates
from src.date_utils import date_context
from datetime import date


@pytest.mark.parametrize('as_of',[date(2024,2,29),date(2026,11,30),date(2030,1,1)])
def test_compact_prompt_calendar_preserves_every_period(as_of):
    original = date_context(as_of)
    compact = compact_dates(original)
    for key,period in original['completed_month_periods'].items():
        bounds = compact['completed_month_periods'][key]
        reconstructed = [month for month in compact['month_starts']
                         if bounds['start'] <= month < bounds['end_exclusive']]
        assert reconstructed == period['month_starts']
    for key in ('last_month','last_quarter','this_month','year_to_date','snapshot_end_exclusive'):
        assert compact[key] == original[key]
    assert 'month_starts' in original['completed_month_periods']['24']


@pytest.mark.parametrize('value',['0','-1','1801','nan','inf','invalid'])
def test_invalid_model_timeouts(monkeypatch,value):
    monkeypatch.setenv('LLM_TIMEOUT_SECONDS',value)
    with pytest.raises(SafeError,match='LLM_TIMEOUT_SECONDS'):
        llm_timeout_seconds()


def test_default_and_local_client_configuration(monkeypatch):
    monkeypatch.delenv('LLM_TIMEOUT_SECONDS',raising=False)
    monkeypatch.delenv('LLM_REASONING_EFFORT',raising=False)
    assert llm_timeout_seconds()==30
    monkeypatch.setenv('LLM_MODEL','claims-qwen8b')
    monkeypatch.setenv('LLM_BASE_URL','http://127.0.0.1:11434/v1')
    monkeypatch.setenv('LLM_API_KEY','ollama')
    client=ModelClient()
    assert client.reasoning_effort is None
    assert client.client.timeout==30
    client.client.close()
    monkeypatch.setenv('LLM_TIMEOUT_SECONDS','300')
    monkeypatch.setenv('LLM_REASONING_EFFORT','none')
    client=ModelClient()
    assert client.client.timeout==300
    assert client.reasoning_effort=='none'
    client.client.close()
