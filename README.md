# Claims BI Agent

A backend and CLI for natural-language analytics over the supplied health insurance claims DuckDB file. A configurable model selects structured business metrics, dimensions and scope; Python compiles SQL, validates policy, executes a bounded read-only query, and formats the actual results. Unusual analyses can use model-generated SQL through the same guard, and direct SQL planning remains configurable. No frontend, vector store or model-generated numerical answer is involved.

**Verification status:** 186 automated tests pass, including semantic compilation against independent reference values at three dates. Real local Qwen3 8B semantic-mode evaluation passes **20/20 cases: 10/10 public, 7/7 paraphrases and 3/3 novel combinations**. Median wall time is 21.610 seconds; nearest-rank P95 is 23.484 seconds (n=20, including the deterministic refusal). Full answers, SQL, paths, latency, settings and source fingerprints are in `evaluation/qwen_results.json`. Q10 refuses without an LLM call. The current report is `docs/report.pdf`. Earlier baselines and unsuccessful probes are retained separately and are not counted as successful answers.

A separate real-model run passes **10/10 public questions on a generated second database at 2024-03-31**, with changed amount 777 and missing-data/zero-month cases. Evidence: `evaluation/qwen_modified_results.json`; its source fingerprints match the main run. These are measured development checks, not a guarantee for arbitrary unseen questions.

## Quick setup

Tested with Python 3.12.13. Use Python 3.12 and run commands from the repository root. Keep the supplied database and CSVs private; they are ignored by Git. Never put credentials in source control.

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
Copy-Item .env.example .env
$env:CLAIMS_DB = (Resolve-Path .\claims.duckdb).Path
$env:LLM_MODEL = 'your-provider-model-id'
$env:LLM_BASE_URL = 'https://api.openai.com/v1'
# Set LLM_API_KEY privately in .env or your shell; do not paste it in reports.
.\.venv\Scripts\python.exe run_agent.py --question 'How many drugs are in the drug table?' --as-of 2026-11-30
.\.venv\Scripts\python.exe run_sql.py --sql 'SELECT count(*) AS n FROM claim'
```

Unix/macOS:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
cp .env.example .env
export CLAIMS_DB="$PWD/claims.duckdb"
export LLM_MODEL='your-provider-model-id'
export LLM_BASE_URL='https://api.openai.com/v1'
# Set LLM_API_KEY privately in .env or your shell.
python run_agent.py --question 'How many approved claims were there last month?' --as-of 2026-11-30
python run_sql.py --sql 'SELECT count(*) AS n FROM claim'
```

For this workspace, the project-local `.venv` is already prepared. Its Windows interpreter works even though the host's `python`/`py` launcher has no registered installation. If using [uv](https://docs.astral.sh/uv/), run `uv venv --python 3.12 .venv` and `uv pip install --python .venv/Scripts/python.exe -r requirements.lock` on Windows (use `.venv/bin/python` on Unix). A uv-created environment does not necessarily contain pip; use `uv pip` for that environment. Activating the virtual environment puts `python` on PATH, matching `submission.json`.

`requirements.txt` pins runtime roots; `requirements-dev.txt` adds pytest; `requirements-report.txt` adds ReportLab and PyMuPDF. `requirements.lock` pins the full tested environment, including reports/tests. Minimal runtime install: `python -m pip install -r requirements.txt`. No system-wide packages are required. Network/package access is required for initial installation; no setup time guarantee is claimed on other machines.

## Configuration and providers

| Variable | Meaning |
|---|---|
| CLAIMS_DB | Existing `.duckdb` file, the sole application database path source. Absolute path recommended; no fallback path. |
| LLM_MODEL | Your provider's model/deployment identifier; required for analytical planning. No provider/model default is hard-coded. |
| LLM_BASE_URL | OpenAI-compatible Chat Completions endpoint base URL, e.g. `https://api.openai.com/v1`. |
| LLM_API_KEY | Provider credential; never logged. |
| LLM_OUTPUT_MODE | `json_object` default; `json_schema` for supported models; `text` for endpoints needing plain validated JSON. |
| LLM_PLAN_MODE | `semantic` recommended and provided in both examples: choose metrics/dimensions, compile SQL in Python. `sql` selects direct SQL planning and is the compatibility default when unset. |
| LLM_TIMEOUT_SECONDS | Optional request timeout, 1-1800 seconds; default 30. Local Qwen example uses 1800. |
| LLM_REASONING_EFFORT | Optional provider-supported thinking control; omitted by default. Local Qwen example uses `none` with the compact prompt. |

Environment variables override `.env`. The SDK supports OpenAI-compatible Chat Completions; endpoints/models can be substituted. Choose a model supporting your output mode. HTTP requests default to a 30-second timeout (configurable through LLM_TIMEOUT_SECONDS), with no SDK retries. The evaluator allows all three attempts plus setup. Mode changes are explicit; unsupported capabilities do not silently trigger extra paid calls. All three output modes passed a local protocol server test; semantic mode also passed an actual HTTP/CLI contract test and real Qwen evaluation. Other providers remain unverified. [Official structured-output documentation](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat) distinguishes schema mode from JSON mode; Pydantic validation applies in every mode.

## Local Qwen3 8B with Ollama (Windows)

Install the current Windows build from [Ollama](https://ollama.com/download/windows), then reopen PowerShell. Ollama runs a local service at localhost:11434; if it is not running, start `ollama serve` in another terminal. No paid provider key is needed for local models. The [qwen3:8b](https://ollama.com/library/qwen3:8b) Q4_K_M download is about 5.2 GB; runtime memory also includes context/cache and the operating system. Actual hardware fit and inference speed were not verified here.

From the project root:

```powershell
ollama pull qwen3:8b
ollama create claims-qwen8b -f .\context\ollama.Modelfile
# If you already have .env, edit it using this example rather than overwriting it.
Copy-Item .\context\ollama.env.example .env
.\.venv\Scripts\python.exe run_agent.py --question 'How many drugs are in the drug table?' --as-of 2026-11-30
```

The provided Modelfile keeps the same 8B model weights and sets a 16,384-token context, a 4,096-token output cap and temperature 0. It does not train a new model. The longer context matters because the request includes schema, semantics and deterministic date context. More context consumes more memory; check allocated context/offloading using `ollama ps`. See [Ollama context settings](https://docs.ollama.com/context-length) and [Modelfile parameters](https://docs.ollama.com/modelfile).

The example sets a local /v1 endpoint, placeholder key `ollama` (ignored by local Ollama), JSON Schema and semantic planning modes, a 1,800-second timeout and `LLM_REASONING_EFFORT=none`. Semantic mode lets Python calculate dates and compile monthly/monetary rules. The optional direct-SQL prompt sends each calendar month once. Earlier thinking-disabled smoke attempts misclassified a table count, and a thinking-enabled monthly request timed out at 600 seconds; historical probes are preserved separately. Only final JSON content is parsed; private reasoning is never recorded. Use a current Ollama version; protocol support is described in its [compatibility documentation](https://docs.ollama.com/api/openai-compatibility). If the server rejects JSON Schema mode, select `LLM_OUTPUT_MODE=json_object`; Pydantic validation remains mandatory.

Reproduce the measured run with `python evaluation/evaluate.py --as-of 2026-11-30 --output evaluation/qwen_results.json`, then rebuild the PDF. The reference date is an argument, never a production constant. Current results use Ollama 0.40.21, Qwen3 8B/Q4_K_M, the provided same-weight profile, semantic mode and thinking disabled. Earlier smoke tests, timeouts and incorrect raw-SQL attempts remain in separate evidence files. These measured cases do not guarantee unseen-question accuracy or a production latency target. Initial model download/serving is separate from Python setup; an evaluator can use an already-available compatible hosted endpoint instead.

## CLI contracts

```sh
python run_agent.py --question "Compare Singapore and Malaysia on claim amount and visit volume, monthly, last 6 months." --as-of 2026-11-30
python run_agent.py --question "Show me the diagnosis notes for the highest-value claim." --as-of 2026-11-30
python run_sql.py --sql "SELECT status, count(*) AS claims FROM claim GROUP BY status" --as-of 2026-11-30
```

Each handled request prints exactly one JSON object to stdout. Structured diagnostics use stderr. Agent responses contain `answer`, actual successful `sql`, status, as_of, complete bounded `data`, assumptions/limitations, path, timings, SQL duration, LLM call count, retries and query events. Scalar and Markdown-table answers are deterministic and include result figures. `chart` is currently null (optional charts were not prioritised). Dates are ISO strings; DECIMAL values serialize as exact strings; unavailable/nonfinite values become JSON null. NULL displays as Unavailable. Empty sets have an explicit answer.

The SQL command needs only CLAIMS_DB and returns `{ok, columns, rows}` or `{ok:false,error}`. Both commands use **the same** validator, connection factory, logical views and executor. SQL CLI without --as-of reads latest supplied versions with no date cutoff; with --as-of it reproduces the agent snapshot. Reported SQL includes a fixed outer row cap and assumes these temporary logical views; reproduce it through run_sql.py with the same --as-of, rather than directly against raw physical tables. Failed SQL attempts appear in `query_events`, not in the successful `sql` list. Results that completed but exceeded the cap are explicitly identified and discarded.

## Architecture and choices

```mermaid
flowchart TD
  Q[Question plus explicit reference date] --> C[Python dates and safe semantic schema]
  C --> P[LangGraph semantic plan - one model call]
  P --> S[Python SQL compiler - dates, joins, aggregation and missingness]
  S --> G[Privacy policy and SQLGlot AST/name resolution]
  P -->|advanced SQL fallback| G
  G --> D[Hardened read-only DuckDB and canonical temporary views]
  D --> F[Bounded results and deterministic formatting]
  F --> J[JSON answer, SQL, path and timings]
  G --> E[Fixed sanitised recoverable error]
  D --> E
  E -->|maximum two repairs| P
```

Python, DuckDB, SQLGlot, Pydantic, LangGraph, the OpenAI SDK, dotenv and YAML each serve one purpose. In recommended semantic mode, one model call interprets the question into composable metrics/dimensions/status/period/filter/rank fields. `src/semantic.py` compiles these without reading question text, public-question IDs, data-specific answers or evaluation SQL. Python owns relative dates, canonical joins, aggregate missingness, monthly grids and global monetary ranking availability. Unusual analyses can supply raw SQL; `LLM_PLAN_MODE=sql` also retains the original direct SQL planner. Every route uses the same safety/execution boundary. No raw records enter prompts and no synthesis model invents numerical prose. At most two SQL repairs means at most three planning attempts; privacy/policy failures never enter repair. No persistent checkpointer or external monitoring service is configured; tracing is disabled. `time.perf_counter()` measures workflow and end-to-end latency, including CLI initialisation.

See `DECISIONS.md`, `docs/architecture.md` and `docs/security.md` for trade-offs and boundaries.

## Business conventions

Exploration found versioned claims, overlapping statuses, orphan dimensions, duplicate diagnosis/lookup relationships and anomalous dates. `docs/data_exploration.md` and safe aggregate evidence in `docs/exploration_stats.json` describe the source. No clinical-note content or doctor names were inspected.

- Use the latest claim version loaded before the reference day's exclusive end. Hide future visits and future status events. Net status precedence is voided > rejected > approved > pending. Ordinary activity excludes voids.
- Claim/visit volume is distinct canonical claim IDs; true visits cannot be identified separately. Approvals use approved_on, rejections rejected_on, ordinary activity visit_date. No submission date exists.
- Last month/N months/quarter mean completed calendar periods, with inclusive start/exclusive end. This month/YTD include the reference day. No business calculation uses the system clock.
- Assume claim_amt is claimable amount and grand_total is submitted gross. Approved amount is claimable amount on net-approved claims, not verified payment. Country means provider geography; unmatched dimensions remain Unknown.
- Stored FX magnitudes suggest local units per SGD: **divide** by each row's currency_rate, never by constants or current external FX. SGD amounts are already comparable. The target/date convention is inferred and needs owner confirmation; exact historical market rates are unavailable. Missing rates/amounts produce NULL and unavailable counts; do not silently sum incomplete groups. Raw local-currency results must remain currency-separated.
- Claimable and submitted amounts have independent missingness flags (`amount_unavailable` and `submitted_amount_unavailable`); a missing claimable value does not imply a missing submitted gross total. Nonfinite conversion results are also unavailable.
- Diagnosis incidence uses distinct claim IDs per diagnosis. Use EXISTS/preaggregation for monetary bridge filters, never SUM(DISTINCT amount). Provider inventory includes inactive providers. Rank ties use stable IDs/codes.
- Provider IDs remain distinct even when normalised business names resemble each other; merging legal entities requires an owner-approved crosswalk. Dimension key duplicates fail closed; numeric provider lookup codes are normalised before deduplication.

All ambiguities, effects and owner questions are recorded in `ASSUMPTIONS.md`.

## Security and privacy

Read-only connections disable external access and extension loading/installation, verify settings, and lock configuration. SQLGlot accepts only reviewed read-only structures/functions/types, resolves aliases/CTEs/nesting, expands safe wildcards, blocks catalog/system/table-function access and emits canonical SQL. Temporary views also exclude diagnosis_note and doctor.name. Sensitive columns cannot be used in filters, sorting or aggregates. Input keyword screening is only a convenience; deterministic SQL policy and view isolation are primary.

Engine limits: 256 MB, one thread, no disk spill, 10-second interrupt; 1,000 result rows, 256 KiB serialized data, 4,096 characters per cell; SQL length/complexity caps. Oversized results are rejected rather than silently truncated. Parser/engine errors are fixed safe messages. Logs contain neither question text nor raw proposals nor credentials. This is defence in depth, not proof of complete security. OS process isolation, concurrency limits, tenant access control and small-cohort protection are future deployment requirements.

## Tests and evaluation

```sh
python -m pytest -q --tb=short --junitxml=evaluation/test_results.xml
python evaluation/evaluate.py --as-of 2026-11-30 --output evaluation/qwen_results.json
python evaluation/evaluate.py --as-of 2026-11-30 --public-only --output evaluation/live_results.json
```

The harness invokes the actual run_agent.py subprocess for every question, executes independently authored SQL through the authorised executor, compares result values (tolerance half a cent, not SQL strings), checks answer completeness/JSON/refusal behavior, and records latency/path/retries/assumptions. It accepts reordered columns and extra result columns while requiring all reference values, including quality indicators. Alternate valid interpretations or table pivots may need a reviewed comparator extension; value equality alone is not a semantic proof. Gold queries are evaluation-only and are never production routing.

With missing credentials, the harness records analytical cases as `not_evaluated_missing_credentials`, still runs independent reference SQL, and measures real error/refusal CLI latency. These measurements must not be described as live model latency or accuracy. No production mock/replay mode exists. Tests inject scripted planners and use a local compatible HTTP server; they prove contracts and execution rather than real model language understanding.

Create a separate modified test file and rerun:

```sh
python evaluation/fixtures.py --output tmp/second.duckdb --amount 777
# Set CLAIMS_DB to the newly created file (PowerShell: $env:CLAIMS_DB='...').
python evaluation/evaluate.py --as-of 2024-03-31 --public-only --output evaluation/qwen_modified_results.json
```

The generator refuses overwrites and uses the exact supplied schema. Fixtures cover changed amounts, status combinations, duplicate links, missing FX/months, orphan dimensions, inactive providers, NULL amounts, a leap day, future visits and synthetic restricted fields. Automated tests use two amount variants and three dates with hand-computed expectations. `evaluation/modified_results.json` records actual public CLI attempts on the generated fixture. To explore the original again: set CLAIMS_DB and run `python tools/explore.py` (also requires the original csv/ headers).

To rebuild and render the report after rerunning tests/evaluation:

```sh
python tools/build_report.py
```

This reads measured JSON/XML evidence and writes `docs/report.pdf`; PNG previews go under ignored `tmp/pdfs/`. PyMuPDF renders pages without requiring system Poppler. Visual inspection is still required after changing report content.

## Repository map

The assignment accepts a source ZIP as an alternative to a public repository. Run `python tools/package_submission.py` to produce `artifacts/FHTHA-submission.zip`. It contains both required root files, the report, code, tests, model-serving configuration, measured evidence and a SHA-256 file manifest. It excludes the supplied database/CSVs, private `.env`, virtual environments, caches and model weights. Unzip into a new folder, supply the assignment's database, and follow Quick setup. The database is supplied separately by the evaluator. The archive verifies its own integrity and every included file's checksum.

The extracted submission package was checked using the fresh locked environment: all 186 tests passed, the SQL command returned the actual drug count, and the agent command refused clinical notes without SQL or a model call. Package test evidence is in `evaluation/package_test_results.xml`.

```text
submission.json, run_agent.py, run_sql.py       Public CLI entry points
requirements*.txt, requirements.lock          Tested dependency versions
src/                                         Agent, model client, policy, dates, execution, formatting
context/                                     Semantic YAML and planning prompt
tests/                                       Safety, dates, analytics, CLI, repair and generalisation
evaluation/                                  Questions, gold SQL, fixtures, harness and real evidence
tools/                                       Read-only exploration, compatibility check, PDF builder
docs/                                        Exploration, architecture, security, interview guide, PDF
ASSUMPTIONS.md, DECISIONS.md, TASKS.md          Conventions, rationale and verified checklist
schema.sql                                   Supplied schema, preserved
```

## Limitations and candidate review

Live semantic-mode measurements are recorded in the evaluation evidence. The public questions informed development; paraphrases/novel combinations provide limited extra coverage rather than a blind accuracy estimate. Unseen metrics, alternative interpretations, other providers and the raw-SQL fallback require more evaluation. SQL can be authorised yet analytically wrong. FX/status/version/financial meanings are assumptions rather than authoritative definitions. No separate encounter/patient/payment/submission fields exist, and ingested versions cannot reconstruct a full event-time ledger. The guard rejects unreviewed SQL and is not OS-level isolation. Currency conversion uses floating point with final rounding. Optional charts are not implemented.

AI assisted implementation, documentation, synthetic tests, reference queries, live evaluation review and report generation. This completion used GPT-6 through Codex; the earlier coding-assistant backend identifier was not recorded. Qwen3 8B powers the agent's interpretation, with no synthesis model or fine-tuning. Automated checks and live model calls actually ran; no candidate manual verification is claimed. Before the interview, independently review the source, assumptions, security boundary and executed SQL, then rerun the commands. Prepare using `docs/interview.md`. Delivery uses the assignment's source-ZIP alternative; supplied data and credentials are excluded.
