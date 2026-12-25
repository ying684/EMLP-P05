---
trigger: glob
globs: "infra/superset/**, backend/superset_adapter/**, frontend/wizard/Step4*.tsx"
---

# Apache Superset 6.1.0 Embedded & RLS Security Rules (v3 / Phase 0.5)

Applies to Superset infrastructure config, `backend/superset_adapter/**`, and `frontend/wizard/Step4*.tsx`.

## 1. Version & Mandatory Superset 6.1.0 Feature Flags
- Target **Apache Superset 6.1.0** specifically (patches `CVE-2026-23980..23985`).
- Enforce explicit hardened flags:
  - `EMBEDDED_SUPERSET = True`
  - `DEBUG = False`
  - `GLOBAL_ASYNC_QUERIES = False` (avoids cross-tenant async worker RLS drop)
  - `CACHE_QUERY_BY_USER = True`
  - `GUEST_ROLE_NAME = "EMLP_EMBEDDED_GUEST"`
  - `AG_GRID_TABLE_ENABLED = False` (use `table` with `query_mode: "aggregate"`, `server_pagination: true`, `server_page_length: 10..200`)
  - `GRANULAR_EXPORT_CONTROLS = False` and `ALLOW_FULL_CSV_EXPORT = False`
  - `ENABLE_TEMPLATE_PROCESSING = False`, `ENABLE_JAVASCRIPT_CONTROLS = False`, `TAGGING_SYSTEM = False`, `WTF_CSRF_ENABLED = True`
- **NEVER set `PUBLIC_ROLE_LIKE = "Public"`** (Apache Superset Issue `#41153` breaks Bearer JWT authentication on 6.1.0) and keep the `Public` role empty.
- Never enable `group_others_when_limit_reached: true` (Issue `#46819` SQL generation defect).

## 2. Contract 3, Guest Token, Minimal Role & Row-Level Security (`gate_rls_csp_embed`)
- Validate all published embed specs strictly against `contracts/embed_publish_spec.v1.1.0.schema.json` (real SHA-256 `approved_spec_hash` and `schema_snapshot_hash`, `column_snapshot`, non-empty HTTPS `allowed_domains`).
- **Mandatory non-empty `user.username`:** Every `/api/v1/security/guest_token/` request MUST supply a non-empty, non-whitespace `guest_username` and server-derived integer `dataset` RLS clauses; never accept `tenant_id` or RLS clauses from client input.
- **Dedicated Blank Guest Role `EMLP_EMBEDDED_GUEST` (NEVER `Gamma`):**
  - **Revoke:** `can_csv` (controls CSV/Excel/JSON export on 6.1.0), `can_export_data` (7.0 forward-defense), `can_samples`, `can_explore`, and all `SQLLab` permissions.
  - **Grant minimal required:** dashboard/chart read + `can_log` and `CurrentUserRestApi` (prevents 403 errors on 6.x).
- **Short TTL:** Enforce `60 <= token_ttl_seconds <= 300` seconds.

## 3. Superset 6.1.0 Write REST API, CSP & Same-Root HTTPS
- For all write REST API calls (`WTF_CSRF_ENABLED = True`), preserve a single `requests.Session()` with `X-CSRFToken` and `Referer` headers.
- When creating charts via `POST /api/v1/chart/`, ALWAYS populate both `params` and `query_context` (prevents 403 Guest tamper Issues `#27177`/`#47651`) and link `dashboards` (Issue `#32966`).
- Enable `TALISMAN_ENABLED = True` with narrow HTTPS `frame-ancestors` CSP (never `*` or `http://`) and deploy host + Superset on **same-root HTTPS** (`SameSite=Lax`, `Secure`) for Safari ITP compatibility.
- Never pass `sqlExpression` or Jinja `{{ }}`, `{% %}`, `{# #}` into compiled chart definitions.
