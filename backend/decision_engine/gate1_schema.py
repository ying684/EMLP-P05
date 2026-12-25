"""Gate 1: Contract 2 v1.1.0 schema, Contract 1 column/dtype semantics & anti-Jinja/sqlExpression gate."""

from __future__ import annotations

from typing import Any

from backend.decision_engine.gate1_validators import (
    ALLOWED_CURATED_VIEWS,
    JINJA_TOKEN_PATTERN,
    NUMERIC_DTYPES,
    SAFE_AGGREGATES,
    SAFE_VIZ_TYPES,
    TEMPORAL_DTYPES,
    GuardrailError,
    _C1_VALIDATOR,
    _C2_VALIDATOR,
    _fmt_path,
    reject_jinja_and_raw_sql_expr,
    validate_chart_semantics,
    validate_contract2_schema,
    validate_data_profile_v110,
)

__all__ = [
    "ALLOWED_CURATED_VIEWS",
    "JINJA_TOKEN_PATTERN",
    "NUMERIC_DTYPES",
    "SAFE_AGGREGATES",
    "SAFE_VIZ_TYPES",
    "TEMPORAL_DTYPES",
    "GuardrailError",
    "_C1_VALIDATOR",
    "_C2_VALIDATOR",
    "_fmt_path",
    "reject_jinja_and_raw_sql_expr",
    "validate_data_profile_v110",
    "validate_gate1_dashboard_spec",
]


def validate_gate1_dashboard_spec(
    dashboard_spec: dict[str, Any],
    data_profile: dict[str, Any] | None = None,
    *,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
) -> dict[str, Any]:
    reject_jinja_and_raw_sql_expr(dashboard_spec)
    validate_contract2_schema(dashboard_spec)

    dataset_id = str(dashboard_spec.get("dataset_id", ""))
    if dataset_id not in allowed_views:
        raise GuardrailError(
            1, "DATASET_NOT_ALLOWLISTED", f"Gate 1: dataset_id {dataset_id!r} not in allowlist", {"dataset_id": dataset_id}
        )

    if data_profile is None:
        return {"gate": 1, "passed": True, "dataset_id": dataset_id, "columns_checked": False}

    validate_data_profile_v110(data_profile)
    profile_ds = str(data_profile.get("dataset_id", ""))
    if profile_ds != dataset_id:
        raise GuardrailError(1, "DATASET_MISMATCH", f"Gate 1: spec dataset_id {dataset_id!r} != {profile_ds!r}")

    col_types = {str(c["name"]): str(c["dtype"]) for c in data_profile.get("columns", [])}
    for chart in dashboard_spec.get("charts", []):
        validate_chart_semantics(chart, col_types)

    return {"gate": 1, "passed": True, "dataset_id": dataset_id, "columns_checked": True}
