"""TC01-TC03 & TC07a/b Verification Suite: DataProfile v1.1.0 (5-key strict), Freshness, Outbound PII Redactor."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
from jsonschema import Draft202012Validator
import pytest

from backend.verifier.intent_schema import select_layout_preset, validate_output_intent
from backend.verifier.pandera_checks import check_column_metadata
from backend.verifier.profiler import (
    assert_zero_pii_payload,
    detect_pii_canary_in_payload,
    scan_and_redact_outbound_payload,
    strip_pii_and_profile,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_json(rel_path: str) -> dict:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def test_tc01_data_profile_v110_schema_and_strict_5_key_columns() -> None:
    """TC01: Contract 1 v1.1.0 requires freshness, pii_scan_status, 5-key columns; bans min/max/mean/sample_values."""
    schema = _load_json("contracts/data_profile.v1.1.0.schema.json")
    sample = _load_json("contracts/examples/data_profile.v1.1.0.example.json")
    validator = Draft202012Validator(schema)

    validator.validate(sample)
    assert sample["schema_version"] == "1.1.0"
    assert sample["rls_tenant_column"] == "tenant_id"
    assert sample["output_intent"]["pii_scan_status"] == "passed_clean"
    assert sample["freshness"]["is_stale"] is False
    region_col = next(col for col in sample["columns"] if col["name"] == "region_code")
    assert region_col["distinct_count"] == 5
    sku_col = next(col for col in sample["columns"] if col["name"] == "product_sku")
    assert sku_col["distinct_count"] > 10000
    assert_zero_pii_payload(sample)
    assert check_column_metadata(sample["columns"]) == []

    # Strictly 5 keys allowed on every column; min, max, mean, sample_values MUST be rejected
    for forbidden_key, bad_val in (
        ("min", 10.0),
        ("max", 85000000.0),
        ("mean", 412500.0),
        ("sample_values", ["tenant_a"]),
        ("extra_meta", "unexpected"),
    ):
        tampered = copy.deepcopy(sample)
        tampered["columns"][3][forbidden_key] = bad_val
        with pytest.raises(jsonschema.ValidationError):
            validator.validate(tampered)
        with pytest.raises(ValueError, match="Zero-PII"):
            assert_zero_pii_payload(tampered)

    # is_pii_dropped must be false on emitted columns
    pii_true = copy.deepcopy(sample)
    pii_true["columns"][0]["is_pii_dropped"] = True
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(pii_true)

    # Missing freshness block MUST fail
    no_freshness = copy.deepcopy(sample)
    del no_freshness["freshness"]
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(no_freshness)

    # Invalid pii_scan_status MUST fail
    bad_status = copy.deepcopy(sample)
    bad_status["output_intent"]["pii_scan_status"] = "skipped"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_status)


def test_tc02_output_intent_covers_three_layers_and_deterministic_layout() -> None:
    """TC02: OutputIntent accepts 3 layers, maps deterministically to layout_preset, rejects invalid."""
    expected_presets = {
        "feature_store": "feature_drift_split",
        "model_prod": "kpi_top_trend_grid",
        "business_kpis": "kpi_top_trend_grid",
    }
    for layer, expected_preset in expected_presets.items():
        intent = validate_output_intent(
            {
                "dashboard_layer": layer,
                "business_goal": f"Monitor {layer} metrics",
                "target_kpis": ["kpi_primary"],
                "time_column": "event_date",
                "pii_scan_status": "passed_clean",
            }
        )
        assert intent.dashboard_layer == layer
        assert select_layout_preset(intent) == expected_preset
        assert select_layout_preset(intent, high_cardinality=True) == "table_detail_focus"

    with pytest.raises(ValueError, match="dashboard_layer"):
        validate_output_intent(
            {
                "dashboard_layer": "raw_sql_lab",
                "business_goal": "Invalid layer",
                "target_kpis": ["kpi_primary"],
            }
        )


def test_tc03_and_tc07_strip_pii_outbound_redactor_and_vn_canaries() -> None:
    """TC03/TC07a/b: PII columns stripped, min/max/mean never emitted, business_goal PII redacted cleanly."""
    schema = _load_json("contracts/data_profile.v1.1.0.schema.json")
    raw_cols = [
        {
            "name": "tenant_id",
            "dtype": "string",
            "null_pct": 0.0,
            "distinct_count": 2,
        },
        {
            "name": "customer_email",
            "dtype": "string",
            "null_pct": 0.0,
            "distinct_count": 500,
        },
        {
            "name": "so_dien_thoai",
            "dtype": "string",
            "null_pct": 0.0,
            "distinct_count": 500,
        },
        {
            "name": "net_revenue_vnd",
            "dtype": "float",
            "null_pct": 0.2,
            "distinct_count": 480,
            "min": 15000.0,
            "max": 85000000.0,
            "mean": 412500.0,
        },
    ]
    profile = strip_pii_and_profile(
        dataset_id="v_biz_orders_daily_no_pii",
        raw_columns=raw_cols,
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "Track revenue for test.user@example.com phone 0912345678 cccd 079099001234",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": None,
        },
        row_count=12500,
        freshness={
            "max_event_time": "2026-12-23T00:00:00Z",
            "profiled_at": "2026-12-25T02:00:00Z",
            "lag_hours": 50.0,
            "sla_hours": 24.0,
            "is_stale": True,
        },
    )
    Draft202012Validator(schema).validate(profile)
    assert profile["row_count"] == 12500
    assert profile["freshness"]["is_stale"] is True
    assert profile["output_intent"]["pii_scan_status"] == "redacted_clean"
    assert "test.user@example.com" not in profile["output_intent"]["business_goal"]
    assert "0912345678" not in profile["output_intent"]["business_goal"]
    assert "079099001234" not in profile["output_intent"]["business_goal"]
    assert "[REDACTED_EMAIL]" in profile["output_intent"]["business_goal"]
    assert "[REDACTED_VN_PHONE]" in profile["output_intent"]["business_goal"]
    assert "[REDACTED_VN_CCCD]" in profile["output_intent"]["business_goal"]

    col_names = {c["name"] for c in profile["columns"]}
    assert "customer_email" not in col_names
    assert "so_dien_thoai" not in col_names
    rev_col = next(c for c in profile["columns"] if c["name"] == "net_revenue_vnd")
    assert set(rev_col.keys()) == {"name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"}
    assert check_column_metadata(profile["columns"]) == []

    # Direct unredacted canary payload MUST fail assert_zero_pii_payload
    raw_canary_payload = {
        "schema_version": "1.1.0",
        "dataset_id": "v_biz_orders_daily_no_pii",
        "rls_tenant_column": "tenant_id",
        "source_view_mode": "curated_no_pii_view",
        "row_count": 10,
        "freshness": {
            "max_event_time": "2026-12-25T01:00:00Z",
            "profiled_at": "2026-12-25T02:00:00Z",
            "lag_hours": 1.0,
            "sla_hours": 24.0,
            "is_stale": False,
        },
        "output_intent": {
            "dashboard_layer": "business_kpis",
            "business_goal": "Canary leak: test.user@example.com 0912345678 079099001234",
            "target_kpis": ["orders"],
            "pii_scan_status": "passed_clean",
        },
        "columns": [
            {
                "name": "orders",
                "dtype": "integer",
                "null_pct": 0.0,
                "distinct_count": 10,
                "is_pii_dropped": False,
            }
        ],
    }
    hits = set(detect_pii_canary_in_payload(raw_canary_payload))
    assert hits == {"EMAIL", "VN_PHONE", "VN_CCCD"}
    with pytest.raises(ValueError, match="canary"):
        assert_zero_pii_payload(raw_canary_payload)

    redacted, labels = scan_and_redact_outbound_payload(raw_canary_payload)
    assert set(labels) == {"EMAIL", "VN_PHONE", "VN_CCCD"}
    assert redacted["output_intent"]["pii_scan_status"] == "redacted_clean"
    assert_zero_pii_payload(redacted)
