"""Schema Drift Steps A-D Workflow: Snapshot, Refresh, Issue #24136 Restore, RLS Block & Gate 5 Fallback."""

from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import Any, Callable

from backend.api.state_store import ApprovedDashboardRecord, WizardStateStore
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, TEMPORAL_DTYPES
from backend.decision_engine.gate5_fallback import build_safe_fallback_dashboard_spec
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.drift_columns import (
    detect_filterable_groupby_resets,
    diff_active_schema_drift,
    normalize_superset_columns,
)
from backend.superset_adapter.publisher import publish_dashboard_to_superset


def _build_surviving_profile(record: ApprovedDashboardRecord, current_snapshot: list[dict[str, str]], stored: dict[str, Any] | None) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prior = {str(c["name"]): c for c in (stored or {}).get("columns", [])}
    cols = [
        {
            "name": str(c["name"]), "dtype": str(c["dtype"]),
            "null_pct": float((prior.get(str(c["name"])) or {}).get("null_pct", 0.0)),
            "distinct_count": int((prior.get(str(c["name"])) or {}).get("distinct_count", 10)),
            "is_pii_dropped": False,
        }
        for c in current_snapshot
    ]
    names = {c["name"] for c in cols}
    temporals = [c["name"] for c in cols if c["dtype"] in TEMPORAL_DTYPES]
    st_int = (stored or {}).get("output_intent") or {}
    kpis = [str(k) for k in st_int.get("target_kpis", []) if str(k) in names] or [cols[0]["name"]]
    tcol = st_int.get("time_column") if st_int.get("time_column") in temporals else (temporals[0] if temporals else None)
    fresh = (stored or {}).get("freshness") or {"max_event_time": now_iso, "profiled_at": now_iso, "lag_hours": 0.0, "sla_hours": 24.0, "is_stale": bool(record.freshness_warning)}
    return {
        "schema_version": "1.1.0", "dataset_id": record.dataset_id, "rls_tenant_column": record.rls_tenant_column,
        "source_view_mode": "curated_no_pii_view", "row_count": int((stored or {}).get("row_count", 1)),
        "freshness": dict(fresh), "columns": cols,
        "output_intent": {
            "dashboard_layer": record.dashboard_layer, "target_kpis": kpis, "time_column": tcol,
            "business_goal": str(st_int.get("business_goal") or f"Safe recovery for {record.dataset_id}")[:240],
            "pii_scan_status": str(st_int.get("pii_scan_status") or "passed_clean"),
        },
    }


def _lookup_record(store: WizardStateStore, *, dataset_id: str | None = None, dataset_pk: int | None = None, embedded_uuid: str | None = None) -> ApprovedDashboardRecord:
    rec = (
        (store.get_approved_by_uuid(embedded_uuid) if embedded_uuid else None)
        or (store.get_approved_by_dataset(dataset_id) if dataset_id else None)
        or (store.get_approved_by_dataset_pk(dataset_pk) if dataset_pk is not None else None)
    )
    if rec is None:
        raise LookupError(f"No approved dashboard found for dataset_id={dataset_id!r}, dataset_pk={dataset_pk!r}")
    return rec


def run_schema_drift_workflow(
    *,
    state_store: WizardStateStore,
    superset_client: SupersetClient,
    dataset_id: str | None = None,
    dataset_pk: int | None = None,
    embedded_uuid: str | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    allowed_domains: list[str] | None = None,
    publish_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute Steps A (snapshot) -> B (refresh) -> C (Issue #24136 2-way restore) -> D (RLS block / Gate 5 fallback)."""
    record = _lookup_record(state_store, dataset_id=dataset_id, dataset_pk=dataset_pk, embedded_uuid=embedded_uuid)
    target_pk = int(record.dataset_pk)
    _, pre_flags = normalize_superset_columns(superset_client.get_dataset(target_pk))
    refresh_resp = superset_client.refresh_dataset(target_pk)

    post_dataset = superset_client.get_dataset(target_pk)
    restored_cols, put_columns = detect_filterable_groupby_resets(pre_flags, post_dataset)
    if restored_cols:
        superset_client.update_dataset_columns(target_pk, put_columns)
        state_store.record_drift_event(
            dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid,
            event_type="filterable_restored", details={"restored_columns": restored_cols},
        )
    current_snapshot, _ = normalize_superset_columns(post_dataset)
    diff = diff_active_schema_drift(record.approved_spec, record.column_snapshot, current_snapshot, rls_tenant_column=record.rls_tenant_column)

    if not diff["breaking"]:
        updated = state_store.update_approved_schema_snapshot(record.embedded_uuid, column_snapshot=current_snapshot, schema_snapshot_hash=diff["schema_snapshot_hash"])
        evt = state_store.record_drift_event(
            dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid, event_type="non_breaking_drift",
            details={"added_columns": diff["added_columns"], "removed_unused_columns": diff["removed_unused_columns"], "schema_snapshot_hash": diff["schema_snapshot_hash"], "filterable_groupby_restored": restored_cols},
        )
        return {
            "status": "ok", "drift_type": "non_breaking", "dataset_id": record.dataset_id, "dataset_pk": target_pk,
            "refresh_called": True, "refresh_response": refresh_resp, "filterable_groupby_restored": restored_cols,
            "broken_columns": [], "fallback_triggered": False, "approved_spec_hash": updated.approved_spec_hash,
            "schema_snapshot_hash": updated.schema_snapshot_hash, "proposed_draft_id": None, "audit_event_id": evt["event_id"],
        }

    broken_cols = list(diff["broken_columns"])
    if record.rls_tenant_column in broken_cols:
        state_store.update_approved_status(record.embedded_uuid, "stale")
        evt = state_store.record_drift_event(
            dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid,
            event_type="rls_column_broken_blocked", broken_columns=broken_cols,
            details={"rls_tenant_column": record.rls_tenant_column, "filterable_groupby_restored": restored_cols},
        )
        return {
            "status": "blocked", "drift_type": "breaking_rls", "rls_blocked": True,
            "warning": f"RLS column '{record.rls_tenant_column}' broken; fallback publish blocked.",
            "dataset_id": record.dataset_id, "dataset_pk": target_pk, "refresh_called": True,
            "refresh_response": refresh_resp, "filterable_groupby_restored": restored_cols,
            "broken_columns": broken_cols, "fallback_triggered": False, "proposed_draft_id": None, "audit_event_id": evt["event_id"],
        }

    surviving_profile = _build_surviving_profile(record, current_snapshot, state_store.get_data_profile(record.dataset_id))
    fallback_spec = build_safe_fallback_dashboard_spec(
        surviving_profile, title=f"Safe Fallback ({record.dataset_id}) - Broken: {', '.join(broken_cols)}"[:240], allowed_views=allowed_views
    )
    domains = allowed_domains or list(record.publish_spec.get("allowed_domains") or ["https://app.emlp.example.com"])
    fb_slug = f"{record.publish_spec['dashboard_slug'][:96]}_fb_{int(time.time())}".lower()
    fb_published = (publish_fn or publish_dashboard_to_superset)(
        superset_client, fallback_spec, column_snapshot=current_snapshot, allowed_domains=domains,
        rls_tenant_column=record.rls_tenant_column, slug_override=fb_slug,
    )
    fb_record = state_store.save_approved_record(
        approved_spec=fallback_spec, publish_spec=fb_published["publish_spec"], status="fallback_active",
        freshness_warning=bool(surviving_profile["freshness"]["is_stale"]),
    )
    state_store.update_approved_status(record.embedded_uuid, "stale")
    proposed = state_store.save_draft(
        dataset_id=record.dataset_id, dashboard_layer=record.dashboard_layer, dashboard_spec=fallback_spec,
        data_profile=surviving_profile, gates_report={"gate5_fallback": True, "drift_warning": True, "broken_columns": broken_cols},
        freshness_warning=bool(surviving_profile["freshness"]["is_stale"]), source_reason="schema_drift_redraft", status="pending_approval",
    )
    evt = state_store.record_drift_event(
        dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid,
        event_type="breaking_drift_fallback", broken_columns=broken_cols,
        details={"warning": f"Breaking schema drift: {', '.join(broken_cols)}", "fallback_dashboard_id": fb_record.dashboard_id, "fallback_embedded_uuid": fb_record.embedded_uuid, "proposed_draft_id": proposed["draft_id"], "filterable_groupby_restored": restored_cols},
    )
    return {
        "status": "ok", "drift_type": "breaking", "warning": f"Breaking schema drift detected on columns: {', '.join(broken_cols)}",
        "dataset_id": record.dataset_id, "dataset_pk": target_pk, "refresh_called": True, "refresh_response": refresh_resp,
        "filterable_groupby_restored": restored_cols, "broken_columns": broken_cols, "fallback_triggered": True,
        "fallback_spec": fallback_spec, "fallback_publish": fb_published, "proposed_draft_id": proposed["draft_id"],
        "proposed_draft_status": proposed["status"], "audit_event_id": evt["event_id"],
    }
