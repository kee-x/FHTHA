import time
STARTED = time.perf_counter()

import json


def main() -> None:
    try:
        from datetime import date
        from src.cli import JsonArgumentParser
        from src.config import load_environment
        from src.database import execute_sql
        from src.errors import SafeError
        from src.formatter import dumps
        load_environment()
        parser = JsonArgumentParser(description='Execute authorised read-only analytical SQL; no LLM required.')
        parser.add_argument('--sql', required=True)
        parser.add_argument('--as-of', help='Optional historical snapshot date; otherwise latest supplied version.')
        args = parser.parse_args()
        try:
            as_of = date.fromisoformat(args.as_of) if args.as_of else None
            if as_of and not 1901 <= as_of.year <= 9998:
                raise ValueError
        except ValueError:
            raise SafeError('Supply --as-of as YYYY-MM-DD with year between 1901 and 9998.', 'input') from None
        result = execute_sql(args.sql, as_of)
        print(dumps({'ok':True, 'columns':result.columns, 'rows':result.rows, 'sql':[result.sql],
                     'sql_execution_time_ms':round(result.execution_ms,3),
                     'response_time_ms':round((time.perf_counter()-STARTED)*1000,3)}))
    except Exception as error:
        safe = isinstance(error, SafeError) if 'SafeError' in locals() else False
        print(json.dumps({'ok':False, 'error':str(error) if safe else 'Application initialisation failed; check dependencies and configuration.',
                          'code':error.code if safe else 'initialisation'}))


if __name__ == '__main__':
    main()
