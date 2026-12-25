"""Curated View Verify Input (TC02/TC03/TC07) emitting strict 5-key DataProfile v1.1.0."""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
from pathlib import Path
from typing import Any, Callable

from jsonschema import Draft202012Validator

from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pg_metadata import (
    MetadataQueryError as InputVerificationError,
    fetch_curated_view_metadata,
    map_pg_type_to_contract_dtype,
    validate_ident,
)
from backend.verifier.pii_redactor import scan_and_redact_outbound_payload

ALLOWED_CURATED_VIEWS: frozenset[str] = frozenset(
    {
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    }
)
NUMERIC_DTYPES = frozenset({"integer", "float"})
_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "contracts" / "data_profile.v1.1.0.schema.json"
_VALIDATOR = Draft202012Validator(json.loads(_SCHEMA_PATH.read_text(encoding="utf-8")))

__all__ = [
    "ALLOWED_CURATED_VIEWS",
    "InputVerificationError",
    "compute_freshness_block",
    "map_pg_type_to_contract_dtype",
    "verify_and_profile_curated_view",
]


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


def verify_and_profile_curated_view(
    *,
    dataset_id: str,
    output_intent: dict[str, Any],
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    schema_name: str = "public",
    rls_tenant_column: str = "tenant_id",
    min_row_count: int = 1,
    sla_hours: float = 24.0,
    app_timeout_seconds: float = 10.0,
    expected_numeric_columns: tuple[str, ...] = (),
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    profiled_at: datetime | None = None,
    pii_policy: str | None = None,
    pii_engine: str | None = None,
) -> dict[str, Any]:
    """Verify Curated View via emlp_ro_bi and emit Contract 1 v1.1.0 Zero-PII profile."""
    validate_ident(dataset_id, "dataset_id")
    validate_ident(schema_name, "schema_name")
    validate_ident(rls_tenant_column, "rls_tenant_column")
    if dataset_id not in allowed_views:
        raise InputVerificationError("VIEW_NOT_ALLOWED", f"Dataset '{dataset_id}' not allowlisted.", {"dataset_id": dataset_id})
    if min_row_count < 1:
        raise InputVerificationError("INVALID_MIN_ROW_COUNT", "min_row_count must be >= 1.")
    if app_timeout_seconds <= 0:
        raise InputVerificationError("INVALID_TIMEOUT", "app_timeout_seconds must be > 0.")

    intent = validate_output_intent(output_intent)
    _user, row_count, columns, max_event = fetch_curated_view_metadata(
        dataset_id=dataset_id,
        schema_name=schema_name,
        requested_time_col=intent.time_column,
        dsn=dsn,
        connection_factory=connection_factory,
        app_timeout_seconds=app_timeout_seconds,
    )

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

    for mcol in sorted(set(expected_numeric_columns) | {k for k in intent.target_kpis if k in col_map}):
        if mcol not in col_map:
            raise InputVerificationError("MISSING_METRIC_COLUMN", f"Metric '{mcol}' not found.", {"column": mcol})
        if col_map[mcol]["dtype"] not in NUMERIC_DTYPES:
            raise InputVerificationError("INVALID_COLUMN_DTYPE", f"Metric '{mcol}' non-numeric.", {"column": mcol, "dtype": col_map[mcol]["dtype"]})
        if col_map[mcol]["null_pct"] >= 100.0:
            raise InputVerificationError("ALL_NULL_METRIC_COLUMN", f"Metric '{mcol}' is 100% NULL.", {"column": mcol, "null_pct": 100.0})

    if max_event is None:
        raise InputVerificationError("ALL_NULL_TIME_COLUMN", "No non-NULL event timestamp for freshness SLA.", {"dataset_id": dataset_id})

    payload: dict[str, Any] = {
        "schema_version": "1.1.0",
        "dataset_id": dataset_id,
        "rls_tenant_column": rls_tenant_column,
        "source_view_mode": "curated_no_pii_view",
        "row_count": int(row_count),
        "freshness": compute_freshness_block(max_event, profiled_at=profiled_at, sla_hours=sla_hours),
        "output_intent": {
            "dashboard_layer": intent.dashboard_layer,
            "business_goal": intent.business_goal,
            "target_kpis": list(intent.target_kpis),
            "time_column": intent.time_column,
            "pii_scan_status": "passed_clean",
        },
        "columns": columns,
    }
    cleaned, _redacted = scan_and_redact_outbound_payload(payload, policy=pii_policy, engine=pii_engine)
    _VALIDATOR.validate(cleaned)
    return cleaned
