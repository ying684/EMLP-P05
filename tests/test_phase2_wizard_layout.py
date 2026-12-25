"""Phase 2 Unit Suite: Deterministic Layout Mapper & Wizard Steps 1-2 FastAPI Routes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.api.wizard_routes import create_wizard_app
from backend.decision_engine.layout_mapper import (
    detect_high_cardinality_dimensions,
    map_intent_to_layout,
)
from backend.verifier.verify_input import InputVerificationError

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_layout_mapper_covers_all_four_presets_deterministically() -> None:
    c1_example = json.loads(
        (REPO_ROOT / "contracts/examples/data_profile.v1.1.0.example.json").read_text(encoding="utf-8")
    )
    assert detect_high_cardinality_dimensions(c1_example) == ["product_sku"]

    p_table = map_intent_to_layout(
        {
            "dashboard_layer": "business_kpis",
            "business_goal": "Chi tiet theo SKU",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        data_profile=c1_example,
    )
    assert p_table.layout_preset == "table_detail_focus"
    assert all(sum(r) == 12 for r in p_table.grid_rows)

    p_kpi = map_intent_to_layout(
        {
            "dashboard_layer": "business_kpis",
            "business_goal": "Doanh thu 30 ngay",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        data_profile=None,
    )
    assert p_kpi.layout_preset == "kpi_top_trend_grid"

    p_drift = map_intent_to_layout(
        {
            "dashboard_layer": "feature_store",
            "business_goal": "Theo doi null_pct va freshness",
            "target_kpis": ["null_pct"],
            "time_column": "snapshot_date",
        }
    )
    assert p_drift.layout_preset == "feature_drift_split"

    p_exec = map_intent_to_layout(
        {
            "dashboard_layer": "business_kpis",
            "business_goal": "Tong hop 4 chi so",
            "target_kpis": ["rev", "orders", "aov", "margin"],
            "time_column": None,
        }
    )
    assert p_exec.layout_preset == "executive_2x2"


def test_wizard_routes_step1_and_step2_api() -> None:
    def _fake_profiler(**kwargs: Any) -> dict[str, Any]:
        if kwargs["dataset_id"] == "v_feature_store_health_no_pii":
            raise InputVerificationError("EMPTY_DATASET", "Dataset rong (0 dong).", {"row_count": 0})
        return {
            "schema_version": "1.1.0",
            "dataset_id": kwargs["dataset_id"],
            "rls_tenant_column": "tenant_id",
            "source_view_mode": "curated_no_pii_view",
            "row_count": 10506,
            "freshness": {
                "max_event_time": "2026-12-23T00:00:00Z",
                "profiled_at": "2026-12-25T00:00:00Z",
                "lag_hours": 48.0,
                "sla_hours": 24.0,
                "is_stale": True,
            },
            "output_intent": {
                **kwargs["output_intent"],
                "pii_scan_status": "passed_clean",
            },
            "columns": [
                {"name": "tenant_id", "dtype": "string", "null_pct": 0.0, "distinct_count": 2, "is_pii_dropped": False},
                {"name": "net_revenue_vnd", "dtype": "float", "null_pct": 0.0, "distinct_count": 9000, "is_pii_dropped": False},
            ],
        }

    app = create_wizard_app(profile_fn=_fake_profiler)
    client = TestClient(app)

    resp_empty = client.post(
        "/api/v1/wizard/profile",
        json={
            "dataset_id": "v_feature_store_health_no_pii",
            "output_intent": {
                "dashboard_layer": "feature_store",
                "business_goal": "Check health",
                "target_kpis": ["null_pct"],
            },
        },
    )
    assert resp_empty.status_code == 422
    assert resp_empty.json()["error_code"] == "EMPTY_DATASET"

    resp_tenant = client.post(
        "/api/v1/wizard/profile",
        json={
            "dataset_id": "v_biz_orders_daily_no_pii",
            "tenant_id": "tenant_b",
            "output_intent": {
                "dashboard_layer": "business_kpis",
                "business_goal": "Revenue",
                "target_kpis": ["net_revenue_vnd"],
            },
        },
    )
    assert resp_tenant.status_code == 422

    resp_ok = client.post(
        "/api/v1/wizard/profile",
        json={
            "dataset_id": "v_biz_orders_daily_no_pii",
            "output_intent": {
                "dashboard_layer": "business_kpis",
                "business_goal": "Theo doi doanh thu",
                "target_kpis": ["net_revenue_vnd"],
                "time_column": "order_date",
            },
        },
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["freshness_warning"] is True

    resp_intent = client.post(
        "/api/v1/wizard/intent",
        json={
            "output_intent": {
                "dashboard_layer": "business_kpis",
                "business_goal": "Gui bao cao cho canary.tenant_a@example.com sdt 0912-345-678 cccd 079 099 001 234",
                "target_kpis": ["net_revenue_vnd"],
                "time_column": "order_date",
            }
        },
    )
    assert resp_intent.status_code == 200
    body = resp_intent.json()
    assert body["output_intent"]["pii_scan_status"] == "redacted_clean"
    assert set(body["redacted_pii_types"]) == {"EMAIL", "VN_PHONE", "VN_CCCD"}
    assert body["layout_plan"]["layout_preset"] == "kpi_top_trend_grid"
