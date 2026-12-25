"""Live [DOCKER_DEV_LIVE] Phase 3 Guardrails: TC04, TC05, TC06 & TC08 on PG 15+ & Superset 6.1.0."""

from __future__ import annotations

import copy
import json
import os
import re
from typing import Any

from fastapi.testclient import TestClient
import pytest

from backend.api.wizard_routes import create_wizard_app
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, GuardrailError
from backend.decision_engine.gate2_sqlglot_ast import validate_sql_ast_allowlist
from backend.decision_engine.gate3_explain import verify_readonly_explain_plan
from backend.decision_engine.gate4_cardinality import apply_gate4_and_remap_layout
from backend.decision_engine.gate5_fallback import run_with_retry_and_fallback
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
from backend.superset_adapter.chart_builder import build_chart_superset_payloads
from backend.superset_adapter.client import SupersetClient
from backend.verifier.verify_input import verify_and_profile_curated_view
from tests.live_test_utils import require_env, ro_dsn, superset_base_url

pytestmark = pytest.mark.docker_dev_live


def _admin_client() -> SupersetClient:
    client = SupersetClient(superset_base_url(), timeout=30.0)
    client.login(os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"), require_env("SUPERSET_ADMIN_PASSWORD"))
    return client


def test_live_tc04_all_5_viz_sql_ast_explain_top10_bar_10506_sku_and_toctou_422() -> None:
    """TC04 live: verify Superset 6.1.0 SQL for all 5 viz_types, bar Top-10 ORDER+LIMIT 10, 10506 SKU table, TOCTOU 422."""
    dsn = ro_dsn()
    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii",
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "Theo doi doanh thu theo khu vuc va SKU",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        dsn=dsn,
    )
    assert profile["row_count"] == 10506
    sku_col = next(c for c in profile["columns"] if c["name"] == "product_sku")
    assert sku_col["distinct_count"] == 10506

    # Build a spec covering ALL 5 viz_types on live v_biz_orders_daily_no_pii
    spec_5viz: dict[str, Any] = {
        "schema_version": "1.1.0",
        "dashboard_id": "live_tc04_5viz_check",
        "title": "TC04 Live 5 Viz Guardrail Check",
        "dashboard_layer": "business_kpis",
        "dataset_id": "v_biz_orders_daily_no_pii",
        "layout_preset": "table_detail_focus",
        "time_range": "No filter",
        "freshness_warning": False,
        "charts": [
            {
                "chart_id": "c_kpi", "title": "Total Revenue", "viz_type": "big_number_total",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "time_column": "order_date", "time_range": "No filter", "grid_width": 4, "row_limit": 1,
            },
            {
                "chart_id": "c_line", "title": "Daily Revenue", "viz_type": "echarts_timeseries_line",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "time_column": "order_date", "time_range": "Last 30 days", "grid_width": 8, "row_limit": 1000,
            },
            {
                "chart_id": "c_pie", "title": "Region Share", "viz_type": "pie",
                "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "orders"}],
                "dimensions": ["region_code"], "time_column": "order_date", "time_range": "No filter",
                "grid_width": 6, "row_limit": 5,
            },
            {
                "chart_id": "c_bar", "title": "Top 10 Order Dates", "viz_type": "echarts_timeseries_bar",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "dimensions": ["order_date"], "time_column": "order_date", "time_range": "No filter",
                "grid_width": 6, "row_limit": 10, "order_desc": True, "group_others_when_limit_reached": False,
            },
            {
                "chart_id": "c_table", "title": "SKU Detail Table", "viz_type": "table",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "dimensions": ["product_sku"], "time_column": "order_date", "time_range": "No filter",
                "grid_width": 12, "row_limit": 10000, "query_mode": "aggregate",
                "server_pagination": True, "server_page_length": 50,
            },
        ],
    }

    # Gate 4 check: 6..10000 (order_date=30) pie -> bar Top-10; >10000 (product_sku=10506) -> table
    mid_pie_spec = copy.deepcopy(spec_5viz)
    mid_pie_spec["charts"] = [
        {
            "chart_id": "mid_pie", "title": "Pie on 30 dates", "viz_type": "pie",
            "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
            "dimensions": ["order_date"], "grid_width": 12, "row_limit": 5,
        },
        {
            "chart_id": "sku_bar", "title": "Bar on 10506 SKUs", "viz_type": "echarts_timeseries_bar",
            "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
            "dimensions": ["product_sku"], "grid_width": 12, "row_limit": 10,
            "order_desc": True, "group_others_when_limit_reached": False,
        },
    ]
    rewritten, _ = apply_gate4_and_remap_layout(mid_pie_spec, profile)
    assert rewritten["charts"][0]["viz_type"] == "echarts_timeseries_bar"
    assert rewritten["charts"][0]["row_limit"] == 10
    assert rewritten["charts"][0]["order_desc"] is True
    assert rewritten["charts"][0]["group_others_when_limit_reached"] is False
    assert rewritten["charts"][1]["viz_type"] == "table"
    assert rewritten["charts"][1]["server_pagination"] is True
    assert rewritten["layout_preset"] == "table_detail_focus"

    client = _admin_client()
    try:
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        compiled_sqls: list[str] = []
        bar_sql = ""
        for ch in spec_5viz["charts"]:
            _, qctx = build_chart_superset_payloads(ch, ds_pk, default_time_range="No filter")
            sqls = client.query_chart_sql(qctx)
            for s in sqls:
                validate_sql_ast_allowlist(s, ALLOWED_CURATED_VIEWS)
                plan = verify_readonly_explain_plan(s, dsn=dsn, max_total_cost=100_000.0)
                assert plan["explain_executed"] is True and plan["explain_analyze_used"] is False
                compiled_sqls.append(s)
            if ch["chart_id"] == "c_bar":
                bar_sql = sqls[0]

        # TC04 Issue #46819 proof: Superset 6.1.0 compiled bar Top-10 SQL retains ORDER BY and LIMIT 10
        assert re.search(r"\bORDER\s+BY\b", bar_sql, re.IGNORECASE), f"Missing ORDER BY in bar SQL: {bar_sql}"
        assert re.search(r"\bLIMIT\s+10\b", bar_sql, re.IGNORECASE), f"Missing LIMIT 10 in bar SQL: {bar_sql}"

        # Live POST /api/v1/wizard/approve: valid spec passes; TOCTOU revert to pie on product_sku -> HTTP 422
        def _resolve_sqls(spec: dict[str, Any]) -> list[str]:
            out: list[str] = []
            for c in spec["charts"]:
                _, qc = build_chart_superset_payloads(c, ds_pk, default_time_range="No filter")
                out.extend(client.query_chart_sql(qc))
            return out

        api = TestClient(create_wizard_app(db_dsn=dsn, query_sql_fn=_resolve_sqls))
        r_ok = api.post("/api/v1/wizard/approve", json={"dashboard_spec": spec_5viz, "data_profile": profile})
        assert r_ok.status_code == 200, r_ok.text
        assert r_ok.json()["revalidation"]["gates_passed"] == [1, 2, 3, 4]

        toctou = copy.deepcopy(spec_5viz)
        toctou["charts"][4] = {
            "chart_id": "c_table", "title": "Tampered Pie on 10506 SKUs", "viz_type": "pie",
            "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
            "dimensions": ["product_sku"], "grid_width": 12, "row_limit": 5,
        }
        r_422 = api.post("/api/v1/wizard/approve", json={"dashboard_spec": toctou, "data_profile": profile})
        assert r_422.status_code == 422
        assert r_422.json()["error_code"] == "TOCTOU_CARDINALITY_VIOLATION"
    finally:
        client.close()


def test_live_tc05_tc06_tc08_ast_before_explain_and_fallback() -> None:
    """TC05/TC06/TC08 live: Gate 2 blocks dangerous SQL BEFORE Gate 3 EXPLAIN on emlp_ro_bi; 2-retry fallback works."""
    dsn = ro_dsn()
    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii",
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "TC05/TC06/TC08 live verification",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        dsn=dsn,
    )

    # TC08 live: 2 failed retries -> 3-chart fallback verified via live Superset SQL + Gate 2 + Gate 3
    fb_result = run_with_retry_and_fallback(
        generate_fn=lambda i, _e: (_ for _ in ()).throw(ValueError(f"llm fail {i}")),
        validate_fn=lambda s: s,
        data_profile=profile,
        max_retries=2,
    )
    assert fb_result["fallback_triggered"] is True and fb_result["retries_used"] == 2
    fb_spec = fb_result["dashboard_spec"]
    assert [c["viz_type"] for c in fb_spec["charts"]] == ["big_number_total", "echarts_timeseries_line", "table"]

    client = _admin_client()
    try:
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        fb_sqls: list[str] = []
        for ch in fb_spec["charts"]:
            _, qc = build_chart_superset_payloads(ch, ds_pk, default_time_range="No filter")
            fb_sqls.extend(client.query_chart_sql(qc))
        reval = revalidate_approved_spec_gates_1_to_4(
            dashboard_spec=fb_spec,
            column_cardinalities={c["name"]: int(c["distinct_count"]) for c in profile["columns"]},
            compiled_sqls=fb_sqls,
            allowed_tables=ALLOWED_CURATED_VIEWS,
            data_profile=profile,
            dsn=dsn,
        )
        assert reval["revalidated"] is True
        assert all(p["explain_executed"] is True and p["explain_analyze_used"] is False for p in reval["explain_plans"])

        # TC06 live: Gate 2 MUST block pg_sleep/CROSS JOIN/WITH RECURSIVE/CTE DML BEFORE touching live PG EXPLAIN
        for dangerous_sql in (
            "WITH x AS (DELETE FROM v_biz_orders_daily_no_pii RETURNING *) SELECT * FROM x LIMIT 1",
            "SELECT * FROM v_biz_orders_daily_no_pii CROSS JOIN v_biz_orders_daily_no_pii LIMIT 5",
            "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r WHERE n < 5) SELECT * FROM r LIMIT 5",
            "SELECT set_config('app.tenant', 'evil', true) FROM v_biz_orders_daily_no_pii LIMIT 1",
            "SELECT pg_sleep(10) FROM v_biz_orders_daily_no_pii LIMIT 1",
            "SELECT pg_read_file('/etc/passwd') FROM v_biz_orders_daily_no_pii LIMIT 1",
        ):
            with pytest.raises(GuardrailError) as err:
                revalidate_approved_spec_gates_1_to_4(
                    dashboard_spec=fb_spec,
                    column_cardinalities={},
                    compiled_sqls=[dangerous_sql],
                    allowed_tables=ALLOWED_CURATED_VIEWS,
                    data_profile=profile,
                    dsn=dsn,
                )
            assert err.value.gate == 2
    finally:
        client.close()
