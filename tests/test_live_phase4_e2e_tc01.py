"""Live [DOCKER_DEV_LIVE] Phase 4: Full E2E Business KPIs, Real TC01 Schema Drift & Incremental Auto-Refresh."""

from __future__ import annotations

import copy
import json
import os
import time
from typing import Any

from fastapi.testclient import TestClient
import psycopg
import pytest
import requests

from backend.api.state_store import WizardStateStore
from backend.api.wizard_draft_routes import create_e2e_app
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import publish_dashboard_to_superset
from backend.superset_adapter.position_grid import compute_spec_digest
from backend.superset_adapter.refresh_orchestrator import run_incremental_auto_refresh
from backend.superset_adapter.webhook_sync import (
    WEBHOOK_SIGNATURE_HEADER,
    compute_webhook_hmac_signature,
    normalize_superset_columns,
)
from tests.live_test_utils import admin_dsn, require_env, ro_dsn, superset_base_url

pytestmark = pytest.mark.docker_dev_live

TEMP_DRIFT_VIEW = "v_tc01_drift_orders_no_pii"


def _admin_client() -> SupersetClient:
    client = SupersetClient(superset_base_url(), timeout=30.0)
    client.login(os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"), require_env("SUPERSET_ADMIN_PASSWORD"))
    return client


def _cleanup_published(client: SupersetClient, pub: dict[str, Any] | None) -> None:
    if not pub:
        return
    try:
        if pub.get("dashboard_pk"):
            client.delete_dashboard(int(pub["dashboard_pk"]))
    except Exception:
        pass
    for ch in pub.get("charts") or []:
        try:
            if ch.get("superset_chart_id"):
                client.delete_chart(int(ch["superset_chart_id"]))
        except Exception:
            pass


def _cleanup_state_tables() -> None:
    with psycopg.connect(admin_dsn(), autocommit=True) as conn:
        with conn.cursor() as cur:
            for tbl in (
                "emlp_drift_events",
                "emlp_approved_dashboards",
                "emlp_wizard_drafts",
                "emlp_data_profiles",
            ):
                cur.execute(f"DROP TABLE IF EXISTS public.{tbl}")


def _find_analytics_db_id(client: SupersetClient) -> int:
    resp = client.request("GET", "/api/v1/database/")
    for db in resp.get("result") or []:
        if db.get("database_name") == "emlp_analytics_ro":
            return int(db["id"])
    raise LookupError("Superset database 'emlp_analytics_ro' not found; run bootstrap_rbac.py first")


def test_live_phase4_e2e_business_kpis_profile_draft_approve_publish_and_guest_token() -> None:
    """Scenario 1 Live: /profile -> /draft -> /approve Pass-2 -> Superset 6.1.0 Publish -> Contract 3 -> X-GuestToken RLS."""
    admin_client = _admin_client()
    published_info: dict[str, Any] | None = None
    _cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    ts_tag = int(time.time())
    active_session = {"tenant_id": "tenant_a", "user_id": "e2e_u1"}

    try:
        app = create_e2e_app(
            state_store=store,
            superset_client=admin_client,
            llm_client=DashboardLLMClient(provider="mock_deterministic"),
            db_dsn=ro_dsn(),
            session_resolver=lambda _r: (active_session["tenant_id"], active_session["user_id"]),
            hmac_secret="live-phase4-e2e-hmac-secret",
            allowed_domains=["https://app.emlp.example.com"],
            slug_override_fn=lambda spec: f"live-p4-e2e-{ts_tag}",
        )
        api = TestClient(app)

        # 1. Step 1: Profile live Curated View via emlp_ro_bi
        r_prof = api.post(
            "/api/v1/wizard/profile",
            json={
                "dataset_id": "v_biz_orders_daily_no_pii",
                "output_intent": {
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Theo doi doanh thu rong va don hang theo khu vuc",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
            },
        )
        assert r_prof.status_code == 200, r_prof.text
        assert store.get_data_profile("v_biz_orders_daily_no_pii") is not None

        # 2. Step 2/3 Draft: Pass-1 (mock_deterministic -> Gate 1 -> Gate 4 -> Superset result_type=query -> Gate 2 -> Gate 3 EXPLAIN)
        r_draft = api.post("/api/v1/wizard/draft", json={"dataset_id": "v_biz_orders_daily_no_pii"})
        assert r_draft.status_code == 200, r_draft.text
        draft_body = r_draft.json()
        assert draft_body["draft_status"] == "pending_approval"
        assert draft_body["outbound_audit"]["raw_rows_sent"] == 0
        assert draft_body["outbound_audit"]["pii_leaks_detected"] == 0
        assert draft_body["gates_report"]["sql_source"] == "superset_query_api"
        assert draft_body["gates_report"]["pipeline_order"] == [
            "gate1_schema",
            "gate4_cardinality",
            "superset_query_sql",
            "gate2_sqlglot_ast",
            "gate3_explain",
        ]

        # 3. Step 3 Approve Pass-2: reject tampered TOCTOU pie on 10506 SKUs -> HTTP 422
        tampered = copy.deepcopy(draft_body["dashboard_spec"])
        tampered["charts"].append(
            {
                "chart_id": "toctou_sku_pie",
                "title": "Tampered SKU Pie",
                "viz_type": "pie",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "dimensions": ["product_sku"],
                "grid_width": 12,
                "row_limit": 5,
            }
        )
        assert api.post("/api/v1/wizard/approve", json={"dashboard_spec": tampered}).status_code == 422

        # Approve clean spec -> publishes live on Superset 6.1.0 & saves Contract 3 in PostgreSQL state_store
        r_approve = api.post("/api/v1/wizard/approve", json={"dashboard_spec": draft_body["dashboard_spec"]})
        assert r_approve.status_code == 200, r_approve.text
        published_info = r_approve.json()["compiled"]
        embedded_uuid = published_info["embedded_uuid"]
        dataset_pk = int(published_info["dataset_pk"])

        rec = store.get_approved_by_uuid(embedded_uuid)
        assert rec is not None and rec.dataset_pk == dataset_pk
        assert rec.approved_spec_hash == compute_spec_digest(draft_body["dashboard_spec"])
        assert store.get_draft(draft_body["draft_id"])["status"] == "approved"

        # 4. Step 4 Guest Token using server-side publish_resolver (client omits dataset_pk; wrong dataset_pk -> 422)
        assert api.post("/api/v1/embed/guest-token", json={"embedded_uuid": embedded_uuid, "dataset_pk": dataset_pk + 999}).status_code == 422
        r_tok_a = api.post("/api/v1/embed/guest-token", json={"embedded_uuid": embedded_uuid})
        assert r_tok_a.status_code == 200, r_tok_a.text
        tok_a = r_tok_a.json()["token"]

        active_session.update({"tenant_id": "tenant_b", "user_id": "e2e_u2"})
        r_tok_b = api.post("/api/v1/embed/guest-token", json={"embedded_uuid": embedded_uuid})
        assert r_tok_b.status_code == 200, r_tok_b.text
        tok_b = r_tok_b.json()["token"]

        # Query first published chart with independent X-GuestToken headers & confirm tenant_a != tenant_b
        kpi_qctx = published_info["charts"][0]["query_context"]
        base_url = superset_base_url()
        vals: dict[str, float] = {}
        for tid, tok in (("tenant_a", tok_a), ("tenant_b", tok_b)):
            r_data = requests.post(
                f"{base_url}/api/v1/chart/data",
                json=kpi_qctx,
                headers={"X-GuestToken": tok, "Accept": "application/json", "Content-Type": "application/json"},
                timeout=20,
            )
            assert r_data.status_code == 200, f"{tid} chart/data failed: {r_data.text}"
            row0 = r_data.json()["result"][0]["data"][0]
            vals[tid] = float(next(iter(row0.values())))
        assert vals["tenant_a"] != vals["tenant_b"]
    finally:
        _cleanup_published(admin_client, published_info)
        admin_client.close()
        store.close()
        _cleanup_state_tables()


def test_live_tc01_real_schema_drift_webhook_refresh_fallback_and_pending_redraft() -> None:
    """Scenario 2 Live (TC01): Temp view -> publish -> ALTER VIEW rename region_code -> HMAC 401/200 -> refresh -> 3-chart fallback."""
    admin_client = _admin_client()
    temp_dataset_pk: int | None = None
    initial_pub: dict[str, Any] | None = None
    fallback_pub: dict[str, Any] | None = None
    _cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    hmac_secret = "live-tc01-schema-drift-hmac-secret"
    ts_tag = int(time.time())

    try:
        # 1. Create temporary Curated View copy of v_biz_orders_daily_no_pii + GRANT SELECT to emlp_ro_bi
        with psycopg.connect(admin_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(f"DROP VIEW IF EXISTS public.{TEMP_DRIFT_VIEW}")
                cur.execute(
                    f"""
                    CREATE VIEW public.{TEMP_DRIFT_VIEW} WITH (security_barrier = true) AS
                    SELECT tenant_id, order_date, order_id, net_revenue_vnd, region_code, product_sku
                    FROM public.v_biz_orders_daily_no_pii
                    """
                )
                cur.execute(f"GRANT SELECT ON public.{TEMP_DRIFT_VIEW} TO emlp_ro_bi")

        # 2. Register temporary dataset in live Superset 6.1.0
        db_id = _find_analytics_db_id(admin_client)
        ds_resp = admin_client.request(
            "POST",
            "/api/v1/dataset/",
            json_body={"database": db_id, "schema": "public", "table_name": TEMP_DRIFT_VIEW},
        )
        temp_dataset_pk = int(ds_resp["id"])
        ds_meta = admin_client.get_dataset(temp_dataset_pk)
        col_snapshot, _ = normalize_superset_columns(ds_meta)

        # 3. Publish dashboard actively plotting region_code (pie) + net_revenue_vnd (KPI & line)
        spec_using_region: dict[str, Any] = {
            "schema_version": "1.1.0",
            "dashboard_id": "tc01_drift_orders_dash",
            "title": "TC01 Live Schema Drift Dashboard",
            "dashboard_layer": "business_kpis",
            "dataset_id": TEMP_DRIFT_VIEW,
            "layout_preset": "kpi_top_trend_grid",
            "time_range": "No filter",
            "freshness_warning": False,
            "charts": [
                {
                    "chart_id": "tc01_kpi_rev",
                    "title": "Total Net Revenue",
                    "viz_type": "big_number_total",
                    "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "total_rev"}],
                    "time_column": "order_date",
                    "time_range": "No filter",
                    "grid_width": 4,
                    "row_limit": 1,
                },
                {
                    "chart_id": "tc01_trend_rev",
                    "title": "Daily Net Revenue",
                    "viz_type": "echarts_timeseries_line",
                    "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "daily_rev"}],
                    "time_column": "order_date",
                    "time_range": "No filter",
                    "grid_width": 8,
                    "row_limit": 1000,
                },
                {
                    "chart_id": "tc01_pie_region",
                    "title": "Orders by Region Code",
                    "viz_type": "pie",
                    "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "order_cnt"}],
                    "dimensions": ["region_code"],
                    "time_column": "order_date",
                    "time_range": "No filter",
                    "grid_width": 12,
                    "row_limit": 5,
                },
            ],
        }
        initial_pub = publish_dashboard_to_superset(
            admin_client,
            spec_using_region,
            column_snapshot=col_snapshot,
            allowed_domains=["https://app.emlp.example.com"],
            slug_override=f"tc01-drift-{ts_tag}",
        )
        store.save_approved_record(approved_spec=spec_using_region, publish_spec=initial_pub["publish_spec"])

        # 4. Trigger real breaking DDL drift: rename actively plotted column region_code -> region_bucket
        with psycopg.connect(admin_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(f"ALTER VIEW public.{TEMP_DRIFT_VIEW} RENAME COLUMN region_code TO region_bucket")

        # 5. Call POST /api/v1/webhooks/schema-drift via create_e2e_app()
        app = create_e2e_app(
            state_store=store,
            superset_client=admin_client,
            hmac_secret=hmac_secret,
            allowed_views=ALLOWED_CURATED_VIEWS | {TEMP_DRIFT_VIEW},
            allowed_domains=["https://app.emlp.example.com"],
        )
        api = TestClient(app)
        raw_payload = json.dumps({"dataset_id": TEMP_DRIFT_VIEW, "dataset_pk": temp_dataset_pk}).encode("utf-8")

        # 5a. Wrong/missing HMAC signature -> HTTP 401
        assert api.post(
            "/api/v1/webhooks/schema-drift",
            content=raw_payload,
            headers={"Content-Type": "application/json", WEBHOOK_SIGNATURE_HEADER: "sha256=" + "f" * 64},
        ).status_code == 401

        # 5b. Valid HMAC signature -> HTTP 200, real PUT /refresh, broken_columns=['region_code'], 3-chart fallback + pending draft
        valid_sig = compute_webhook_hmac_signature(raw_payload, hmac_secret)
        r_ok = api.post(
            "/api/v1/webhooks/schema-drift",
            content=raw_payload,
            headers={"Content-Type": "application/json", WEBHOOK_SIGNATURE_HEADER: f"sha256={valid_sig}"},
        )
        assert r_ok.status_code == 200, r_ok.text
        res = r_ok.json()
        assert res["refresh_called"] is True
        assert res["drift_type"] == "breaking"
        assert res["broken_columns"] == ["region_code"]
        assert res["fallback_triggered"] is True
        assert res["proposed_draft_status"] == "pending_approval"
        assert [c["viz_type"] for c in res["fallback_spec"]["charts"]] == [
            "big_number_total",
            "echarts_timeseries_line",
            "table",
        ]
        assert "region_code" in res["warning"]
        assert "region_code" not in json.dumps(res["fallback_spec"]["charts"])
        fallback_pub = res["fallback_publish"]

        # Confirm Superset dataset really refreshed and now exposes region_bucket instead of region_code
        refreshed_names = {c["column_name"] for c in admin_client.get_dataset(temp_dataset_pk).get("columns", [])}
        assert "region_bucket" in refreshed_names and "region_code" not in refreshed_names

        # Prove all 3 published fallback charts execute cleanly on live Superset 6.1.0 (zero broken page!)
        for ch in fallback_pub["charts"]:
            data_resp = admin_client.query_chart_data(ch["query_context"])
            assert data_resp.get("result") and len(data_resp["result"][0].get("data") or []) > 0

        # Confirm pending_approval redraft & breaking_drift_fallback audit event persisted in PostgreSQL
        draft = store.get_draft(res["proposed_draft_id"])
        assert draft is not None and draft["status"] == "pending_approval"
        events = store.list_drift_events(dataset_id=TEMP_DRIFT_VIEW)
        assert any(e["event_type"] == "breaking_drift_fallback" and e["broken_columns"] == ["region_code"] for e in events)
    finally:
        _cleanup_published(admin_client, fallback_pub)
        _cleanup_published(admin_client, initial_pub)
        if temp_dataset_pk is not None:
            try:
                admin_client.request("DELETE", f"/api/v1/dataset/{temp_dataset_pk}")
            except Exception:
                pass
        admin_client.close()
        with psycopg.connect(admin_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(f"DROP VIEW IF EXISTS public.{TEMP_DRIFT_VIEW}")
        store.close()
        _cleanup_state_tables()


def test_live_incremental_auto_refresh_preserves_approved_spec_hash_and_zero_llm_calls() -> None:
    """Scenario 3 Live: New log batch signal -> 2 Tech layers refreshed, approved_spec_hash preserved, llm_call_count == 0."""
    admin_client = _admin_client()
    biz_pub: dict[str, Any] | None = None
    _cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    ts_tag = int(time.time())

    try:
        ds_pk = int(admin_client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        col_snapshot, _ = normalize_superset_columns(admin_client.get_dataset(ds_pk))
        approved_spec: dict[str, Any] = {
            "schema_version": "1.1.0",
            "dashboard_id": "live_incr_refresh_biz",
            "title": "Live Incremental Refresh Business KPIs",
            "dashboard_layer": "business_kpis",
            "dataset_id": "v_biz_orders_daily_no_pii",
            "layout_preset": "kpi_top_trend_grid",
            "time_range": "No filter",
            "freshness_warning": False,
            "charts": [
                {
                    "chart_id": "incr_kpi_rev",
                    "title": "Total Revenue",
                    "viz_type": "big_number_total",
                    "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "total_rev"}],
                    "time_column": "order_date",
                    "time_range": "No filter",
                    "grid_width": 4,
                    "row_limit": 1,
                },
                {
                    "chart_id": "incr_region_pie",
                    "title": "Orders by Region",
                    "viz_type": "pie",
                    "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "order_cnt"}],
                    "dimensions": ["region_code"],
                    "time_column": "order_date",
                    "time_range": "No filter",
                    "grid_width": 8,
                    "row_limit": 5,
                },
            ],
        }
        biz_pub = publish_dashboard_to_superset(
            admin_client,
            approved_spec,
            column_snapshot=col_snapshot,
            allowed_domains=["https://app.emlp.example.com"],
            slug_override=f"live-incr-biz-{ts_tag}",
        )
        store.save_approved_record(approved_spec=approved_spec, publish_spec=biz_pub["publish_spec"])
        initial_hash = biz_pub["publish_spec"]["approved_spec_hash"]
        initial_dashboard_pk = int(biz_pub["dashboard_pk"])

        llm_spy = DashboardLLMClient(provider="mock_deterministic")
        ref_res = run_incremental_auto_refresh(
            superset_client=admin_client,
            state_store=store,
            business_dataset_id="v_biz_orders_daily_no_pii",
            dsn=ro_dsn(),
            llm_client=llm_spy,
            allowed_domains=["https://app.emlp.example.com"],
        )
        assert ref_res["mode"] == "incremental_auto_refresh"
        assert ref_res["llm_call_count"] == 0
        assert llm_spy.call_count == 0
        assert ref_res["approved_spec_hash"] == initial_hash
        assert ref_res["spec_hash_preserved"] is True
        assert ref_res["dashboard_overwritten"] is False
        assert ref_res["business_kpis_action"] == "REUSE_APPROVED_SPEC"
        assert len(ref_res["tech_refreshed"]) == 3

        # Confirm running Business KPIs dashboard was NOT replaced in state_store or Superset
        reloaded = store.get_approved_by_uuid(biz_pub["embedded_uuid"])
        assert reloaded is not None
        assert reloaded.dashboard_id == initial_dashboard_pk
        assert reloaded.approved_spec_hash == initial_hash
    finally:
        _cleanup_published(admin_client, biz_pub)
        admin_client.close()
        store.close()
        _cleanup_state_tables()
