"""Server-side Wizard State Store for pending_approval Drafts & ApprovedDashboardRecords."""

from __future__ import annotations

import json
from typing import Any
import uuid

from backend.api.state_db import (
    ALLOWED_DRAFT_STATUSES,
    ALLOWED_RECORD_STATUSES,
    ApprovedDashboardRecord,
    StateStoreBase,
    utc_now_iso,
)

__all__ = ["ALLOWED_DRAFT_STATUSES", "ALLOWED_RECORD_STATUSES", "ApprovedDashboardRecord", "WizardStateStore"]


class WizardStateStore(StateStoreBase):
    """High-level repository for Wizard drafts, ApprovedDashboardRecords (Contract 3) & publish_resolver."""

    def save_draft(
        self,
        *,
        dataset_id: str,
        dashboard_layer: str,
        dashboard_spec: dict[str, Any],
        data_profile: dict[str, Any],
        gates_report: dict[str, Any] | None = None,
        freshness_warning: bool = False,
        source_reason: str = "wizard_draft",
        status: str = "pending_approval",
        draft_id: str | None = None,
    ) -> dict[str, Any]:
        if status not in ALLOWED_DRAFT_STATUSES:
            raise ValueError(f"Unsupported draft status: {status!r}")
        did, now = draft_id or f"draft_{uuid.uuid4().hex[:16]}", utc_now_iso()
        self._exec(
            "INSERT INTO emlp_wizard_drafts (draft_id, dataset_id, dashboard_layer, status, dashboard_spec_json, "
            "data_profile_json, gates_report_json, freshness_warning, source_reason, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (draft_id) DO UPDATE SET status = excluded.status, "
            "dashboard_spec_json = excluded.dashboard_spec_json, data_profile_json = excluded.data_profile_json, "
            "gates_report_json = excluded.gates_report_json, freshness_warning = excluded.freshness_warning, updated_at = excluded.updated_at",
            (did, dataset_id, dashboard_layer, status, json.dumps(dashboard_spec, sort_keys=True), json.dumps(data_profile, sort_keys=True), json.dumps(gates_report or {}, sort_keys=True), int(bool(freshness_warning)), source_reason, now, now),
        )
        return self.get_draft(did) or {}

    def get_draft(self, draft_id: str) -> dict[str, Any] | None:
        row = self._exec("SELECT * FROM emlp_wizard_drafts WHERE draft_id = ?", (draft_id,), fetch="one")
        return self._row_to_draft(row) if row else None

    def list_drafts(self, *, dataset_id: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        if dataset_id is not None and status is not None:
            rows = self._exec("SELECT * FROM emlp_wizard_drafts WHERE dataset_id = ? AND status = ? ORDER BY created_at DESC", (dataset_id, status), fetch="all")
        elif dataset_id is not None:
            rows = self._exec("SELECT * FROM emlp_wizard_drafts WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,), fetch="all")
        elif status is not None:
            rows = self._exec("SELECT * FROM emlp_wizard_drafts WHERE status = ? ORDER BY created_at DESC", (status,), fetch="all")
        else:
            rows = self._exec("SELECT * FROM emlp_wizard_drafts ORDER BY created_at DESC", fetch="all")
        return [self._row_to_draft(r) for r in rows]

    def update_draft_status(self, draft_id: str, status: str) -> None:
        if status not in ALLOWED_DRAFT_STATUSES:
            raise ValueError(f"Unsupported draft status: {status!r}")
        self._exec("UPDATE emlp_wizard_drafts SET status = ?, updated_at = ? WHERE draft_id = ?", (status, utc_now_iso(), draft_id))

    def mark_pending_drafts_approved(self, dataset_id: str, dashboard_layer: str) -> None:
        self._exec(
            "UPDATE emlp_wizard_drafts SET status = 'approved', updated_at = ? WHERE dataset_id = ? AND dashboard_layer = ? AND status = 'pending_approval'",
            (utc_now_iso(), dataset_id, dashboard_layer),
        )

    def save_approved_record(
        self,
        *,
        approved_spec: dict[str, Any],
        publish_spec: dict[str, Any],
        status: str = "active",
        freshness_warning: bool | None = None,
        record_id: str | None = None,
    ) -> ApprovedDashboardRecord:
        if status not in ALLOWED_RECORD_STATUSES:
            raise ValueError(f"Unsupported record status: {status!r}")
        now = utc_now_iso()
        rec = ApprovedDashboardRecord(
            record_id=record_id or f"rec_{uuid.uuid4().hex[:16]}", dataset_id=str(publish_spec["dataset_id"]),
            dashboard_layer=str(publish_spec["dashboard_layer"]), dashboard_id=int(publish_spec["dashboard_id"]),
            embedded_uuid=str(publish_spec["embedded_uuid"]), dataset_pk=int(publish_spec["dataset_pk"]),
            rls_tenant_column=str(publish_spec["rls_tenant_column"]), approved_spec=dict(approved_spec),
            publish_spec=dict(publish_spec), status=status,
            freshness_warning=bool(approved_spec.get("freshness_warning", False) if freshness_warning is None else freshness_warning),
            created_at=now, updated_at=now,
        )
        self._exec(
            "INSERT INTO emlp_approved_dashboards (embedded_uuid, record_id, dataset_id, dashboard_layer, dashboard_id, "
            "dataset_pk, rls_tenant_column, approved_spec_json, publish_spec_json, status, freshness_warning, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (embedded_uuid) DO UPDATE SET dashboard_id = excluded.dashboard_id, "
            "dataset_pk = excluded.dataset_pk, rls_tenant_column = excluded.rls_tenant_column, approved_spec_json = excluded.approved_spec_json, "
            "publish_spec_json = excluded.publish_spec_json, status = excluded.status, freshness_warning = excluded.freshness_warning, updated_at = excluded.updated_at",
            (rec.embedded_uuid, rec.record_id, rec.dataset_id, rec.dashboard_layer, rec.dashboard_id, rec.dataset_pk, rec.rls_tenant_column, json.dumps(rec.approved_spec, sort_keys=True), json.dumps(rec.publish_spec, sort_keys=True), rec.status, int(rec.freshness_warning), rec.created_at, rec.updated_at),
        )
        return rec

    def get_approved_by_uuid(self, embedded_uuid: str) -> ApprovedDashboardRecord | None:
        row = self._exec("SELECT * FROM emlp_approved_dashboards WHERE embedded_uuid = ?", (embedded_uuid,), fetch="one")
        return self._row_to_approved(row) if row else None

    def get_approved_by_dataset(self, dataset_id: str, *, dashboard_layer: str | None = None) -> ApprovedDashboardRecord | None:
        row = (
            self._exec("SELECT * FROM emlp_approved_dashboards WHERE dataset_id = ? AND dashboard_layer = ? ORDER BY updated_at DESC LIMIT 1", (dataset_id, dashboard_layer), fetch="one")
            if dashboard_layer is not None
            else self._exec("SELECT * FROM emlp_approved_dashboards WHERE dataset_id = ? ORDER BY updated_at DESC LIMIT 1", (dataset_id,), fetch="one")
        )
        return self._row_to_approved(row) if row else None

    def get_approved_by_dataset_pk(self, dataset_pk: int) -> ApprovedDashboardRecord | None:
        row = self._exec("SELECT * FROM emlp_approved_dashboards WHERE dataset_pk = ? ORDER BY updated_at DESC LIMIT 1", (int(dataset_pk),), fetch="one")
        return self._row_to_approved(row) if row else None

    def update_approved_schema_snapshot(self, embedded_uuid: str, *, column_snapshot: list[dict[str, str]], schema_snapshot_hash: str, freshness_warning: bool | None = None) -> ApprovedDashboardRecord:
        rec = self.get_approved_by_uuid(embedded_uuid)
        if rec is None:
            raise LookupError(f"Approved dashboard not found for embedded_uuid={embedded_uuid!r}")
        updated_pub = {**rec.publish_spec, "column_snapshot": list(column_snapshot), "schema_snapshot_hash": str(schema_snapshot_hash)}
        return self.save_approved_record(approved_spec=rec.approved_spec, publish_spec=updated_pub, status=rec.status, freshness_warning=rec.freshness_warning if freshness_warning is None else bool(freshness_warning), record_id=rec.record_id)

    def update_approved_freshness(self, embedded_uuid: str, *, freshness_warning: bool) -> ApprovedDashboardRecord:
        rec = self.get_approved_by_uuid(embedded_uuid)
        if rec is None:
            raise LookupError(f"Approved dashboard not found for embedded_uuid={embedded_uuid!r}")
        self._exec("UPDATE emlp_approved_dashboards SET freshness_warning = ?, updated_at = ? WHERE embedded_uuid = ?", (int(bool(freshness_warning)), utc_now_iso(), embedded_uuid))
        return self.get_approved_by_uuid(embedded_uuid) or rec

    def update_approved_status(self, embedded_uuid: str, status: str) -> None:
        if status not in ALLOWED_RECORD_STATUSES:
            raise ValueError(f"Unsupported record status: {status!r}")
        self._exec("UPDATE emlp_approved_dashboards SET status = ?, updated_at = ? WHERE embedded_uuid = ?", (status, utc_now_iso(), embedded_uuid))

    def resolve_publish_binding(self, embedded_uuid: str) -> dict[str, Any]:
        """Server-side publish_resolver for /api/v1/embed/guest-token."""
        rec = self.get_approved_by_uuid(embedded_uuid)
        if rec is None:
            raise LookupError(f"No approved publish record for embedded_uuid={embedded_uuid!r}")
        return {"dataset_pk": rec.dataset_pk, "rls_tenant_column": rec.rls_tenant_column, "dataset_id": rec.dataset_id, "dashboard_id": rec.dashboard_id}
