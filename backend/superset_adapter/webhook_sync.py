"""Phase 0 stub: Superset webhook & DashboardSpec drift detection."""

from __future__ import annotations

from typing import Any

from backend.superset_adapter.compiler import compute_spec_digest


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
