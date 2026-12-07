"""Explicit logical schema; physical extra columns never become authorised."""

SAFE_SCHEMA = {
    'claim': {'claim_id':'BIGINT','provider_id':'BIGINT','doctor_id':'BIGINT','visit_date':'DATE',
              'approved_on':'TIMESTAMP','rejected_on':'TIMESTAMP','voided_on':'TIMESTAMP',
              'currency_code':'VARCHAR','currency_rate':'DOUBLE','claim_amt':'DECIMAL(18,2)',
              'grand_total':'DECIMAL(18,2)','visit_type':'VARCHAR','loaded_at':'TIMESTAMP',
              'status':'VARCHAR','claim_amount_sgd':'DOUBLE','submitted_amount_sgd':'DOUBLE',
              'amount_unavailable':'BOOLEAN','submitted_amount_unavailable':'BOOLEAN'},
    'provider': {'provider_id':'BIGINT','name':'VARCHAR','type':'BIGINT','country_code':'VARCHAR','region':'VARCHAR'},
    'doctor': {'doctor_id':'BIGINT','specialty':'VARCHAR'},
    'ref_icd': {'icd_id':'BIGINT','icd_code':'VARCHAR','descr':'VARCHAR'},
    'drug': {'drug_id':'BIGINT','name':'VARCHAR','type':'VARCHAR'},
    'claim_diagnosis': {'claim_id':'BIGINT','icd_id':'BIGINT'},
    'claim_drug': {'claim_id':'BIGINT','drug_id':'BIGINT','qty':'INTEGER','cost':'DECIMAL(18,2)'},
    'lookup': {'type':'VARCHAR','value':'VARCHAR','descr':'VARCHAR'},
}

PHYSICAL_COLUMNS = {table: list(columns) for table, columns in SAFE_SCHEMA.items()}
PHYSICAL_COLUMNS['claim'] = list(SAFE_SCHEMA['claim'])[:13]


def schema_context() -> dict:
    return SAFE_SCHEMA
