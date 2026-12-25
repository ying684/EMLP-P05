"""Freshness SLA computation, allowlisted Curated Views, input guards, and Contract 1 builder."""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from backend.verifier.pg_metadata import MetadataQueryError as InputVerificationError, validate_ident

ALLOWED_CURATED_VIEWS: frozenset[str] = frozenset(
    {
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    }
)
NUMERIC_DTYPES: frozenset[str] = frozenset({"integer", "float"})
_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "contracts" / "data_profile.v1.1.0.schema.json"
_VALIDATOR = Draft202012Validator(json.loads(_SCHEMA_PATH.read_text(encoding="utf-8")))


def _to_utc(val: datetime | date) -> datetime:
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc) if val.tzinfo else val.replace(tzinfo=timezone.utc)
    return datetime(val.year, val.month, val.day, tzinfo=timezone.utc)


def compute_freshness_block(
    max_event_time: datetime | date,
    *,
    profiled_at: datetime | None = None,
    sla_hours: float = 24.0,
) -> dict[str, Any]:
    """Compute exact Contract 1 freshness block for TC03 SLA verification."""
    if sla_hours <= 0:
        raise InputVerificationError("INVALID_SLA", "sla_hours must be > 0.")
    now_utc = _to_utc(profiled_at or datetime.now(timezone.utc))
    max_utc = _to_utc(max_event_time)
    lag = round(max(0.0, (now_utc - max_utc).total_seconds() / 3600.0), 4)
    return {
        "max_event_time": max_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "profiled_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lag_hours": lag,
        "sla_hours": float(sla_hours),
        "is_stale": lag > float(sla_hours),
    }


def validate_verify_inputs(
    *,
    dataset_id: str,
    schema_name: str,
    rls_tenant_column: str,
    allowed_views: frozenset[str],
    min_row_count: int,
    app_timeout_seconds: float,
) -> None:
    validate_ident(dataset_id, "dataset_id")
    validate_ident(schema_name, "schema_name")
    validate_ident(rls_tenant_column, "rls_tenant_column")
    if dataset_id not in allowed_views:
        raise InputVerificationError("VIEW_NOT_ALLOWED", f"Dataset '{dataset_id}' not allowlisted.", {"dataset_id": dataset_id})
    if min_row_count < 1:
        raise InputVerificationError("INVALID_MIN_ROW_COUNT", "min_row_count must be >= 1.")
    if app_timeout_seconds <= 0:
        raise InputVerificationError("INVALID_TIMEOUT", "app_timeout_seconds must be > 0.")


def validate_dataset_stats(
    *,
    dataset_id: str,
    row_count: int,
    min_row_count: int,
    rls_tenant_column: str,
    columns: list[dict[str, Any]],
    metric_columns: set[str],
    max_event: datetime | date | None,
) -> datetime | date:
    if row_count == 0:
        raise InputVerificationError("EMPTY_DATASET", f"Dataset '{dataset_id}' has 0 rows.", {"dataset_id": dataset_id, "row_count": 0})
    if row_count < min_row_count:
        raise InputVerificationError(
            "INSUFFICIENT_ROWS",
            f"Dataset '{dataset_id}' has {row_count} rows (< min {min_row_count}).",
            {"dataset_id": dataset_id, "row_count": row_count, "min_row_count": min_row_count},
        )
    col_map = {c["name"]: c for c in columns}
    if rls_tenant_column not in col_map:
        raise InputVerificationError("MISSING_RLS_COLUMN", f"Missing RLS column '{rls_tenant_column}'.", {"rls_tenant_column": rls_tenant_column})
    for mcol in sorted(metric_columns):
        if mcol not in col_map:
            raise InputVerificationError("MISSING_METRIC_COLUMN", f"Metric '{mcol}' not found.", {"column": mcol})
        if col_map[mcol]["dtype"] not in NUMERIC_DTYPES:
            raise InputVerificationError("INVALID_COLUMN_DTYPE", f"Metric '{mcol}' non-numeric.", {"column": mcol, "dtype": col_map[mcol]["dtype"]})
        if col_map[mcol]["null_pct"] >= 100.0:
            raise InputVerificationError("ALL_NULL_METRIC_COLUMN", f"Metric '{mcol}' is 100% NULL.", {"column": mcol, "null_pct": 100.0})
    if max_event is None:
        raise InputVerificationError("ALL_NULL_TIME_COLUMN", "No non-NULL event timestamp for freshness SLA.", {"dataset_id": dataset_id})
    return max_event


def validate_contract1_profile(payload: dict[str, Any]) -> None:
    """Validate emitted Zero-PII DataProfile against Contract 1 v1.1.0 schema."""
    _VALIDATOR.validate(payload)


__all__ = [
    "ALLOWED_CURATED_VIEWS",
    "NUMERIC_DTYPES",
    "_VALIDATOR",
    "_to_utc",
    "compute_freshness_block",
    "validate_contract1_profile",
    "validate_dataset_stats",
    "validate_verify_inputs",
]
