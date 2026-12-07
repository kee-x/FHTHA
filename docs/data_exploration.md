# Read-only data exploration

Source: supplied `schema.sql`, actual DuckDB metadata and safe aggregate queries in `tools/explore.py`. Reproducible machine-readable evidence: `exploration_stats.json`. DuckDB 2.0.1. No clinical notes or doctor names were retrieved. Counts below describe this supplied file only; none are runtime constants.

## Entities and grains

No primary/foreign key constraints are declared. Eight tables match schema.sql.

CSV headers were also read (never clinical rows) and recorded alongside metadata. NULL counts were aggregated for every source column: only the status timestamps contain NULLs in this supplied file; empty doctor IDs are non-null but invalid. A normalised business-name check finds 12 provider-name alias candidate groups (12 additional IDs). These are retained as separate providers because punctuation/case similarity does not establish legal identity; a master-data crosswalk is required to merge them.

| Table | Observed rows | Grain and relationship |
|---|---:|---|
| claim | 82,549 | Version of claim; 60,000 distinct claim IDs; later `loaded_at` versions change amounts/status |
| provider | 412 | One provider per provider_id; provider.type is a numeric lookup code |
| doctor | 120 | One doctor per doctor_id; specialty is a lookup code |
| ref_icd | 150 | One diagnosis reference per icd_id; standard code/description, not patient notes |
| drug | 200 | One drug per drug_id |
| claim_diagnosis | 91,274 | Claim-to-diagnosis link, potentially repeated; 4,103 extra duplicate key rows |
| claim_drug | 60,042 | Drug line, not unique by (claim_id, drug_id); repeats may be separate dispensing lines |
| lookup | 24 | Type/code/description; five duplicate region keys, all identical descriptions |

Claim joins many-to-one to provider by provider_id and doctor by TRY_CAST(claim.doctor_id AS BIGINT). Claim.doctor_id is VARCHAR; 16,872 rows cannot be cast. It is never exposed as raw text in the logical schema. Diagnosis links join claim_id to canonical claim, icd_id to ref_icd. Drug lines join claim_id and drug_id. Both bridges can multiply a claim; combining them multiplies further. Lookup joins must constrain type and deduplicate first; numeric provider codes require TRY_CAST(lookup.value AS BIGINT).

## Meaning and quality

`visit_date` is the only service/visit date. `approved_on`, `rejected_on`, `voided_on` are status events; there is no explicit status column or submission date. `loaded_at` is a version ingestion timestamp, not a substitute for service/approval date. `claim_amt` and `grand_total` are non-null and positive here, with claim_amt below grand_total in every row. There is no explicit approved-payment field: calling claim_amt the claimable amount and grand_total submitted gross amount is an assumption, not a verified financial definition.

17,815 claim IDs have multiple versions; 4,246 change claim_amt. No (claim_id, loaded_at) ties in this file. Provider and visit date do not change across versions. Raw status combinations: 20,649 pending-only rows, 12,446 rejected-only, 40,373 approved-only, 4,801 approved plus voided, 4,280 approved plus rejected. Counting approval timestamps alone counts reversals. Canonical status uses effective events known by the reference date with voided > rejected > approved > pending precedence.

30,815 claim versions lack matching provider and doctor dimensions. Preserve them as Unknown for all-country totals; specific country/specialty filters cannot attribute them. 1,871 diagnosis links lack an ICD reference; no link lacks a claim. Drug links have no observed orphans. Diagnosis fan-out ranges 1-6 rows per claim; the bridge covers 60,000 distinct claims. No provider lacks claims in this file, but tests must include inactive providers.

Visit dates range from 2024-11-30 to 2099-12-21; status/load timestamps run from 2024-12-01 to 2026-12-02. 308 approval rows and 111 rejection rows precede visit_date. These anomalies must be disclosed; they are not silently corrected. Agent reference-date views exclude future visits and versions loaded after the reference day's exclusive end. They cannot reconstruct events before ingestion.

Safe categories: provider countries SG, MY, ID, VN. Types GP, Specialist, Dental, Hospital; specialties General Practice, Cardiology, Dermatology, Orthopaedics; visits Sickness, Injury, Not Applicable; drugs Generic, Proprietary, Unknown. These are observations, not hard-coded runtime dictionaries; labels come from lookup.

## Currency evidence and strategy

Currency is on each claim (visit), not inferred from provider country. Observed SGD rate 1, MYR rate 3.3, IDR rate 11,500. Rates are constant within these currencies in this file, positive and non-null. VN providers have SGD claims, so country-to-currency inference would be incorrect. No rate table, target currency metadata, effective date or source is present.

The magnitudes support the documented assumption that currency_rate is local units per SGD; conversion divides claim_amt (or grand_total) by the row rate. Use the stored claim-level rate, never current external FX or these observed constants. SGD needs no conversion. Exact market-date conversion is unavailable. Missing/nonpositive/nonfinite rates or unknown currencies yield NULL converted amounts and explicit unavailable counts. Suppress a mixed total when any contributing amount is unavailable; do not present a partial sum as complete. Round only final aggregates. See ASSUMPTIONS.md.

## Privacy

`claim_diagnosis.diagnosis_note` is restricted clinical free text. Exploration inspected only NULL counts and lengths (0-71 characters). `doctor.name` is identifying and excluded. Claim IDs are synthetic analytical identifiers; provider names are business network names required for provider rankings. Ref_icd descriptions and drug names are reference vocabularies. The model receives only static authorised schema and semantics, never data records or dimension values. Treat provider/reference text in results as untrusted display content. Real deployments require review of identifiers, tenant isolation and small-cohort disclosure controls.

## Analytical pitfalls

Deduplicate versions before summing; distinct IDs alone do not fix duplicated money. Deduplicate claim-diagnosis pairs for incidence and use EXISTS or preaggregation for monetary filters. Never SUM(DISTINCT amount). Count visits as distinct claim IDs because no visit/patient identifier exists. Do not add diagnosis counts across diagnoses as if they were disjoint claims. Zero-fill monthly periods using deterministic month boundaries, distinguish zero activity from missing monetary/rate data, and use stable ID tie-breakers in rankings.
