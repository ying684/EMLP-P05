"""Deterministic Superset 6.1.0 DashboardSpec v1.1.0 Compiler facade."""

from __future__ import annotations

from typing import Any

from backend.superset_adapter.chart_builder import (
    BAR_MAX_ROW_LIMIT,
    PIE_MAX_ROW_LIMIT,
    SAFE_AGGREGATES,
    SAFE_VIZ_TYPES,
    compile_chart_spec,
)
from backend.superset_adapter.position_grid import (
    SAFE_LAYOUT_PRESETS,
    build_position_json,
    compute_schema_snapshot_hash,
    compute_spec_digest,
)
from backend.superset_adapter.publisher import publish_dashboard_to_superset


def compile_dashboard_spec(dashboard_spec: dict[str, Any]) -> dict[str, Any]:
    """Compile validated DashboardSpec v1.1.0 into Superset 6.1.0 SIMPLE metrics & v2 12-col grid."""
    charts = dashboard_spec.get("charts")
    if not isinstance(charts, list) or not charts:
        raise ValueError("DashboardSpec must contain at least one chart")
    layout_preset = str(dashboard_spec.get("layout_preset") or "kpi_top_trend_grid")
    if layout_preset not in SAFE_LAYOUT_PRESETS:
        raise ValueError(f"Unsupported layout_preset: {layout_preset!r}")

    compiled_charts = [compile_chart_spec(c) for c in charts]
    return {
        "dashboard_id": str(dashboard_spec["dashboard_id"]),
        "dashboard_layer": str(dashboard_spec["dashboard_layer"]),
        "layout_preset": layout_preset,
        "freshness_warning": bool(dashboard_spec.get("freshness_warning", False)),
        "spec_digest": compute_spec_digest(dashboard_spec),
        "position_json": build_position_json(compiled_charts, layout_preset),
        "charts": compiled_charts,
    }
