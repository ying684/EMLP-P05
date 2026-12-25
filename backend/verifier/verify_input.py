"""Curated View Verify Input (TC02/TC03/TC07) emitting strict 5-key DataProfile v1.1.0."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from backend.verifier.freshness import (
    ALLOWED_CURATED_VIEWS,
    NUMERIC_DTYPES,
    _VALIDATOR,
    _to_utc,
    compute_freshness_block,
    validate_contract1_profile,
    validate_dataset_stats,
    validate_verify_inputs,
)
from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pg_metadata import (
    MetadataQueryError as InputVerificationError,
    fetch_curated_view_metadata,
    map_pg_type_to_contract_dtype,
)
from backend.verifier.pii_redactor import scan_and_redact_outbound_payload

__all__ = [
    "ALLOWED_CURATED_VIEWS",
    "NUMERIC_DTYPES",
    "InputVerificationError",
    "_VALIDATOR",
    "_to_utc",
    "compute_freshness_block",
    "map_pg_type_to_contract_dtype",
    "verify_and_profile_curated_view",
]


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
    validate_verify_inputs(
        dataset_id=dataset_id, schema_name=schema_name, rls_tenant_column=rls_tenant_column,
        allowed_views=allowed_views, min_row_count=min_row_count, app_timeout_seconds=app_timeout_seconds,
    )
    intent = validate_output_intent(output_intent)
    _user, row_count, columns, max_event = fetch_curated_view_metadata(
        dataset_id=dataset_id, schema_name=schema_name, requested_time_col=intent.time_column,
        dsn=dsn, connection_factory=connection_factory, app_timeout_seconds=app_timeout_seconds,
    )
    col_names = {c["name"] for c in columns}
    verified_max_event = validate_dataset_stats(
        dataset_id=dataset_id, row_count=row_count, min_row_count=min_row_count,
        rls_tenant_column=rls_tenant_column, columns=columns,
        metric_columns=set(expected_numeric_columns) | {k for k in intent.target_kpis if k in col_names},
        max_event=max_event,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.1.0",
        "dataset_id": dataset_id,
        "rls_tenant_column": rls_tenant_column,
        "source_view_mode": "curated_no_pii_view",
        "row_count": int(row_count),
        "freshness": compute_freshness_block(verified_max_event, profiled_at=profiled_at, sla_hours=sla_hours),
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
    validate_contract1_profile(cleaned)
    return cleaned
