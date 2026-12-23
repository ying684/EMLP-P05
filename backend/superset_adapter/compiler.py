"""Phase 0 stub: Deterministic Superset DashboardSpec compiler."""

from __future__ import annotations

import hashlib
import json
from typing import Any

SAFE_VIZ_TYPES = frozenset(
    {
        "big_number_total",
        "echarts_timeseries_line",
        "echarts_timeseries_bar",
        "echarts_area",
        "pie",
        "table",
        "pivot_table_v2",
        "dist_bar",
    }
)
SAFE_AGGREGATES = frozenset({"SUM", "AVG", "COUNT", "MIN", "MAX"})


def compute_spec_digest(dashboard_spec: dict[str, Any]) -> str:
    """Return deterministic SHA-256 hex digest of a DashboardSpec payload."""
    canonical = json.dumps(dashboard_spec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compile_dashboard_spec(dashboard_spec: dict[str, Any]) -> dict[str, Any]:
    """Compile validated DashboardSpec into deterministic Superset chart descriptors."""
    charts = dashboard_spec.get("charts")
    if not isinstance(charts, list) or not charts:
        raise ValueError("DashboardSpec must contain at least one chart")

    compiled_charts: list[dict[str, Any]] = []
    for chart in charts:
        viz_type = chart.get("viz_type")
        if viz_type not in SAFE_VIZ_TYPES:
            raise ValueError(f"Unsafe viz_type: {viz_type!r}")
        if "sqlExpression" in chart:
            raise ValueError("sqlExpression is strictly forbidden")

        compiled_metrics: list[dict[str, str]] = []
        for metric in chart.get("metrics", []):
            if "sqlExpression" in metric:
                raise ValueError("Metric sqlExpression is strictly forbidden")
            agg = metric.get("aggregate")
            if agg not in SAFE_AGGREGATES:
                raise ValueError(f"Unsupported metric aggregate: {agg!r}")
            compiled_metrics.append(
                {
                    "column": str(metric["column"]),
                    "aggregate": str(agg),
                    "label": str(metric.get("label") or f"{agg}({metric['column']})"),
                }
            )
        compiled_charts.append(
            {
                "chart_id": str(chart["chart_id"]),
                "viz_type": str(viz_type),
                "metrics": compiled_metrics,
                "row_limit": int(chart["row_limit"]),
            }
        )

    return {
        "dashboard_id": str(dashboard_spec["dashboard_id"]),
        "dashboard_layer": str(dashboard_spec["dashboard_layer"]),
        "spec_digest": compute_spec_digest(dashboard_spec),
        "charts": compiled_charts,
    }
