"""Layer 1 Tech Dashboard Template: Feature Store Health (v_feature_store_health_no_pii)."""

from __future__ import annotations

import time
from typing import Any

from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import publish_dashboard_to_superset

FEATURE_STORE_VIEW = "v_feature_store_health_no_pii"

FEATURE_STORE_COLUMN_SNAPSHOT: list[dict[str, str]] = [
    {"name": "tenant_id", "dtype": "string"},
    {"name": "feature_group", "dtype": "string"},
    {"name": "feature_name", "dtype": "string"},
    {"name": "snapshot_date", "dtype": "date"},
    {"name": "row_count", "dtype": "integer"},
    {"name": "null_pct", "dtype": "float"},
    {"name": "distinct_count", "dtype": "integer"},
    {"name": "freshness_lag_hours", "dtype": "float"},
    {"name": "sla_hours", "dtype": "float"},
    {"name": "is_stale", "dtype": "boolean"},
    {"name": "computed_at", "dtype": "timestamp"},
]


def build_feature_store_dashboard_spec(
    *,
    dashboard_id: str = "tech_feature_store_health",
    freshness_warning: bool = True,
) -> dict[str, Any]:
    """Return deterministic Contract 2 v1.1.0 DashboardSpec for Layer 1 Feature Store Health."""
    return {
        "schema_version": "1.1.0",
        "dashboard_id": dashboard_id,
        "title": "Feature Store Health - Freshness SLA & Null Rate",
        "dashboard_layer": "feature_store",
        "dataset_id": FEATURE_STORE_VIEW,
        "layout_preset": "feature_drift_split",
        "time_range": "No filter",
        "freshness_warning": bool(freshness_warning),
        "charts": [
            {
                "chart_id": "fs_max_freshness_lag_kpi",
                "title": "Max Freshness Lag (Hours)",
                "viz_type": "big_number_total",
                "metrics": [
                    {
                        "column": "freshness_lag_hours",
                        "aggregate": "MAX",
                        "label": "Max Freshness Lag (h)",
                    }
                ],
                "time_column": "snapshot_date",
                "time_range": "No filter",
                "grid_width": 4,
                "row_limit": 1,
            },
            {
                "chart_id": "fs_freshness_lag_trend",
                "title": "Daily Average Freshness Lag Trend",
                "viz_type": "echarts_timeseries_line",
                "metrics": [
                    {
                        "column": "freshness_lag_hours",
                        "aggregate": "AVG",
                        "label": "Avg Freshness Lag (h)",
                    }
                ],
                "time_column": "snapshot_date",
                "time_range": "No filter",
                "grid_width": 8,
                "row_limit": 1000,
            },
            {
                "chart_id": "fs_top_null_features_bar",
                "title": "Top 10 Features by Null Percentage",
                "viz_type": "echarts_timeseries_bar",
                "metrics": [
                    {
                        "column": "null_pct",
                        "aggregate": "MAX",
                        "label": "Max Null Pct",
                    }
                ],
                "dimensions": ["feature_name"],
                "time_column": "snapshot_date",
                "time_range": "No filter",
                "grid_width": 12,
                "row_limit": 10,
                "order_desc": True,
                "group_others_when_limit_reached": False,
            },
            {
                "chart_id": "fs_health_detail_table",
                "title": "Feature Store Health Summary Table",
                "viz_type": "table",
                "metrics": [
                    {"column": "row_count", "aggregate": "MAX", "label": "Row Count"},
                    {"column": "null_pct", "aggregate": "AVG", "label": "Avg Null Pct"},
                    {
                        "column": "freshness_lag_hours",
                        "aggregate": "MAX",
                        "label": "Max Lag Hours",
                    },
                ],
                "dimensions": ["feature_group", "feature_name"],
                "time_column": "snapshot_date",
                "time_range": "No filter",
                "grid_width": 12,
                "row_limit": 10000,
                "query_mode": "aggregate",
                "server_pagination": True,
                "server_page_length": 50,
            },
        ],
    }


def build_and_publish_feature_store_dashboard(
    client: SupersetClient,
    *,
    allowed_domains: list[str] | None = None,
    slug_override: str | None = None,
) -> dict[str, Any]:
    """Compile and publish Feature Store Health dashboard on Superset 6.1.0 with timing."""
    t0 = time.monotonic()
    spec = build_feature_store_dashboard_spec()
    published = publish_dashboard_to_superset(
        client,
        spec,
        column_snapshot=FEATURE_STORE_COLUMN_SNAPSHOT,
        allowed_domains=allowed_domains,
        slug_override=slug_override,
    )
    published["dashboard_spec"] = spec
    published["elapsed_seconds"] = round(time.monotonic() - t0, 3)
    return published
