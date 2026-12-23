"""TC01-TC03 Verification Suite: Zero-PII DataProfile, OutputIntent, and Metadata Checks."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
from jsonschema import Draft202012Validator
import pytest

from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pandera_checks import check_column_metadata
from backend.verifier.profiler import assert_zero_pii_payload, strip_pii_and_profile

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_json(rel_path: str) -> dict:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def test_tc01_data_profile_schema_and_zero_pii_enforcement() -> None:
    """TC01: Valid sample passes; sample_values and string min/max are rejected."""
    schema = _load_json("contracts/data_profile.schema.json")
    sample = _load_json("contracts/examples/data_profile_sample.json")
    validator = Draft202012Validator(schema)

    validator.validate(sample)
    assert_zero_pii_payload(sample)

    with_samples = copy.deepcopy(sample)
    with_samples["columns"][0]["sample_values"] = ["alice@example.com"]
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(with_samples)
    with pytest.raises(ValueError, match="sample_values"):
        assert_zero_pii_payload(with_samples)

    with_string_minmax = copy.deepcopy(sample)
    for col in with_string_minmax["columns"]:
        if col["dtype"] == "string":
            col["min"] = "alice"
            col["max"] = "zoe"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(with_string_minmax)
    with pytest.raises(ValueError, match="min/max"):
        assert_zero_pii_payload(with_string_minmax)


def test_tc02_output_intent_covers_three_dashboard_layers() -> None:
    """TC02: OutputIntent accepts feature_store, model_prod, business_kpis and rejects others."""
    for layer in ("feature_store", "model_prod", "business_kpis"):
        intent = validate_output_intent(
            {
                "dashboard_layer": layer,
                "business_goal": f"Monitor {layer} metrics",
                "target_kpis": ["kpi_primary"],
                "time_column": "event_date",
            }
        )
        assert intent.dashboard_layer == layer

    with pytest.raises(ValueError, match="dashboard_layer"):
        validate_output_intent(
            {
                "dashboard_layer": "raw_sql_lab",
                "business_goal": "Invalid layer",
                "target_kpis": ["kpi_primary"],
            }
        )


def test_tc03_pandera_checks_and_strip_pii_profiler() -> None:
    """TC03: Metadata checks validate bounds and strip_pii_and_profile drops unsafe fields."""
    schema = _load_json("contracts/data_profile.schema.json")
    raw_cols = [
        {
            "name": "customer_name",
            "dtype": "string",
            "null_pct": 0.0,
            "distinct_count": 500,
            "sample_values": ["Alice", "Bob"],
            "min": "Aaron",
            "max": "Zoe",
        },
        {
            "name": "revenue_usd",
            "dtype": "float",
            "null_pct": 1.2,
            "distinct_count": 480,
            "min": 10.0,
            "max": 9999.5,
            "mean": 250.4,
        },
    ]
    profile = strip_pii_and_profile(
        dataset_id="biz_kpi_orders",
        raw_columns=raw_cols,
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "Track revenue by region",
            "target_kpis": ["revenue_usd"],
            "time_column": None,
        },
    )
    Draft202012Validator(schema).validate(profile)
    assert check_column_metadata(profile["columns"]) == []

    bad_errors = check_column_metadata(
        [
            {
                "name": "bad_col",
                "dtype": "string",
                "null_pct": 150.0,
                "distinct_count": -1,
                "sample_values": ["leak"],
            }
        ]
    )
    assert len(bad_errors) == 3
