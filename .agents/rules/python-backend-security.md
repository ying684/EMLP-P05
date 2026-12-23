---
trigger: glob
globs: "backend/**/*.py, contracts/**/*.json"
---

# Python Backend & Boundary Contract Security Rules

Applies to all Python backend modules and JSON Schema boundary contracts.

## 1. Zero-PII LLM Boundary (`gate_zero_pii`)
- Treat `EMLP_BACKEND_VERIFIER` as the last zone permitted to inspect raw datasets.
- Any payload emitted to `LLM_BOUNDARY_ZERO_PII` must strictly validate against `contracts/data_profile.schema.json`.
- **Forbidden fields:** Never emit `sample_values`, `raw_rows`, or `pii_samples`.
- **String column restriction:** Never compute or emit `min` or `max` on columns with `dtype` in `{"string", "categorical"}` (prevents lexicographical PII exfiltration such as names/emails).

## 2. SQLGlot AST Allowlist & Anti-Jinja (`gate_sqlglot_ast`)
- Parse every generated SQL query through a SQLGlot AST allowlist permitting **SELECT-only** statements against explicitly allowlisted tables and columns.
- Reject DDL (`DROP`, `ALTER`, `CREATE`), DML (`INSERT`, `UPDATE`, `DELETE`, `MERGE`), administrative commands (`GRANT`, `COPY`, `SET`), and stacked statements (`;`).
- **Absolute ban on `sqlExpression`:** Never accept or emit `sqlExpression` in `DashboardSpec` or Superset chart definitions. Use structured `{column, aggregate}` objects where `aggregate` is strictly in `{SUM, AVG, COUNT, MIN, MAX}`.
- **Anti-Jinja injection:** Reject any string containing `{{` or `}}` via JSON Schema regex and runtime validation.

## 3. Read-Only Database & Bounded Cost (`gate_readonly_db`)
- Every verifier/BI query session must authenticate with a dedicated **Read-Only** database role (`READONLY_DB_ZONE`); reject admin or write-capable roles.
- Run `EXPLAIN (FORMAT JSON)` before execution to reject unbounded full-table scans or disallowed plan nodes.
- Enforce a mandatory row `LIMIT` (`1 <= row_limit <= 10000`) on every query and chart specification.

## 4. Clean Static Analysis & Secret Hygiene
- Never use `yaml.load` (use `yaml.safe_load`), `eval`, `exec`, or `subprocess(..., shell=True)`.
- Never suppress security checks with `# nosec`, `# nosemgrep`, or `# gitleaks:allow`.
