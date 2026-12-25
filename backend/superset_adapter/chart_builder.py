"""Superset 6.1.0 Chart Builder emitting SIMPLE params + query_context for all 5 allowlisted viz_types."""

from __future__ import annotations

from typing import Any

SAFE_VIZ_TYPES: frozenset[str] = frozenset(
    {"big_number_total", "echarts_timeseries_line", "echarts_timeseries_bar", "pie", "table"}
)
SAFE_AGGREGATES: frozenset[str] = frozenset({"SUM", "AVG", "COUNT", "MIN", "MAX"})
PIE_MAX_ROW_LIMIT = 5
BAR_MAX_ROW_LIMIT = 10


def _compile_simple_metrics(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("Chart must include at least one metric")
    compiled: list[dict[str, Any]] = []
    for m in metrics:
        if "sqlExpression" in m or "sql_expression" in m:
            raise ValueError("Metric sqlExpression is strictly forbidden")
        agg = m.get("aggregate")
        if agg not in SAFE_AGGREGATES:
            raise ValueError(f"Unsupported metric aggregate: {agg!r}")
        col = str(m["column"])
        compiled.append({"expressionType": "SIMPLE", "column": {"column_name": col}, "aggregate": str(agg), "label": str(m.get("label") or f"{agg}({col})")})
    return compiled


def compile_chart_spec(chart: dict[str, Any]) -> dict[str, Any]:
    """Validate and compile one DashboardSpec chart into deterministic Superset SIMPLE structures."""
    viz = chart.get("viz_type")
    if viz not in SAFE_VIZ_TYPES:
        raise ValueError(f"Unsafe viz_type: {viz!r}")
    if "sqlExpression" in chart or "sql_expression" in chart:
        raise ValueError("sqlExpression is strictly forbidden")

    row_limit = int(chart["row_limit"])
    if not (1 <= row_limit <= 10000):
        raise ValueError(f"row_limit {row_limit} out of range 1..10000")
    if viz == "pie" and row_limit > PIE_MAX_ROW_LIMIT:
        raise ValueError(f"Pie row_limit {row_limit} exceeds max {PIE_MAX_ROW_LIMIT}")
    if viz == "echarts_timeseries_bar":
        if row_limit > BAR_MAX_ROW_LIMIT:
            raise ValueError(f"Bar row_limit {row_limit} exceeds max {BAR_MAX_ROW_LIMIT}")
        if chart.get("order_desc") is not True:
            raise ValueError("echarts_timeseries_bar requires order_desc=True")
        if chart.get("group_others_when_limit_reached") is not False:
            raise ValueError("echarts_timeseries_bar requires group_others_when_limit_reached=False (Issue #46819)")
    if viz == "table":
        if chart.get("query_mode") != "aggregate" or chart.get("server_pagination") is not True:
            raise ValueError("table requires query_mode='aggregate' and server_pagination=True")
        page_len = chart.get("server_page_length")
        if not isinstance(page_len, int) or isinstance(page_len, bool) or not (10 <= page_len <= 200):
            raise ValueError("table requires server_page_length within 10..200")

    entry: dict[str, Any] = {
        "chart_id": str(chart["chart_id"]),
        "title": str(chart.get("title") or chart["chart_id"]),
        "viz_type": str(viz),
        "metrics": _compile_simple_metrics(chart.get("metrics", [])),
        "row_limit": row_limit,
    }
    if chart.get("dimensions"):
        entry["dimensions"] = [str(d) for d in chart["dimensions"]]
    if chart.get("time_column") is not None:
        entry["time_column"] = str(chart["time_column"])
    if "grid_width" in chart:
        entry["grid_width"] = int(chart["grid_width"])
    if "time_range" in chart:
        entry["time_range"] = str(chart["time_range"])
    if chart.get("filters"):
        entry["filters"] = list(chart["filters"])
    if viz == "echarts_timeseries_bar":
        entry["order_desc"] = True
        entry["group_others_when_limit_reached"] = False
    if viz == "table":
        entry["query_mode"] = "aggregate"
        entry["server_pagination"] = True
        entry["server_page_length"] = int(chart["server_page_length"])
    return entry


def _compile_filters(filters: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    adhoc, qfilters = [], []
    for flt in filters:
        if "sqlExpression" in flt or "sql_expression" in flt:
            raise ValueError("Filter sqlExpression is strictly forbidden")
        col, op, val = str(flt["column"]), str(flt["operator"]), flt["value"]
        adhoc.append({"clause": "WHERE", "expressionType": "SIMPLE", "subject": col, "operator": op, "comparator": val})
        qfilters.append({"col": col, "op": op, "val": val})
    return adhoc, qfilters


def build_chart_superset_payloads(
    chart: dict[str, Any],
    datasource_id: int,
    *,
    default_time_range: str = "No filter",
    dashboard_id: int | None = None,
    slice_id: int | None = None,
    row_offset: int = 0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build Superset 6.1.0 params (SIMPLE) AND query_context for any of the 5 allowlisted viz_types."""
    compiled = compile_chart_spec(chart) if "expressionType" not in (chart.get("metrics") or [{}])[0] else chart
    viz, metrics = str(compiled["viz_type"]), list(compiled["metrics"])
    dims = list(compiled.get("dimensions") or [])
    time_col = compiled.get("time_column")
    time_range = str(compiled.get("time_range") or default_time_range)
    row_limit = int(compiled["row_limit"])
    adhoc_filters, qfilters = _compile_filters(list(compiled.get("filters") or []))

    params: dict[str, Any] = {"datasource": f"{int(datasource_id)}__table", "viz_type": viz, "adhoc_filters": adhoc_filters, "time_range": time_range}
    if time_col:
        params["granularity_sqla"] = time_col
    if dashboard_id is not None:
        params["dashboardId"] = int(dashboard_id)
    if slice_id is not None:
        params["slice_id"] = int(slice_id)

    qobj: dict[str, Any] = {"extras": {"having": "", "where": ""}, "filters": qfilters, "time_range": time_range}
    if time_col and time_range != "No filter":
        qobj["granularity"] = time_col

    if viz == "big_number_total":
        params.update({"metric": metrics[0], "row_limit": row_limit})
        qobj.update({"columns": [], "metrics": [metrics[0]], "row_limit": row_limit})
    elif viz == "echarts_timeseries_line":
        x_col = time_col or (dims[0] if dims else None)
        q_cols = ([x_col] if x_col else []) + [d for d in dims if d != x_col]
        params.update({"x_axis": x_col, "metrics": metrics, "groupby": dims, "row_limit": row_limit, "order_desc": True})
        qobj.update({"columns": q_cols, "metrics": metrics, "orderby": [[metrics[0], False]], "row_limit": row_limit, "order_desc": True})
    elif viz == "echarts_timeseries_bar":
        x_col = dims[0] if dims else time_col
        q_cols = list(dims) if dims else ([time_col] if time_col else [])
        params.update({"x_axis": x_col, "metrics": metrics, "groupby": dims[1:] if len(dims) > 1 else [], "row_limit": row_limit, "order_desc": True, "group_others_when_limit_reached": False})
        qobj.update({"columns": q_cols, "metrics": metrics, "orderby": [[metrics[0], False]], "row_limit": row_limit, "order_desc": True})
    elif viz == "pie":
        params.update({"groupby": dims, "metric": metrics[0], "row_limit": row_limit, "sort_by_metric": True})
        qobj.update({"columns": dims, "metrics": [metrics[0]], "orderby": [[metrics[0], False]], "row_limit": row_limit, "order_desc": True})
    elif viz == "table":
        page_len = int(compiled["server_page_length"])
        params.update({"query_mode": "aggregate", "groupby": dims, "metrics": metrics, "order_desc": True, "server_pagination": True, "server_page_length": page_len, "row_limit": row_limit})
        qobj.update({"columns": dims, "metrics": metrics, "orderby": [[metrics[0], False]], "row_limit": page_len, "row_offset": int(row_offset), "is_rowcount": False})

    qctx: dict[str, Any] = {
        "datasource": {"id": int(datasource_id), "type": "table"},
        "force": False,
        "form_data": params,
        "result_format": "json",
        "result_type": "full",
        "queries": [qobj],
    }
    return params, qctx


def build_paginated_table_payloads(
    datasource_id: int,
    *,
    groupby_column: str,
    metric_column: str,
    aggregate: str = "SUM",
    metric_label: str = "total_net_revenue_vnd",
    page_length: int = 50,
    row_limit: int = 10000,
    row_offset: int = 0,
    order_desc: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build Superset 6.1.0 params + query_context for aggregate server-paginated table."""
    if not (10 <= page_length <= 200):
        raise ValueError("page_length must be within 10..200")
    if not (1 <= row_limit <= 10000):
        raise ValueError("row_limit must be within 1..10000")
    if row_offset < 0:
        raise ValueError("row_offset must be non-negative")
    metric = {"expressionType": "SIMPLE", "column": {"column_name": metric_column}, "aggregate": aggregate, "label": metric_label}
    params: dict[str, Any] = {
        "datasource": f"{int(datasource_id)}__table", "viz_type": "table", "query_mode": "aggregate",
        "groupby": [groupby_column], "metrics": [metric], "order_desc": order_desc,
        "server_pagination": True, "server_page_length": int(page_length), "row_limit": int(row_limit), "adhoc_filters": [],
    }
    qctx: dict[str, Any] = {
        "datasource": {"id": int(datasource_id), "type": "table"}, "force": False, "form_data": params,
        "result_format": "json", "result_type": "full",
        "queries": [{"columns": [groupby_column], "metrics": [metric], "orderby": [[metric, not order_desc]], "row_limit": int(page_length), "row_offset": int(row_offset), "extras": {"having": "", "where": ""}, "filters": [], "is_rowcount": False}],
    }
    return params, qctx
