---
trigger: glob
globs: "infra/superset/**, backend/superset_adapter/**, frontend/wizard/Step4*.tsx"
---

# Apache Superset Embedded & RLS Security Rules

Applies to Superset infrastructure config, `backend/superset_adapter/**`, and `frontend/wizard/Step4*.tsx`.

## 1. Version & Feature Flag Baseline
- Target **Apache Superset >= 5.0 / 6.0** only.
- Set `EMBEDDED_SUPERSET = True` explicitly in Superset configuration.
- Set `GLOBAL_ASYNC_QUERIES = False` for embedded guest flows to avoid cross-tenant async cache leakage and unsigned query polling risks.

## 2. Guest Token & Row-Level Security (`gate_rls_csp_embed`)
- **Mandatory non-empty `user.username`:** Every `/api/v1/security/guest_token/` request MUST supply a non-empty, non-whitespace `guest_username` (mitigates the Superset 5.0 RLS bypass defect when `username` is empty/missing).
- **Mandatory RLS enforcement:** `rls_enforced` must always be `true` with at least one server-derived tenant RLS clause attached; never accept RLS clauses or `tenant_id` from client input.
- **Dedicated Guest Role:** Assign the minimal custom role `EMLP_EMBEDDED_GUEST` with **SQL Lab explicitly forbidden** (`can_sqllab` and SQL execution permissions removed). **NEVER** reuse the built-in `Gamma` role.
- **Short TTL:** Cap `guest_token_ttl_seconds` at **300 seconds maximum** (`1 <= ttl <= 300`).

## 3. CSP, Talisman & Same-Root HTTPS
- Enable `TALISMAN_ENABLED = True` with a strict, narrow `Content-Security-Policy` `frame-ancestors` directive listing only trusted HTTPS EMLP host origins (never `*` or `http://`).
- Deploy EMLP host and Superset BI domain under a **same-root HTTPS** hierarchy (e.g., `https://app.emlp.example.com` and `https://bi.emlp.example.com`) with `SameSite=Lax` / `Secure` cookies to remain compatible with Safari Intelligent Tracking Prevention (ITP).
- Never pass raw `sqlExpression` or Jinja `{{ }}` blocks into compiled Superset chart templates.
