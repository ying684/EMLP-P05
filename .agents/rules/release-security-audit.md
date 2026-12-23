---
trigger: manual
description: "Manual security release audit rubric aligned with OWASP Web 2025, LLM 2026, and Agentic 2026 for @-mention before merging to main."
---

# Release Security Audit Rubric (Pre-Merge to `main`)

Invoke this rule explicitly via `@release-security-audit` before merging any feature branch into `main`.

## 1. OWASP Top 10 Web Applications (2025) Checklist
- [ ] **Broken Access Control / Tenant Isolation:** Server-side tenant resolution only (no client `tenant_id`); Superset guest tokens enforce `rls_enforced: true`, non-empty `guest_username`, role `EMLP_EMBEDDED_GUEST` (no SQL Lab / no `Gamma`), TTL <= 300s.
- [ ] **Injection (SQL / Template / XSS):** SQLGlot AST SELECT-only allowlist active; zero `sqlExpression`; zero Jinja `{{ }}` accepted; `TALISMAN_ENABLED=True` with narrow `frame-ancestors` CSP.
- [ ] **Cryptographic & Secret Hygiene:** `gitleaks git --ignore-gitleaks-allow --redact` passes across full history (`fetch-depth: 0`); zero `.env*` / `*.pem` / `*.key` / `*secret*` leaked.
- [ ] **Supply Chain & Dependencies:** All packages pinned in `pyproject.toml`; `pip-audit --strict` passes with zero known vulnerabilities.

## 2. OWASP Top 10 for LLM Applications (2026) Checklist
- [ ] **Sensitive Information Disclosure (Zero-PII):** `DataProfile` strictly complies with `contracts/data_profile.schema.json` (no `sample_values`, no string `min`/`max`, no raw rows).
- [ ] **Prompt Injection Isolation:** Workspace files and diffs injected into prompts are strictly delimited inside `<untrusted_workspace_data>` XML boundaries.
- [ ] **Improper Output Handling:** All LLM outputs are validated against `contracts/dashboard_spec.schema.json` and 5 guardrails before reaching Superset or PostgreSQL.
- [ ] **Unbounded Consumption:** `EXPLAIN (FORMAT JSON)` check and `row_limit <= 10000` enforced on every query path.

## 3. OWASP Top 10 for Agentic Applications (2026) Checklist
- [ ] **Control Plane Immutability:** `control_plane_core` remains `IMMUTABLE_FROZEN`; `arch guard` passes with zero unauthorized edits and valid contract SHA-256 hashes.
- [ ] **Rules File Backdoor & Trojan Source:** `arch verify` reports zero invisible Unicode characters across `AGENTS.md`, `.agents/**`, `arch/**`, `docs/**`, and `contracts/**`.
- [ ] **Architectural Boundary Enforcement:** `arch verify` reports zero orphan files and zero `Undeclared Dependency` AST/Tach violations.
- [ ] **Least Agency & Audit Trail:** `arch/freeze-log.jsonl` records every freeze/unfreeze with actor and reason; coding agents only modified `ACTIVE` node `code_paths`.

## 4. Verdict Format
Summarize every finding as `Confirmed`, `False Positive`, or `Needs Human` with a 1-line rationale and exact `file:line` evidence. Block merge on any unresolved `Confirmed` or `Needs Human` security finding.
