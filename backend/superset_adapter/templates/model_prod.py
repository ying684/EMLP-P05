"""Layer 2 Tech Dashboard Templates: Model Production & Drift PSI/KS."""

from __future__ import annotations

import time
from typing import Any

from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import publish_dashboard_to_superset

MODEL_PREDICTIONS_VIEW = "v_ml_prod_predictions_daily_no_pii"
MODEL_DRIFT_VIEW = "v_ml_prod_drift_no_pii"

MODEL_PREDICTIONS_COLUMN_SNAPSHOT: list[dict[str, str]] = [
    {"name": "tenant_id", "dtype": "string"},
    {"name": "event_date", "dtype": "date"},
    {"name": "model_id", "dtype": "string"},
    {"name": "model_version", "dtype": "string"},
    {"name": "model_segment", "dtype": "string"},
    {"name": "latency_ms", "dtype": "float"},
    {"name": "prediction_score", "dtype": "float"},
    {"name": "is_error", "dtype": "boolean"},
]

MODEL_DRIFT_COLUMN_SNAPSHOT: list[dict[str, str]] = [
    {"name": "tenant_id", "dtype": "string"},
    {"name": "model_id", "dtype": "string"},
    {"name": "feature_name", "dtype": "string"},
    {"name": "window_date", "dtype": "date"},
    {"name": "psi_value", "dtype": "float"},
    {"name": "ks_stat", "dtype": "float"},
    {"name": "ks_p_value", "dtype": "float"},
    {"name": "drift_status", "dtype": "string"},
    {"name": "computed_at", "dtype": "timestamp"},
]


def build_model_prod_predictions_spec(
    *,
    dashboard_id: str = "tech_model_prod_predictions",
    freshness_warning: bool = False,
) -> dict[str, Any]:
    """Return Contract 2 v1.1.0 DashboardSpec for Layer 2 Model Production Predictions & Latency."""
    return {
        "schema_version": "1.1.0",
        "dashboard_id": dashboard_id,
        "title": "Model Production - Inference Volume, Latency & Score",
        "dashboard_layer": "model_prod",
        "dataset_id": MODEL_PREDICTIONS_VIEW,
        "layout_preset": "kpi_top_trend_grid",
        "time_range": "No filter",
        "freshness_warning": bool(freshness_warning),
        "charts": [
            {
                "chart_id": "mp_avg_latency_kpi",
                "title": "Average Inference Latency (ms)",
                "viz_type": "big_number_total",
                "metrics": [{"column": "latency_ms", "aggregate": "AVG", "label": "Avg Latency (ms)"}],
                "time_column": "event_date",
                "time_range": "No filter",
                "grid_width": 4,
                "row_limit": 1,
            },
            {
                "chart_id": "mp_daily_score_trend",
                "title": "Daily Mean Prediction Score",
                "viz_type": "echarts_timeseries_line",
                "metrics": [
                    {"column": "prediction_score", "aggregate": "AVG", "label": "Avg Prediction Score"}
                ],
                "time_column": "event_date",
                "time_range": "No filter",
                "grid_width": 8,
                "row_limit": 1000,
            },
            {
                "chart_id": "mp_segment_share_pie",
                "title": "Inference Share by Segment (5 regions)",
                "viz_type": "pie",
                "metrics": [{"column": "model_id", "aggregate": "COUNT", "label": "Inference Count"}],
                "dimensions": ["model_segment"],
                "time_column": "event_date",
                "time_range": "No filter",
                "grid_width": 6,
                "row_limit": 5,
            },
            {
                "chart_id": "mp_latency_by_segment_bar",
                "title": "Top Segments by Latency (ms)",
                "viz_type": "echarts_timeseries_bar",
                "metrics": [{"column": "latency_ms", "aggregate": "AVG", "label": "Avg Latency (ms)"}],
                "dimensions": ["model_segment"],
                "time_column": "event_date",
                "time_range": "No filter",
                "grid_width": 6,
                "row_limit": 10,
                "order_desc": True,
                "group_others_when_limit_reached": False,
            },
        ],
    }


def build_model_prod_drift_spec(
    *,
    dashboard_id: str = "tech_model_prod_drift_psi_ks",
    freshness_warning: bool = False,
) -> dict[str, Any]:
    """Return Contract 2 v1.1.0 DashboardSpec for Layer 2 Model Drift PSI/KS Monitoring."""
    return {
        "schema_version": "1.1.0",
        "dashboard_id": dashboard_id,
        "title": "Model Production - Drift PSI & KS Monitoring",
        "dashboard_layer": "model_prod",
        "dataset_id": MODEL_DRIFT_VIEW,
        "layout_preset": "feature_drift_split",
        "time_range": "No filter",
        "freshness_warning": bool(freshness_warning),
        "charts": [
            {
                "chart_id": "drift_max_psi_trend",
                "title": "Max PSI Trend by Window Date",
                "viz_type": "echarts_timeseries_line",
                "metrics": [{"column": "psi_value", "aggregate": "MAX", "label": "Max PSI"}],
                "time_column": "window_date",
                "time_range": "No filter",
                "grid_width": 6,
                "row_limit": 1000,
            },
            {
                "chart_id": "drift_top_features_psi_bar",
                "title": "Top 10 Features by PSI",
                "viz_type": "echarts_timeseries_bar",
                "metrics": [{"column": "psi_value", "aggregate": "MAX", "label": "Max PSI"}],
                "dimensions": ["feature_name"],
                "time_column": "window_date",
                "time_range": "No filter",
                "grid_width": 6,
                "row_limit": 10,
                "order_desc": True,
                "group_others_when_limit_reached": False,
            },
            {
                "chart_id": "drift_psi_ks_detail_table",
                "title": "Feature Drift PSI & KS Summary Table",
                "viz_type": "table",
                "metrics": [
                    {"column": "psi_value", "aggregate": "MAX", "label": "PSI"},
                    {"column": "ks_stat", "aggregate": "MAX", "label": "KS Stat"},
                    {"column": "ks_p_value", "aggregate": "MIN", "label": "KS P-Value"},
                ],
                "dimensions": ["model_id", "feature_name", "drift_status"],
                "time_column": "window_date",
                "time_range": "No filter",
                "grid_width": 12,
                "row_limit": 10000,
                "query_mode": "aggregate",
                "server_pagination": True,
                "server_page_length": 50,
            },
        ],
    }


def build_and_publish_model_prod_dashboards(
    client: SupersetClient,
    *,
    allowed_domains: list[str] | None = None,
    slug_prefix: str | None = None,
) -> dict[str, Any]:
    """Compile and publish Model Prod Predictions + Drift PSI/KS dashboards on Superset 6.1.0."""
    t0 = time.monotonic()
    pred_spec = build_model_prod_predictions_spec()
    drift_spec = build_model_prod_drift_spec()

    pred_pub = publish_dashboard_to_superset(
        client,
        pred_spec,
        column_snapshot=MODEL_PREDICTIONS_COLUMN_SNAPSHOT,
        allowed_domains=allowed_domains,
        slug_override=f"{slug_prefix}_pred" if slug_prefix else None,
    )
    drift_pub = publish_dashboard_to_superset(
        client,
        drift_spec,
        column_snapshot=MODEL_DRIFT_COLUMN_SNAPSHOT,
        allowed_domains=allowed_domains,
        slug_override=f"{slug_prefix}_drift" if slug_prefix else None,
    )
    return {
        "predictions": {**pred_pub, "dashboard_spec": pred_spec},
        "drift": {**drift_pub, "dashboard_spec": drift_spec},
        "elapsed_seconds": round(time.monotonic() - t0, 3),
    }
