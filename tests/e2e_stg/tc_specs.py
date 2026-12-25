"""Shared DashboardSpec builders and PostgreSQL/Superset helpers for TC01-TC10 E2E suites."""

from __future__ import annotations

import json
import time
from typing import Any

import psycopg

from backend.superset_adapter.chart_builder import build_chart_superset_payloads
from backend.superset_adapter.compiler import publish_dashboard_to_superset
from backend.superset_adapter.webhook_sync import (
    WEBHOOK_SIGNATURE_HEADER,
    compute_webhook_hmac_signature,
    normalize_superset_columns,
)
from tests.e2e_stg.stg_harness import admin_dsn, find_analytics_db_id


def exec_admin_sql(*statements: str) -> None:
    with psycopg.connect(admin_dsn(), autocommit=True) as conn:
        with conn.cursor() as cur:
            for sql in statements:
                cur.execute(sql)


def create_tc02_temp_views(v_empty: str, v_null: str) -> None:
    exec_admin_sql(
        f"CREATE OR REPLACE VIEW public.{v_empty} WITH (security_barrier = true) AS "
        "SELECT * FROM public.v_biz_orders_daily_no_pii WHERE 1 = 0",
        f"CREATE OR REPLACE VIEW public.{v_null} WITH (security_barrier = true) AS "
        "SELECT tenant_id, order_date, order_id, NULL::NUMERIC(14,2) AS net_revenue_vnd, region_code, product_sku "
        "FROM public.v_biz_orders_daily_no_pii LIMIT 50",
        f"GRANT SELECT ON public.{v_empty}, public.{v_null} TO emlp_ro_bi",
    )


def create_tc03_stale_view(v_stale: str) -> None:
    exec_admin_sql(
        f"CREATE OR REPLACE VIEW public.{v_stale} WITH (security_barrier = true) AS "
        "SELECT tenant_id, (CURRENT_DATE - INTERVAL '5 days')::DATE AS order_date, "
        "order_id, net_revenue_vnd, region_code, product_sku FROM public.v_biz_orders_daily_no_pii LIMIT 200",
        f"GRANT SELECT ON public.{v_stale} TO emlp_ro_bi",
    )


def query_tenant_truth(ro_dsn_str: str) -> dict[str, tuple[float, int]]:
    truth: dict[str, tuple[float, int]] = {}
    with psycopg.connect(ro_dsn_str, autocommit=True) as conn:
        with conn.cursor() as cur:
            for tid in ("tenant_a", "tenant_b"):
                cur.execute(
                    "SELECT SUM(net_revenue_vnd)::DOUBLE PRECISION, COUNT(order_id)::BIGINT "
                    "FROM public.v_biz_orders_daily_no_pii WHERE tenant_id = %s", (tid,),
                )
                row = cur.fetchone()
                truth[tid] = (float(row[0]), int(row[1]))
    return truth


def query_sku_page2_pg(ro_dsn_str: str) -> list[tuple[str, float]]:
    with psycopg.connect(ro_dsn_str, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT product_sku, ROUND(SUM(net_revenue_vnd)::NUMERIC, 2)::DOUBLE PRECISION "
                "FROM public.v_biz_orders_daily_no_pii GROUP BY product_sku "
                "ORDER BY SUM(net_revenue_vnd) DESC, product_sku ASC OFFSET 50 LIMIT 50"
            )
            return [(str(r[0]), round(float(r[1]), 2)) for r in cur.fetchall()]


def query_sku_page2_superset(client: Any, tbl_ch: dict[str, Any], ds_pk: int) -> list[tuple[str, float]]:
    _, tbl_qctx = build_chart_superset_payloads(tbl_ch, ds_pk, default_time_range="No filter")
    tbl_qctx["queries"][0].update({
        "row_limit": 50, "row_offset": 50,
        "orderby": [
            [{"expressionType": "SIMPLE", "column": {"column_name": "net_revenue_vnd"}, "aggregate": "SUM", "label": "rev"}, False],
            ["product_sku", True],
        ],
    })
    rows = client.query_chart_data(tbl_qctx)["result"][0]["data"]
    return [(str(r["product_sku"]), round(float(r["rev"]), 2)) for r in rows]


def post_signed_drift_webhook(api: Any, payload: dict[str, Any], secret: str, *, bad_sig: bool = False) -> Any:
    body = json.dumps(payload).encode("utf-8")
    sig = "0" * 64 if bad_sig else compute_webhook_hmac_signature(body, secret)
    return api.post(
        "/api/v1/webhooks/schema-drift",
        content=body,
        headers={"Content-Type": "application/json", WEBHOOK_SIGNATURE_HEADER: f"sha256={sig}"},
    )


def setup_temp_drift_dataset(client: Any, view_name: str, app_origin: str) -> tuple[int, dict[str, Any], dict[str, Any]]:
    exec_admin_sql(
        f"DROP VIEW IF EXISTS public.{view_name}",
        f"CREATE VIEW public.{view_name} WITH (security_barrier = true) AS "
        "SELECT tenant_id, order_date, order_id, net_revenue_vnd, region_code, product_sku FROM public.v_biz_orders_daily_no_pii",
        f"GRANT SELECT ON public.{view_name} TO emlp_ro_bi",
    )
    ds_resp = client.request(
        "POST", "/api/v1/dataset/",
        json_body={"database": find_analytics_db_id(client), "schema": "public", "table_name": view_name},
    )
    temp_pk = int(ds_resp["id"])
    snap, _ = normalize_superset_columns(client.get_dataset(temp_pk))
    spec = {
        "schema_version": "1.1.0", "dashboard_id": "stg_tc01_drift_dash", "title": "TC01 Drift Test",
        "dashboard_layer": "business_kpis", "dataset_id": view_name, "layout_preset": "kpi_top_trend_grid",
        "time_range": "No filter", "freshness_warning": False,
        "charts": [
            {"chart_id": "tc01_kpi", "title": "Revenue", "viz_type": "big_number_total",
             "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
             "time_column": "order_date", "time_range": "No filter", "grid_width": 4, "row_limit": 1},
            {"chart_id": "tc01_pie", "title": "Region Share", "viz_type": "pie",
             "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "cnt"}],
             "dimensions": ["region_code"], "time_column": "order_date", "time_range": "No filter",
             "grid_width": 8, "row_limit": 5},
        ],
    }
    pub = publish_dashboard_to_superset(
        client, spec, column_snapshot=snap, allowed_domains=[app_origin], slug_override=f"stg-tc01-{int(time.time())}",
    )
    return temp_pk, spec, pub


def build_tc04_cardinality_spec() -> dict[str, Any]:
    return {
        "schema_version": "1.1.0", "dashboard_id": "stg_tc04_card", "title": "TC04 Cardinality",
        "dashboard_layer": "business_kpis", "dataset_id": "v_biz_orders_daily_no_pii",
        "layout_preset": "kpi_top_trend_grid", "time_range": "No filter", "freshness_warning": False,
        "charts": [
            {"chart_id": "c_mid", "title": "Mid Card Pie", "viz_type": "pie",
             "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
             "dimensions": ["order_date"], "time_column": "order_date", "grid_width": 6, "row_limit": 5},
            {"chart_id": "c_sku", "title": "SKU Bar", "viz_type": "echarts_timeseries_bar",
             "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
             "dimensions": ["product_sku"], "time_column": "order_date", "grid_width": 6,
             "row_limit": 10, "order_desc": True, "group_others_when_limit_reached": False},
        ],
    }


def build_base_valid_spec() -> dict[str, Any]:
    return {
        "schema_version": "1.1.0", "dashboard_id": "stg_tc05_valid", "title": "Valid Spec",
        "dashboard_layer": "business_kpis", "dataset_id": "v_biz_orders_daily_no_pii",
        "layout_preset": "kpi_top_trend_grid", "time_range": "No filter", "freshness_warning": False,
        "charts": [{
            "chart_id": "c_kpi", "title": "Revenue", "viz_type": "big_number_total",
            "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
            "time_column": "order_date", "time_range": "No filter", "grid_width": 12, "row_limit": 1,
        }],
    }


def publish_rls_browser_dashboard(client: Any, store: Any, allowed_domain: str, slug_prefix: str) -> dict[str, Any]:
    ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
    snap, _ = normalize_superset_columns(client.get_dataset(ds_pk))
    spec = {
        "schema_version": "1.1.0", "dashboard_id": f"{slug_prefix}_dash", "title": "TC09/TC10 Browser RLS Dashboard",
        "dashboard_layer": "business_kpis", "dataset_id": "v_biz_orders_daily_no_pii",
        "layout_preset": "kpi_top_trend_grid", "time_range": "No filter", "freshness_warning": False,
        "charts": [
            {"chart_id": "br_kpi_rev", "title": "Total Revenue", "viz_type": "big_number_total",
             "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "total_rev"}],
             "time_column": "order_date", "time_range": "No filter", "grid_width": 4, "row_limit": 1},
            {"chart_id": "br_pie_reg", "title": "Orders by Region", "viz_type": "pie",
             "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "order_cnt"}],
             "dimensions": ["region_code"], "time_column": "order_date", "time_range": "No filter",
             "grid_width": 8, "row_limit": 5},
        ],
    }
    pub = publish_dashboard_to_superset(
        client, spec, column_snapshot=snap, allowed_domains=[allowed_domain],
        slug_override=f"{slug_prefix}-{int(time.time())}",
    )
    store.save_approved_record(approved_spec=spec, publish_spec=pub["publish_spec"])
    return pub
