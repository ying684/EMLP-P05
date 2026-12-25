---
trigger: manual
description: "Manual security release audit rubric aligned with OWASP Web 2025, LLM 2026, and Agentic 2026 for @-mention before merging to main."
---

# Release Security Audit Rubric (Pre-Merge to `main` — v3 / Phase 0.5)

Invoke this rule explicitly via `@release-security-audit` before merging any feature branch into `main`.

## 1. OWASP Top 10 Web Applications (2025) Checklist
- [ ] **Broken Access Control / Tenant Isolation:** Server-side tenant resolution only (no client `tenant_id`); **Apache Superset 6.1.0** enforces `EMBEDDED_SUPERSET = True`, `DEBUG = False`, `GLOBAL_ASYNC_QUERIES = False`, `CACHE_QUERY_BY_USER = True`, non-empty `guest_username`, blank role `EMLP_EMBEDDED_GUEST` (revoking `can_csv`, `can_export_data`, `can_samples`, `can_explore`, `SQLLab`; granting minimal `can_log` + `CurrentUserRestApi`), `PUBLIC_ROLE_LIKE` NOT set to `"Public"` (Issue `#41153`), `Public` role empty, `token_ttl_seconds` in `60..300`, non-empty HTTPS `allowed_domains`.
- [ ] **Injection (SQL / Template / XSS / TOCTOU):** Gate 2 runs BEFORE Gate 3 via recursive SQLGlot AST (blocking CTE DML, `WITH RECURSIVE`, `SELECT INTO`, `FOR UPDATE`, `CROSS JOIN`, using a Function Allowlist) followed by `EXPLAIN (FORMAT JSON)` (banning `EXPLAIN ANALYZE`); zero `sqlExpression`; zero Jinja `{{ }}` / `{% %}` / `{# #}`; **Backend Re-Validation Gate** re-runs Gates 1–4 after Step 3 approval; `TALISMAN_ENABLED = True` narrow `frame-ancestors` CSP; `WTF_CSRF_ENABLED = True` with `requests.Session()` + `X-CSRFToken` + `Referer`.
- [ ] **Database Hardening (PostgreSQL 15+):** Dedicated `emlp_ro_bi` role with `statement_timeout = 15s`, `lock_timeout = 2s`, `CONNECTION LIMIT 20`, application-layer timeout, `pg_proc` (`prosecdef = true`) audit + `REVOKE EXECUTE ON FUNCTION ... FROM PUBLIC`, reading only `WITH (security_barrier = true)` Curated Views.
- [ ] **Cryptographic & Secret Hygiene:** `gitleaks git --ignore-gitleaks-allow --redact` passes across full history (`fetch-depth: 0`); Contract 3 (`contracts/embed_publish_spec.v1.1.0.schema.json`) carries real SHA-256 `approved_spec_hash` and `schema_snapshot_hash`; zero `.env*` / `*.pem` / `*.key` / `*secret*` leaked.
- [ ] **Supply Chain & Dependencies:** All packages pinned in `pyproject.toml`; `pip-audit --strict` passes with zero known vulnerabilities.

## 2. OWASP Top 10 for LLM Applications (2026) Checklist
- [ ] **Sensitive Information Disclosure (Zero-PII):** `DataProfile` strictly complies with `contracts/data_profile.v1.1.0.schema.json` (5 keys/column, zero `min`/`max`/`mean`/`sample_values`, `freshness` required) and passes **Runtime Outbound PII Scanner & Redactor** across entire payload including `output_intent.business_goal` (`pii_scan_status`).
- [ ] **Prompt Injection Isolation:** Workspace files and diffs injected into prompts are strictly delimited inside `<untrusted_workspace_data>` XML boundaries.
- [ ] **Improper Output Handling:** All LLM outputs validate against `contracts/dashboard_spec.v1.1.0.schema.json` (5 `viz_type`, `pie <= 5`, `bar <= 10` `group_others_when_limit_reached: false`, aggregate paginated `table`) and pass 5 guardrails + post-Step-3 Backend Re-Validation Gate.
- [ ] **Unbounded Consumption:** `EXPLAIN (FORMAT JSON)` check and `row_limit <= 10000` enforced on every query path.

## 3. OWASP Top 10 for Agentic Applications (2026) Checklist
- [ ] **Control Plane Immutability:** `control_plane_core` remains `IMMUTABLE_FROZEN`; `arch guard` passes with zero unauthorized edits and valid contract SHA-256 hashes.
- [ ] **Rules File Backdoor & Trojan Source:** `arch verify` reports zero invisible Unicode characters across `AGENTS.md`, `.agents/**`, `arch/**`, `docs/**`, and `contracts/**`.
- [ ] **Architectural Boundary Enforcement:** `arch verify` reports zero orphan files and zero `Undeclared Dependency` AST/Tach violations.
- [ ] **Least Agency & Audit Trail:** `arch/freeze-log.jsonl` records every freeze/unfreeze with actor and reason; coding agents only modified `ACTIVE` node `code_paths`.

## 4. Verdict Format
Summarize every finding as `Confirmed`, `False Positive`, or `Needs Human` with a 1-line rationale and exact `file:line` evidence. Block merge on any unresolved `Confirmed` or `Needs Human` security finding.
