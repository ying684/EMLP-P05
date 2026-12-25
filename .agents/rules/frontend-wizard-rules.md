---
trigger: glob
globs: "frontend/**/*.ts, frontend/**/*.tsx"
---

# Frontend Wizard Security & Ownership Rules (v3 / Phase 0.5)

Applies to all TypeScript and React files under `frontend/`.

## 1. Contract Validation with Zod (v1.1.0 Draft 2020-12)
- Validate every API request payload and backend response with **Zod** schemas derived strictly from `contracts/*.v1.1.0.schema.json`:
  - `contracts/data_profile.v1.1.0.schema.json` (Step 1 & Step 2 — strict 5-key columns, `freshness`, `pii_scan_status`)
  - `contracts/dashboard_spec.v1.1.0.schema.json` (Step 3 Draft Review — 5 allowlisted `viz_type` only: `big_number_total`, `echarts_timeseries_line`, `echarts_timeseries_bar`, `pie`, `table`)
  - `contracts/embed_publish_spec.v1.1.0.schema.json` (Step 4 Embedded View — `EMLP_EMBEDDED_GUEST`, TTL `60..300s`, non-empty HTTPS `allowed_domains`)
- Reject payloads containing `min`/`max`/`mean`/`sample_values`, `sqlExpression`, or Jinja tokens `{{ }}`, `{% %}`, `{# #}` before rendering or submitting.
- Every approved Step 3 draft MUST be submitted to the server-side **Backend Re-Validation Gate** (re-running Gates 1–4, anti-TOCTOU) before compilation.

## 2. Server-Side Tenant Isolation
- **NEVER send `tenant_id` from the client browser** in request bodies, query strings, headers, or local storage.
- Tenant identity and Row-Level Security (RLS) predicates must be resolved exclusively by the backend from the authenticated session.

## 3. Strict Module Ownership Boundaries
- **Steps 1–3 (`nhan`):** `frontend/wizard/Step1Input.tsx`, `frontend/wizard/Step2OutputIntent.tsx`, `frontend/wizard/Step3DraftReview.tsx`.
- **Step 4 (`chau`):** `frontend/wizard/Step4EmbeddedView.tsx`.
- Never import Step 4 Superset SDK embedding logic into Steps 1–3, and never mutate `nhan`-owned files while working on a `chau`-owned node (or vice versa).
