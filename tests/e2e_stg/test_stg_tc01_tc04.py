"""Live E2E Suite TC01-TC04 (Drift+409, Input 422, Freshness, Cardinality+Page2+TOCTOU)."""

from __future__ import annotations

import copy
import re
import secrets

from fastapi.testclient import TestClient
import pytest

from backend.api.state_store import WizardStateStore
from backend.api.wizard_draft_routes import create_e2e_app
from backend.api.wizard_routes import create_wizard_app
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
from backend.decision_engine.gate2_sqlglot_ast import validate_sql_ast_allowlist
from backend.decision_engine.gate3_explain import verify_readonly_explain_plan
from backend.decision_engine.gate4_cardinality import apply_gate4_and_remap_layout
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.superset_adapter.chart_builder import build_chart_superset_payloads
from backend.verifier.verify_input import verify_and_profile_curated_view
from tests.e2e_stg.stg_harness import (
    admin_dsn, admin_superset_client, cleanup_published, cleanup_state_tables,
    load_stg_config, record_tc_evidence, ro_dsn,
)
from tests.e2e_stg.tc_specs import (
    build_tc04_cardinality_spec, create_tc02_temp_views, create_tc03_stale_view, exec_admin_sql,
    post_signed_drift_webhook, query_sku_page2_pg, query_sku_page2_superset, setup_temp_drift_dataset,
)

pytestmark = pytest.mark.stg_live
TEMP_DRIFT_VIEW = "v_tc01_drift_orders_no_pii"


def test_stg_tc01_schema_drift_webhook_refresh_fallback_and_409_missing_tenant_id() -> None:
    """TC01: ALTER VIEW -> HMAC 401/200 -> PUT /refresh -> 3-chart live fallback + pending draft + 409."""
    cfg = load_stg_config()
    client = admin_superset_client(cfg)
    cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    temp_pk, init_pub, fb_pub, hmac_key = None, None, None, secrets.token_hex(16)
    try:
        temp_pk, spec, init_pub = setup_temp_drift_dataset(client, TEMP_DRIFT_VIEW, cfg.app_origin)
        store.save_approved_record(approved_spec=spec, publish_spec=init_pub["publish_spec"])
        exec_admin_sql(f"ALTER VIEW public.{TEMP_DRIFT_VIEW} RENAME COLUMN region_code TO region_bucket")

        api = TestClient(create_e2e_app(
            state_store=store, superset_client=client, hmac_secret=hmac_key,
            allowed_views=ALLOWED_CURATED_VIEWS | {TEMP_DRIFT_VIEW}, allowed_domains=[cfg.app_origin],
        ))
        payload = {"dataset_id": TEMP_DRIFT_VIEW, "dataset_pk": temp_pk}
        assert post_signed_drift_webhook(api, payload, hmac_key, bad_sig=True).status_code == 401
        r200 = post_signed_drift_webhook(api, payload, hmac_key)
        assert r200.status_code == 200, r200.text
        res = r200.json()
        assert res["refresh_called"] is True and res["broken_columns"] == ["region_code"]
        assert res["fallback_triggered"] is True and res["proposed_draft_status"] == "pending_approval"
        assert [c["viz_type"] for c in res["fallback_spec"]["charts"]] == ["big_number_total", "echarts_timeseries_line", "table"]
        fb_pub = res["fallback_publish"]
        for ch in fb_pub["charts"]:
            assert len(client.query_chart_data(ch["query_context"])["result"][0]["data"]) > 0

        exec_admin_sql(f"ALTER VIEW public.{TEMP_DRIFT_VIEW} RENAME COLUMN tenant_id TO tenant_legacy")
        r409 = post_signed_drift_webhook(api, {"embedded_uuid": fb_pub["embedded_uuid"]}, hmac_key)
        assert r409.status_code == 409 and r409.json()["rls_blocked"] is True and r409.json()["fallback_triggered"] is False
        record_tc_evidence("TC01", passed=True, execution_scope=cfg.scope_tag(), details={
            "hmac_invalid_status": 401, "breaking_drift_status": 200, "broken_columns": res["broken_columns"],
            "fallback_viz_types": [c["viz_type"] for c in res["fallback_spec"]["charts"]],
            "proposed_draft_status": res["proposed_draft_status"], "missing_tenant_id_status": 409,
        })
    finally:
        cleanup_published(client, fb_pub); cleanup_published(client, init_pub)
        if temp_pk is not None:
            try:
                client.request("DELETE", f"/api/v1/dataset/{temp_pk}")
            except Exception:
                pass
        client.close(); exec_admin_sql(f"DROP VIEW IF EXISTS public.{TEMP_DRIFT_VIEW}"); store.close(); cleanup_state_tables()


def test_stg_tc02_empty_all_null_and_bad_dtype_blocked_422_at_step1() -> None:
    """TC02: Empty view, 100% NULL metric column, and bad metric dtype return friendly HTTP 422."""
    cfg = load_stg_config()
    v_empty, v_null = "v_tc02_empty_orders_no_pii", "v_tc02_all_null_orders_no_pii"
    try:
        create_tc02_temp_views(v_empty, v_null)
        extra = ALLOWED_CURATED_VIEWS | {v_empty, v_null}
        api = TestClient(create_wizard_app(db_dsn=ro_dsn(), profile_fn=lambda **kw: verify_and_profile_curated_view(**kw, allowed_views=extra)))
        intent = {"dashboard_layer": "business_kpis", "business_goal": "TC02", "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"}
        r_empty = api.post("/api/v1/wizard/profile", json={"dataset_id": v_empty, "output_intent": intent})
        r_null = api.post("/api/v1/wizard/profile", json={"dataset_id": v_null, "output_intent": intent})
        r_dtype = api.post("/api/v1/wizard/profile", json={"dataset_id": "v_biz_orders_daily_no_pii", "output_intent": {**intent, "target_kpis": ["region_code"]}, "expected_numeric_columns": ["region_code"]})
        assert r_empty.status_code == 422 and r_empty.json()["error_code"] == "EMPTY_DATASET"
        assert r_null.status_code == 422 and r_null.json()["error_code"] == "ALL_NULL_METRIC_COLUMN"
        assert r_dtype.status_code == 422 and r_dtype.json()["error_code"] == "INVALID_COLUMN_DTYPE"
        record_tc_evidence("TC02", passed=True, execution_scope=cfg.scope_tag(), details={"empty": 422, "all_null": 422, "bad_dtype": 422})
    finally:
        exec_admin_sql(f"DROP VIEW IF EXISTS public.{v_empty}, public.{v_null}")


def test_stg_tc03_stale_data_over_24h_triggers_freshness_warning() -> None:
    """TC03: Data delayed > 24h sets freshness.is_stale=True and freshness_warning=True."""
    cfg = load_stg_config()
    v_stale = "v_tc03_stale_orders_no_pii"
    cleanup_state_tables(); store = WizardStateStore(pg_dsn=admin_dsn())
    try:
        create_tc03_stale_view(v_stale)
        api = TestClient(create_e2e_app(state_store=store, llm_client=DashboardLLMClient(provider="mock_deterministic"), db_dsn=ro_dsn(), allowed_views=ALLOWED_CURATED_VIEWS | {v_stale}))
        r_prof = api.post("/api/v1/wizard/profile", json={"dataset_id": v_stale, "sla_hours": 24.0, "output_intent": {"dashboard_layer": "business_kpis", "business_goal": "TC03", "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"}})
        assert r_prof.status_code == 200 and r_prof.json()["freshness_warning"] is True and r_prof.json()["data_profile"]["freshness"]["is_stale"] is True
        assert api.post("/api/v1/wizard/draft", json={"dataset_id": v_stale}).json()["freshness_warning"] is True
        record_tc_evidence("TC03", passed=True, execution_scope=cfg.scope_tag(), details={"lag_hours": r_prof.json()["data_profile"]["freshness"]["lag_hours"], "is_stale": True, "freshness_warning": True})
    finally:
        exec_admin_sql(f"DROP VIEW IF EXISTS public.{v_stale}"); store.close(); cleanup_state_tables()


def test_stg_tc04_cardinality_bar_top10_sku_table_page2_and_toctou_422() -> None:
    """TC04: 6..10k -> bar Top-10 (ORDER+LIMIT 10); >10k SKU -> table Page 2 == PG; TOCTOU pie -> 422."""
    cfg, dsn = load_stg_config(), ro_dsn()
    profile = verify_and_profile_curated_view(dataset_id="v_biz_orders_daily_no_pii", dsn=dsn, output_intent={"dashboard_layer": "business_kpis", "business_goal": "TC04", "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"})
    od_card = next(int(c["distinct_count"]) for c in profile["columns"] if c["name"] == "order_date")
    sku_card = next(int(c["distinct_count"]) for c in profile["columns"] if c["name"] == "product_sku")
    assert 6 <= od_card <= 10000 and sku_card > 10000

    rewritten, _ = apply_gate4_and_remap_layout(build_tc04_cardinality_spec(), profile)
    bar_ch, tbl_ch = rewritten["charts"][0], rewritten["charts"][1]
    assert bar_ch["viz_type"] == "echarts_timeseries_bar" and bar_ch["row_limit"] == 10 and bar_ch["group_others_when_limit_reached"] is False
    assert tbl_ch["viz_type"] == "table" and tbl_ch["server_pagination"] is True

    client = admin_superset_client(cfg)
    try:
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        bar_sql = client.query_chart_sql(build_chart_superset_payloads(bar_ch, ds_pk, default_time_range="No filter")[1])[0]
        validate_sql_ast_allowlist(bar_sql, ALLOWED_CURATED_VIEWS); verify_readonly_explain_plan(bar_sql, dsn=dsn)
        assert re.search(r"\bORDER\s+BY\b", bar_sql, re.IGNORECASE) and re.search(r"\bLIMIT\s+10\b", bar_sql, re.IGNORECASE)

        sup_page2, pg_page2 = query_sku_page2_superset(client, tbl_ch, ds_pk), query_sku_page2_pg(dsn)
        assert len(sup_page2) == 50 and sup_page2 == pg_page2

        toctou = copy.deepcopy(rewritten)
        toctou["charts"][1] = {"chart_id": "c_sku", "title": "Tampered SKU Pie", "viz_type": "pie", "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}], "dimensions": ["product_sku"], "grid_width": 12, "row_limit": 5}
        api = TestClient(create_wizard_app(db_dsn=dsn, query_sql_fn=lambda sp: [s for ch in sp["charts"] for s in client.query_chart_sql(build_chart_superset_payloads(ch, ds_pk, default_time_range="No filter")[1])]))
        r422 = api.post("/api/v1/wizard/approve", json={"dashboard_spec": toctou, "data_profile": profile})
        assert r422.status_code == 422 and r422.json()["error_code"] == "TOCTOU_CARDINALITY_VIOLATION"
        record_tc_evidence("TC04", passed=True, execution_scope=cfg.scope_tag(), details={"order_date_distinct": od_card, "product_sku_distinct": sku_card, "bar_sql_order_limit10": True, "table_page2_match_pg_rows": len(pg_page2), "toctou_code": "TOCTOU_CARDINALITY_VIOLATION"})
    finally:
        client.close()
