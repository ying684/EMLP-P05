"""Deterministic OutputIntent + DataProfile mapper to 4 Superset 12-column layout presets."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable

from backend.verifier.intent_schema import OutputIntent, validate_output_intent

HIGH_CARDINALITY_THRESHOLD = 10000
ID_LIKE_SUFFIXES = ("_id", "id")
DRIFT_KEYWORDS = frozenset({"drift", "psi", "ks", "feature_store", "null_pct", "freshness"})
_GENERIC_COL_PARTS = frozenset({"product", "customer", "user", "order", "item", "data", "code", "name", "type", "value", "date", "time"})

PRESET_GRID_BLUEPRINTS: dict[str, tuple[tuple[int, ...], ...]] = {
    "kpi_top_trend_grid": ((4, 8), (12,)),
    "executive_2x2": ((6, 6), (6, 6)),
    "feature_drift_split": ((6, 6), (12,)),
    "table_detail_focus": ((4, 4, 4), (12,)),
}


@dataclass(frozen=True)
class LayoutPlan:
    layout_preset: str
    dashboard_layer: str
    grid_rows: tuple[tuple[int, ...], ...]
    recommended_viz_slots: tuple[str, ...]
    high_cardinality_columns: tuple[str, ...]
    freshness_warning: bool
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "layout_preset": self.layout_preset,
            "dashboard_layer": self.dashboard_layer,
            "grid_rows": [list(row) for row in self.grid_rows],
            "recommended_viz_slots": list(self.recommended_viz_slots),
            "high_cardinality_columns": list(self.high_cardinality_columns),
            "freshness_warning": self.freshness_warning,
            "rationale": self.rationale,
        }


def detect_high_cardinality_dimensions(data_profile: dict[str, Any] | None) -> list[str]:
    """Identify non-ID categorical/string dimensions with distinct_count > 10,000 (TC04)."""
    if not data_profile:
        return []
    rls_col = str(data_profile.get("rls_tenant_column") or "tenant_id")
    hits: list[str] = []
    for col in data_profile.get("columns", []):
        name = str(col.get("name", ""))
        dtype = str(col.get("dtype", ""))
        distinct = int(col.get("distinct_count", 0))
        if name == rls_col or name.endswith(ID_LIKE_SUFFIXES):
            continue
        if dtype in {"string", "categorical"} and distinct > HIGH_CARDINALITY_THRESHOLD:
            hits.append(name)
    return sorted(hits)


def _referenced_high_card_cols(high_card_cols: list[str], goal_lower: str, kpi_text: str) -> list[str]:
    """Return only high-cardinality columns actually referenced in target_kpis or business_goal."""
    combined = f"{goal_lower} {kpi_text}"
    matched: list[str] = []
    for col in high_card_cols:
        col_low = col.lower()
        tokens = [col_low] + [
            part for part in col_low.split("_") if len(part) >= 3 and part not in _GENERIC_COL_PARTS
        ]
        if any(re.search(rf"(?<![a-z0-9_]){re.escape(tok)}(?![a-z0-9_])", combined) for tok in tokens):
            matched.append(col)
    return matched


def map_intent_to_layout(
    output_intent: OutputIntent | dict[str, Any],
    *,
    data_profile: dict[str, Any] | None = None,
    prefer_executive_2x2: bool = False,
    force_table_focus: bool = False,
    used_columns: Iterable[str] | None = None,
) -> LayoutPlan:
    """Deterministically map OutputIntent & DataProfile into one of 4 schema-valid presets.

    Never forces table_detail_focus merely because an unused >10,000 column exists in data_profile:
    only chooses table_detail_focus when force_table_focus=True (actual detail table after Gate 4)
    or when a >10,000 column is explicitly referenced in target_kpis / business_goal (and not
    excluded by used_columns).
    """
    intent = (
        output_intent
        if isinstance(output_intent, OutputIntent)
        else validate_output_intent(output_intent)
    )
    high_card_cols = detect_high_cardinality_dimensions(data_profile)
    freshness = (data_profile or {}).get("freshness") or {}
    freshness_warning = bool(freshness.get("is_stale", False))

    goal_lower = intent.business_goal.lower()
    kpi_text = " ".join(intent.target_kpis).lower()
    is_drift_focus = any(tok in goal_lower or tok in kpi_text for tok in DRIFT_KEYWORDS)

    if used_columns is not None:
        used_set = {str(c) for c in used_columns}
        active_high_card = [c for c in high_card_cols if c in used_set]
    else:
        active_high_card = _referenced_high_card_cols(high_card_cols, goal_lower, kpi_text)

    if force_table_focus or (
        active_high_card and not prefer_executive_2x2 and intent.dashboard_layer == "business_kpis"
    ):
        preset = "table_detail_focus"
        slots = ("big_number_total", "big_number_total", "big_number_total", "table")
        reason = (
            f"Detail table or referenced high-cardinality dimensions {active_high_card} "
            f"(> {HIGH_CARDINALITY_THRESHOLD}) require full-width server-paginated aggregate table."
        )
    elif intent.dashboard_layer == "feature_store" or (
        intent.dashboard_layer == "model_prod" and is_drift_focus
    ):
        preset = "feature_drift_split"
        slots = ("echarts_timeseries_line", "echarts_timeseries_bar", "table")
        reason = f"Layer '{intent.dashboard_layer}' routes deterministically to split drift/health layout."
    elif prefer_executive_2x2 or (
        intent.dashboard_layer == "business_kpis"
        and len(intent.target_kpis) >= 4
        and intent.time_column is None
    ):
        preset = "executive_2x2"
        slots = ("big_number_total", "echarts_timeseries_bar", "pie", "table")
        reason = "Balanced 2x2 executive grid selected for multi-KPI summary."
    else:
        preset = "kpi_top_trend_grid"
        slots = ("big_number_total", "echarts_timeseries_line", "pie")
        reason = f"Default 4+8 top KPI/trend + 12-col breakdown for '{intent.dashboard_layer}'."

    return LayoutPlan(
        layout_preset=preset,
        dashboard_layer=intent.dashboard_layer,
        grid_rows=PRESET_GRID_BLUEPRINTS[preset],
        recommended_viz_slots=slots,
        high_cardinality_columns=tuple(high_card_cols),
        freshness_warning=freshness_warning,
        rationale=reason,
    )
