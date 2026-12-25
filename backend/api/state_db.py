"""Low-level State Store DB Backend (SQLite / PostgreSQL), ApprovedDashboardRecord & Drift History."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import sqlite3
import threading
from typing import Any
import uuid

import psycopg

ALLOWED_DRAFT_STATUSES: frozenset[str] = frozenset({"pending_approval", "approved", "superseded", "rejected"})
ALLOWED_RECORD_STATUSES: frozenset[str] = frozenset({"active", "fallback_active", "stale"})


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class ApprovedDashboardRecord:
    """Authoritative server-side record pairing Approved DashboardSpec with Contract 3 metadata."""

    record_id: str
    dataset_id: str
    dashboard_layer: str
    dashboard_id: int
    embedded_uuid: str
    dataset_pk: int
    rls_tenant_column: str
    approved_spec: dict[str, Any]
    publish_spec: dict[str, Any]
    status: str = "active"
    freshness_warning: bool = False
    created_at: str = ""
    updated_at: str = ""

    @property
    def approved_spec_hash(self) -> str:
        return str(self.publish_spec.get("approved_spec_hash", ""))

    @property
    def schema_snapshot_hash(self) -> str:
        return str(self.publish_spec.get("schema_snapshot_hash", ""))

    @property
    def column_snapshot(self) -> list[dict[str, str]]:
        return list(self.publish_spec.get("column_snapshot", []))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class StateStoreBase:
    """Shared SQLite/PostgreSQL transport, schema DDL, DataProfile storage, and Drift Event history."""

    def __init__(self, *, sqlite_path: str = ":memory:", pg_dsn: str | None = None) -> None:
        self._lock = threading.RLock()
        self._backend = "postgres" if pg_dsn else "sqlite"
        self._pg_dsn = pg_dsn
        self._sqlite_conn: sqlite3.Connection | None = None
        if self._backend == "sqlite":
            self._sqlite_conn = sqlite3.connect(sqlite_path, check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row
        self._init_schema()

    def _exec(self, sql_sqlite: str, params: tuple[Any, ...] = (), *, fetch: str = "none") -> Any:
        with self._lock:
            if self._backend == "sqlite":
                assert self._sqlite_conn is not None
                cur = self._sqlite_conn.execute(sql_sqlite, params)
                self._sqlite_conn.commit()
                if fetch == "one":
                    row = cur.fetchone()
                    return dict(row) if row is not None else None
                if fetch == "all":
                    return [dict(r) for r in cur.fetchall()]
                return None

            pg_sql = sql_sqlite.replace("?", "%s")
            assert self._pg_dsn is not None
            with psycopg.connect(self._pg_dsn, autocommit=True) as conn:
                with conn.cursor() as cur:
                    cur.execute(pg_sql, params)
                    if fetch == "none":
                        return None
                    cols = [desc[0] for desc in (cur.description or ())]
                    if fetch == "one":
                        row = cur.fetchone()
                        return dict(zip(cols, row)) if row is not None else None
                    return [dict(zip(cols, r)) for r in cur.fetchall()]

    def _init_schema(self) -> None:
        for stmt in (
            "CREATE TABLE IF NOT EXISTS emlp_data_profiles (dataset_id TEXT PRIMARY KEY, draft_id TEXT, profile_json TEXT NOT NULL, updated_at TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS emlp_wizard_drafts (draft_id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, dashboard_layer TEXT NOT NULL, status TEXT NOT NULL, dashboard_spec_json TEXT NOT NULL, data_profile_json TEXT NOT NULL, gates_report_json TEXT NOT NULL, freshness_warning INTEGER NOT NULL, source_reason TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS emlp_approved_dashboards (embedded_uuid TEXT PRIMARY KEY, record_id TEXT NOT NULL, dataset_id TEXT NOT NULL, dashboard_layer TEXT NOT NULL, dashboard_id INTEGER NOT NULL, dataset_pk INTEGER NOT NULL, rls_tenant_column TEXT NOT NULL, approved_spec_json TEXT NOT NULL, publish_spec_json TEXT NOT NULL, status TEXT NOT NULL, freshness_warning INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS emlp_drift_events (event_id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, dataset_pk INTEGER, embedded_uuid TEXT, event_type TEXT NOT NULL, broken_columns_json TEXT NOT NULL, details_json TEXT NOT NULL, created_at TEXT NOT NULL)",
        ):
            self._exec(stmt)

    def save_data_profile(self, data_profile: dict[str, Any], *, draft_id: str | None = None) -> str:
        dataset_id = str(data_profile.get("dataset_id") or "").strip()
        if not dataset_id:
            raise ValueError("data_profile.dataset_id is required")
        self._exec(
            "INSERT INTO emlp_data_profiles (dataset_id, draft_id, profile_json, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (dataset_id) DO UPDATE SET draft_id = COALESCE(excluded.draft_id, emlp_data_profiles.draft_id), "
            "profile_json = excluded.profile_json, updated_at = excluded.updated_at",
            (dataset_id, draft_id, json.dumps(data_profile, sort_keys=True), utc_now_iso()),
        )
        return dataset_id

    def get_data_profile(self, dataset_id: str) -> dict[str, Any] | None:
        row = self._exec("SELECT profile_json FROM emlp_data_profiles WHERE dataset_id = ?", (dataset_id,), fetch="one")
        return json.loads(row["profile_json"]) if row else None

    def get_data_profile_required(self, dataset_id: str) -> dict[str, Any]:
        profile = self.get_data_profile(dataset_id)
        if profile is None:
            raise ValueError(f"No verified DataProfile stored for dataset_id={dataset_id!r}")
        return profile

    def get_data_profile_by_draft(self, draft_id: str) -> dict[str, Any] | None:
        row = self._exec("SELECT data_profile_json FROM emlp_wizard_drafts WHERE draft_id = ?", (draft_id,), fetch="one")
        return json.loads(row["data_profile_json"]) if row else None

    def _row_to_draft(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "draft_id": str(row["draft_id"]), "dataset_id": str(row["dataset_id"]),
            "dashboard_layer": str(row["dashboard_layer"]), "status": str(row["status"]),
            "dashboard_spec": json.loads(row["dashboard_spec_json"]),
            "data_profile": json.loads(row["data_profile_json"]),
            "gates_report": json.loads(row["gates_report_json"]),
            "freshness_warning": bool(row["freshness_warning"]),
            "source_reason": str(row["source_reason"]),
            "created_at": str(row["created_at"]), "updated_at": str(row["updated_at"]),
        }

    def _row_to_approved(self, row: dict[str, Any]) -> ApprovedDashboardRecord:
        return ApprovedDashboardRecord(
            record_id=str(row["record_id"]), dataset_id=str(row["dataset_id"]),
            dashboard_layer=str(row["dashboard_layer"]), dashboard_id=int(row["dashboard_id"]),
            embedded_uuid=str(row["embedded_uuid"]), dataset_pk=int(row["dataset_pk"]),
            rls_tenant_column=str(row["rls_tenant_column"]),
            approved_spec=json.loads(row["approved_spec_json"]),
            publish_spec=json.loads(row["publish_spec_json"]),
            status=str(row["status"]), freshness_warning=bool(row["freshness_warning"]),
            created_at=str(row["created_at"]), updated_at=str(row["updated_at"]),
        )

    def record_drift_event(
        self,
        *,
        dataset_id: str,
        event_type: str,
        broken_columns: list[str] | None = None,
        dataset_pk: int | None = None,
        embedded_uuid: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        eid, now = f"evt_{uuid.uuid4().hex[:16]}", utc_now_iso()
        self._exec(
            "INSERT INTO emlp_drift_events (event_id, dataset_id, dataset_pk, embedded_uuid, event_type, broken_columns_json, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (eid, dataset_id, int(dataset_pk) if dataset_pk is not None else None, embedded_uuid, event_type, json.dumps(sorted(broken_columns or [])), json.dumps(details or {}, sort_keys=True), now),
        )
        return {"event_id": eid, "dataset_id": dataset_id, "dataset_pk": dataset_pk, "embedded_uuid": embedded_uuid, "event_type": event_type, "broken_columns": sorted(broken_columns or []), "details": dict(details or {}), "created_at": now}

    def list_drift_events(self, *, dataset_id: str | None = None) -> list[dict[str, Any]]:
        rows = (
            self._exec("SELECT * FROM emlp_drift_events WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,), fetch="all")
            if dataset_id is not None
            else self._exec("SELECT * FROM emlp_drift_events ORDER BY created_at DESC", fetch="all")
        )
        return [
            {"event_id": str(r["event_id"]), "dataset_id": str(r["dataset_id"]), "dataset_pk": r["dataset_pk"], "embedded_uuid": r["embedded_uuid"], "event_type": str(r["event_type"]), "broken_columns": json.loads(r["broken_columns_json"]), "details": json.loads(r["details_json"]), "created_at": str(r["created_at"])}
            for r in rows
        ]

    def close(self) -> None:
        with self._lock:
            if self._sqlite_conn is not None:
                self._sqlite_conn.close()
                self._sqlite_conn = None
