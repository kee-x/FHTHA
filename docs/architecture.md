# Architecture

```mermaid
flowchart TD
  A[Question and explicit as-of date] --> B[Python date context and safe schema]
  B --> C[LangGraph: one structured model plan]
  C --> S[Python semantic SQL compiler]
  S --> D[Intent and privacy policy]
  C -->|unusual SQL fallback| D
  D --> E[SQLGlot AST and schema resolution]
  E --> F[Read-only DuckDB with safe temporary views]
  F --> G[Bounded results and deterministic formatter]
  G --> H[JSON answer, executed SQL and timings]
  E --> I[Sanitised recoverable error]
  F --> I
  I -->|at most two repairs| C
```

In the recommended `LLM_PLAN_MODE=semantic`, one model call selects intent, metrics, dimensions, status, relative period, country filters and ranking. Pydantic validates this plan. A reusable Python compiler turns the combinations into SQL: it never receives the question text, imports evaluation queries or matches public question IDs. It calculates dates from `--as-of`, builds canonical joins, propagates missing amounts, fills monthly grids and marks globally unavailable monetary ranks. A distinct claim/dimension base prevents bridge multiplication. Provider inventory starts from all providers.

The model may supply guarded raw SQL for combinations outside the structured vocabulary. `LLM_PLAN_MODE=sql` retains direct SQL planning as a compatibility option. Both routes pass the same AST validator and read-only executor. LangGraph owns the bounded plan/execute/repair route; Python owns policy, compilation, execution and formatting. No model-produced numerical prose is used as the answer. The SQL CLI calls the identical executor without loading model credentials. `compile_semantic_plan` appears in the measured path; its short duration is included in the enclosing planning step as well as recorded separately.

The logical schema retains familiar table names, adds canonical claim status and converted monetary fields, hides clinical notes/doctor names and deduplicates diagnosis links/lookup labels. Temporary views shadow physical tables only within a read-only connection; validation forbids schema/catalog qualification, arbitrary functions and relation objects. Trusted view SQL alone accesses the physical catalog. This keeps the supplied file unchanged and gives both CLIs consistent grain semantics.

OpenAI-compatible Chat Completions supports configurable provider endpoints. JSON Schema mode is optional; validated JSON object mode is the portable default and text JSON fallback is explicitly configurable. No silent capability probe or SDK retries add hidden calls. No model default is selected without credentials and a provider decision. No raw database records enter prompts.

Dependencies each have a role: DuckDB execution, SQLGlot AST/name resolution, Pydantic contracts, LangGraph workflow, OpenAI SDK protocol client, dotenv environment loading, YAML semantic context, pytest tests. ReportLab/PyMuPDF are reporting-only dependencies. Versions are pinned after local compatibility verification. A full lock file records transitive versions.

Sources consulted: [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat), [DuckDB security](https://duckdb.org/docs/stable/operations_manual/securing_duckdb/overview), [SQLGlot qualification source](https://github.com/tobymao/sqlglot/blob/main/sqlglot/optimizer/qualify.py). Installed versions are also checked directly: external access/extension settings, configuration locking, read-only temporary views and resolver behavior are verified with executable tests.
