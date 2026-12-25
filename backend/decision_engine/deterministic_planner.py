"""Deterministic Contract 2 v1.1.0 DashboardSpec Planner from Zero-PII DataProfile."""

from __future__ import annotations

import re
from typing import Any

from backend.decision_engine.gate1_schema import NUMERIC_DTYPES, TEMPORAL_DTYPES
from backend.decision_engine.layout_mapper import HIGH_CARDINALITY_THRESHOLD, map_intent_to_layout

_SAFE_IDENT_RE = re.compile(r"[^a-zA-Z0-9_]+")
_PII_COL_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password"}
)


def sanitize_identifier(raw: str, prefix: str = "dash") -> str:
    cleaned = _SAFE_IDENT_RE.sub("_", raw.strip()).strip("_")
    if not cleaned or not (cleaned[0].isalpha() or cleaned[0] == "_"):
        cleaned = f"{prefix}_{cleaned}" if cleaned else prefix
    return cleaned[:64]


def build_deterministic_dashboard_spec(data_profile: dict[str, Any]) -> dict[str, Any]:
    """Deterministically build a Contract 2 v1.1.0 DashboardSpec from a clean Zero-PII DataProfile."""
    dataset_id = str(data_profile["dataset_id"])
    rls_col = str(data_profile.get("rls_tenant_column") or "tenant_id")
    intent = dict(data_profile["output_intent"])
    layer = str(intent["dashboard_layer"])
    is_stale = bool(data_profile.get("freshness", {}).get("is_stale", False))

    safe_cols = [
        col
        for col in data_profile.get("columns", [])
        if not any(tok in str(col["name"]).lower() for tok in _PII_COL_TOKENS)
    ]
    if not safe_cols:
        raise ValueError("DataProfile contains no non-PII columns")

    numeric_cols = [c for c in safe_cols if c["dtype"] in NUMERIC_DTYPES]
    temporal_cols = [c for c in safe_cols if c["dtype"] in TEMPORAL_DTYPES]
    dim_cols = [c for c in safe_cols if c["name"] != rls_col and c["dtype"] in {"string", "categorical"}]

    target_kpis = [str(k) for k in intent.get("target_kpis", [])]
    num_names = {c["name"] for c in numeric_cols}
    metric_col = next((k for k in target_kpis if k in num_names), None)
    if metric_col is not None:
        metric_agg = "SUM"
    elif numeric_cols:
        metric_col, metric_agg = str(numeric_cols[0]["name"]), "SUM"
    else:
        metric_col, metric_agg = str(safe_cols[0]["name"]), "COUNT"

    time_names = {c["name"] for c in temporal_cols}
    time_col = intent.get("time_column") if intent.get("time_column") in time_names else (
        str(temporal_cols[0]["name"]) if temporal_cols else None
    )

    low_card = [c for c in dim_cols if 1 <= int(c["distinct_count"]) <= 5 and not str(c["name"]).endswith("_id")]
    mid_card = [c for c in dim_cols if 5 < int(c["distinct_count"]) <= HIGH_CARDINALITY_THRESHOLD and not str(c["name"]).endswith("_id")]
    high_card = [c for c in dim_cols if int(c["distinct_count"]) > HIGH_CARDINALITY_THRESHOLD and not str(c["name"]).endswith("_id")]
    count_col = next((c["name"] for c in dim_cols if str(c["name"]).endswith("_id")), metric_col)
    count_agg = "COUNT" if count_col != metric_col or metric_agg == "COUNT" else "SUM"

    kpi_chart: dict[str, Any] = {
        "chart_id": f"kpi_{sanitize_identifier(metric_col, 'm')}"[:64],
        "title": f"Total {metric_col}",
        "viz_type": "big_number_total",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "time_range": "No filter",
        "grid_width": 4,
        "row_limit": 1,
    }
    line_chart: dict[str, Any] = {
        "chart_id": f"trend_{sanitize_identifier(metric_col, 'm')}"[:64],
        "title": f"Trend of {metric_col}",
        "viz_type": "echarts_timeseries_line",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "time_range": "No filter",
        "grid_width": 8,
        "row_limit": 1000,
    }
    if time_col:
        kpi_chart["time_column"] = time_col
        line_chart["time_column"] = time_col
    elif dim_cols:
        line_chart["dimensions"] = [str(dim_cols[0]["name"])]
    charts: list[dict[str, Any]] = [kpi_chart, line_chart]

    if low_card:
        dim = str(low_card[0]["name"])
        pie_chart: dict[str, Any] = {
            "chart_id": f"share_by_{sanitize_identifier(dim, 'd')}"[:64],
            "title": f"Share by {dim}",
            "viz_type": "pie",
            "metrics": [{"column": count_col, "aggregate": count_agg, "label": f"{count_agg} {count_col}"}],
            "dimensions": [dim],
            "time_range": "No filter",
            "grid_width": 12,
            "row_limit": 5,
        }
        if time_col:
            pie_chart["time_column"] = time_col
        charts.append(pie_chart)
    elif mid_card:
        dim = str(mid_card[0]["name"])
        bar_chart: dict[str, Any] = {
            "chart_id": f"top10_{sanitize_identifier(dim, 'd')}"[:64],
            "title": f"Top 10 by {dim}",
            "viz_type": "echarts_timeseries_bar",
            "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
            "dimensions": [dim],
            "time_range": "No filter",
            "grid_width": 12,
            "row_limit": 10,
            "order_desc": True,
            "group_others_when_limit_reached": False,
        }
        if time_col:
            bar_chart["time_column"] = time_col
        charts.append(bar_chart)

    goal_and_kpis = f"{intent.get('business_goal', '')} {' '.join(target_kpis)}".lower()
    wants_top10_bar = any(k in goal_and_kpis for k in ("top 10", "top-10", "xếp hạng", "xep hang", "biểu đồ cột", "bieu do cot"))
    if wants_top10_bar and not any(c["viz_type"] == "echarts_timeseries_bar" for c in charts):
        bar_dim = str(mid_card[0]["name"]) if mid_card else (time_col or (str(low_card[0]["name"]) if low_card else str(safe_cols[0]["name"])))
        bar_extra: dict[str, Any] = {
            "chart_id": f"top10_{sanitize_identifier(bar_dim, 'd')}"[:64],
            "title": f"Top 10 by {bar_dim}",
            "viz_type": "echarts_timeseries_bar",
            "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
            "dimensions": [bar_dim],
            "time_range": "No filter",
            "grid_width": 12,
            "row_limit": 10,
            "order_desc": True,
            "group_others_when_limit_reached": False,
        }
        if time_col:
            bar_extra["time_column"] = time_col
        charts.append(bar_extra)

    ref_high = [
        c for c in high_card
        if c["name"].lower() in goal_and_kpis or any(p in goal_and_kpis for p in c["name"].lower().split("_") if len(p) >= 3)
    ]
    if ref_high or len(charts) < 3:
        table_dim = str(ref_high[0]["name"]) if ref_high else (str(dim_cols[0]["name"]) if dim_cols else str(safe_cols[0]["name"]))
        table_chart: dict[str, Any] = {
            "chart_id": f"detail_{sanitize_identifier(table_dim, 'd')}"[:64],
            "title": f"Aggregated Breakdown by {table_dim}",
            "viz_type": "table",
            "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
            "dimensions": [table_dim],
            "time_range": "No filter",
            "grid_width": 12,
            "row_limit": 10000,
            "query_mode": "aggregate",
            "server_pagination": True,
            "server_page_length": 50,
        }
        if time_col:
            table_chart["time_column"] = time_col
        charts.append(table_chart)

    used_cols = {metric_col} | ({time_col} if time_col else set())
    for ch in charts:
        used_cols.update(str(d) for d in (ch.get("dimensions") or []))
    plan = map_intent_to_layout(intent, data_profile=data_profile, force_table_focus=any(c["viz_type"] == "table" for c in charts), used_columns=used_cols)
    return {
        "schema_version": "1.1.0",
        "dashboard_id": sanitize_identifier(f"auto_{layer}_{dataset_id}", "auto"),
        "title": f"{layer.replace('_', ' ').title()} - {dataset_id}",
        "dashboard_layer": layer,
        "dataset_id": dataset_id,
        "layout_preset": plan.layout_preset,
        "time_range": "No filter",
        "freshness_warning": is_stale,
        "charts": charts,
    }
