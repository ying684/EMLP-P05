"""Phase 0 stub: Zero-PII dataset profiler enforcing gate_zero_pii."""

from __future__ import annotations

from backend.verifier.intent_schema import validate_output_intent

FORBIDDEN_TOP_KEYS = frozenset({"sample_values", "raw_rows", "pii_samples"})
STRING_LIKE_DTYPES = frozenset({"string", "categorical"})


def assert_zero_pii_payload(profile_payload: dict[str, object]) -> None:
    """Reject any DataProfile payload containing sample_values or string min/max."""
    leaked_top = FORBIDDEN_TOP_KEYS.intersection(profile_payload.keys())
    if leaked_top:
        raise ValueError(f"Zero-PII gate violation: forbidden top-level keys {sorted(leaked_top)}")

    columns = profile_payload.get("columns")
    if not isinstance(columns, list) or not columns:
        raise ValueError("DataProfile must include a non-empty columns list")

    for col in columns:
        if not isinstance(col, dict):
            raise ValueError("Each column profile entry must be a mapping")
        if "sample_values" in col:
            raise ValueError(f"Zero-PII gate violation: sample_values present on column {col.get('name')!r}")
        if col.get("dtype") in STRING_LIKE_DTYPES and ("min" in col or "max" in col):
            raise ValueError(
                f"Zero-PII gate violation: min/max forbidden on string column {col.get('name')!r}"
            )


def strip_pii_and_profile(
    dataset_id: str,
    raw_columns: list[dict[str, object]],
    output_intent: dict[str, object],
) -> dict[str, object]:
    """Emit a metadata-only DataProfile stripped of sample_values and string min/max."""
    intent = validate_output_intent(output_intent)
    safe_columns: list[dict[str, object]] = []
    for raw in raw_columns:
        dtype = str(raw["dtype"])
        entry: dict[str, object] = {
            "name": str(raw["name"]),
            "dtype": dtype,
            "null_pct": float(raw["null_pct"]),
            "distinct_count": int(raw["distinct_count"]),
        }
        if dtype not in STRING_LIKE_DTYPES:
            for stat_key in ("min", "max", "mean"):
                if stat_key in raw and isinstance(raw[stat_key], (int, float)):
                    entry[stat_key] = raw[stat_key]
        safe_columns.append(entry)

    payload: dict[str, object] = {
        "schema_version": "1.0.0",
        "dataset_id": dataset_id,
        "row_count": int(sum(int(c.get("distinct_count", 0)) for c in safe_columns)),
        "output_intent": {
            "dashboard_layer": intent.dashboard_layer,
            "business_goal": intent.business_goal,
            "target_kpis": list(intent.target_kpis),
            "time_column": intent.time_column,
        },
        "columns": safe_columns,
    }
    assert_zero_pii_payload(payload)
    return payload
