"""Gate 5: Bounded 2-Round Retry Controller & Safe Zero-PII 3-Chart Fallback (TC08)."""

from __future__ import annotations

from typing import Any, Callable

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    NUMERIC_DTYPES,
    TEMPORAL_DTYPES,
    validate_data_profile_v110,
    validate_gate1_dashboard_spec,
)

MAX_RETRY_ROUNDS = 2
PII_NAME_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password"}
)


def build_safe_fallback_dashboard_spec(
    data_profile: dict[str, Any],
    *,
    dashboard_id: str | None = None,
    title: str | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
) -> dict[str, Any]:
    """Build deterministic Zero-PII 3-chart fallback spec (big_number_total + line + paginated table)."""
    validate_data_profile_v110(data_profile)
    dataset_id = str(data_profile["dataset_id"])
    if dataset_id not in allowed_views:
        raise GuardrailError(
            5,
            "FALLBACK_VIEW_NOT_ALLOWED",
            f"Gate 5: Fallback refuses non-allowlisted dataset {dataset_id!r}",
        )

    rls_col = str(data_profile.get("rls_tenant_column") or "tenant_id")
    safe_cols = [
        col
        for col in data_profile["columns"]
        if not any(tok in str(col["name"]).lower() for tok in PII_NAME_TOKENS)
    ]
    if not safe_cols:
        raise GuardrailError(5, "NO_SAFE_COLUMNS", "Gate 5: No non-PII columns available for fallback")

    intent = data_profile["output_intent"]
    layer = str(intent["dashboard_layer"])
    numeric_cols = [c["name"] for c in safe_cols if c["dtype"] in NUMERIC_DTYPES]
    temporal_cols = [c["name"] for c in safe_cols if c["dtype"] in TEMPORAL_DTYPES]
    dim_cols = [
        c["name"]
        for c in safe_cols
        if c["name"] != rls_col and c["dtype"] in {"string", "categorical"}
    ]

    metric_col = next((k for k in intent.get("target_kpis", []) if k in numeric_cols), None)
    if metric_col is not None:
        metric_agg = "SUM"
    elif numeric_cols:
        metric_col = numeric_cols[0]
        metric_agg = "SUM"
    else:
        metric_col = safe_cols[0]["name"]
        metric_agg = "COUNT"

    time_col = intent.get("time_column")
    if time_col not in temporal_cols:
        time_col = temporal_cols[0] if temporal_cols else None

    dim_col = dim_cols[0] if dim_cols else (temporal_cols[0] if temporal_cols else safe_cols[0]["name"])
    safe_dash_id = dashboard_id or f"fallback_{dataset_id[:48]}"
    safe_title = title or f"Safe Fallback Dashboard ({dataset_id})"
    is_stale = bool(data_profile.get("freshness", {}).get("is_stale", False))

    kpi_chart: dict[str, Any] = {
        "chart_id": "fallback_kpi_total",
        "title": f"Total {metric_col}",
        "viz_type": "big_number_total",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "time_range": "No filter",
        "grid_width": 4,
        "row_limit": 1,
    }
    line_chart: dict[str, Any] = {
        "chart_id": "fallback_trend_line",
        "title": f"Trend of {metric_col}",
        "viz_type": "echarts_timeseries_line",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "time_range": "No filter",
        "grid_width": 8,
        "row_limit": 1000,
    }
    if time_col is not None:
        kpi_chart["time_column"] = time_col
        line_chart["time_column"] = time_col
    else:
        line_chart["dimensions"] = [dim_col]

    table_chart: dict[str, Any] = {
        "chart_id": "fallback_detail_table",
        "title": f"Aggregated Detail by {dim_col}",
        "viz_type": "table",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "dimensions": [dim_col],
        "time_range": "No filter",
        "grid_width": 12,
        "row_limit": 10000,
        "query_mode": "aggregate",
        "server_pagination": True,
        "server_page_length": 50,
    }
    if time_col is not None:
        table_chart["time_column"] = time_col

    fallback_spec: dict[str, Any] = {
        "schema_version": "1.1.0",
        "dashboard_id": safe_dash_id,
        "title": safe_title,
        "dashboard_layer": layer,
        "dataset_id": dataset_id,
        "layout_preset": "table_detail_focus",
        "time_range": "No filter",
        "freshness_warning": is_stale,
        "charts": [kpi_chart, line_chart, table_chart],
    }
    validate_gate1_dashboard_spec(fallback_spec, data_profile, allowed_views=allowed_views)
    return fallback_spec


def run_with_retry_and_fallback(
    *,
    generate_fn: Callable[[int, str | None], dict[str, Any]],
    validate_fn: Callable[[dict[str, Any]], dict[str, Any]],
    data_profile: dict[str, Any],
    max_retries: int = MAX_RETRY_ROUNDS,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
) -> dict[str, Any]:
    """Execute guarded generation with at most 2 retry rounds; fallback to safe 3-chart spec on exhaustion."""
    if not (0 <= max_retries <= MAX_RETRY_ROUNDS):
        raise GuardrailError(
            5, "INVALID_RETRY_BUDGET", f"Gate 5: max_retries must be in 0..{MAX_RETRY_ROUNDS}"
        )

    errors: list[str] = []
    last_error: str | None = None
    total_attempts = max_retries + 1

    for attempt_idx in range(total_attempts):
        try:
            candidate = generate_fn(attempt_idx, last_error)
            validated = validate_fn(candidate)
            return {
                "dashboard_spec": validated,
                "fallback_triggered": False,
                "attempts": attempt_idx + 1,
                "retries_used": attempt_idx,
                "errors": errors,
            }
        except Exception as exc:
            last_error = str(exc)
            errors.append(last_error)

    fallback = build_safe_fallback_dashboard_spec(data_profile, allowed_views=allowed_views)
    return {
        "dashboard_spec": fallback,
        "fallback_triggered": True,
        "attempts": total_attempts,
        "retries_used": max_retries,
        "errors": errors,
    }
