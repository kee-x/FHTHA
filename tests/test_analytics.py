from datetime import date

import duckdb
import pytest

from src.config import Limits
from src.database import execute_sql
from src.errors import SafeError

AS_OF = date(2024,3,31)


def test_canonical_grain_and_status(database):
    result = execute_sql('SELECT status,count(*) AS n FROM claim GROUP BY status ORDER BY status', AS_OF)
    assert result.rows == [('approved',3),('pending',2),('rejected',1),('voided',1)]
    assert execute_sql('SELECT count(*) FROM claim',date(2024,1,31)).rows == [(1,)]
    assert execute_sql('SELECT claim_amt FROM claim WHERE claim_id=1',date(2024,1,31)).rows[0][0] == 100
    assert execute_sql('SELECT claim_amt FROM claim WHERE claim_id=1',AS_OF).rows[0][0] == 120


def test_currency_conversion_and_unknowns(database):
    rows = execute_sql('SELECT claim_id,claim_amount_sgd,amount_unavailable FROM claim ORDER BY claim_id',AS_OF).rows
    assert rows[0] == (1,120,False)
    assert rows[1] == (2,100,False)
    assert rows[3] == (4,None,True)
    assert rows[-2] == (7,200,False)
    assert rows[-1] == (8,None,True)
    result = execute_sql("SELECT CASE WHEN count(*) FILTER(WHERE amount_unavailable)>0 THEN NULL ELSE sum(claim_amount_sgd) END AS total_sgd, count(*) FILTER(WHERE amount_unavailable) AS unavailable FROM claim WHERE status<>'voided'",AS_OF)
    assert result.rows == [(None,2)]


def test_approved_period_and_money(database):
    rows = execute_sql("SELECT count(DISTINCT claim_id),sum(claim_amount_sgd) FROM claim WHERE status='approved' AND approved_on>=DATE '2024-02-01' AND approved_on<DATE '2024-03-01'",AS_OF).rows
    assert rows == [(2,220)]


def test_diagnosis_distinct_and_amount_at_claim_grain(database):
    result = execute_sql("SELECT d.icd_id,count(DISTINCT c.claim_id) AS n FROM claim c JOIN claim_diagnosis d ON c.claim_id=d.claim_id WHERE c.status<>'voided' GROUP BY d.icd_id ORDER BY d.icd_id",AS_OF)
    assert result.rows == [(10,2),(20,1)]
    result = execute_sql("SELECT sum(c.claim_amount_sgd) FROM claim c WHERE c.status<>'voided' AND EXISTS(SELECT 1 FROM claim_diagnosis d WHERE d.claim_id=c.claim_id)",AS_OF)
    assert result.rows == [(220,)]


def test_inactive_provider_and_lookup_dedup(database):
    result = execute_sql('SELECT p.provider_id,count(c.claim_id) AS n FROM provider p LEFT JOIN claim c ON p.provider_id=c.provider_id GROUP BY p.provider_id ORDER BY p.provider_id',AS_OF)
    assert result.rows[-1] == (3,0)
    assert execute_sql("SELECT count(*) FROM lookup WHERE type='PROVIDER_REGION'",AS_OF).rows == [(1,)]


def test_zero_months_vs_missing_amount(database):
    sql = """WITH m(month) AS (VALUES(DATE '2023-12-01'),(DATE '2024-01-01'),(DATE '2024-02-01'),(DATE '2024-03-01')),
        a AS (SELECT DATE_TRUNC('month',visit_date) AS month,COUNT(*) AS claims,
        COUNT(*) FILTER(WHERE amount_unavailable) AS unavailable,
        CASE WHEN count(*) FILTER(WHERE amount_unavailable)>0 THEN NULL ELSE sum(claim_amount_sgd) END AS amount_sgd
        FROM claim WHERE status<>'voided' GROUP BY 1)
        SELECT m.month,COALESCE(a.claims,0),CASE WHEN a.claims IS NULL THEN 0 ELSE a.amount_sgd END,COALESCE(a.unavailable,0)
        FROM m LEFT JOIN a ON m.month=a.month ORDER BY m.month"""
    rows = execute_sql(sql,AS_OF).rows
    assert rows == [(date(2023,12,1),0,0,0),(date(2024,1,1),1,120,0),
                    (date(2024,2,1),3,380,0),(date(2024,3,1),2,None,2)]


def test_empty_tables(database):
    con = duckdb.connect(str(database))
    con.execute('DELETE FROM claim')
    con.close()
    assert execute_sql('SELECT count(*) FROM claim',AS_OF).rows == [(0,)]
    assert execute_sql('SELECT claim_id FROM claim',AS_OF).rows == []
    assert execute_sql('SELECT sum(claim_amount_sgd) FROM claim',AS_OF).rows == [(None,)]


def test_execution_timeout(database):
    sql = 'SELECT SUM(a.claim_amt+b.claim_amt+c.claim_amt+d.claim_amt+e.claim_amt+f.claim_amt) FROM claim a CROSS JOIN claim b CROSS JOIN claim c CROSS JOIN claim d CROSS JOIN claim e CROSS JOIN claim f'
    with pytest.raises(SafeError) as error:
        execute_sql(sql,AS_OF,Limits(timeout_seconds=0.00001))
    assert error.value.code == 'timeout'


@pytest.mark.parametrize('rate',[0,-1,float('inf'),float('nan')])
def test_invalid_currency_rates(database,rate):
    con=duckdb.connect(str(database))
    con.execute('UPDATE claim SET currency_rate=? WHERE claim_id=2',[rate])
    con.close()
    assert execute_sql('SELECT claim_amount_sgd,amount_unavailable FROM claim WHERE claim_id=2',AS_OF).rows==[(None,True)]


def test_dimension_duplicates_fail_closed(database):
    con=duckdb.connect(str(database))
    con.execute("INSERT INTO provider VALUES (1,'Conflicting',1,'SG','C')")
    con.close()
    with pytest.raises(SafeError,match='Dimension keys'):
        execute_sql('SELECT count(*) FROM claim',AS_OF)


def test_numeric_lookup_duplicates_do_not_multiply(database):
    con=duckdb.connect(str(database))
    con.execute("INSERT INTO lookup VALUES ('PROVIDER_TYPE','1','GP')")
    con.close()
    result=execute_sql("SELECT count(*) FROM provider p JOIN lookup l ON l.type='PROVIDER_TYPE' AND TRY_CAST(l.value AS BIGINT)=p.type",AS_OF)
    assert result.rows==[(3,)]


def test_submitted_and_claimable_missingness_are_independent(database):
    con=duckdb.connect(str(database))
    con.execute('UPDATE claim SET grand_total=NULL WHERE claim_id=2')
    con.close()
    result=execute_sql('SELECT claim_id,amount_unavailable,submitted_amount_unavailable,submitted_amount_sgd FROM claim WHERE claim_id IN (2,8) ORDER BY claim_id',AS_OF)
    assert result.rows==[(2,False,True,None),(8,True,False,20)]


def test_conversion_overflow_is_unavailable(database):
    con=duckdb.connect(str(database))
    con.execute('UPDATE claim SET currency_rate=1e-320 WHERE claim_id=2')
    con.close()
    result=execute_sql('SELECT claim_amount_sgd,amount_unavailable,submitted_amount_sgd,submitted_amount_unavailable FROM claim WHERE claim_id=2',AS_OF)
    assert result.rows==[(None,True,None,True)]
