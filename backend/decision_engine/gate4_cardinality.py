"""Gate 4: Perceptual Cardinality Guardrail & Deterministic Layout Preset Re-Mapping."""

from __future__ import annotations

import copy
from typing import Any

from backend.decision_engine.gate1_schema import GuardrailError
from backend.decision_engine.layout_mapper import map_intent_to_layout

PIE_MAX_SLICES = 5
HIGH_CARDINALITY_TABLE_THRESHOLD = 10000
BAR_TOP_N_DEFAULT = 10
TABLE_ROW_LIMIT_DEFAULT = 10000
TABLE_PAGE_LENGTH_MIN = 10
TABLE_PAGE_LENGTH_MAX = 200
TABLE_PAGE_LENGTH_DEFAULT = 50


def enforce_viz_cardinality_guardrail(viz_type: str, distinct_count: int) -> dict[str, object]:
    """Gate 4 deterministic fallback chain (Superset 6.1.0 safe):

    - pie: allowed only when distinct_count <= 5 (row_limit <= 5).
    - 6 <= distinct_count <= 10000 (when pie requested): route to echarts_timeseries_bar Top-10
      descending (row_limit=10, order_desc=True, group_others_when_limit_reached=False, Issue #46819).
    - distinct_count > 10000: route to aggregate server-paginated table
      (query_mode='aggregate', server_pagination=True, server_page_length=50, row_limit=10000).
    """
    if distinct_count < 0:
        raise GuardrailError(4, "NEGATIVE_CARDINALITY", "distinct_count must be non-negative")

    if distinct_count > HIGH_CARDINALITY_TABLE_THRESHOLD and viz_type not in {"big_number_total", "table"}:
        return {
            "viz_type": "table",
            "fallback_applied": True,
            "reason": (
                f"Cardinality {distinct_count} exceeds {HIGH_CARDINALITY_TABLE_THRESHOLD}; "
                "routed to aggregate server-paginated table."
            ),
            "query_mode": "aggregate",
            "server_pagination": True,
            "server_page_length": TABLE_PAGE_LENGTH_DEFAULT,
            "row_limit": TABLE_ROW_LIMIT_DEFAULT,
        }

    if viz_type == "pie" and distinct_count > PIE_MAX_SLICES:
        return {
            "viz_type": "echarts_timeseries_bar",
            "fallback_applied": True,
            "reason": (
                f"Pie chart exceeds max {PIE_MAX_SLICES} slices ({distinct_count} categories); "
                f"routed to Top-{BAR_TOP_N_DEFAULT} ordered bar with group_others_when_limit_reached=False."
            ),
            "row_limit": BAR_TOP_N_DEFAULT,
            "order_desc": True,
            "group_others_when_limit_reached": False,
        }

    return {
        "viz_type": viz_type,
        "fallback_applied": False,
        "reason": "Chart type within perceptual cardinality threshold.",
    }


def apply_gate4_and_remap_layout(
    dashboard_spec: dict[str, Any],
    data_profile: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Rewrite charts violating Gate 4 cardinality bounds and deterministically re-select layout_preset."""
    updated = copy.deepcopy(dashboard_spec)
    col_cardinalities = {
        str(col["name"]): int(col["distinct_count"])
        for col in data_profile.get("columns", [])
    }
    adjustments: list[dict[str, Any]] = []

    for chart in updated.get("charts", []):
        dims = list(chart.get("dimensions") or [])
        max_card = max((col_cardinalities.get(d, 0) for d in dims), default=0)
        orig_viz = str(chart.get("viz_type", ""))
        verdict = enforce_viz_cardinality_guardrail(orig_viz, max_card)

        if verdict["fallback_applied"]:
            new_viz = str(verdict["viz_type"])
            chart["viz_type"] = new_viz
            chart["row_limit"] = int(verdict["row_limit"])
            if new_viz == "echarts_timeseries_bar":
                chart["order_desc"] = True
                chart["group_others_when_limit_reached"] = False
                for key in ("query_mode", "server_pagination", "server_page_length"):
                    chart.pop(key, None)
            elif new_viz == "table":
                chart["query_mode"] = "aggregate"
                chart["server_pagination"] = True
                chart["server_page_length"] = TABLE_PAGE_LENGTH_DEFAULT
                chart["row_limit"] = TABLE_ROW_LIMIT_DEFAULT
                chart["grid_width"] = 12
                chart.pop("group_others_when_limit_reached", None)
            adjustments.append(
                {
                    "chart_id": str(chart.get("chart_id", "")),
                    "from_viz_type": orig_viz,
                    "to_viz_type": new_viz,
                    "max_distinct_count": max_card,
                    "reason": str(verdict["reason"]),
                }
            )
        elif orig_viz == "pie":
            chart["row_limit"] = min(int(chart.get("row_limit", PIE_MAX_SLICES)), PIE_MAX_SLICES)
        elif orig_viz == "echarts_timeseries_bar":
            chart["row_limit"] = min(int(chart.get("row_limit", BAR_TOP_N_DEFAULT)), BAR_TOP_N_DEFAULT)
            chart["order_desc"] = True
            chart["group_others_when_limit_reached"] = False
        elif orig_viz == "table":
            chart["query_mode"] = "aggregate"
            chart["server_pagination"] = True
            page_len = int(chart.get("server_page_length", TABLE_PAGE_LENGTH_DEFAULT))
            chart["server_page_length"] = max(TABLE_PAGE_LENGTH_MIN, min(TABLE_PAGE_LENGTH_MAX, page_len))
            chart["row_limit"] = min(int(chart.get("row_limit", TABLE_ROW_LIMIT_DEFAULT)), TABLE_ROW_LIMIT_DEFAULT)

    charts = updated.get("charts", [])
    has_detail_table = any(c.get("viz_type") == "table" for c in charts)
    used_cols: set[str] = set()
    for c in charts:
        used_cols.update(str(d) for d in (c.get("dimensions") or []))
        used_cols.update(str(m.get("column", "")) for m in (c.get("metrics") or []))
        if c.get("time_column"):
            used_cols.add(str(c["time_column"]))
        used_cols.update(str(f.get("column", "")) for f in (c.get("filters") or []))

    output_intent = data_profile.get("output_intent")
    if isinstance(output_intent, dict):
        plan = map_intent_to_layout(
            output_intent,
            data_profile=data_profile,
            force_table_focus=has_detail_table,
            used_columns=used_cols,
        )
        updated["layout_preset"] = plan.layout_preset
    elif has_detail_table:
        updated["layout_preset"] = "table_detail_focus"

    return updated, adjustments
