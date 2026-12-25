"""Live [DOCKER_DEV_LIVE] Phase 3 Compiler, 2 Tech Dashboards (<5m), Drift Batch Job & TC09 RLS."""

from __future__ import annotations

from datetime import date, datetime, timezone
import os
import time
from typing import Any

from fastapi.testclient import TestClient
import numpy as np
import psycopg
import pytest
import requests

from backend.api.embed_routes import create_embed_app
from backend.jobs.drift_batch_job import run_drift_batch_job
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import publish_dashboard_to_superset
from backend.superset_adapter.templates.feature_store import build_and_publish_feature_store_dashboard
from backend.superset_adapter.templates.model_prod import build_and_publish_model_prod_dashboards
from tests.live_test_utils import admin_dsn, require_env, ro_dsn, superset_base_url

pytestmark = pytest.mark.docker_dev_live


def _admin_client() -> SupersetClient:
    client = SupersetClient(superset_base_url(), timeout=30.0)
    client.login(os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"), require_env("SUPERSET_ADMIN_PASSWORD"))
    return client


def _cleanup(client: SupersetClient, pub: dict[str, Any]) -> None:
    try:
        client.delete_dashboard(int(pub["dashboard_pk"]))
    except Exception:
        pass
    for ch in pub.get("charts", []):
        try:
            client.delete_chart(int(ch["superset_chart_id"]))
        except Exception:
            pass


def test_live_tc09_guest_token_rls_isolation_export_deny_and_zero_false_403() -> None:
    """TC09 real Superset 6.1.0: X-GuestToken ONLY session proves 0 cross-tenant leak, 403 on SQL Lab/samples/CSV, 0 false 403."""
    base_url = superset_base_url()
    admin_client = _admin_client()
    published: dict[str, Any] | None = None
    try:
        spec = {
            "schema_version": "1.1.0",
            "dashboard_id": "live_tc09_rls_biz_orders",
            "title": "TC09 Live Business Orders RLS Test",
            "dashboard_layer": "business_kpis",
            "dataset_id": "v_biz_orders_daily_no_pii",
            "layout_preset": "kpi_top_trend_grid",
            "time_range": "No filter",
            "freshness_warning": False,
            "charts": [
                {
                    "chart_id": "tc09_total_rev", "title": "Total Revenue", "viz_type": "big_number_total",
                    "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "total_rev"}],
                    "time_column": "order_date", "time_range": "No filter", "grid_width": 4, "row_limit": 1,
                },
                {
                    "chart_id": "tc09_region_pie", "title": "Orders by Region", "viz_type": "pie",
                    "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "order_cnt"}],
                    "dimensions": ["region_code"], "time_column": "order_date", "time_range": "No filter",
                    "grid_width": 8, "row_limit": 5,
                },
            ],
        }
        col_snap = [
            {"name": "tenant_id", "dtype": "string"}, {"name": "order_date", "dtype": "date"},
            {"name": "order_id", "dtype": "string"}, {"name": "net_revenue_vnd", "dtype": "float"},
            {"name": "region_code", "dtype": "string"}, {"name": "product_sku", "dtype": "string"},
        ]
        published = publish_dashboard_to_superset(
            admin_client, spec, column_snapshot=col_snap,
            allowed_domains=["https://app.emlp.example.com"],
            slug_override=f"tc09-rls-{int(time.time())}",
        )
        embedded_uuid, dataset_pk = published["embedded_uuid"], int(published["dataset_pk"])
        rev_qctx, pie_qctx = published["charts"][0]["query_context"], published["charts"][1]["query_context"]

        pg_truth: dict[str, tuple[float, int]] = {}
        with psycopg.connect(ro_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                for tid in ("tenant_a", "tenant_b"):
                    cur.execute(
                        "SELECT SUM(net_revenue_vnd)::DOUBLE PRECISION, COUNT(order_id)::BIGINT "
                        "FROM public.v_biz_orders_daily_no_pii WHERE tenant_id = %s", (tid,),
                    )
                    row = cur.fetchone()
                    pg_truth[tid] = (float(row[0]), int(row[1]))
        assert pg_truth["tenant_a"] != pg_truth["tenant_b"]

        # Mint guest tokens via real /api/v1/embed/guest-token API (server-side session) & verify client tenant_id -> 422
        active_session = {"tenant_id": "tenant_a", "user_id": "ua1"}
        embed_api = TestClient(
            create_embed_app(
                superset_client=admin_client,
                session_resolver=lambda _r: (active_session["tenant_id"], active_session["user_id"]),
            )
        )
        assert embed_api.post(
            "/api/v1/embed/guest-token",
            json={"embedded_uuid": embedded_uuid, "dataset_pk": dataset_pk, "tenant_id": "tenant_b"},
        ).status_code == 422

        tokens: dict[str, str] = {}
        for tid, uid in (("tenant_a", "ua1"), ("tenant_b", "ub1")):
            active_session.update({"tenant_id": tid, "user_id": uid})
            r_tok = embed_api.post("/api/v1/embed/guest-token", json={"embedded_uuid": embedded_uuid, "dataset_pk": dataset_pk})
            assert r_tok.status_code == 200, r_tok.text
            tokens[tid] = r_tok.json()["token"]

        # Independent HTTP sessions carrying ONLY X-GuestToken (NO admin JWT)
        for tid, gtok in tokens.items():
            sess = requests.Session()
            headers = {"X-GuestToken": gtok, "Accept": "application/json", "Content-Type": "application/json"}
            try:
                r_rev = sess.post(f"{base_url}/api/v1/chart/data", json=rev_qctx, headers=headers, timeout=20)
                assert r_rev.status_code == 200, f"{tid} rev: {r_rev.status_code} {r_rev.text}"
                assert float(r_rev.json()["result"][0]["data"][0]["total_rev"]) == pytest.approx(pg_truth[tid][0], rel=1e-6)

                r_pie = sess.post(f"{base_url}/api/v1/chart/data", json=pie_qctx, headers=headers, timeout=20)
                assert r_pie.status_code == 200, f"{tid} pie: {r_pie.status_code} {r_pie.text}"
                assert sum(int(r["order_cnt"]) for r in r_pie.json()["result"][0]["data"]) == pg_truth[tid][1]

                # Zero false 403 on /api/v1/me/roles/ and /superset/log/
                assert sess.get(f"{base_url}/api/v1/me/roles/", headers={"X-GuestToken": gtok}, timeout=15).status_code == 200
                r_log = sess.post(
                    f"{base_url}/superset/log/?explode=events",
                    data={"events": "[]"},
                    headers={"X-GuestToken": gtok, "Referer": f"{base_url}/"},
                    timeout=15,
                )
                assert r_log.status_code == 200, f"/superset/log/ returned {r_log.status_code}: {r_log.text}"

                # Forbidden actions MUST return HTTP 403
                assert sess.get(f"{base_url}/api/v1/sqllab/", headers={"X-GuestToken": gtok}, timeout=15).status_code == 403
                assert sess.post(
                    f"{base_url}/datasource/samples?datasource_type=table&datasource_id={dataset_pk}",
                    json={"filters": []}, headers=headers, timeout=15,
                ).status_code == 403
                assert sess.get(
                    f"{base_url}/api/v1/datasource/table/{dataset_pk}/column/region_code/values/",
                    headers={"X-GuestToken": gtok}, timeout=15,
                ).status_code == 403
                assert sess.post(
                    f"{base_url}/api/v1/chart/data", json={**pie_qctx, "result_format": "csv"}, headers=headers, timeout=15,
                ).status_code == 403
            finally:
                sess.close()
    finally:
        if published is not None:
            _cleanup(admin_client, published)
        admin_client.close()


def test_live_tech_dashboards_under_5_minutes_and_drift_batch_job_idempotent() -> None:
    """Build 2 Tech Dashboards via Compiler (<5 min) & run drift_batch_job idempotently on live PG."""
    test_window = date(2026, 12, 26)
    rng = np.random.default_rng(123)
    samples = [
        {"tenant_id": "tenant_a", "model_id": "churn_xgb_v2", "feature_name": "live_psi_probe",
         "baseline": rng.normal(10.0, 2.0, 400).tolist(), "production": rng.normal(13.0, 2.0, 400).tolist()},
        {"tenant_id": "tenant_b", "model_id": "churn_xgb_v2", "feature_name": "live_psi_probe",
         "baseline": rng.normal(10.0, 2.0, 400).tolist(), "production": rng.normal(10.1, 2.0, 400).tolist()},
    ]
    with pytest.raises(PermissionError):
        run_drift_batch_job(samples, window_date=test_window, writer_dsn=ro_dsn())

    try:
        r1 = run_drift_batch_job(samples, window_date=test_window, writer_dsn=admin_dsn(), computed_at=datetime(2026, 12, 26, 1, 0, tzinfo=timezone.utc))
        r2 = run_drift_batch_job(samples, window_date=test_window, writer_dsn=admin_dsn(), computed_at=datetime(2026, 12, 26, 2, 0, tzinfo=timezone.utc))
        assert len(r1) == 2 and len(r2) == 2
        with psycopg.connect(ro_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT tenant_id, drift_status FROM public.v_ml_prod_drift_no_pii "
                    "WHERE feature_name = 'live_psi_probe' AND window_date = %s ORDER BY tenant_id", (test_window,),
                )
                assert cur.fetchall() == [("tenant_a", "critical"), ("tenant_b", "stable")]
    finally:
        with psycopg.connect(admin_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM public.model_drift_metrics WHERE feature_name = 'live_psi_probe' AND window_date = %s", (test_window,))

    client = _admin_client()
    ts_tag = int(time.time())
    fs_pub: dict[str, Any] | None = None
    mp_pub: dict[str, Any] | None = None
    try:
        t0 = time.monotonic()
        fs_pub = build_and_publish_feature_store_dashboard(client, allowed_domains=["https://app.emlp.example.com"], slug_override=f"live-fs-{ts_tag}")
        mp_pub = build_and_publish_model_prod_dashboards(client, allowed_domains=["https://app.emlp.example.com"], slug_prefix=f"live-mp-{ts_tag}")
        total_elapsed = time.monotonic() - t0
        assert total_elapsed < 300.0, f"Tech dashboards took {total_elapsed:.1f}s (>= 300s)"
        assert fs_pub["publish_spec"]["dashboard_layer"] == "feature_store"
        assert mp_pub["predictions"]["publish_spec"]["dashboard_layer"] == "model_prod"
        assert mp_pub["drift"]["publish_spec"]["dashboard_layer"] == "model_prod"
    finally:
        if fs_pub is not None:
            _cleanup(client, fs_pub)
        if mp_pub is not None:
            _cleanup(client, mp_pub["predictions"])
            _cleanup(client, mp_pub["drift"])
        client.close()
