import os
import duckdb
from sqlglot import parse_one
from sqlglot.optimizer.qualify import qualify

c = duckdb.connect(os.environ['CLAIMS_DB'], read_only=True, config={
    'enable_external_access': 'false', 'autoload_known_extensions': 'false',
    'autoinstall_known_extensions': 'false', 'allow_unsigned_extensions': 'false',
    'allow_community_extensions': 'false', 'memory_limit': '256MB',
    'threads': '1', 'max_temp_directory_size': '0B',
})
db = c.execute('SELECT current_database()').fetchone()[0].replace('"', '""')
c.execute(f'CREATE TEMP VIEW claim AS SELECT claim_id FROM "{db}".main.claim')
print('Temporary view:', c.execute('DESCRIBE claim').fetchall())
print('Settings:', c.execute("SELECT name,value FROM duckdb_settings() WHERE name IN ('enable_external_access','lock_configuration','allow_unsigned_extensions','autoload_known_extensions','autoinstall_known_extensions','memory_limit','threads','max_temp_directory_size','allow_community_extensions','enable_logging')").fetchall())
c.execute('SET lock_configuration=true')
print('Read-only analytical result:', c.execute('SELECT count(*) FROM claim').fetchone())
for sql in ['select count(*) from claim', 'with x as (select * from claim) select * from x', 'select c from claim c']:
    try:
        tree = qualify(parse_one(sql, read='duckdb'), dialect='duckdb', schema={'claim': {'claim_id': 'BIGINT'}})
        print('Qualified:', tree.sql(dialect='duckdb'))
    except Exception as error:
        print('Qualification error class:', type(error).__name__)
c.close()
for sql in ["SELECT date_trunc('month',visit_date), sum(claim_amt) FILTER(WHERE claim_amt>0) FROM claim GROUP BY 1",
            "WITH m(month) AS (VALUES (DATE '2026-01-01')) SELECT * FROM m",
            'SELECT count(DISTINCT c.claim_id) OVER (PARTITION BY c.provider_id) FROM claim c',
            "SELECT CASE WHEN sum(x)>0 THEN round(avg(x),2) ELSE NULL END FROM (SELECT 1 x)"]:
    tree = parse_one(sql, read='duckdb')
    print('AST classes:', sorted({type(n).__name__ for n in tree.walk()}))
