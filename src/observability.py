import hashlib
import json
import logging
import sys
import time

LOGGER = logging.getLogger('claims_bi')


def configure_logging() -> None:
    LOGGER.handlers.clear()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter('%(message)s'))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False
    for name in ('openai', 'httpx', 'httpcore', 'langgraph', 'langsmith'):
        logging.getLogger(name).setLevel(logging.CRITICAL)


def fingerprint(sql: str) -> str:
    return hashlib.sha256(sql.encode('utf-8')).hexdigest()[:16]


def record_event(state: dict, name: str, started: float, outcome: str) -> None:
    event = {'step': name, 'duration_ms': round((time.perf_counter()-started)*1000, 3), 'outcome': outcome}
    state.setdefault('execution_path', []).append(name)
    state.setdefault('timing_information', []).append(event)
    LOGGER.info(json.dumps(event))
