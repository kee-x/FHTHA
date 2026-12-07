# Engineering decisions

## Scope and workflow

Follow the ten phases in TASKS.md. Preserve supplied database and CSVs. Deliver a source ZIP without publishing private assets. Reference answers are evaluation assets, never production routing. A single model interprets analytical intent; deterministic Python owns standard SQL compilation, execution, dates, policy and answers. No multi-agent framework or frontend is needed.

## Verification evidence

Current automated evidence is stored in evaluation/test_results.xml; the live local-model evaluation is recorded in evaluation/qwen_results.json. The earlier evaluation/results.json and evaluation/modified_results.json are credential-unavailable baselines, retained for provenance. Local protocol tests and scripted planners are not described as model accuracy.

## Composable semantic compilation (2026-12-07)

Real Qwen direct-SQL tests exposed a 600-second monthly timeout, cumulative-month logic, missing quality indicators, an invented approval/current-month filter on an all-time ranking, and unresolved columns. Raw attempts are retained in evaluation/qwen_initial_results.json, qwen_first_full_attempt.json and the probe files. Moving repeated business rules into a small compiler was more reliable than adding question-specific prompts. The model now selects a validated combination of metrics, dimensions, status, relative period, country filters and ranking. Python compiles those combinations with no access to question strings or evaluation templates. This is a domain semantic layer, not public-question routing or answer replay. Arbitrary analyses can still use guarded SQL fallback/direct SQL mode; their accuracy is not established by the standard-metric results.

Compiler tests compare independent reference values at three dates on synthetic data with missing FX, orphan dimensions, duplicate bridges, zero months, inactive providers and unavailable rankings. Separate tests exercise invalid/injection inputs and the actual HTTP/CLI semantic-plan contract. Serving uses the same Qwen weights and parameters; thinking is disabled to keep typed interpretation economical. A compact calendar also reduces the optional direct-SQL prompt without changing period boundaries.

## Canonical logical relations instead of raw-table prompts

Exploration found 82,549 physical rows for 60,000 claims, version changes, overlapping status events, duplicate diagnosis links and missing dimensions. Prompts alone cannot reliably make every generated query compensate. Read-only TEMP views provide a shared latest-known claim grain and remove restricted columns before arbitrary query evaluation. Alternative: repeat cleaning CTEs in every model query; rejected for repeated logic and fragility. Alternative: materialise a second cleaned database; rejected because evaluators swap CLAIMS_DB and the supplied file must remain untouched.

Safe views do not create file-level access controls; the AST guard remains mandatory. Fully qualified physical access is trusted factory code only. Unknown fields are never exposed automatically. Dimension keys are checked before joins; missing attribution is preserved with LEFT JOIN/Unknown. Similar business provider names remain distinct IDs pending owner crosswalk.

## Snapshot and status conventions

Filter loaded_at before the supplied reference day's exclusive end, then take latest version per claim. An old version is not replaced by one not yet ingested. Hide future visits and status events. Voided > rejected > approved > pending describes net status, avoiding counting reversals as active approvals. Alternative: count every approval event regardless of reversal; valid for gross event reporting but not chosen for these snapshot questions. No source history can prove a complete event-time ledger. Tie ordering uses safe columns; conflicting versions still require owner review.

## Monetary meaning and FX

claim_amt is treated as claimable, grand_total as submitted gross, not verified payment. Rate magnitudes support local units per SGD, so divide using the stored claim-specific rate. This is a disclosed inference; there is no rate target/effective-date metadata. No external FX service is used: offline reproducibility and unknown rate-date semantics outweigh unverified market precision. Missing/nonpositive/nonfinite rates produce NULL; quality counts accompany metrics and incomplete groups must not masquerade as complete totals. FLOAT conversion plus final rounding is adequate for assignment BI but not audited accounting. Avoid currency constants and country-based currency inference.

## Fail-closed SQL subset

SQLGlot AST parsing, explicit structural/function/type allowlists, schema qualification and post-resolution checks precede canonical SQL emission and revalidation. A positive list rejects new features until reviewed. This excludes some legitimate SQL, a deliberate trade-off. COUNT/SUM/AVG/joins/CTEs/EXISTS/set operations/windows/date arithmetic remain supported. Wildcards expand only safe columns; whole-row objects and arbitrary temporal text casts are blocked. Regex appears only in convenience question screening and ISO literal validation, never as the SQL security boundary. Engine read-only mode and locked external/extension settings add defence in depth.

## Planner and response design

One primary OpenAI-compatible Chat Completions call combines interpretation and SQL. LangGraph has two nodes: plan and execute, with a maximum two-repair back-edge. More agents, RAG, vector storage or an answer-synthesis call add cost without a demonstrated need. Pydantic validates JSON in all provider modes. Explicit json_schema/json_object/text modes avoid silent extra calls; SDK retries are disabled. Model prose is not factual evidence and is not copied into numerical answers. Python formats every returned row and static documented conventions; no charts were prioritised over correctness.

## Execution limits and telemetry

Read-only DuckDB 2.0.1 was tested with external access, autoload/autoinstall, unsigned/community extensions disabled and lock_configuration=true. A startup enable_logging option was rejected by this installed build; it was removed and the default native logging state checked separately. No failure was silently ignored. Query memory/thread/spill limits plus an interrupt timer and output/SQL-size caps limit abuse; OS isolation remains future work. Actual completed SQL and failed attempts are distinct. Proposals/rejections use fingerprints, sanitised errors are fixed strings and timings use perf_counter. Framework tracing is forcibly disabled to avoid inherited external telemetry.

## Dependencies and packaging

Runtime: DuckDB, SQLGlot, Pydantic, LangGraph, OpenAI SDK, dotenv and YAML; pytest is development-only, ReportLab/PyMuPDF reporting-only. All roots are pinned and requirements.lock records the tested transitive environment. Python was installed project-locally because the host had no registered runtime. PyMuPDF was pinned to 1.26.7 to avoid an unnecessary layout/ONNX dependency tree in the newest package; unused packages were removed from the environment. No system-wide software, data publishing or commits were performed.

## Evaluation interpretation

Gold SQL is independently authored in evaluation/, never imported into production. It executes through the same safe logical schema; hand-computed fixture expectations independently validate view semantics so a shared view bug is less likely to hide. Value comparison tolerates order/aliases and half-cent rounding but requires reference quality columns. Pivots/alternate interpretations may need reviewer adjudication. Missing credentials are recorded as unmeasured, not as successful accuracy or fabricated numerical agent answers. Error/refusal latency is labelled separately from successful inference latency.

## Local Qwen configuration follow-up

Added an Ollama Modelfile/env example for Qwen3 8B, a configurable model request timeout and optional provider-supported reasoning_effort. Defaults preserve existing provider behavior. The initial local baseline used JSON Schema mode, 16K context and thinking disabled; context/cache requires additional memory beyond quantized weights. Evaluator subprocess timeout scales with all three possible model attempts plus setup time. At that stage the local server/model had not been installed or run; subsequent checks are recorded below. Original credential-unavailable JSON remains a baseline snapshot.

After the user downloaded Qwen, connected Ollama 0.40.21 and created the same-weight claims-qwen8b profile. Initial thinking-disabled requests incorrectly classified the drug-count question. Moving reviewed schema/business/date context into the system message corrected provenance; the untrusted user message contains only question/repair. A thinking-enabled CLI request then returned the independently verified drug count of 200 in 206.769 seconds, one call, zero retries. That historical example enabled thinking with a 600-second timeout; full analytical accuracy was then unmeasured. No private reasoning was logged. CLI tests were isolated from the real .env to prevent accidental model calls, and 140 tests passed at that stage. The current semantic-mode configuration and broader measured evidence supersede this one-question setup.
