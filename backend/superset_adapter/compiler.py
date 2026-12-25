"""Deterministic Superset 6.1.0 DashboardSpec v1.1.0 compiler with 12-column position_json."""

from __future__ import annotations

import hashlib
import json
from typing import Any

SAFE_VIZ_TYPES = frozenset(
    {
        "big_number_total",
        "echarts_timeseries_line",
        "echarts_timeseries_bar",
        "pie",
        "table",
    }
)
SAFE_AGGREGATES = frozenset({"SUM", "AVG", "COUNT", "MIN", "MAX"})
SAFE_LAYOUT_PRESETS = frozenset(
    {"kpi_top_trend_grid", "executive_2x2", "feature_drift_split", "table_detail_focus"}
)
PIE_MAX_ROW_LIMIT = 5
BAR_MAX_ROW_LIMIT = 10


def compute_spec_digest(dashboard_spec: dict[str, Any]) -> str:
    """Return deterministic SHA-256 hex digest of a DashboardSpec payload."""
    canonical = json.dumps(dashboard_spec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_schema_snapshot_hash(column_snapshot: list[dict[str, str]]) -> str:
    """Return deterministic SHA-256 hex digest of a dataset column_snapshot list."""
    canonical = json.dumps(column_snapshot, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_position_json(
    compiled_charts: list[dict[str, Any]],
    layout_preset: str,
) -> dict[str, Any]:
    """Build deterministic Superset 12-column GRID/ROW/CHART position_json."""
    if layout_preset not in SAFE_LAYOUT_PRESETS:
        raise ValueError(f"Unsupported layout_preset: {layout_preset!r}")

    position: dict[str, Any] = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
        "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": []},
    }

    rows: list[list[tuple[str, int]]] = []
    current_row: list[tuple[str, int]] = []
    current_width = 0

    for chart in compiled_charts:
        default_width = (
            12
            if layout_preset == "table_detail_focus"
            else (4 if chart["viz_type"] == "big_number_total" else 6)
        )
        width = int(chart.get("grid_width") or default_width)
        if not (2 <= width <= 12):
            raise ValueError(f"Chart grid_width must be in 2..12, got {width}")
        if current_width + width > 12 and current_row:
            rows.append(current_row)
            current_row = []
            current_width = 0
        current_row.append((str(chart["chart_id"]), width))
        current_width += width

    if current_row:
        rows.append(current_row)

    for row_idx, row_items in enumerate(rows, start=1):
        row_id = f"ROW-{row_idx}"
        position["GRID_ID"]["children"].append(row_id)
        chart_node_ids: list[str] = []
        for chart_id, width in row_items:
            node_id = f"CHART-{chart_id}"
            chart_node_ids.append(node_id)
            position[node_id] = {
                "type": "CHART",
                "id": node_id,
                "children": [],
                "meta": {"chartId": chart_id, "width": width, "height": 50},
            }
        position[row_id] = {
            "type": "ROW",
            "id": row_id,
            "children": chart_node_ids,
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }

    return position


def compile_dashboard_spec(dashboard_spec: dict[str, Any]) -> dict[str, Any]:
    """Compile validated DashboardSpec v1.1.0 into Superset 6.1.0 SIMPLE metrics & 12-col grid."""
    charts = dashboard_spec.get("charts")
    if not isinstance(charts, list) or not charts:
        raise ValueError("DashboardSpec must contain at least one chart")

    layout_preset = str(dashboard_spec.get("layout_preset") or "kpi_top_trend_grid")
    if layout_preset not in SAFE_LAYOUT_PRESETS:
        raise ValueError(f"Unsupported layout_preset: {layout_preset!r}")

    compiled_charts: list[dict[str, Any]] = []
    for chart in charts:
        viz_type = chart.get("viz_type")
        if viz_type not in SAFE_VIZ_TYPES:
            raise ValueError(f"Unsafe viz_type: {viz_type!r}")
        if "sqlExpression" in chart or "sql_expression" in chart:
            raise ValueError("sqlExpression is strictly forbidden")

        row_limit = int(chart["row_limit"])
        if viz_type == "pie" and row_limit > PIE_MAX_ROW_LIMIT:
            raise ValueError(f"Pie row_limit {row_limit} exceeds max {PIE_MAX_ROW_LIMIT}")
        if viz_type == "echarts_timeseries_bar":
            if row_limit > BAR_MAX_ROW_LIMIT:
                raise ValueError(f"Bar row_limit {row_limit} exceeds max {BAR_MAX_ROW_LIMIT}")
            if chart.get("order_desc") is not True:
                raise ValueError("echarts_timeseries_bar requires order_desc=True")
            if chart.get("group_others_when_limit_reached") is not False:
                raise ValueError(
                    "echarts_timeseries_bar requires group_others_when_limit_reached=False (Superset Issue #46819)"
                )
        if viz_type == "table":
            if chart.get("query_mode") != "aggregate":
                raise ValueError("table requires query_mode='aggregate'")
            if chart.get("server_pagination") is not True:
                raise ValueError("table requires server_pagination=True")
            page_len = chart.get("server_page_length")
            if not isinstance(page_len, int) or isinstance(page_len, bool) or not (10 <= page_len <= 200):
                raise ValueError("table requires server_page_length within 10..200")

        compiled_metrics: list[dict[str, Any]] = []
        for metric in chart.get("metrics", []):
            if "sqlExpression" in metric or "sql_expression" in metric:
                raise ValueError("Metric sqlExpression is strictly forbidden")
            agg = metric.get("aggregate")
            if agg not in SAFE_AGGREGATES:
                raise ValueError(f"Unsupported metric aggregate: {agg!r}")
            col_name = str(metric["column"])
            compiled_metrics.append(
                {
                    "expressionType": "SIMPLE",
                    "column": {"column_name": col_name},
                    "aggregate": str(agg),
                    "label": str(metric.get("label") or f"{agg}({col_name})"),
                }
            )

        compiled_entry: dict[str, Any] = {
            "chart_id": str(chart["chart_id"]),
            "viz_type": str(viz_type),
            "metrics": compiled_metrics,
            "row_limit": row_limit,
        }
        if "grid_width" in chart:
            compiled_entry["grid_width"] = int(chart["grid_width"])
        if "time_range" in chart:
            compiled_entry["time_range"] = str(chart["time_range"])
        if viz_type == "echarts_timeseries_bar":
            compiled_entry["order_desc"] = True
            compiled_entry["group_others_when_limit_reached"] = False
        if viz_type == "table":
            compiled_entry["query_mode"] = "aggregate"
            compiled_entry["server_pagination"] = True
            compiled_entry["server_page_length"] = int(chart["server_page_length"])
        compiled_charts.append(compiled_entry)

    return {
        "dashboard_id": str(dashboard_spec["dashboard_id"]),
        "dashboard_layer": str(dashboard_spec["dashboard_layer"]),
        "layout_preset": layout_preset,
        "freshness_warning": bool(dashboard_spec.get("freshness_warning", False)),
        "spec_digest": compute_spec_digest(dashboard_spec),
        "position_json": build_position_json(compiled_charts, layout_preset),
        "charts": compiled_charts,
    }
