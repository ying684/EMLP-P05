"""Superset webhook drift detection & 2-mode lifecycle refresh (onboarding / incremental_auto_refresh)."""

from __future__ import annotations

from typing import Any

from backend.superset_adapter.position_grid import (
    compute_schema_snapshot_hash,
    compute_spec_digest,
)

ALLOWED_LIFECYCLE_MODES = frozenset({"onboarding", "incremental_auto_refresh"})


def detect_dashboard_drift(
    dashboard_spec: dict[str, Any],
    remote_spec_digest: str,
) -> dict[str, object]:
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
    """Evaluate EMLP-P05 v3 2-mode lifecycle policy without leaking PII or secrets.

    - onboarding: auto-build 2 Tech layers (feature_store, model_prod) + propose Business KPIs draft for Step 3 approval.
    - incremental_auto_refresh: auto-refresh 2 Tech layers + reuse Approved Business KPIs Spec by approved_spec_hash;
      only trigger fallback & propose a new draft when Schema Drift breaks a column in column_snapshot.
    """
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

    prior_snapshot = publish_spec.get("column_snapshot", [])
    prior_map = {str(col["name"]): str(col["dtype"]) for col in prior_snapshot}
    current_map = {str(col["name"]): str(col["dtype"]) for col in current_columns}

    broken_columns = sorted(
        name
        for name, dtype in prior_map.items()
        if name not in current_map or current_map[name] != dtype
    )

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
        "business_kpis_action": (
            "REUSE_APPROVED_SPEC" if spec_hash_match else "REVALIDATE_APPROVED_SPEC"
        ),
        "fallback_triggered": False,
        "broken_columns": [],
        "approved_spec_hash": actual_spec_hash,
        "schema_snapshot_hash": compute_schema_snapshot_hash(current_columns),
        "spec_hash_match": spec_hash_match,
    }
