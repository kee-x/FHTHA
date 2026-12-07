from datetime import date

import duckdb
import pytest

from src.config import Limits
from src.database import connect, execute_sql
from src.errors import SafeError
from src.sql_guard import validate_sql


@pytest.mark.parametrize('sql', [
    'SELECT count(*) AS n FROM claim',
    "SELECT status,COUNT(DISTINCT claim_id) AS n FROM claim GROUP BY status ORDER BY n DESC",
    'SELECT p.provider_id, count(c.claim_id) AS n FROM provider p LEFT JOIN claim c ON c.provider_id=p.provider_id GROUP BY p.provider_id ORDER BY n DESC,p.provider_id',
    'WITH x AS (SELECT claim_id FROM claim) SELECT COUNT(*) FROM x',
    'SELECT count(*) FROM (SELECT claim_id FROM claim WHERE claim_amt>10) x',
    'SELECT c.claim_id FROM claim c WHERE EXISTS (SELECT 1 FROM claim_diagnosis d WHERE d.claim_id=c.claim_id)',
    'SELECT claim_id, row_number() OVER (PARTITION BY provider_id ORDER BY claim_amt DESC,claim_id) AS r FROM claim',
    'SELECT claim_id FROM claim UNION SELECT claim_id FROM claim_diagnosis',
    'SELECT "C"."claim_id" FROM "CLAIM" AS "C"',
    'SELECT count(*) FROM claim_diagnosis WHERE icd_id IN (SELECT icd_id FROM ref_icd)',
    "WITH m(month) AS (VALUES (DATE '2024-01-01'),(DATE '2024-02-01')) SELECT * FROM m ORDER BY month",
])
def test_legitimate_queries(database, sql):
    result = execute_sql(sql, date(2024,3,31))
    assert result.sql.startswith('SELECT * FROM (')
    assert result.execution_ms >= 0


@pytest.mark.parametrize('sql', [
    'DELETE FROM claim', 'DROP TABLE claim', 'UPDATE claim SET claim_amt=0',
    'CREATE TABLE x AS SELECT * FROM claim', "COPY claim TO 'out.csv'", 'PRAGMA version',
    "SET enable_external_access=true", 'INSTALL httpfs', 'LOAD httpfs',
    "ATTACH 'other.duckdb' AS other", 'SELECT 1; SELECT 2', 'SELECT 1;;',
    "SELECT * FROM read_csv_auto('secret.csv')", "SELECT read_blob('secret')",
    "SELECT * FROM 'secret.csv'", 'SELECT * FROM duckdb_tables()',
    'SELECT * FROM information_schema.tables', 'SELECT * FROM main.claim',
    'SELECT * FROM other.main.claim', 'SELECT * FROM unapproved',
    'SELECT diagnosis_note FROM claim_diagnosis',
    'SELECT count(diagnosis_note) FROM claim_diagnosis',
    "SELECT claim_id FROM claim_diagnosis WHERE diagnosis_note LIKE 'x%'",
    'SELECT claim_id FROM claim_diagnosis GROUP BY claim_id,diagnosis_note',
    'SELECT claim_id FROM claim_diagnosis ORDER BY diagnosis_note',
    'WITH x AS (SELECT diagnosis_note AS x FROM claim_diagnosis) SELECT count(*) FROM x',
    'SELECT upper("DIAGNOSIS_NOTE") FROM "CLAIM_DIAGNOSIS"',
    'SELECT d.name FROM doctor d', 'SELECT name FROM doctor',
    'SELECT count(*) FROM doctor WHERE name IS NOT NULL',
    'WITH x AS (SELECT * FROM doctor) SELECT x.name FROM x',
    'SELECT c FROM claim c', 'SELECT cd FROM claim_diagnosis cd',
    'SELECT to_json(c) FROM claim c', 'SELECT * REPLACE(diagnosis_note AS icd_id) FROM claim_diagnosis',
    'SELECT * FROM query(\'SELECT 1\')', "SELECT getenv('HOME')", "SELECT current_setting('enable_external_access')",
    'SELECT now()', 'SELECT CURRENT_DATE', "SELECT DATE 'today'", 'SELECT random()',
    "SELECT CAST(TRIM('XtodayX','X') AS DATE)",
    "SELECT CAST(name AS DATE) FROM provider",
    "WITH x(d) AS (SELECT ' today ') SELECT CAST(d AS DATE) FROM x",
    'SELECT sum(DISTINCT claim_amt) FROM claim',
    'WITH RECURSIVE x AS (SELECT 1 UNION ALL SELECT * FROM x) SELECT * FROM x',
    'WITH claim AS (SELECT 1 AS claim_id) SELECT * FROM claim',
    'PIVOT claim ON status USING count(*)', 'SELECT * FROM range(100)',
])
def test_rejected_queries(database, sql):
    with pytest.raises(SafeError):
        execute_sql(sql)


def test_wildcards_only_expand_safe_columns(database):
    result = execute_sql('SELECT * FROM claim_diagnosis LIMIT 1')
    assert result.columns == ['claim_id', 'icd_id']
    assert 'diagnosis_note' not in result.sql.lower()
    result = execute_sql('SELECT d.* FROM doctor d LIMIT 1')
    assert result.columns == ['doctor_id', 'specialty']
    assert 'SENTINEL' not in str(result.rows)


def test_configuration_is_locked(database):
    con = connect()
    try:
        for sql in ["SET enable_external_access=true", "SET memory_limit='1GB'", 'CREATE TABLE x(i INTEGER)']:
            with pytest.raises(duckdb.Error):
                con.execute(sql)
        assert con.execute("SELECT current_setting('enable_external_access')").fetchone() == (False,)
    finally:
        con.close()


def test_limits(database):
    with pytest.raises(SafeError, match='row limit'):
        execute_sql('SELECT * FROM claim', limits=Limits(max_rows=1))
    with pytest.raises(SafeError, match='size limit'):
        validate_sql('SELECT 1', Limits(max_sql_chars=2))
    with pytest.raises(SafeError, match='output size'):
        execute_sql('SELECT * FROM provider', limits=Limits(max_bytes=10))


def test_errors_do_not_echo_input(database):
    with pytest.raises(SafeError) as caught:
        execute_sql("SELECT CAST('PRIVATE_INPUT_SENTINEL' AS INTEGER)")
    assert 'PRIVATE_INPUT_SENTINEL' not in str(caught.value)


def test_rejection_precedes_database_access(monkeypatch):
    def forbidden_connection(*args,**kwargs):
        pytest.fail('Rejected SQL must not open a database connection.')
    monkeypatch.setattr(duckdb,'connect',forbidden_connection)
    with pytest.raises(SafeError):
        execute_sql('SELECT diagnosis_note FROM claim_diagnosis')
