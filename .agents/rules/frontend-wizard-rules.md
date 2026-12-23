---
trigger: glob
globs: "frontend/**/*.ts, frontend/**/*.tsx"
---

# Frontend Wizard Security & Ownership Rules

Applies to all TypeScript and React files under `frontend/`.

## 1. Contract Validation with Zod
- Validate every API request payload and backend response with **Zod** schemas derived strictly from `contracts/*.schema.json`:
  - `contracts/data_profile.schema.json` (Step 1 & Step 2)
  - `contracts/dashboard_spec.schema.json` (Step 3 Draft Review)
  - `contracts/embedded_response.schema.json` (Step 4 Embedded View)
- Reject payloads containing `sample_values`, `sqlExpression`, or Jinja tokens `{{` / `}}` before rendering or submitting.

## 2. Server-Side Tenant Isolation
- **NEVER send `tenant_id` from the client browser** in request bodies, query strings, headers, or local storage.
- Tenant identity and Row-Level Security (RLS) predicates must be resolved exclusively by the backend from the authenticated session.

## 3. Strict Module Ownership Boundaries
- **Steps 1–3 (`nhan`):** `frontend/wizard/Step1Input.tsx`, `frontend/wizard/Step2OutputIntent.tsx`, `frontend/wizard/Step3DraftReview.tsx`.
- **Step 4 (`chau`):** `frontend/wizard/Step4EmbeddedView.tsx`.
- Never import Step 4 Superset SDK embedding logic into Steps 1–3, and never mutate `nhan`-owned files while working on a `chau`-owned node (or vice versa).

## 4. Phase 0 Scope Guardrail
- During Phase 0, keep frontend files as minimal typed contract stubs only. Do not build Web Studio UI or 3D graph views.
