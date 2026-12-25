"""Superset webhook drift detection & 2-mode lifecycle refresh facade."""

from __future__ import annotations

from typing import Any

from backend.superset_adapter.drift_columns import (
    WEBHOOK_SIGNATURE_HEADER,
    compute_webhook_hmac_signature,
    detect_filterable_groupby_resets,
    diff_active_schema_drift,
    extract_spec_used_columns,
    map_sql_type_to_contract_dtype,
    normalize_superset_columns,
    verify_webhook_hmac_signature,
)
from backend.superset_adapter.position_grid import (
    compute_schema_snapshot_hash,
    compute_spec_digest,
)

ALLOWED_LIFECYCLE_MODES = frozenset({"onboarding", "incremental_auto_refresh"})

__all__ = [
    "ALLOWED_LIFECYCLE_MODES",
    "WEBHOOK_SIGNATURE_HEADER",
    "compute_webhook_hmac_signature",
    "detect_dashboard_drift",
    "detect_filterable_groupby_resets",
    "diff_active_schema_drift",
    "evaluate_lifecycle_refresh",
    "extract_spec_used_columns",
    "map_sql_type_to_contract_dtype",
    "normalize_superset_columns",
    "verify_webhook_hmac_signature",
]


def detect_dashboard_drift(dashboard_spec: dict[str, Any], remote_spec_digest: str) -> dict[str, object]:
    """Compare local canonical DashboardSpec digest against Superset remote digest."""
    expected_digest = compute_spec_digest(dashboard_spec)
    drifted = expected_digest != remote_spec_digest.strip()
    return {
        "dashboard_id": str(dashboard_spec.get("dashboard_id", "")),
        "expected_digest": expected_digest,
        "remote_digest": remote_spec_digest.strip(),
        "drift_detected": drifted,
        "status": "DRIFT_DETECTED" if drifted else "SYNCED",
    }


def evaluate_lifecycle_refresh(
    mode: str,
    publish_spec: dict[str, Any],
    current_columns: list[dict[str, str]],
    approved_spec: dict[str, Any],
) -> dict[str, object]:
    """Evaluate EMLP-P05 v3 2-mode lifecycle policy without leaking PII or secrets."""
    if mode not in ALLOWED_LIFECYCLE_MODES:
        raise ValueError(f"Unsupported lifecycle mode: {mode!r}")
    if mode == "onboarding":
        return {
            "mode": "onboarding",
            "tech_layers_action": "AUTO_BUILD_TECH_LAYERS",
            "business_kpis_action": "PROPOSE_DRAFT_FOR_STEP3_APPROVAL",
            "fallback_triggered": False,
            "broken_columns": [],
            "approved_spec_hash": compute_spec_digest(approved_spec),
        }

    expected_spec_hash = str(publish_spec.get("approved_spec_hash", ""))
    actual_spec_hash = compute_spec_digest(approved_spec)
    spec_hash_match = actual_spec_hash == expected_spec_hash
    prior_map = {str(col["name"]): str(col["dtype"]) for col in publish_spec.get("column_snapshot", [])}
    current_map = {str(col["name"]): str(col["dtype"]) for col in current_columns}
    broken_columns = sorted(n for n, dt in prior_map.items() if n not in current_map or current_map[n] != dt)
    if broken_columns:
        return {
            "mode": "incremental_auto_refresh",
            "tech_layers_action": "AUTO_REFRESH_TECH_LAYERS",
            "business_kpis_action": "TRIGGER_FALLBACK_AND_PROPOSE_NEW_DRAFT",
            "fallback_triggered": True,
            "broken_columns": broken_columns,
            "approved_spec_hash": actual_spec_hash,
            "schema_snapshot_hash": compute_schema_snapshot_hash(current_columns),
            "spec_hash_match": spec_hash_match,
        }
    return {
        "mode": "incremental_auto_refresh",
        "tech_layers_action": "AUTO_REFRESH_TECH_LAYERS",
        "business_kpis_action": "REUSE_APPROVED_SPEC" if spec_hash_match else "REVALIDATE_APPROVED_SPEC",
        "fallback_triggered": False,
        "broken_columns": [],
        "approved_spec_hash": actual_spec_hash,
        "schema_snapshot_hash": compute_schema_snapshot_hash(current_columns),
        "spec_hash_match": spec_hash_match,
    }
