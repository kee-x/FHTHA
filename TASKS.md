# Implementation checklist

Items are checked only after their deliverables have been inspected or tested.

- [x] 1. Explore supplied schema and data read-only; document grains, quality, privacy and currency evidence.
- [x] 2. Define semantic layer and explicit business assumptions.
- [x] 3. Document lightweight architecture and dependency choices.
- [x] 4. Implement and verify shared deterministic SQL guard and restricted connections (66 security tests pass).
- [x] 5. Implement typed, single-model agent workflow with bounded repair (scripted and protocol tests).
- [x] 6. Implement JSON CLIs, deterministic answers and observability (actual subprocess tests).
- [x] 7. Execute deterministic accuracy, security, date and application tests (186 pass; evaluation/test_results.xml).
- [x] 8. Test modified data/reference dates and build evaluation harness (fixture tests and real CLI attempts).
- [x] 9. Complete reproducible setup and documentation (fresh locked environment installed offline; SQL CLI verified).
- [x] 10. Finish live evaluations, regenerate/render/inspect the current PDF and verify the source ZIP.

## Sequence and verification plan

Explore metadata and safe aggregates first, then record assumptions before implementing SQL generation. Use one shared SQL interface for agent, SQL CLI and independent references. Validate ASTs against an explicit safe schema, execute only canonical validated SQL on hardened read-only connections, and test adversarial queries. Unit and subprocess tests use scripted model responses; live evaluation remains separately identified if credentials are unavailable. Reference queries remain evaluation-only. Report actual measurements and incomplete checks candidly.

## Historical verification limits (before model configuration)

At that stage LLM_MODEL, LLM_BASE_URL and LLM_API_KEY were unavailable. The original CLI evaluation returned valid JSON for all cases, but only Q10 was a verified answer. Those credential-unavailable baseline JSON files remain separately labelled; they are not included in current live pass counts. Candidate manual review and data-owner approval are not claimed.

## Local-model configuration follow-up (2026-12-06)

- [x] Add Qwen3 8B Ollama Modelfile and environment example.
- [x] Support optional model timeout and reasoning_effort; extend evaluator timeout for slow local inference.
- [x] Verify default configuration, invalid timeout rejection, SDK options and all three HTTP output modes: `python -m pytest -q --tb=short` passed 140 tests.
- [x] After the user downloaded Qwen, connect running Ollama and verify one real end-to-end inference (200 drugs; one call, zero retries; 206.769 seconds).
- [x] Evaluate Qwen accuracy and regenerate submission evidence (completed 2026-12-07; current results below).

The credential-unavailable evaluation JSON remains a baseline snapshot. The current test XML and PDF are regenerated from newer evidence.

Real smoke evidence: evaluation/qwen_smoke_success.json and evaluation/qwen_smoke_summary.json. Initial misclassifications are preserved separately. At this historical one-question stage, the full evaluation was outstanding. The original 140-test evidence remains in evaluation/local_model_test_results.xml.

## Submission completion (2026-12-07)

- [x] Replace fragile standard raw-SQL generation with composable semantic compilation; no question matching, replay or imports from evaluation SQL.
- [x] Verify compiler combinations against independent references at three dates, including missing FX, zero months, orphan dimensions, deduplicated bridges and unavailable rankings.
- [x] Pass 186 tests in a fresh locked environment; evaluation/test_results.xml.
- [x] Verify a fresh 51-package install and required SQL command; evaluation/setup_verification.json. Cache install took 12.24 seconds; internet/model download time was not measured.
- [x] Finish final real-model evaluations: 20/20 main cases and 10/10 public cases on a changed database/date. Source fingerprints match.
- [x] Regenerate and inspect all eight PDF pages; all 10 public headings, actual SQL, timings and paths verified.
- [x] Verify the extracted ZIP: 186 tests passed, both entry points worked, required root files/exclusions/checksums passed. Evidence: evaluation/package_test_results.xml.

Direct-SQL timeouts/errors and intermediate semantic/grouping failures are retained as historical probes. Current settings use the same Qwen3 8B weights, semantic planning and thinking disabled. Financial/FX/status/history definitions still need owner confirmation; the assignment says the owner is unavailable, so documented assumptions are used. Development examples do not establish universal model accuracy or production security/performance. Delivery uses the assignment's source-ZIP alternative and excludes supplied data, private .env, caches and model weights.
