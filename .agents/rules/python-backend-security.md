---
trigger: glob
globs: "backend/**/*.py, contracts/**/*.json"
---

# Python Backend & Boundary Contract Security Rules (v3 / Phase 0.5)

Applies to all Python backend modules and Draft 2020-12 v1.1.0 JSON Schema boundary contracts.

## 1. Zero-PII LLM Boundary & Outbound Redactor (`gate_zero_pii`)
- Treat `EMLP_BACKEND_VERIFIER` as the last zone permitted to inspect raw datasets.
- Any payload emitted to `LLM_BOUNDARY_ZERO_PII` must strictly validate against `contracts/data_profile.v1.1.0.schema.json`.
- **Strict 5-key column profile:** Every column entry permits ONLY `{name, dtype, null_pct, distinct_count, is_pii_dropped: false}`.
- **Absolute ban on value statistics & samples:** Never compute or emit `min`, `max`, `mean`, `sample_values`, `raw_rows`, or `pii_samples` on **any** column (numeric, date, string, or categorical).
- **Mandatory freshness & outbound PII redaction:** Require `freshness` metadata (`max_event_time`, `profiled_at`, `lag_hours`, `sla_hours`, `is_stale`) and run **Runtime Outbound PII Scanner & Redactor** over the entire outbound LLM payload (including `output_intent.business_goal`), recording `output_intent.pii_scan_status` (`passed_clean` | `redacted_clean`).

## 2. 5-Gate Guardrails, SQLGlot AST & Anti-TOCTOU (`gate_sqlglot_ast`)
- Validate all dashboard specs against `contracts/dashboard_spec.v1.1.0.schema.json` (5 allowlisted `viz_type`: `big_number_total`, `echarts_timeseries_line`, `echarts_timeseries_bar`, `pie`, `table`; `pie` `row_limit <= 5`; `echarts_timeseries_bar` `row_limit <= 10`, `order_desc: true`, `group_others_when_limit_reached: false`; `table` `query_mode: "aggregate"`, `server_pagination: true`, `server_page_length: 10..200`).
- **Absolute ban on `sqlExpression`:** Never accept or emit `sqlExpression` in `DashboardSpec` or Superset chart definitions. Use structured `SIMPLE` `{column, aggregate, label}` objects where `aggregate` is strictly in `{SUM, AVG, COUNT, MIN, MAX}`.
- **Anti-Jinja injection:** Reject any string containing `{{`, `}}`, `{%`, `%}`, `{#`, or `#}` via JSON Schema regex and runtime validation.
- **Gate 2 MUST run BEFORE Gate 3:** Recursively inspect the compiled SQL AST (via SQLGlot on `POST /api/v1/chart/data` with `result_type: "query"`) permitting a single `SELECT`-only statement against allowlisted Curated Views; block CTE DML (`WITH x AS (DELETE...)`), `WITH RECURSIVE`, `SELECT INTO`, `FOR UPDATE`, `CROSS JOIN`, DDL/DML/stacked statements (`;`), SQL comments, and enforce a strict **Function Allowlist**.
- **Anti-TOCTOU Backend Re-Validation Gate:** Always re-run Gates 1–4 server-side AFTER Step 3 user draft approval before Superset compilation.

## 3. Read-Only Database, Curated Views & Bounded Cost (`gate_readonly_db`)
- Every verifier/BI query session must authenticate with a dedicated **Read-Only** database role (`emlp_ro_bi` in `READONLY_DB_ZONE`) configured with `statement_timeout = '15s'`, `lock_timeout = '2s'`, `CONNECTION LIMIT 20`, application-layer query timeout, and zero `pg_read_all_data` or raw-table privileges.
- Read ONLY from PostgreSQL 15+ Curated Views (`WITH (security_barrier = true)`) that strip PII columns; audit `pg_proc` (`prosecdef = true`) and run `REVOKE EXECUTE ON FUNCTION ... FROM PUBLIC`.
- Run `EXPLAIN (FORMAT JSON)` (NEVER `EXPLAIN ANALYZE`) after Gate 2 and enforce a mandatory row `LIMIT` (`1 <= row_limit <= 10000`).

## 4. Clean Static Analysis & Secret Hygiene
- Never use `yaml.load` (use `yaml.safe_load`), `eval`, `exec`, or `subprocess(..., shell=True)`.
- Never suppress security checks with `# nosec`, `# nosemgrep`, or `# gitleaks:allow`.
