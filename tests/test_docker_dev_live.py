"""Live [DOCKER_DEV_LIVE] Integration Suite against real PostgreSQL 15+ and Apache Superset 6.1.0."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
import psycopg
import pytest

from backend.api.wizard_routes import create_wizard_app
from backend.superset_adapter.client import SupersetClient, build_paginated_table_payloads
from backend.verifier.verify_input import InputVerificationError, verify_and_profile_curated_view

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = REPO_ROOT / "infra" / "docker-compose.yml"

pytestmark = pytest.mark.docker_dev_live


def _env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None or not str(val).strip():
        pytest.fail(f"Missing required live Docker env var: {name}")
    return str(val).strip()


def _compose_cmd(*args: str) -> subprocess.CompletedProcess[str]:
    docker_exe = shutil.which("docker")
    assert docker_exe is not None, "docker executable not found in PATH"
    cmd = [docker_exe, "compose", "-f", str(COMPOSE_FILE), *args]
    return subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _pg_dsn(user: str, password: str) -> str:
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PG_HOST", "127.0.0.1"),
        port=int(os.environ.get("PG_HOST_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "emlp_analytics"),
        user=user,
        password=password,
    )


def _ro_dsn() -> str:
    return _pg_dsn("emlp_ro_bi", _env("EMLP_RO_BI_PASSWORD"))


def _admin_dsn() -> str:
    return _pg_dsn(os.environ.get("POSTGRES_USER", "postgres"), _env("POSTGRES_PASSWORD"))


# ---------------------------------------------------------------------------
# 1. PostgreSQL 15+ Migration 001 + 002 Idempotency & emlp_ro_bi Hardening
# ---------------------------------------------------------------------------
def test_live_pg_migrations_idempotent_and_ro_bi_hardening() -> None:
    """Run 001 + 002 twice on live PG 15+, verify emlp_ro_bi reads 4 views and is denied biz_orders_raw."""
    pg_user = os.environ.get("POSTGRES_USER", "postgres")
    pg_db = os.environ.get("POSTGRES_DB", "emlp_analytics")
    ro_pwd = _env("EMLP_RO_BI_PASSWORD")

    # Prove pg_proc SECURITY DEFINER revocation & ALTER DEFAULT PRIVILEGES on real functions
    with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                CREATE OR REPLACE FUNCTION public.fn_tc_audit_secdef_probe()
                RETURNS INTEGER
                LANGUAGE sql
                SECURITY DEFINER
                AS $$ SELECT 1; $$;
                GRANT EXECUTE ON FUNCTION public.fn_tc_audit_secdef_probe() TO PUBLIC;
                """
            )
            cur.execute(
                "SELECT has_function_privilege('public', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE')"
            )
            assert cur.fetchone()[0] is True

    try:
        for run_idx in (1, 2):
            r1 = _compose_cmd(
                "exec", "-T", "postgres",
                "psql", "-v", "ON_ERROR_STOP=1", "-U", pg_user, "-d", pg_db,
                "-f", "/migrations/001_drift_and_seed_contract.sql",
            )
            assert r1.returncode == 0, f"001 run #{run_idx} failed: {r1.stderr}"

            r2 = _compose_cmd(
                "exec", "-T", "postgres",
                "psql", "-v", "ON_ERROR_STOP=1",
                "-v", f"emlp_ro_bi_password={ro_pwd}",
                "-U", pg_user, "-d", pg_db,
                "-f", "/migrations/002_hardened_ro_role_and_grants.sql",
            )
            assert r2.returncode == 0, f"002 run #{run_idx} failed: {r2.stderr}"
            assert "ro_bi_password_loaded" in r2.stdout
            assert "ro_bi_password_cleared" in r2.stdout
            assert ro_pwd not in r2.stdout, "Migration 002 leaked emlp_ro_bi password to psql stdout!"
            assert ro_pwd not in r2.stderr, "Migration 002 leaked emlp_ro_bi password to psql stderr!"

        # Verify role hardening attributes & pg_proc SECURITY DEFINER revocation via admin connection
        with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT rolcanlogin, rolinherit, rolsuper, rolcreatedb, rolcreaterole,
                           rolconnlimit, pg_has_role('emlp_ro_bi', 'pg_read_all_data', 'MEMBER')
                    FROM pg_roles
                    WHERE rolname = 'emlp_ro_bi'
                    """
                )
                row = cur.fetchone()
                assert row == (True, False, False, False, False, 20, False)

                cur.execute(
                    """
                    SELECT
                        has_function_privilege('public', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE'),
                        has_function_privilege('emlp_ro_bi', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE')
                    """
                )
                assert cur.fetchone() == (False, False)

                # Prove ALTER DEFAULT PRIVILEGES blocks PUBLIC execute on newly created functions
                cur.execute(
                    """
                    CREATE OR REPLACE FUNCTION public.fn_tc_default_priv_probe()
                    RETURNS INTEGER
                    LANGUAGE sql
                    AS $$ SELECT 2; $$;
                    """
                )
                cur.execute(
                    "SELECT has_function_privilege('public', 'public.fn_tc_default_priv_probe()', 'EXECUTE')"
                )
                assert cur.fetchone()[0] is False

                cur.execute(
                    """
                    SELECT count(*)
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE p.prosecdef = true
                      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                      AND (
                        has_function_privilege('public', p.oid, 'EXECUTE')
                        OR has_function_privilege('emlp_ro_bi', p.oid, 'EXECUTE')
                      )
                    """
                )
                assert cur.fetchone()[0] == 0
    finally:
        with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(
                    "DROP FUNCTION IF EXISTS public.fn_tc_audit_secdef_probe(), public.fn_tc_default_priv_probe();"
                )

    # Verify emlp_ro_bi session timeouts, 4 Curated Views readable, and 4 raw tables DENIED
    with psycopg.connect(_ro_dsn(), autocommit=True) as ro_conn:
        with ro_conn.cursor() as cur:
            cur.execute("SHOW statement_timeout")
            assert cur.fetchone()[0] == "15s"
            cur.execute("SHOW lock_timeout")
            assert cur.fetchone()[0] == "2s"

            expected_views = (
                "v_feature_store_health_no_pii",
                "v_ml_prod_predictions_daily_no_pii",
                "v_ml_prod_drift_no_pii",
                "v_biz_orders_daily_no_pii",
            )
            counts: dict[str, int] = {}
            for view_name in expected_views:
                cur.execute(f"SELECT COUNT(*) FROM public.{view_name}")
                counts[view_name] = int(cur.fetchone()[0])
                assert counts[view_name] > 0, f"Curated view {view_name} unexpectedly empty"
            assert counts["v_biz_orders_daily_no_pii"] >= 10500

            for raw_table in (
                "biz_orders_raw",
                "model_drift_metrics",
                "feature_store_health",
                "model_inference_logs",
            ):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(f"SELECT COUNT(*) FROM public.{raw_table}")


# ---------------------------------------------------------------------------
# 2. Apache Superset 6.1.0 TALISMAN_CONFIG & Hardened Config Smoke Check
# ---------------------------------------------------------------------------
def test_live_superset_talisman_defaults_and_config_via_shell() -> None:
    """Verify current_app.config via `superset shell` keeps all Superset 6.1.0 CSP defaults + frame-ancestors."""
    shell_script = (
        "import json\n"
        "from flask import current_app\n"
        "cfg = current_app.config\n"
        "out = {\n"
        "  'DEBUG': cfg.get('DEBUG'),\n"
        "  'PUBLIC_ROLE_LIKE': cfg.get('PUBLIC_ROLE_LIKE'),\n"
        "  'GUEST_ROLE_NAME': cfg.get('GUEST_ROLE_NAME'),\n"
        "  'GUEST_TOKEN_JWT_EXP_SECONDS': cfg.get('GUEST_TOKEN_JWT_EXP_SECONDS'),\n"
        "  'WTF_CSRF_ENABLED': cfg.get('WTF_CSRF_ENABLED'),\n"
        "  'TALISMAN_ENABLED': cfg.get('TALISMAN_ENABLED'),\n"
        "  'ENABLE_PROXY_FIX': cfg.get('ENABLE_PROXY_FIX'),\n"
        "  'SESSION_COOKIE_NAME': cfg.get('SESSION_COOKIE_NAME'),\n"
        "  'SESSION_COOKIE_HTTPONLY': cfg.get('SESSION_COOKIE_HTTPONLY'),\n"
        "  'FEATURE_FLAGS': cfg.get('FEATURE_FLAGS'),\n"
        "  'TALISMAN_CONFIG': cfg.get('TALISMAN_CONFIG'),\n"
        "}\n"
        "print('EMLP_SHELL_JSON:' + json.dumps(out))\n"
    )
    docker_exe = shutil.which("docker")
    assert docker_exe is not None
    proc = subprocess.run(
        [docker_exe, "compose", "-f", str(COMPOSE_FILE), "exec", "-T", "superset", "superset", "shell"],
        input=shell_script,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"superset shell failed: {proc.stderr}\n{proc.stdout}"
    marker_line = next(
        (line for line in proc.stdout.splitlines() if "EMLP_SHELL_JSON:" in line),
        None,
    )
    assert marker_line is not None, f"Missing JSON marker in superset shell output: {proc.stdout}"
    cfg = json.loads(marker_line.split("EMLP_SHELL_JSON:", 1)[1])

    assert cfg["DEBUG"] is False
    assert cfg["PUBLIC_ROLE_LIKE"] is None
    assert cfg["GUEST_ROLE_NAME"] == "EMLP_EMBEDDED_GUEST"
    assert cfg["GUEST_TOKEN_JWT_EXP_SECONDS"] == 300
    assert cfg["WTF_CSRF_ENABLED"] is True
    assert cfg["TALISMAN_ENABLED"] is True
    assert cfg["ENABLE_PROXY_FIX"] is True
    assert cfg["SESSION_COOKIE_NAME"] == "superset_session"
    assert cfg["SESSION_COOKIE_HTTPONLY"] is True

    flags = cfg["FEATURE_FLAGS"]
    assert flags["EMBEDDED_SUPERSET"] is True
    assert flags["AG_GRID_TABLE_ENABLED"] is False
    assert flags["GRANULAR_EXPORT_CONTROLS"] is False
    assert flags["GLOBAL_ASYNC_QUERIES"] is False
    assert flags["ENABLE_TEMPLATE_PROCESSING"] is False
    assert flags["ENABLE_JAVASCRIPT_CONTROLS"] is False
    assert flags["TAGGING_SYSTEM"] is False
    assert flags["ALLOW_FULL_CSV_EXPORT"] is False
    assert flags["CACHE_QUERY_BY_USER"] is True

    talisman = cfg["TALISMAN_CONFIG"]
    csp = talisman["content_security_policy"]
    for default_directive in (
        "base-uri",
        "default-src",
        "img-src",
        "worker-src",
        "connect-src",
        "object-src",
        "style-src",
        "font-src",
        "script-src",
        "frame-ancestors",
    ):
        assert default_directive in csp, f"Missing CSP directive {default_directive!r}"
    assert "script-src" in talisman["content_security_policy_nonce_in"]
    expected_origin = os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com")
    assert expected_origin in csp["frame-ancestors"]


# ---------------------------------------------------------------------------
# 3. Apache Superset 6.1.0 RBAC Bootstrap (Public=0, EMLP_EMBEDDED_GUEST)
# ---------------------------------------------------------------------------
def test_live_superset_rbac_bootstrap_idempotent() -> None:
    """Run bootstrap_rbac.py twice on live Superset 6.1.0 and assert Public=0 & guest allowlist."""
    for run_idx in (1, 2):
        proc = _compose_cmd(
            "exec", "-T", "superset", "python", "/app/pythonpath/bootstrap_rbac.py"
        )
        assert proc.returncode == 0, f"bootstrap_rbac run #{run_idx} failed: {proc.stderr}\n{proc.stdout}"
        json_start = proc.stdout.find("{")
        assert json_start != -1, f"No JSON in bootstrap output: {proc.stdout}"
        res = json.loads(proc.stdout[json_start:])
        assert res["status"] == "ok"
        assert res["public_role_permission_count"] == 0
        assert res["guest_role_name"] == "EMLP_EMBEDDED_GUEST"
        assert set(res["datasets"].keys()) == {
            "v_feature_store_health_no_pii",
            "v_ml_prod_predictions_daily_no_pii",
            "v_ml_prod_drift_no_pii",
            "v_biz_orders_daily_no_pii",
        }
        assert res["guest_role_permission_count"] == 14


# ---------------------------------------------------------------------------
# 4. Superset 6.1.0 REST API Session/CSRF + Paginated Table Page 2 Global Sort
# ---------------------------------------------------------------------------
def test_live_superset_client_paginated_table_page2_global_sorting() -> None:
    """Create aggregate paginated table chart on v_biz_orders_daily_no_pii & verify Page 2 global sort."""
    base_url = os.environ.get("SUPERSET_BASE_URL", "http://127.0.0.1:8088")
    admin_user = os.environ.get("SUPERSET_ADMIN_USERNAME", "admin")
    admin_pwd = _env("SUPERSET_ADMIN_PASSWORD")

    client = SupersetClient(base_url, timeout=30.0)
    created_chart_id: int | None = None
    try:
        tokens = client.login(admin_user, admin_pwd)
        assert tokens["access_token"]
        assert tokens["csrf_token"]

        ds = client.find_dataset("v_biz_orders_daily_no_pii")
        ds_id = int(ds["id"])

        params_p1, qctx_p1 = build_paginated_table_payloads(
            ds_id,
            groupby_column="product_sku",
            metric_column="net_revenue_vnd",
            aggregate="SUM",
            metric_label="total_net_revenue_vnd",
            page_length=50,
            row_limit=10000,
            row_offset=0,
            order_desc=True,
        )
        created = client.create_chart(
            slice_name="EMLP Live Pagination Test Table",
            viz_type="table",
            datasource_id=ds_id,
            params=params_p1,
            query_context=qctx_p1,
        )
        created_chart_id = int(created["id"])
        assert created_chart_id > 0

        # Query Page 1 (offset=0) and Page 2 (offset=50)
        res_p1 = client.query_chart_data(qctx_p1)
        rows_p1 = res_p1["result"][0]["data"]
        assert len(rows_p1) == 50

        _, qctx_p2 = build_paginated_table_payloads(
            ds_id,
            groupby_column="product_sku",
            metric_column="net_revenue_vnd",
            aggregate="SUM",
            metric_label="total_net_revenue_vnd",
            page_length=50,
            row_limit=10000,
            row_offset=50,
            order_desc=True,
        )
        res_p2 = client.query_chart_data(qctx_p2)
        rows_p2 = res_p2["result"][0]["data"]
        assert len(rows_p2) == 50

        vals_p1 = [float(r["total_net_revenue_vnd"]) for r in rows_p1]
        vals_p2 = [float(r["total_net_revenue_vnd"]) for r in rows_p2]
        skus_p1 = {str(r["product_sku"]) for r in rows_p1}
        skus_p2 = {str(r["product_sku"]) for r in rows_p2}

        assert vals_p1 == sorted(vals_p1, reverse=True), "Page 1 not sorted descending"
        assert vals_p2 == sorted(vals_p2, reverse=True), "Page 2 not sorted descending"
        assert min(vals_p1) >= max(vals_p2), (
            f"Global server pagination sort broken: min(page1)={min(vals_p1)} < max(page2)={max(vals_p2)}"
        )
        assert skus_p1.isdisjoint(skus_p2), "Page 1 and Page 2 returned overlapping SKUs"

        # Cross-verify Page 2 revenue bounds against live PostgreSQL ground truth
        with psycopg.connect(_ro_dsn(), autocommit=True) as ro_conn:
            with ro_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT SUM(net_revenue_vnd)::DOUBLE PRECISION AS rev
                    FROM public.v_biz_orders_daily_no_pii
                    GROUP BY product_sku
                    ORDER BY rev DESC
                    LIMIT 50 OFFSET 50
                    """
                )
                pg_p2_vals = [float(r[0]) for r in cur.fetchall()]
        assert len(pg_p2_vals) == 50
        assert vals_p2 == pytest.approx(pg_p2_vals, rel=1e-6)
    finally:
        if created_chart_id is not None:
            client.delete_chart(created_chart_id)
        client.close()


# ---------------------------------------------------------------------------
# 5. Live PostgreSQL 15+ Verification of TC02, TC03, TC07a & TC07b
# ---------------------------------------------------------------------------
def test_live_pg_tc02_tc03_tc07a_tc07b_end_to_end() -> None:
    """Verify TC02, TC03, TC07a, and TC07b against real PostgreSQL 15+ via emlp_ro_bi."""
    schema = json.loads(
        (REPO_ROOT / "contracts/data_profile.v1.1.0.schema.json").read_text(encoding="utf-8")
    )
    ro_dsn = _ro_dsn()

    # TC07a + TC07b + TC03 on live v_biz_orders_daily_no_pii via emlp_ro_bi
    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii",
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": (
                "Bao cao doanh thu cho canary.tenant_a@example.com, "
                "SDT 0912-345-678, co dinh +84 28 3822 1234, "
                "CCCD 079 099 001 234, CMND 123456789"
            ),
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        dsn=ro_dsn,
        sla_hours=24.0,
        profiled_at=datetime(2026, 12, 27, 1, 30, 0, tzinfo=timezone.utc),
    )
    Draft202012Validator(schema).validate(profile)

    # TC07a: Exact row count >= 10,500, zero PII columns, strictly 5 keys/col
    assert profile["row_count"] == 10506
    col_names = {c["name"] for c in profile["columns"]}
    assert col_names == {"tenant_id", "order_date", "order_id", "net_revenue_vnd", "region_code", "product_sku"}
    for col in profile["columns"]:
        assert set(col.keys()) == {"name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"}

    # TC07b: Outbound PII redactor scrubbed all 4 types in business_goal
    goal = profile["output_intent"]["business_goal"]
    assert profile["output_intent"]["pii_scan_status"] == "redacted_clean"
    for raw_canary in ("canary.tenant_a@example.com", "0912-345-678", "3822 1234", "079 099 001 234", "123456789"):
        assert raw_canary not in goal
    assert "[REDACTED_EMAIL]" in goal
    assert "[REDACTED_VN_PHONE]" in goal
    assert "[REDACTED_VN_CCCD]" in goal
    assert "[REDACTED_VN_CMND]" in goal

    # TC03: Freshness lag > 24h flags is_stale=True
    assert profile["freshness"]["lag_hours"] > 24.0
    assert profile["freshness"]["is_stale"] is True

    # TC02 on live PG: empty view & all-NULL metric view blocked cleanly with friendly 422 (never 500)
    with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                CREATE OR REPLACE VIEW public.v_tc02_empty_test_no_pii
                WITH (security_barrier = true) AS
                SELECT tenant_id, order_date, net_revenue_vnd
                FROM public.biz_orders_raw
                WHERE 1 = 0;

                CREATE OR REPLACE VIEW public.v_tc02_all_null_test_no_pii
                WITH (security_barrier = true) AS
                SELECT tenant_id, order_date, NULL::DOUBLE PRECISION AS net_revenue_vnd
                FROM public.biz_orders_raw
                LIMIT 10;

                GRANT SELECT ON public.v_tc02_empty_test_no_pii, public.v_tc02_all_null_test_no_pii TO emlp_ro_bi;
                """
            )
    try:
        test_views = frozenset({"v_tc02_empty_test_no_pii", "v_tc02_all_null_test_no_pii"})
        with pytest.raises(InputVerificationError) as err_empty:
            verify_and_profile_curated_view(
                dataset_id="v_tc02_empty_test_no_pii",
                output_intent={
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Test empty",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                dsn=ro_dsn,
                allowed_views=test_views,
            )
        assert err_empty.value.code == "EMPTY_DATASET"

        with pytest.raises(InputVerificationError) as err_null:
            verify_and_profile_curated_view(
                dataset_id="v_tc02_all_null_test_no_pii",
                output_intent={
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Test all null metric",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                dsn=ro_dsn,
                allowed_views=test_views,
            )
        assert err_null.value.code == "ALL_NULL_METRIC_COLUMN"

        # Wizard API live check against emlp_ro_bi
        app = create_wizard_app(db_dsn=ro_dsn)
        api_client = TestClient(app)
        resp_live = api_client.post(
            "/api/v1/wizard/profile",
            json={
                "dataset_id": "v_biz_orders_daily_no_pii",
                "output_intent": {
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Doanh thu 30 ngay (contact canary.tenant_a@example.com)",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                "min_row_count": 20000,
            },
        )
        # TC02 min_row_count friendly 422 via live Wizard API (10506 < 20000)
        assert resp_live.status_code == 422
        assert resp_live.json()["error_code"] == "INSUFFICIENT_ROWS"

        resp_live_ok = api_client.post(
            "/api/v1/wizard/profile",
            json={
                "dataset_id": "v_biz_orders_daily_no_pii",
                "output_intent": {
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Doanh thu 30 ngay (contact canary.tenant_a@example.com)",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                "min_row_count": 1000,
            },
        )
        assert resp_live_ok.status_code == 200
        body = resp_live_ok.json()
        assert body["pii_scan_status"] == "redacted_clean"
        assert body["data_profile"]["row_count"] == 10506
    finally:
        with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(
                    "DROP VIEW IF EXISTS public.v_tc02_empty_test_no_pii, public.v_tc02_all_null_test_no_pii;"
                )
