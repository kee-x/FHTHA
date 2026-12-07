import os
import math
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .errors import SafeError

ROOT = Path(__file__).resolve().parents[1]


def load_environment() -> None:
    load_dotenv(ROOT / '.env', override=False)
    disable_tracing()


def disable_tracing() -> None:
    """Keep inherited optional framework tracing outside the private workflow."""
    for name in ('LANGSMITH_TRACING','LANGCHAIN_TRACING','LANGCHAIN_TRACING_V2'):
        os.environ[name] = 'false'


def database_path() -> str:
    """The sole database path source is CLAIMS_DB; never infer a default."""
    value = os.environ.get('CLAIMS_DB')
    if not value:
        raise SafeError('Set CLAIMS_DB to the supplied DuckDB file.', 'configuration')
    path = Path(value).expanduser()
    if not path.is_file() or path.suffix.lower() != '.duckdb':
        raise SafeError('CLAIMS_DB must identify an existing .duckdb file.', 'configuration')
    return str(path.resolve())


@dataclass(frozen=True)
class Limits:
    timeout_seconds: float = 10.0
    max_rows: int = 1000
    max_bytes: int = 262144
    max_cell_chars: int = 4096
    max_sql_chars: int = 30000
    max_ast_nodes: int = 2500


def model_config() -> dict:
    names = ('LLM_MODEL', 'LLM_BASE_URL', 'LLM_API_KEY')
    if any(not os.environ.get(key) for key in names):
        raise SafeError('Configure LLM_MODEL, LLM_BASE_URL and LLM_API_KEY to enable SQL planning.', 'configuration')
    mode = os.environ.get('LLM_OUTPUT_MODE', 'json_object')
    if mode not in {'json_schema', 'json_object', 'text'}:
        raise SafeError('LLM_OUTPUT_MODE must be json_schema, json_object or text.', 'configuration')
    plan_mode = os.environ.get('LLM_PLAN_MODE','sql')
    if plan_mode not in {'sql','semantic'}:
        raise SafeError('LLM_PLAN_MODE must be semantic or sql.', 'configuration')
    return {'model': os.environ['LLM_MODEL'], 'base_url': os.environ['LLM_BASE_URL'],
            'api_key': os.environ['LLM_API_KEY'], 'mode': mode, 'plan_mode':plan_mode,
            'timeout_seconds': llm_timeout_seconds(),
            'reasoning_effort': os.environ.get('LLM_REASONING_EFFORT','').strip() or None}


def llm_timeout_seconds() -> float:
    """Local inference may need longer than the hosted-provider default."""
    try:
        value = float(os.environ.get('LLM_TIMEOUT_SECONDS','30'))
        if not math.isfinite(value) or not 1 <= value <= 1800:
            raise ValueError
        return value
    except ValueError:
        raise SafeError('LLM_TIMEOUT_SECONDS must be a finite number between 1 and 1800.', 'configuration') from None
