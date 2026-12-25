"""OutputIntent validation and deterministic layout_preset routing (3 EMLP-P05 layers)."""

from __future__ import annotations

from dataclasses import dataclass

ALLOWED_DASHBOARD_LAYERS = frozenset({"feature_store", "model_prod", "business_kpis"})
ALLOWED_PII_SCAN_STATUSES = frozenset({"passed_clean", "redacted_clean"})
LAYER_DEFAULT_LAYOUT: dict[str, str] = {
    "feature_store": "feature_drift_split",
    "model_prod": "kpi_top_trend_grid",
    "business_kpis": "kpi_top_trend_grid",
}


@dataclass(frozen=True)
class OutputIntent:
    dashboard_layer: str
    business_goal: str
    target_kpis: tuple[str, ...]
    time_column: str | None = None
    pii_scan_status: str = "passed_clean"


def validate_output_intent(payload: dict[str, object]) -> OutputIntent:
    """Validate output intent dictionary against allowed 3-layer taxonomy."""
    layer = payload.get("dashboard_layer")
    if not isinstance(layer, str) or layer not in ALLOWED_DASHBOARD_LAYERS:
        raise ValueError(f"Unsupported dashboard_layer: {layer!r}")

    goal = payload.get("business_goal")
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("business_goal must be a non-empty string")

    kpis = payload.get("target_kpis")
    if not isinstance(kpis, list) or not kpis or not all(isinstance(k, str) and k.strip() for k in kpis):
        raise ValueError("target_kpis must be a non-empty list of strings")

    time_col = payload.get("time_column")
    if time_col is not None and (not isinstance(time_col, str) or not time_col.strip()):
        raise ValueError("time_column must be a non-empty string or None")

    scan_status = payload.get("pii_scan_status", "passed_clean")
    if not isinstance(scan_status, str) or scan_status not in ALLOWED_PII_SCAN_STATUSES:
        raise ValueError(f"Unsupported pii_scan_status: {scan_status!r}")

    return OutputIntent(
        dashboard_layer=layer,
        business_goal=goal.strip(),
        target_kpis=tuple(k.strip() for k in kpis),
        time_column=time_col.strip() if isinstance(time_col, str) else None,
        pii_scan_status=scan_status,
    )


def select_layout_preset(intent: OutputIntent, high_cardinality: bool = False) -> str:
    """Deterministically map OutputIntent to a 12-column Superset layout_preset."""
    if high_cardinality:
        return "table_detail_focus"
    return LAYER_DEFAULT_LAYOUT[intent.dashboard_layer]
