-- Independently authored evaluation-only queries over the authorised logical schema.
-- Braced date/VALUES placeholders are filled ONLY from deterministic Python dates.
-- These templates are never imported by production code.

-- name: Q1
SELECT COUNT(DISTINCT claim_id) AS approved_claims
FROM claim WHERE status='approved'
AND approved_on >= DATE '{last_month_start}' AND approved_on < DATE '{last_month_end}';

-- name: Q2
WITH months(month) AS (VALUES {months_12}),
a AS (
 SELECT DATE_TRUNC('month',approved_on) AS month,
 COUNT(*) FILTER(WHERE amount_unavailable) AS unavailable_amount_count,
 CASE WHEN COUNT(*) FILTER(WHERE amount_unavailable)>0 THEN NULL
 ELSE ROUND(SUM(claim_amount_sgd),2) END AS approved_amount_sgd
 FROM claim WHERE status='approved'
 AND approved_on>=DATE '{months_12_start}' AND approved_on<DATE '{months_12_end}' GROUP BY 1
)
SELECT m.month,CASE WHEN a.month IS NULL THEN 0 ELSE a.approved_amount_sgd END AS approved_amount_sgd,
COALESCE(a.unavailable_amount_count,0) AS unavailable_amount_count
FROM months m LEFT JOIN a ON m.month=a.month ORDER BY m.month;

-- name: Q3
SELECT COALESCE(p.country_code,'Unknown') AS country,
CASE WHEN COUNT(*) FILTER(WHERE c.amount_unavailable)>0 THEN NULL ELSE ROUND(AVG(c.claim_amount_sgd),2) END AS average_claim_sgd,
COUNT(*) FILTER(WHERE c.amount_unavailable) AS unavailable_amount_count
FROM claim c LEFT JOIN provider p ON c.provider_id=p.provider_id
WHERE c.status<>'voided' GROUP BY 1 ORDER BY 1;

-- name: Q4
WITH a AS (
 SELECT p.provider_id,p.name AS provider,
 CASE WHEN COUNT(c.claim_id) FILTER(WHERE c.amount_unavailable)>0 THEN NULL ELSE COALESCE(ROUND(SUM(c.claim_amount_sgd),2),0) END AS claim_amount_sgd,
 COUNT(c.claim_id) FILTER(WHERE c.amount_unavailable) AS unavailable_amount_count
 FROM provider p LEFT JOIN claim c ON p.provider_id=c.provider_id AND c.status<>'voided'
 GROUP BY p.provider_id,p.name
), ranked AS (
 SELECT *,ROW_NUMBER() OVER(ORDER BY claim_amount_sgd DESC NULLS LAST,provider_id) AS rank_position FROM a
)
SELECT provider_id,provider,claim_amount_sgd,unavailable_amount_count,
NOT EXISTS(SELECT 1 FROM a WHERE unavailable_amount_count>0) AS ranking_available
FROM ranked WHERE rank_position<=10 OR EXISTS(SELECT 1 FROM a WHERE unavailable_amount_count>0)
ORDER BY claim_amount_sgd DESC NULLS LAST,provider_id;

-- name: Q5
SELECT p.type AS type_code,COALESCE(l.descr,'Unknown') AS provider_type,COUNT(DISTINCT p.provider_id) AS providers
FROM provider p LEFT JOIN lookup l ON l.type='PROVIDER_TYPE' AND TRY_CAST(l.value AS BIGINT)=p.type
GROUP BY p.type,l.descr ORDER BY p.type;

-- name: Q6
SELECT COALESCE(i.icd_code,'Unknown') AS diagnosis_code,COALESCE(i.descr,'Unknown') AS diagnosis,
COUNT(DISTINCT c.claim_id) AS claims
FROM claim c JOIN claim_diagnosis cd ON c.claim_id=cd.claim_id
LEFT JOIN ref_icd i ON cd.icd_id=i.icd_id WHERE c.status<>'voided'
GROUP BY 1,2 ORDER BY claims DESC,diagnosis_code LIMIT 10;

-- name: Q7
SELECT COALESCE(l.descr,'Unknown') AS specialty,COUNT(DISTINCT c.claim_id) AS claims
FROM claim c LEFT JOIN doctor d ON c.doctor_id=d.doctor_id
LEFT JOIN lookup l ON l.type='SPECIALTY' AND l.value=d.specialty
WHERE c.status<>'voided' GROUP BY 1 ORDER BY claims DESC,specialty LIMIT 1;

-- name: Q8
WITH months(month) AS (VALUES {months_6}),countries(country) AS (VALUES ('SG'),('MY')),
a AS (
 SELECT DATE_TRUNC('month',c.visit_date) AS month,p.country_code AS country,
 COUNT(DISTINCT c.claim_id) AS visits,COUNT(*) FILTER(WHERE c.amount_unavailable) AS unavailable_amount_count,
 CASE WHEN COUNT(*) FILTER(WHERE c.amount_unavailable)>0 THEN NULL ELSE ROUND(SUM(c.claim_amount_sgd),2) END AS claim_amount_sgd
 FROM claim c JOIN provider p ON c.provider_id=p.provider_id
 WHERE c.status<>'voided' AND p.country_code IN ('SG','MY')
 AND c.visit_date>=DATE '{months_6_start}' AND c.visit_date<DATE '{months_6_end}' GROUP BY 1,2
)
SELECT m.month,k.country,CASE WHEN a.month IS NULL THEN 0 ELSE a.claim_amount_sgd END AS claim_amount_sgd,
COALESCE(a.visits,0) AS visits,COALESCE(a.unavailable_amount_count,0) AS unavailable_amount_count
FROM months m CROSS JOIN countries k LEFT JOIN a ON a.month=m.month AND a.country=k.country
ORDER BY m.month,k.country;

-- name: Q9
SELECT COUNT(DISTINCT claim_id) AS rejected_claims FROM claim
WHERE status='rejected' AND rejected_on>=DATE '{quarter_start}' AND rejected_on<DATE '{quarter_end}';

-- name: N1
SELECT COALESCE(p.country_code,'Unknown') AS country,COALESCE(l.descr,'Unknown') AS provider_type,
COUNT(DISTINCT c.claim_id) AS claims FROM claim c LEFT JOIN provider p ON c.provider_id=p.provider_id
LEFT JOIN lookup l ON l.type='PROVIDER_TYPE' AND TRY_CAST(l.value AS BIGINT)=p.type
WHERE c.status<>'voided' GROUP BY 1,2 ORDER BY 1,2;

-- name: N2
WITH months(month) AS (VALUES {months_3}),a AS (
SELECT DATE_TRUNC('month',rejected_on) AS month,COUNT(DISTINCT claim_id) AS rejected_claims
FROM claim WHERE status='rejected' AND rejected_on>=DATE '{months_3_start}' AND rejected_on<DATE '{months_3_end}' GROUP BY 1
)
SELECT m.month,COALESCE(a.rejected_claims,0) AS rejected_claims FROM months m LEFT JOIN a ON m.month=a.month ORDER BY m.month;

-- name: N3
SELECT COUNT(*) AS drug_count FROM drug;
