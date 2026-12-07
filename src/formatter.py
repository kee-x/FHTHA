import json
import math
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any


def json_value(value: Any) -> Any:
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, Decimal):
        return str(value) if value.is_finite() else None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(key): json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    return value


def dumps(value: Any) -> str:
    return json.dumps(json_value(value), ensure_ascii=True, allow_nan=False)


def display(value: Any, column: str = '') -> str:
    if value is None:
        return 'Unavailable'
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, int):
        return f'{value:,}'
    if isinstance(value, (Decimal, float)):
        if not math.isfinite(float(value)):
            return 'Unavailable'
        return f'{value:,.2f}'
    return str(json_value(value)).replace('|', '\\|').replace('\n', ' ').replace('\r', ' ')


def format_answer(columns: list[str], rows: list[tuple], output_format: str) -> tuple[str, str]:
    if not rows:
        return 'No matching records were found for the requested scope.', 'text'
    if len(rows) == 1 and len(columns) == 1:
        return f'{columns[0].replace("_", " ")}: {display(rows[0][0], columns[0])}.', 'scalar'
    headers = [name.replace('_', ' ') for name in columns]
    lines = ['| ' + ' | '.join(display(h) for h in headers) + ' |',
             '| ' + ' | '.join('---' for _ in headers) + ' |']
    lines += ['| ' + ' | '.join(display(value, name) for name, value in zip(columns, row)) + ' |' for row in rows]
    return '\n'.join(lines), 'table'
