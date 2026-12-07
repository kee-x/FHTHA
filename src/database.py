"""The only application connection factory and execution function."""
import json
import threading
import time
from dataclasses import dataclass
from datetime import date, timedelta

import duckdb

from .config import Limits, database_path
from .errors import SafeError
from .formatter import json_value
from .schema import PHYSICAL_COLUMNS
from .sql_guard import validate_sql


def _ident(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def connect(as_of: date | None = None) -> duckdb.DuckDBPyConnection:
    """Open only CLAIMS_DB, validate expected schema, install safe TEMP views, lock."""
    path = database_path()
    con = None
    try:
        settings = {'enable_external_access':'false', 'autoload_known_extensions':'false',
                    'autoinstall_known_extensions':'false', 'allow_unsigned_extensions':'false',
                    'allow_community_extensions':'false', 'memory_limit':'256MB', 'threads':'1',
                    'max_temp_directory_size':'0B'}
        con = duckdb.connect(path, read_only=True, config=settings)
        catalog = _ident(con.execute('SELECT current_database()').fetchone()[0])
        def physical(table: str) -> str:
            return f'{catalog}.main.{_ident(table)}'
        # Trusted metadata only: no source data values enter schema context.
        for table, required in PHYSICAL_COLUMNS.items():
            fields = {row[0].lower() for row in con.execute(f'DESCRIBE {physical(table)}').fetchall()}
            if not set(required) <= fields:
                raise SafeError('The database does not match the supported claims schema.', 'schema')
        for table,key in (('provider','provider_id'),('doctor','doctor_id'),('ref_icd','icd_id'),('drug','drug_id')):
            total,distinct,missing = con.execute(f'SELECT COUNT(*),COUNT(DISTINCT {_ident(key)}),COUNT(*) FILTER(WHERE {_ident(key)} IS NULL) FROM {physical(table)}').fetchone()
            if total != distinct or missing:
                raise SafeError('Dimension keys must be unique and non-null before analytical joins are permitted.', 'schema')
        if con.execute(f'SELECT COUNT(*) FROM {physical("claim")} WHERE claim_id IS NULL').fetchone()[0]:
            raise SafeError('Claims with missing identifiers require data stewardship before analysis.', 'schema')
        cutoff = (as_of + timedelta(days=1)).isoformat() if as_of else None
        where = f"WHERE loaded_at < TIMESTAMP '{cutoff}'" if cutoff else ''
        fields = []
        for column in PHYSICAL_COLUMNS['claim']:
            if column == 'doctor_id':
                fields.append('TRY_CAST(doctor_id AS BIGINT) AS doctor_id')
            elif column in ('approved_on','rejected_on','voided_on') and cutoff:
                fields.append(f"CASE WHEN {column} < TIMESTAMP '{cutoff}' THEN {column} END AS {column}")
            else:
                fields.append(_ident(column))
        # A total safe-column ordering gives deterministic tie behavior without
        # reading clinical text. loaded_at remains the primary version order.
        order = ','.join(_ident(c) + ' DESC NULLS LAST' for c in ['loaded_at'] + [c for c in PHYSICAL_COLUMNS['claim'] if c not in ('loaded_at','claim_id')])
        visit_filter = f"WHERE visit_date < DATE '{cutoff}' OR visit_date IS NULL" if cutoff else ''
        def converted(amount: str) -> str:
            expression = f"CASE WHEN UPPER(TRIM(currency_code))='SGD' THEN {amount}::DOUBLE WHEN currency_code IS NOT NULL AND LENGTH(TRIM(currency_code))>0 AND currency_rate>0 AND isfinite(currency_rate) THEN {amount}/currency_rate ELSE NULL END"
            return f'CASE WHEN isfinite({expression}) THEN ({expression}) ELSE NULL END'
        con.execute(f'''CREATE TEMP VIEW claim AS
            WITH versions AS (SELECT {','.join(_ident(c) for c in PHYSICAL_COLUMNS['claim'])},
                ROW_NUMBER() OVER(PARTITION BY claim_id ORDER BY {order}) AS _version
                FROM {physical('claim')} {where}),
            latest AS (SELECT {','.join(fields)} FROM versions WHERE _version=1),
            monetary AS (SELECT *, {converted('claim_amt')} AS claim_amount_sgd,
                {converted('grand_total')} AS submitted_amount_sgd FROM latest {visit_filter})
            SELECT *, CASE WHEN voided_on IS NOT NULL THEN 'voided'
                WHEN rejected_on IS NOT NULL THEN 'rejected'
                WHEN approved_on IS NOT NULL THEN 'approved' ELSE 'pending' END AS status,
                claim_amount_sgd IS NULL AS amount_unavailable,
                submitted_amount_sgd IS NULL AS submitted_amount_unavailable FROM monetary''')
        for table, fields in PHYSICAL_COLUMNS.items():
            if table == 'claim':
                continue
            if table == 'lookup':
                select = f"SELECT type,value,MIN(descr) AS descr FROM (SELECT type,CASE WHEN type='PROVIDER_TYPE' THEN COALESCE(CAST(TRY_CAST(value AS BIGINT) AS VARCHAR),value) ELSE value END AS value,descr FROM {physical(table)}) labels GROUP BY type,value"
            else:
                distinct = 'DISTINCT ' if table == 'claim_diagnosis' else ''
                select = f'SELECT {distinct}{",".join(_ident(c) for c in fields)} FROM {physical(table)}'
            con.execute(f'CREATE TEMP VIEW {_ident(table)} AS {select}')
        con.execute('SET lock_configuration=true')
        verified = dict(con.execute("SELECT name,value FROM duckdb_settings() WHERE name IN ('enable_external_access','autoload_known_extensions','autoinstall_known_extensions','allow_unsigned_extensions','allow_community_extensions','lock_configuration')").fetchall())
        if any(verified.get(name) != ('true' if name == 'lock_configuration' else 'false') for name in
               ('enable_external_access','autoload_known_extensions','autoinstall_known_extensions','allow_unsigned_extensions','allow_community_extensions','lock_configuration')):
            raise SafeError('Required database security settings could not be verified.', 'configuration')
        return con
    except SafeError:
        if con is not None:
            con.close()
        raise
    except Exception:
        if con is not None:
            con.close()
        raise SafeError('The database could not be opened with the required read-only security configuration.', 'database') from None


@dataclass
class QueryResult:
    sql: str
    columns: list[str]
    rows: list[tuple]
    execution_ms: float


def execute_sql(sql: str, as_of: date | None = None, limits: Limits = Limits()) -> QueryResult:
    canonical = validate_sql(sql, limits)
    # The outer cap is part of the reported SQL. It bounds engine-to-Python output;
    # oversized results are refused, never silently truncated into a false answer.
    executed = f'SELECT * FROM ({canonical}) AS "_bounded_result" LIMIT {limits.max_rows + 1}'
    con = connect(as_of)
    started = time.perf_counter()
    timed_out = threading.Event()
    def interrupt() -> None:
        timed_out.set()
        con.interrupt()
    timer = threading.Timer(limits.timeout_seconds, interrupt)
    timer.daemon = True
    completed = False
    try:
        timer.start()
        result = con.execute(executed)
        columns = [item[0] for item in result.description]
        rows = result.fetchmany(limits.max_rows + 1)
        completed = True
        if timed_out.is_set():
            raise SafeError('The SQL execution time limit was exceeded.', 'timeout')
        if len(rows) > limits.max_rows:
            raise SafeError('The result exceeds the row limit; request an aggregate or a smaller scope.', 'limit')
        if any(isinstance(value, str) and len(value) > limits.max_cell_chars for row in rows for value in row):
            raise SafeError('The result exceeds the permitted cell size.', 'limit')
        if len(json.dumps(json_value([columns, rows])).encode('utf-8')) > limits.max_bytes:
            raise SafeError('The result exceeds the permitted output size.', 'limit')
        return QueryResult(executed, columns, rows, (time.perf_counter()-started)*1000)
    except SafeError as error:
        error.attempted_sql = executed
        error.completed = completed
        error.execution_ms = (time.perf_counter()-started)*1000
        raise
    except (duckdb.ParserException, duckdb.BinderException, duckdb.ConversionException, duckdb.InvalidInputException):
        # Raw engine errors may echo values. Only a fixed error class leaves here.
        error = SafeError('The SQL has a syntax, type or function argument error; use the authorised schema and explicit types.',
                          'execution', True, executed)
        error.execution_ms = (time.perf_counter()-started)*1000
        raise error from None
    except Exception:
        code = 'timeout' if timed_out.is_set() else 'execution'
        message = 'The SQL execution time limit was exceeded.' if timed_out.is_set() else 'SQL execution failed within the configured resource limits.'
        error = SafeError(message, code, False, executed)
        error.execution_ms = (time.perf_counter()-started)*1000
        raise error from None
    finally:
        timer.cancel()
        timer.join() if timer.ident is not None else None
        con.close()
