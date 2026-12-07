# Security model and limitations

## Trust boundaries

Questions and model plans are untrusted. The model has no database tool or file handle. Database records never enter prompts. Only static authorised schema, business semantics, explicit dates and a fixed sanitised repair message are sent. Database schema/data are supplied by the evaluator; application source, pinned dependencies and the host OS are trusted. Database field names outside the reviewed schema never gain access automatically.

## Deterministic controls shared by both CLIs

1. `database_path()` reads only CLAIMS_DB, requires an existing .duckdb file and exposes no filesystem paths on errors.
2. `validate_sql()` parses exactly one DuckDB statement. A positive structural-node/function/type allowlist rejects unreviewed syntax. DDL/DML/COPY/ATTACH/PRAGMA/SET/INSTALL/LOAD, file relations, table functions, dot/struct access, unknown functions, clock functions, recursive queries and catalog qualification are excluded.
3. SQLGlot qualification expands wildcards against the explicit logical schema, validates aliases/CTEs/subqueries/set operations and resolves columns. Extra checks reject unresolved whole-row objects and restricted identifiers in every expression position. Doctor.name is blocked; diagnosis_note is unavailable. CTEs cannot shadow authorised base relations. Correlated EXISTS is supported.
4. SQL is canonicalised with quoted identifiers, comments removed and DuckDB syntax, then reparsed/revalidated. The exact emitted statement, with a fixed outer output cap, is the statement executed and reported. Submitted SQL is never executed directly.
5. Read-only connections open the supplied file; safe TEMP views shadow original relation names, omit restricted columns, parse doctor IDs to BIGINT, canonicalise versions/status/currency and deduplicate diagnosis links. Numeric provider-type lookup codes are normalised before grouping. Dimension keys must be unique/non-null and claim identifiers non-null; otherwise startup fails rather than risking join multiplication or collapsed identities. Trusted fully qualified view definitions alone reach the physical catalog. Submitted SQL cannot qualify a catalog/schema or return a whole-row struct. Underlying supplied tables are unchanged.
6. External file/network access, autoload/autoinstall, unsigned/community extension loading are disabled at connection creation. Relevant booleans are read back, then lock_configuration prevents SET changes. DuckDB 2.0.1 was checked in this environment; unsupported settings fail startup closed. Native logging is disabled by default in the tested build; arbitrary logging controls are not exposed. A startup attempt to set enable_logging was rejected by this build and removed, rather than ignoring the exception.
7. Each connection has 256 MB engine memory, one thread, no disk spill. A timer interrupts SQL after 10 seconds; max SQL 30,000 characters / 2,500 AST nodes. Fetch at most 1,001 rows; reject results beyond 1,000 rows, 256 KiB serialized data or 4,096 characters per cell. Reject oversized results rather than presenting partial totals. Native-process-level CPU/memory isolation is a proposed production improvement.

The SQL CLI does not require LLM credentials. Optional --as-of selects the same historical snapshot as the agent. Without it, SQL CLI uses latest supplied versions without a clock-derived cutoff; this distinction is explicit.

## Privacy, repair and telemetry

Clinical notes and doctor names are never projected into safe views or model context. Sensitive references in filters, joins, aggregates, ordering, functions, CTEs or subqueries are denied, rather than fetched and redacted. Wildcards safely expand to permitted columns. A convenience question preflight refuses obvious clinical-text requests, but AST validation and view isolation are the primary controls.

Privacy/policy violations terminate without repair. At most two regenerations follow recoverable syntax/name/type errors; every proposal re-enters the guard. Only fixed errors leave the database boundary. Engine/parser messages and raw exception tracebacks are never returned, logged or sent to the model, since they can echo literals. Questions and raw proposals are not logged. Proposed/rejected queries are represented by hashes; only canonical attempted/successful SQL appears in query_events. Failed executions are separate from successful sql entries. A successfully completed result rejected for size is labelled distinctly.

No persistent LangGraph checkpointer or tracing service is configured. Set LANGSMITH_TRACING=false; the application also disables inherited LangChain/LangSmith tracing before workflow imports. Do not enable external tracing with private questions. API keys are configuration-only and are not logged. Evaluation/reporting includes only authorised aggregate data and operational measurements.

## Remaining risks

This is a reviewed analytical SQL subset, not a claim of complete security. Parser/engine bugs and differences remain possible despite canonicalisation tests. DuckDB views do not provide database ACLs: bypassing this application's validator with a direct connection still exposes the file to its owner. Untrusted hosts, modified source/dependencies and malicious preinstalled database macros/extensions are outside the trust model. Deploy behind OS/container isolation with a curated file, service identity, network policy and request concurrency limits.

There is no multi-tenant authorisation, patient-level access policy, differential privacy or small-cell suppression. Business identifiers/provider names are permitted for this synthetic assignment; real data needs classification and cohort rules. Users could supply sensitive text themselves; no general-purpose input PII classifier is claimed. The app never retrieves restricted data, but a user must not paste private records into the question.

Policy correctness does not establish business correctness. FX direction, version semantics and status precedence require owner approval. LLM queries may still choose a wrong metric, period or join; static semantics and independent reference evaluations expose these errors but do not mathematically prevent all analytical mistakes. Monetary arithmetic uses DOUBLE conversion with final two-decimal rounding; high-precision audited accounting would require a confirmed fixed-scale FX model. Temporal casts of arbitrary text/derived columns are deliberately restricted to avoid DuckDB clock-relative parsing; use explicit ISO date literals and known temporal source columns.
