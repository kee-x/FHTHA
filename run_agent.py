"""Exactly one JSON object on stdout; all diagnostics on stderr."""
import time
STARTED = time.perf_counter()

import json


def main() -> None:
    try:
        from datetime import date
        from src.cli import JsonArgumentParser
        from src.config import load_environment
        from src.errors import SafeError
        from src.observability import configure_logging
        from src.formatter import dumps
        load_environment()
        configure_logging()
        parser = JsonArgumentParser(description='Read-only natural-language claims analytics.')
        parser.add_argument('--question', required=True)
        parser.add_argument('--as-of', required=True)
        args = parser.parse_args()
        try:
            as_of = date.fromisoformat(args.as_of)
        except ValueError:
            raise SafeError('Supply --as-of as a valid YYYY-MM-DD reference date.', 'input') from None
        from src.agent import run_agent
        response = run_agent(args.question, as_of, started=STARTED)
        print(dumps(response))
    except Exception as error:
        safe = isinstance(error, SafeError) if 'SafeError' in locals() else False
        print(json.dumps({'answer':str(error) if safe else 'Application initialisation failed; check installed dependencies and configuration.',
                          'sql':[], 'status':'error', 'errors':[{'code':error.code if safe else 'initialisation'}],
                          'execution_path':['cli_error'], 'timings':[], 'llm_calls':0, 'retry_count':0,
                          'sql_execution_time_ms':0, 'response_time_ms':round((time.perf_counter()-STARTED)*1000,3)}))


if __name__ == '__main__':
    main()
