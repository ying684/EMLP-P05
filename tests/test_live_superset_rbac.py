"""Live [DOCKER_DEV_LIVE] Apache Superset 6.1.0 Talisman CSP, RBAC Bootstrap & Paginated Table."""

from __future__ import annotations

import json
import os

import psycopg
import pytest

from backend.superset_adapter.client import SupersetClient, build_paginated_table_payloads
from tests.live_test_utils import compose_cmd, require_env, ro_dsn, superset_base_url

pytestmark = pytest.mark.docker_dev_live


def test_live_superset_talisman_defaults_and_config_via_shell() -> None:
    """Verify current_app.config via superset shell keeps all Superset 6.1.0 CSP defaults + frame-ancestors."""
    shell_script = (
        "import json\n"
        "from flask import current_app\n"
        "cfg = current_app.config\n"
        "keys = ['DEBUG','PUBLIC_ROLE_LIKE','GUEST_ROLE_NAME','GUEST_TOKEN_JWT_EXP_SECONDS',"
        "'GUEST_TOKEN_JWT_AUDIENCE','WTF_CSRF_ENABLED','TALISMAN_ENABLED','ENABLE_PROXY_FIX',"
        "'SESSION_COOKIE_NAME','SESSION_COOKIE_HTTPONLY','FEATURE_FLAGS','TALISMAN_CONFIG']\n"
        "print('EMLP_SHELL_JSON:' + json.dumps({k: cfg.get(k) for k in keys}))\n"
    )
    proc = compose_cmd("exec", "-T", "superset", "superset", "shell", stdin_text=shell_script)
    assert proc.returncode == 0, f"superset shell failed: {proc.stderr}\n{proc.stdout}"
    marker_line = next((line for line in proc.stdout.splitlines() if "EMLP_SHELL_JSON:" in line), None)
    assert marker_line is not None
    cfg = json.loads(marker_line.split("EMLP_SHELL_JSON:", 1)[1])

    assert cfg["DEBUG"] is False
    assert cfg["PUBLIC_ROLE_LIKE"] is None
    assert cfg["GUEST_ROLE_NAME"] == "EMLP_EMBEDDED_GUEST"
    assert cfg["GUEST_TOKEN_JWT_EXP_SECONDS"] == 300
    assert isinstance(cfg["GUEST_TOKEN_JWT_AUDIENCE"], str) and cfg["GUEST_TOKEN_JWT_AUDIENCE"]
    assert cfg["WTF_CSRF_ENABLED"] is True
    assert cfg["TALISMAN_ENABLED"] is True
    assert cfg["ENABLE_PROXY_FIX"] is True
    assert cfg["SESSION_COOKIE_NAME"] == "superset_session"
    assert cfg["SESSION_COOKIE_HTTPONLY"] is True

    flags = cfg["FEATURE_FLAGS"]
    assert flags["EMBEDDED_SUPERSET"] is True
    assert flags["CACHE_QUERY_BY_USER"] is True
    for off_flag in (
        "AG_GRID_TABLE_ENABLED",
        "GRANULAR_EXPORT_CONTROLS",
        "GLOBAL_ASYNC_QUERIES",
        "ENABLE_TEMPLATE_PROCESSING",
        "ENABLE_JAVASCRIPT_CONTROLS",
        "TAGGING_SYSTEM",
        "ALLOW_FULL_CSV_EXPORT",
    ):
        assert flags[off_flag] is False

    csp = cfg["TALISMAN_CONFIG"]["content_security_policy"]
    for directive in (
        "base-uri", "default-src", "img-src", "worker-src", "connect-src",
        "object-src", "style-src", "font-src", "script-src", "frame-ancestors",
    ):
        assert directive in csp
    assert "script-src" in cfg["TALISMAN_CONFIG"]["content_security_policy_nonce_in"]
    expected_origin = os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com")
    assert expected_origin in csp["frame-ancestors"]


def test_live_superset_rbac_bootstrap_idempotent() -> None:
    """Run bootstrap_rbac.py twice on live Superset 6.1.0 and assert Public=0 & guest allowlist."""
    for run_idx in (1, 2):
        proc = compose_cmd("exec", "-T", "superset", "python", "/app/pythonpath/bootstrap_rbac.py")
        assert proc.returncode == 0, f"bootstrap_rbac run #{run_idx} failed: {proc.stderr}\n{proc.stdout}"
        res = json.loads(proc.stdout[proc.stdout.find("{"):])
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


def test_live_superset_client_paginated_table_page2_global_sorting() -> None:
    """Create aggregate paginated table chart on v_biz_orders_daily_no_pii & verify Page 2 global sort."""
    admin_user = os.environ.get("SUPERSET_ADMIN_USERNAME", "admin")
    admin_pwd = require_env("SUPERSET_ADMIN_PASSWORD")
    client = SupersetClient(superset_base_url(), timeout=30.0)
    created_chart_id: int | None = None
    try:
        tokens = client.login(admin_user, admin_pwd)
        assert tokens["access_token"] and tokens["csrf_token"]
        ds_id = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])

        params_p1, qctx_p1 = build_paginated_table_payloads(
            ds_id, groupby_column="product_sku", metric_column="net_revenue_vnd",
            aggregate="SUM", metric_label="total_net_revenue_vnd",
            page_length=50, row_limit=10000, row_offset=0, order_desc=True,
        )
        created = client.create_chart(
            slice_name="EMLP Live Pagination Test Table", viz_type="table",
            datasource_id=ds_id, params=params_p1, query_context=qctx_p1,
        )
        created_chart_id = int(created["id"])

        rows_p1 = client.query_chart_data(qctx_p1)["result"][0]["data"]
        _, qctx_p2 = build_paginated_table_payloads(
            ds_id, groupby_column="product_sku", metric_column="net_revenue_vnd",
            aggregate="SUM", metric_label="total_net_revenue_vnd",
            page_length=50, row_limit=10000, row_offset=50, order_desc=True,
        )
        rows_p2 = client.query_chart_data(qctx_p2)["result"][0]["data"]
        assert len(rows_p1) == 50 and len(rows_p2) == 50

        vals_p1 = [float(r["total_net_revenue_vnd"]) for r in rows_p1]
        vals_p2 = [float(r["total_net_revenue_vnd"]) for r in rows_p2]
        assert vals_p1 == sorted(vals_p1, reverse=True)
        assert vals_p2 == sorted(vals_p2, reverse=True)
        assert min(vals_p1) >= max(vals_p2)
        assert {str(r["product_sku"]) for r in rows_p1}.isdisjoint({str(r["product_sku"]) for r in rows_p2})

        with psycopg.connect(ro_dsn(), autocommit=True) as ro_conn:
            with ro_conn.cursor() as cur:
                cur.execute(
                    "SELECT SUM(net_revenue_vnd)::DOUBLE PRECISION AS rev "
                    "FROM public.v_biz_orders_daily_no_pii GROUP BY product_sku ORDER BY rev DESC LIMIT 50 OFFSET 50"
                )
                pg_p2_vals = [float(r[0]) for r in cur.fetchall()]
        assert vals_p2 == pytest.approx(pg_p2_vals, rel=1e-6)
    finally:
        if created_chart_id is not None:
            client.delete_chart(created_chart_id)
        client.close()
