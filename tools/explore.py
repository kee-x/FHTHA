"""Read-only exploration: metadata and safe aggregates; never retrieve clinical text."""
import json
import os
from pathlib import Path

import duckdb


def explore() -> dict:
    con = duckdb.connect(os.environ['CLAIMS_DB'], read_only=True)
    def query(sql: str) -> dict:
        result = con.execute(sql)
        return {'columns': [c[0] for c in result.description], 'rows': result.fetchall()}
    tables = ['lookup', 'provider', 'doctor', 'ref_icd', 'drug', 'claim', 'claim_diagnosis', 'claim_drug']
    output = {'version': duckdb.__version__, 'schema': {}, 'counts': {}, 'analyses': {}}
    for table in tables:
        output['schema'][table] = query(f'DESCRIBE "{table}"')
        output['counts'][table] = query(f'SELECT count(*) AS rows FROM "{table}"')
        columns = [row[0] for row in output['schema'][table]['rows']]
        aggregates = ','.join(f'COUNT(*) FILTER(WHERE "{column}" IS NULL) AS "{column}_nulls"' for column in columns)
        output['analyses'][table+'_nulls'] = query(f'SELECT {aggregates} FROM "{table}"')
    output['csv_headers'] = {}
    import csv
    for table in tables:
        with (Path('csv')/(table+'.csv')).open(encoding='utf-8-sig',newline='') as stream:
            output['csv_headers'][table] = next(csv.reader(stream))
    statements = {
        'constraints': 'SELECT table_name, constraint_type FROM duckdb_constraints()',
        'lookup_categories': 'SELECT type, value, descr FROM lookup ORDER BY type, value',
        'countries': 'SELECT country_code, count(*) AS providers FROM provider GROUP BY 1 ORDER BY 1',
        'provider_types': 'SELECT type, count(*) AS providers FROM provider GROUP BY 1 ORDER BY 1',
        'specialties': 'SELECT specialty, count(*) AS doctors FROM doctor GROUP BY 1 ORDER BY 1',
        'visits': 'SELECT visit_type, count(*) AS claims FROM claim GROUP BY 1 ORDER BY 1',
        'status': '''SELECT approved_on IS NOT NULL AS approved, rejected_on IS NOT NULL AS rejected,
            voided_on IS NOT NULL AS voided, count(*) AS claims FROM claim GROUP BY 1,2,3 ORDER BY 1,2,3''',
        'dates': '''SELECT min(visit_date),max(visit_date),min(approved_on),max(approved_on),
            min(rejected_on),max(rejected_on),min(loaded_at),max(loaded_at),
            count(*) FILTER(WHERE approved_on::DATE < visit_date),
            count(*) FILTER(WHERE rejected_on::DATE < visit_date) FROM claim''',
        'money': '''SELECT currency_code, count(*) AS claims, min(currency_rate),max(currency_rate),
            median(currency_rate),count(*) FILTER(WHERE currency_rate IS NULL OR currency_rate<=0),
            count(*) FILTER(WHERE claim_amt IS NULL),count(*) FILTER(WHERE grand_total IS NULL),
            count(*) FILTER(WHERE claim_amt>grand_total),count(*) FILTER(WHERE claim_amt<0),
            min(claim_amt),max(claim_amt),min(grand_total),max(grand_total)
            FROM claim GROUP BY 1 ORDER BY 1''',
        'money_by_status': '''SELECT approved_on IS NOT NULL AS approved, count(*),
            count(*) FILTER(WHERE claim_amt=grand_total),count(*) FILTER(WHERE claim_amt=0),
            count(*) FILTER(WHERE grand_total=0) FROM claim GROUP BY 1''',
        'country_currency': '''SELECT p.country_code,c.currency_code,count(*) AS claims FROM claim c
            LEFT JOIN provider p ON c.provider_id=p.provider_id GROUP BY 1,2 ORDER BY 1,2''',
        'orphans': '''SELECT count(*) FILTER(WHERE p.provider_id IS NULL) AS missing_provider,
            count(*) FILTER(WHERE d.doctor_id IS NULL) AS missing_doctor,
            count(*) FILTER(WHERE c.visit_date IS NULL) AS missing_visit_date,
            count(*) FILTER(WHERE try_cast(c.doctor_id AS BIGINT) IS NULL) AS invalid_doctor_id
            FROM claim c LEFT JOIN provider p ON c.provider_id=p.provider_id
            LEFT JOIN doctor d ON try_cast(c.doctor_id AS BIGINT)=d.doctor_id''',
        'diagnosis_quality': '''SELECT count(*) AS relationships, count(DISTINCT claim_id) AS claims,
            count(*) FILTER(WHERE diagnosis_note IS NULL) AS missing_notes,
            min(length(diagnosis_note)) AS min_note_length,max(length(diagnosis_note)) AS max_note_length
            FROM claim_diagnosis''',
        'diagnosis_fanout': '''SELECT min(n),max(n),avg(n) FROM
            (SELECT claim_id,count(*) AS n FROM claim_diagnosis GROUP BY 1)''',
        'diagnosis_orphans': '''SELECT count(*) FILTER(WHERE c.claim_id IS NULL),
            count(*) FILTER(WHERE i.icd_id IS NULL) FROM claim_diagnosis cd
            LEFT JOIN claim c ON cd.claim_id=c.claim_id LEFT JOIN ref_icd i ON cd.icd_id=i.icd_id''',
        'drug_orphans': '''SELECT count(*) FILTER(WHERE c.claim_id IS NULL),
            count(*) FILTER(WHERE d.drug_id IS NULL) FROM claim_drug cd
            LEFT JOIN claim c ON cd.claim_id=c.claim_id LEFT JOIN drug d ON cd.drug_id=d.drug_id''',
        'no_claim_providers': 'SELECT count(*) FROM provider p WHERE NOT EXISTS (SELECT 1 FROM claim c WHERE c.provider_id=p.provider_id)',
        'provider_name_alias_candidates': '''SELECT count(*) AS normalized_name_groups,sum(n-1) AS additional_provider_ids
            FROM (SELECT lower(regexp_replace(name,'[^a-zA-Z0-9]','','g')) AS k,count(*) AS n
            FROM provider GROUP BY 1 HAVING count(*)>1)''',
        'doctor_id_shapes': '''SELECT count(*),count(*) FILTER(WHERE doctor_id IS NULL),
            count(*) FILTER(WHERE try_cast(doctor_id AS BIGINT) IS NULL) FROM claim''',
        'doctor_id_patterns': '''SELECT
            count(*) FILTER(WHERE regexp_full_match(doctor_id,'[0-9]+')) AS numeric,
            count(*) FILTER(WHERE regexp_full_match(doctor_id,'[0-9]+[.][0-9]+')) AS decimal_numeric,
            count(*) FILTER(WHERE regexp_full_match(doctor_id,'[0-9]+[,|; ].*')) AS list_like,
            min(length(doctor_id)),max(length(doctor_id)) FROM claim''',
        'claim_version_dates': '''SELECT loaded_at::DATE AS load_date,count(*) AS rows,
            count(DISTINCT claim_id) AS claims,
            count(*) FILTER(WHERE p.provider_id IS NULL) AS missing_provider,
            count(*) FILTER(WHERE visit_date>loaded_at::DATE) AS future_visit
            FROM claim c LEFT JOIN provider p USING(provider_id) GROUP BY 1 ORDER BY 1''',
        'claim_version_summary': '''SELECT count(*) AS distinct_safe_rows FROM
            (SELECT DISTINCT claim_id,provider_id,doctor_id,visit_date,approved_on,rejected_on,
            voided_on,currency_code,currency_rate,claim_amt,grand_total,visit_type,loaded_at FROM claim)''',
        'claim_version_ties': '''SELECT count(*) AS groups FROM (SELECT claim_id,loaded_at,count(*)
            FROM claim GROUP BY 1,2 HAVING count(*)>1)''',
        'claim_version_changes': '''SELECT count(*) AS claims,
            count(*) FILTER(WHERE providers>1) AS changed_provider,
            count(*) FILTER(WHERE amounts>1) AS changed_amount,
            count(*) FILTER(WHERE visits>1) AS changed_visit,
            count(*) FILTER(WHERE loads>1) AS changed_load FROM
            (SELECT claim_id,count(DISTINCT provider_id) AS providers,count(DISTINCT claim_amt) AS amounts,
            count(DISTINCT visit_date) AS visits,count(DISTINCT loaded_at) AS loads FROM claim GROUP BY 1)''',
    }
    keys = {'claim':'claim_id','provider':'provider_id','doctor':'doctor_id','drug':'drug_id','ref_icd':'icd_id',
            'claim_diagnosis':'claim_id,icd_id','claim_drug':'claim_id,drug_id','lookup':'type,value'}
    for table, key in keys.items():
        statements[f'{table}_duplicate_keys'] = f'SELECT count(*) AS groups, coalesce(sum(n-1),0) AS extra_rows FROM (SELECT count(*) AS n FROM "{table}" GROUP BY {key} HAVING count(*)>1)'
    for name, sql in statements.items():
        output['analyses'][name] = query(sql)
    con.close()
    return output


if __name__ == '__main__':
    destination = Path('docs/exploration_stats.json')
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(explore(), indent=2, default=str), encoding='utf-8')
    print('Safe aggregate exploration written to docs/exploration_stats.json')
