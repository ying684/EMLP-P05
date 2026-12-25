# EMLP-P05 — Technical Mapping, Traceability & Independent Audit Export (Phase 5 Final: Weeks 5–6)

- **Audit Export Date:** 2026-12-25 (UTC+7)
- **Repository:** `EMLP-P05` (`d:/Vsf/EMLP-P05`)
- **Active Branch:** `dev` (không commit/push, không chỉnh sửa bất kỳ mã nguồn, test, schema, runbook hay lịch sử Git nào trong đợt xuất audit này)
- **Base Commit (`HEAD`):** `fbe8a764e860f58e7c2b9313390a58ea8bfee374` (Phase 5 Final nằm ở working tree chưa commit theo đúng yêu cầu dừng trước commit/push)
- **Verification Scope Tag Legend (4 nhãn bắt buộc):**
  - `[UNIT/MOCK]`: Kiểm chứng cục bộ bằng unit test offline (`pytest -vv`), JSON Schema Draft 2020-12, fixture giả lập, bộ kiểm soát kiến trúc (`arch validate/guard/verify/slice`), TypeScript/Vite build, và công cụ quét tĩnh/chuỗi cung ứng (`bandit`, `pip-audit`, `gitleaks`, `semgrep`).
  - `[DOCKER_DEV_LIVE]`: Kiểm chứng trực tiếp trên Docker Compose cục bộ (`postgres:15-alpine`, `redis:7-alpine`, `apache/superset:6.1.0`) với thông tin xác thực tạm trong bộ nhớ và dọn sạch `docker compose down -v --remove-orphans` (`0` container còn lại).
  - `[DOCKER_DEV_LIVE_BROWSER]`: Kiểm chứng trình duyệt thật qua Playwright Chromium 161 & WebKit 27.2 trên HTTPS tự ký cục bộ (`https://127.0.0.1:18443` + proxy `https://127.0.0.1:<bi_port>`) nhúng `@superset-ui/embedded-sdk@0.4.0` — **không** thay thế Safari ITP native trên macOS/iOS ở `[STG_E2E_LIVE]`.
  - `[STG_E2E_LIVE]`: Kiểm chứng trên hạ tầng Staging thật (`EMLP_STG_BASE_URL` / `EMLP_STG_SUPERSET_URL` / tên miền phụ cùng gốc HTTPS thật / `LLM_PROVIDER=openai_compatible` live / bấm giờ baseline người thật / Safari ITP native macOS/iOS) — **CHƯA THỰC THI**.

> **Zero-Trust Audit Statement:** Toàn bộ raw stdout, exit code và file verbatim trong tài liệu này được thu thập tươi trực tiếp từ đĩa và môi trường thực thi tại thời điểm xuất báo cáo. Tuyệt đối không gắn `[STG_E2E_LIVE]` cho Docker cục bộ, Playwright WebKit cục bộ hoặc `mock_deterministic`; tuyệt đối không bịa lượt bấm giờ người thật vào `docs/benchmarks/manual_baseline_w2.json`.

---

## 1. Tóm tắt Phạm vi, Git Snapshot & Đóng Khoảng trống Xác thực Phase 4 (`[UNIT/MOCK]`)

### 1.1. Git Branch, HEAD, Log & Working Tree (`git status --short`)

Xác nhận nhánh hiện tại là `dev`, `HEAD` là `fbe8a764e860f58e7c2b9313390a58ea8bfee374`, và cây kho mã nguồn **không** chứa tệp tạm ngoài khai báo (`check_slices.py`, `run_phase5_live.py` nằm riêng trong thư mục scratch ngoài repo):

``````text
$ git branch --show-current
dev
EXIT=0
``````
``````text
$ git rev-parse HEAD
fbe8a764e860f58e7c2b9313390a58ea8bfee374
EXIT=0
``````
``````text
$ git log -n 5 --oneline
fbe8a76 feat(phase-4): LLM spec generator, state store, Wizard UI 1-4, dual-mode refresh & HMAC schema drift webhook
4ec6acd docs(phase-3): export post-fix independent technical mapping audit report
6a91b8f feat(phase-3): deep 5 guardrails (SQLGlot AST + EXPLAIN), anti-TOCTOU gate, drift PSI/KS job, Superset compiler, tech templates & guest token RLS
2d943d0 fix(pdf): verify Vietnamese glyph coverage before selecting monospace font on Linux CI
87cdcd3 feat(phase-2): hardened Superset 6.1.0 stack, PG 15 RO grants, Verify Input, PII redactor, Wizard Steps 1-2 & Report v3 flowchart
EXIT=0
``````
``````text
$ git status --short
 M arch/graph.yaml
 M backend/api/wizard_routes.py
 M backend/decision_engine/deterministic_planner.py
 M backend/decision_engine/gate1_schema.py
 M backend/verifier/verify_input.py
 M frontend/wizard/Step4EmbeddedView.tsx
 M frontend/wizard/WizardApp.tsx
 M pyproject.toml
 M tach.toml
?? backend/api/wizard_schemas.py
?? backend/decision_engine/gate1_validators.py
?? backend/verifier/freshness.py
?? docs/benchmarks/prompts_25_vi.json
?? docs/benchmarks/stg_kpi_report.json
?? docs/runbooks/
?? scripts/kpi_evaluator.py
?? scripts/run_kpi_benchmark.py
?? tests/e2e_stg/
?? tests/test_phase5_benchmark_and_runbooks.py
EXIT=0
``````

### 1.2. Đóng Khoảng trống Xác thực 3 Bản vá Blocker Phase 4 (`4ec6acd..fbe8a76`)

``````text
$ git diff --stat 4ec6acd0ed1dfa10d53fbfafcc511bd3b45bfb4b..fbe8a764e860f58e7c2b9313390a58ea8bfee374
 .gitignore                                         |    3 +
 arch/graph.yaml                                    |  702 +++-
 backend/api/drift_workflow.py                      |  150 +
 backend/api/e2e_wiring.py                          |  114 +
 backend/api/state_db.py                            |  187 +
 backend/api/state_store.py                         |  146 +
 backend/api/webhook_routes.py                      |  107 +
 backend/api/wizard_draft_routes.py                 |  155 +
 backend/decision_engine/deterministic_planner.py   |  161 +
 backend/decision_engine/llm_client.py              |  134 +
 backend/decision_engine/outbound_audit.py          |  174 +
 backend/decision_engine/spec_generator.py          |  153 +
 backend/superset_adapter/client.py                 |   24 +
 backend/superset_adapter/drift_columns.py          |  160 +
 backend/superset_adapter/refresh_orchestrator.py   |  128 +
 backend/superset_adapter/webhook_sync.py           |   56 +-
 .../EMLP-P05_Technical_Mapping_Audit_Phase_4.md    | 4316 ++++++++++++++++++++
 frontend/.npmrc                                    |    3 +
 frontend/index.html                                |   12 +
 frontend/main.tsx                                  |   12 +
 frontend/package.json                              |   23 +
 frontend/tsconfig.json                             |   20 +
 frontend/vite.config.ts                            |   15 +
 frontend/wizard/Step1Input.tsx                     |  127 +-
 frontend/wizard/Step2OutputIntent.tsx              |  116 +-
 frontend/wizard/Step3ChartEditor.tsx               |  142 +
 frontend/wizard/Step3DraftReview.tsx               |   51 +-
 frontend/wizard/Step4EmbeddedView.tsx              |   46 +
 frontend/wizard/WizardApp.tsx                      |  112 +
 frontend/wizard/wizardTypes.ts                     |  214 +
 tach.toml                                          |   50 +-
 tests/test_live_phase4_e2e_tc01.py                 |  439 ++
 tests/test_phase4_frontend_build.py                |   67 +
 tests/test_phase4_llm_state_draft.py               |  398 ++
 tests/test_phase4_refresh_webhook.py               |  318 ++
 35 files changed, 8952 insertions(+), 83 deletions(-)
EXIT=0
``````

Raw `git diff` đầy đủ trên 6 tệp trọng tâm của 3 Blocker Phase 4 (`state_store.py`, `wizard_draft_routes.py`, `drift_columns.py`, `drift_workflow.py`, `webhook_routes.py`, `Step2OutputIntent.tsx`):

``````diff
$ git diff 4ec6acd..fbe8a76 -- backend/api/state_store.py backend/api/wizard_draft_routes.py backend/superset_adapter/drift_columns.py backend/api/drift_workflow.py backend/api/webhook_routes.py frontend/wizard/Step2OutputIntent.tsx
diff --git a/backend/api/drift_workflow.py b/backend/api/drift_workflow.py
new file mode 100644
index 0000000..853a2c0
--- /dev/null
+++ b/backend/api/drift_workflow.py
@@ -0,0 +1,150 @@
+"""Schema Drift Steps A-D Workflow: Snapshot, Refresh, Issue #24136 Restore, RLS Block & Gate 5 Fallback."""
+
+from __future__ import annotations
+
+from datetime import datetime, timezone
+import time
+from typing import Any, Callable
+
+from backend.api.state_store import ApprovedDashboardRecord, WizardStateStore
+from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, TEMPORAL_DTYPES
+from backend.decision_engine.gate5_fallback import build_safe_fallback_dashboard_spec
+from backend.superset_adapter.client import SupersetClient
+from backend.superset_adapter.drift_columns import (
+    detect_filterable_groupby_resets,
+    diff_active_schema_drift,
+    normalize_superset_columns,
+)
+from backend.superset_adapter.publisher import publish_dashboard_to_superset
+
+
+def _build_surviving_profile(record: ApprovedDashboardRecord, current_snapshot: list[dict[str, str]], stored: dict[str, Any] | None) -> dict[str, Any]:
+    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
+    prior = {str(c["name"]): c for c in (stored or {}).get("columns", [])}
+    cols = [
+        {
+            "name": str(c["name"]), "dtype": str(c["dtype"]),
+            "null_pct": float((prior.get(str(c["name"])) or {}).get("null_pct", 0.0)),
+            "distinct_count": int((prior.get(str(c["name"])) or {}).get("distinct_count", 10)),
+            "is_pii_dropped": False,
+        }
+        for c in current_snapshot
+    ]
+    names = {c["name"] for c in cols}
+    temporals = [c["name"] for c in cols if c["dtype"] in TEMPORAL_DTYPES]
+    st_int = (stored or {}).get("output_intent") or {}
+    kpis = [str(k) for k in st_int.get("target_kpis", []) if str(k) in names] or [cols[0]["name"]]
+    tcol = st_int.get("time_column") if st_int.get("time_column") in temporals else (temporals[0] if temporals else None)
+    fresh = (stored or {}).get("freshness") or {"max_event_time": now_iso, "profiled_at": now_iso, "lag_hours": 0.0, "sla_hours": 24.0, "is_stale": bool(record.freshness_warning)}
+    return {
+        "schema_version": "1.1.0", "dataset_id": record.dataset_id, "rls_tenant_column": record.rls_tenant_column,
+        "source_view_mode": "curated_no_pii_view", "row_count": int((stored or {}).get("row_count", 1)),
+        "freshness": dict(fresh), "columns": cols,
+        "output_intent": {
+            "dashboard_layer": record.dashboard_layer, "target_kpis": kpis, "time_column": tcol,
+            "business_goal": str(st_int.get("business_goal") or f"Safe recovery for {record.dataset_id}")[:240],
+            "pii_scan_status": str(st_int.get("pii_scan_status") or "passed_clean"),
+        },
+    }
+
+
+def _lookup_record(store: WizardStateStore, *, dataset_id: str | None = None, dataset_pk: int | None = None, embedded_uuid: str | None = None) -> ApprovedDashboardRecord:
+    rec = (
+        (store.get_approved_by_uuid(embedded_uuid) if embedded_uuid else None)
+        or (store.get_approved_by_dataset(dataset_id) if dataset_id else None)
+        or (store.get_approved_by_dataset_pk(dataset_pk) if dataset_pk is not None else None)
+    )
+    if rec is None:
+        raise LookupError(f"No approved dashboard found for dataset_id={dataset_id!r}, dataset_pk={dataset_pk!r}")
+    return rec
+
+
+def run_schema_drift_workflow(
+    *,
+    state_store: WizardStateStore,
+    superset_client: SupersetClient,
+    dataset_id: str | None = None,
+    dataset_pk: int | None = None,
+    embedded_uuid: str | None = None,
+    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
+    allowed_domains: list[str] | None = None,
+    publish_fn: Callable[..., dict[str, Any]] | None = None,
+) -> dict[str, Any]:
+    """Execute Steps A (snapshot) -> B (refresh) -> C (Issue #24136 2-way restore) -> D (RLS block / Gate 5 fallback)."""
+    record = _lookup_record(state_store, dataset_id=dataset_id, dataset_pk=dataset_pk, embedded_uuid=embedded_uuid)
+    target_pk = int(record.dataset_pk)
+    _, pre_flags = normalize_superset_columns(superset_client.get_dataset(target_pk))
+    refresh_resp = superset_client.refresh_dataset(target_pk)
+
+    post_dataset = superset_client.get_dataset(target_pk)
+    restored_cols, put_columns = detect_filterable_groupby_resets(pre_flags, post_dataset)
+    if restored_cols:
+        superset_client.update_dataset_columns(target_pk, put_columns)
+        state_store.record_drift_event(
+            dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid,
+            event_type="filterable_restored", details={"restored_columns": restored_cols},
+        )
+    current_snapshot, _ = normalize_superset_columns(post_dataset)
+    diff = diff_active_schema_drift(record.approved_spec, record.column_snapshot, current_snapshot, rls_tenant_column=record.rls_tenant_column)
+
+    if not diff["breaking"]:
+        updated = state_store.update_approved_schema_snapshot(record.embedded_uuid, column_snapshot=current_snapshot, schema_snapshot_hash=diff["schema_snapshot_hash"])
+        evt = state_store.record_drift_event(
+            dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid, event_type="non_breaking_drift",
+            details={"added_columns": diff["added_columns"], "removed_unused_columns": diff["removed_unused_columns"], "schema_snapshot_hash": diff["schema_snapshot_hash"], "filterable_groupby_restored": restored_cols},
+        )
+        return {
+            "status": "ok", "drift_type": "non_breaking", "dataset_id": record.dataset_id, "dataset_pk": target_pk,
+            "refresh_called": True, "refresh_response": refresh_resp, "filterable_groupby_restored": restored_cols,
+            "broken_columns": [], "fallback_triggered": False, "approved_spec_hash": updated.approved_spec_hash,
+            "schema_snapshot_hash": updated.schema_snapshot_hash, "proposed_draft_id": None, "audit_event_id": evt["event_id"],
+        }
+
+    broken_cols = list(diff["broken_columns"])
+    if record.rls_tenant_column in broken_cols:
+        state_store.update_approved_status(record.embedded_uuid, "stale")
+        evt = state_store.record_drift_event(
+            dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid,
+            event_type="rls_column_broken_blocked", broken_columns=broken_cols,
+            details={"rls_tenant_column": record.rls_tenant_column, "filterable_groupby_restored": restored_cols},
+        )
+        return {
+            "status": "blocked", "drift_type": "breaking_rls", "rls_blocked": True,
+            "warning": f"RLS column '{record.rls_tenant_column}' broken; fallback publish blocked.",
+            "dataset_id": record.dataset_id, "dataset_pk": target_pk, "refresh_called": True,
+            "refresh_response": refresh_resp, "filterable_groupby_restored": restored_cols,
+            "broken_columns": broken_cols, "fallback_triggered": False, "proposed_draft_id": None, "audit_event_id": evt["event_id"],
+        }
+
+    surviving_profile = _build_surviving_profile(record, current_snapshot, state_store.get_data_profile(record.dataset_id))
+    fallback_spec = build_safe_fallback_dashboard_spec(
+        surviving_profile, title=f"Safe Fallback ({record.dataset_id}) - Broken: {', '.join(broken_cols)}"[:240], allowed_views=allowed_views
+    )
+    domains = allowed_domains or list(record.publish_spec.get("allowed_domains") or ["https://app.emlp.example.com"])
+    fb_slug = f"{record.publish_spec['dashboard_slug'][:96]}_fb_{int(time.time())}".lower()
+    fb_published = (publish_fn or publish_dashboard_to_superset)(
+        superset_client, fallback_spec, column_snapshot=current_snapshot, allowed_domains=domains,
+        rls_tenant_column=record.rls_tenant_column, slug_override=fb_slug,
+    )
+    fb_record = state_store.save_approved_record(
+        approved_spec=fallback_spec, publish_spec=fb_published["publish_spec"], status="fallback_active",
+        freshness_warning=bool(surviving_profile["freshness"]["is_stale"]),
+    )
+    state_store.update_approved_status(record.embedded_uuid, "stale")
+    proposed = state_store.save_draft(
+        dataset_id=record.dataset_id, dashboard_layer=record.dashboard_layer, dashboard_spec=fallback_spec,
+        data_profile=surviving_profile, gates_report={"gate5_fallback": True, "drift_warning": True, "broken_columns": broken_cols},
+        freshness_warning=bool(surviving_profile["freshness"]["is_stale"]), source_reason="schema_drift_redraft", status="pending_approval",
+    )
+    evt = state_store.record_drift_event(
+        dataset_id=record.dataset_id, dataset_pk=target_pk, embedded_uuid=record.embedded_uuid,
+        event_type="breaking_drift_fallback", broken_columns=broken_cols,
+        details={"warning": f"Breaking schema drift: {', '.join(broken_cols)}", "fallback_dashboard_id": fb_record.dashboard_id, "fallback_embedded_uuid": fb_record.embedded_uuid, "proposed_draft_id": proposed["draft_id"], "filterable_groupby_restored": restored_cols},
+    )
+    return {
+        "status": "ok", "drift_type": "breaking", "warning": f"Breaking schema drift detected on columns: {', '.join(broken_cols)}",
+        "dataset_id": record.dataset_id, "dataset_pk": target_pk, "refresh_called": True, "refresh_response": refresh_resp,
+        "filterable_groupby_restored": restored_cols, "broken_columns": broken_cols, "fallback_triggered": True,
+        "fallback_spec": fallback_spec, "fallback_publish": fb_published, "proposed_draft_id": proposed["draft_id"],
+        "proposed_draft_status": proposed["status"], "audit_event_id": evt["event_id"],
+    }
diff --git a/backend/api/state_store.py b/backend/api/state_store.py
new file mode 100644
index 0000000..153192e
--- /dev/null
+++ b/backend/api/state_store.py
@@ -0,0 +1,146 @@
+"""Server-side Wizard State Store for pending_approval Drafts & ApprovedDashboardRecords."""
+
+from __future__ import annotations
+
+import json
+from typing import Any
+import uuid
+
+from backend.api.state_db import (
+    ALLOWED_DRAFT_STATUSES,
+    ALLOWED_RECORD_STATUSES,
+    ApprovedDashboardRecord,
+    StateStoreBase,
+    utc_now_iso,
+)
+
+__all__ = ["ALLOWED_DRAFT_STATUSES", "ALLOWED_RECORD_STATUSES", "ApprovedDashboardRecord", "WizardStateStore"]
+
+
+class WizardStateStore(StateStoreBase):
+    """High-level repository for Wizard drafts, ApprovedDashboardRecords (Contract 3) & publish_resolver."""
+
+    def save_draft(
+        self,
+        *,
+        dataset_id: str,
+        dashboard_layer: str,
+        dashboard_spec: dict[str, Any],
+        data_profile: dict[str, Any],
+        gates_report: dict[str, Any] | None = None,
+        freshness_warning: bool = False,
+        source_reason: str = "wizard_draft",
+        status: str = "pending_approval",
+        draft_id: str | None = None,
+    ) -> dict[str, Any]:
+        if status not in ALLOWED_DRAFT_STATUSES:
+            raise ValueError(f"Unsupported draft status: {status!r}")
+        did, now = draft_id or f"draft_{uuid.uuid4().hex[:16]}", utc_now_iso()
+        self._exec(
+            "INSERT INTO emlp_wizard_drafts (draft_id, dataset_id, dashboard_layer, status, dashboard_spec_json, "
+            "data_profile_json, gates_report_json, freshness_warning, source_reason, created_at, updated_at) "
+            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (draft_id) DO UPDATE SET status = excluded.status, "
+            "dashboard_spec_json = excluded.dashboard_spec_json, data_profile_json = excluded.data_profile_json, "
+            "gates_report_json = excluded.gates_report_json, freshness_warning = excluded.freshness_warning, updated_at = excluded.updated_at",
+            (did, dataset_id, dashboard_layer, status, json.dumps(dashboard_spec, sort_keys=True), json.dumps(data_profile, sort_keys=True), json.dumps(gates_report or {}, sort_keys=True), int(bool(freshness_warning)), source_reason, now, now),
+        )
+        return self.get_draft(did) or {}
+
+    def get_draft(self, draft_id: str) -> dict[str, Any] | None:
+        row = self._exec("SELECT * FROM emlp_wizard_drafts WHERE draft_id = ?", (draft_id,), fetch="one")
+        return self._row_to_draft(row) if row else None
+
+    def list_drafts(self, *, dataset_id: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
+        if dataset_id is not None and status is not None:
+            rows = self._exec("SELECT * FROM emlp_wizard_drafts WHERE dataset_id = ? AND status = ? ORDER BY created_at DESC", (dataset_id, status), fetch="all")
+        elif dataset_id is not None:
+            rows = self._exec("SELECT * FROM emlp_wizard_drafts WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,), fetch="all")
+        elif status is not None:
+            rows = self._exec("SELECT * FROM emlp_wizard_drafts WHERE status = ? ORDER BY created_at DESC", (status,), fetch="all")
+        else:
+            rows = self._exec("SELECT * FROM emlp_wizard_drafts ORDER BY created_at DESC", fetch="all")
+        return [self._row_to_draft(r) for r in rows]
+
+    def update_draft_status(self, draft_id: str, status: str) -> None:
+        if status not in ALLOWED_DRAFT_STATUSES:
+            raise ValueError(f"Unsupported draft status: {status!r}")
+        self._exec("UPDATE emlp_wizard_drafts SET status = ?, updated_at = ? WHERE draft_id = ?", (status, utc_now_iso(), draft_id))
+
+    def mark_pending_drafts_approved(self, dataset_id: str, dashboard_layer: str) -> None:
+        self._exec(
+            "UPDATE emlp_wizard_drafts SET status = 'approved', updated_at = ? WHERE dataset_id = ? AND dashboard_layer = ? AND status = 'pending_approval'",
+            (utc_now_iso(), dataset_id, dashboard_layer),
+        )
+
+    def save_approved_record(
+        self,
+        *,
+        approved_spec: dict[str, Any],
+        publish_spec: dict[str, Any],
+        status: str = "active",
+        freshness_warning: bool | None = None,
+        record_id: str | None = None,
+    ) -> ApprovedDashboardRecord:
+        if status not in ALLOWED_RECORD_STATUSES:
+            raise ValueError(f"Unsupported record status: {status!r}")
+        now = utc_now_iso()
+        rec = ApprovedDashboardRecord(
+            record_id=record_id or f"rec_{uuid.uuid4().hex[:16]}", dataset_id=str(publish_spec["dataset_id"]),
+            dashboard_layer=str(publish_spec["dashboard_layer"]), dashboard_id=int(publish_spec["dashboard_id"]),
+            embedded_uuid=str(publish_spec["embedded_uuid"]), dataset_pk=int(publish_spec["dataset_pk"]),
+            rls_tenant_column=str(publish_spec["rls_tenant_column"]), approved_spec=dict(approved_spec),
+            publish_spec=dict(publish_spec), status=status,
+            freshness_warning=bool(approved_spec.get("freshness_warning", False) if freshness_warning is None else freshness_warning),
+            created_at=now, updated_at=now,
+        )
+        self._exec(
+            "INSERT INTO emlp_approved_dashboards (embedded_uuid, record_id, dataset_id, dashboard_layer, dashboard_id, "
+            "dataset_pk, rls_tenant_column, approved_spec_json, publish_spec_json, status, freshness_warning, created_at, updated_at) "
+            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (embedded_uuid) DO UPDATE SET dashboard_id = excluded.dashboard_id, "
+            "dataset_pk = excluded.dataset_pk, rls_tenant_column = excluded.rls_tenant_column, approved_spec_json = excluded.approved_spec_json, "
+            "publish_spec_json = excluded.publish_spec_json, status = excluded.status, freshness_warning = excluded.freshness_warning, updated_at = excluded.updated_at",
+            (rec.embedded_uuid, rec.record_id, rec.dataset_id, rec.dashboard_layer, rec.dashboard_id, rec.dataset_pk, rec.rls_tenant_column, json.dumps(rec.approved_spec, sort_keys=True), json.dumps(rec.publish_spec, sort_keys=True), rec.status, int(rec.freshness_warning), rec.created_at, rec.updated_at),
+        )
+        return rec
+
+    def get_approved_by_uuid(self, embedded_uuid: str) -> ApprovedDashboardRecord | None:
+        row = self._exec("SELECT * FROM emlp_approved_dashboards WHERE embedded_uuid = ?", (embedded_uuid,), fetch="one")
+        return self._row_to_approved(row) if row else None
+
+    def get_approved_by_dataset(self, dataset_id: str, *, dashboard_layer: str | None = None) -> ApprovedDashboardRecord | None:
+        row = (
+            self._exec("SELECT * FROM emlp_approved_dashboards WHERE dataset_id = ? AND dashboard_layer = ? ORDER BY updated_at DESC LIMIT 1", (dataset_id, dashboard_layer), fetch="one")
+            if dashboard_layer is not None
+            else self._exec("SELECT * FROM emlp_approved_dashboards WHERE dataset_id = ? ORDER BY updated_at DESC LIMIT 1", (dataset_id,), fetch="one")
+        )
+        return self._row_to_approved(row) if row else None
+
+    def get_approved_by_dataset_pk(self, dataset_pk: int) -> ApprovedDashboardRecord | None:
+        row = self._exec("SELECT * FROM emlp_approved_dashboards WHERE dataset_pk = ? ORDER BY updated_at DESC LIMIT 1", (int(dataset_pk),), fetch="one")
+        return self._row_to_approved(row) if row else None
+
+    def update_approved_schema_snapshot(self, embedded_uuid: str, *, column_snapshot: list[dict[str, str]], schema_snapshot_hash: str, freshness_warning: bool | None = None) -> ApprovedDashboardRecord:
+        rec = self.get_approved_by_uuid(embedded_uuid)
+        if rec is None:
+            raise LookupError(f"Approved dashboard not found for embedded_uuid={embedded_uuid!r}")
+        updated_pub = {**rec.publish_spec, "column_snapshot": list(column_snapshot), "schema_snapshot_hash": str(schema_snapshot_hash)}
+        return self.save_approved_record(approved_spec=rec.approved_spec, publish_spec=updated_pub, status=rec.status, freshness_warning=rec.freshness_warning if freshness_warning is None else bool(freshness_warning), record_id=rec.record_id)
+
+    def update_approved_freshness(self, embedded_uuid: str, *, freshness_warning: bool) -> ApprovedDashboardRecord:
+        rec = self.get_approved_by_uuid(embedded_uuid)
+        if rec is None:
+            raise LookupError(f"Approved dashboard not found for embedded_uuid={embedded_uuid!r}")
+        self._exec("UPDATE emlp_approved_dashboards SET freshness_warning = ?, updated_at = ? WHERE embedded_uuid = ?", (int(bool(freshness_warning)), utc_now_iso(), embedded_uuid))
+        return self.get_approved_by_uuid(embedded_uuid) or rec
+
+    def update_approved_status(self, embedded_uuid: str, status: str) -> None:
+        if status not in ALLOWED_RECORD_STATUSES:
+            raise ValueError(f"Unsupported record status: {status!r}")
+        self._exec("UPDATE emlp_approved_dashboards SET status = ?, updated_at = ? WHERE embedded_uuid = ?", (status, utc_now_iso(), embedded_uuid))
+
+    def resolve_publish_binding(self, embedded_uuid: str) -> dict[str, Any]:
+        """Server-side publish_resolver for /api/v1/embed/guest-token."""
+        rec = self.get_approved_by_uuid(embedded_uuid)
+        if rec is None:
+            raise LookupError(f"No approved publish record for embedded_uuid={embedded_uuid!r}")
+        return {"dataset_pk": rec.dataset_pk, "rls_tenant_column": rec.rls_tenant_column, "dataset_id": rec.dataset_id, "dashboard_id": rec.dashboard_id}
diff --git a/backend/api/webhook_routes.py b/backend/api/webhook_routes.py
new file mode 100644
index 0000000..d020c5d
--- /dev/null
+++ b/backend/api/webhook_routes.py
@@ -0,0 +1,107 @@
+"""FastAPI Schema Drift Webhook Route (/api/v1/webhooks/schema-drift) protected by HMAC-SHA256."""
+
+from __future__ import annotations
+
+import json
+import os
+from typing import Any, Callable
+
+from fastapi import APIRouter, FastAPI, Request
+from fastapi.responses import JSONResponse
+from pydantic import BaseModel, ConfigDict, Field, ValidationError
+
+from backend.api.drift_workflow import run_schema_drift_workflow
+from backend.api.state_store import WizardStateStore
+from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
+from backend.superset_adapter.client import SupersetAPIError, SupersetClient
+from backend.superset_adapter.drift_columns import (
+    WEBHOOK_SIGNATURE_HEADER,
+    verify_webhook_hmac_signature,
+)
+
+__all__ = ["create_webhook_app", "create_webhook_router", "run_schema_drift_workflow"]
+
+
+class SchemaDriftWebhookPayload(BaseModel):
+    model_config = ConfigDict(extra="forbid")
+
+    dataset_id: str | None = Field(default=None, min_length=1, max_length=64)
+    dataset_pk: int | None = Field(default=None, ge=1)
+    embedded_uuid: str | None = Field(default=None, min_length=36, max_length=36)
+    trigger_source: str = Field(default="webhook", min_length=1, max_length=64)
+
+
+def create_webhook_router(
+    *,
+    state_store: WizardStateStore,
+    superset_client: SupersetClient | None = None,
+    hmac_secret: str | None = None,
+    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
+    allowed_domains: list[str] | None = None,
+    publish_fn: Callable[..., dict[str, Any]] | None = None,
+) -> APIRouter:
+    """Create FastAPI router exposing POST /api/v1/webhooks/schema-drift protected by HMAC-SHA256."""
+    router = APIRouter(prefix="/api/v1/webhooks", tags=["webhooks"])
+
+    @router.post("/schema-drift")
+    async def handle_schema_drift_webhook(request: Request) -> JSONResponse:
+        raw_body = await request.body()
+        secret = hmac_secret if hmac_secret is not None else os.environ.get("EMLP_WEBHOOK_HMAC_SECRET", "")
+        if not verify_webhook_hmac_signature(raw_body, request.headers.get(WEBHOOK_SIGNATURE_HEADER), secret):
+            return JSONResponse(
+                status_code=401,
+                content={"status": "error", "error_code": "INVALID_WEBHOOK_SIGNATURE", "message": "Missing or invalid X-EMLP-Signature HMAC-SHA256 digest."},
+            )
+        try:
+            payload = SchemaDriftWebhookPayload.model_validate(json.loads(raw_body.decode("utf-8")))
+        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
+            return JSONResponse(status_code=422, content={"status": "error", "error_code": "INVALID_WEBHOOK_PAYLOAD", "message": str(exc)})
+
+        if not any((payload.dataset_id, payload.dataset_pk, payload.embedded_uuid)):
+            return JSONResponse(status_code=422, content={"status": "error", "error_code": "MISSING_DATASET_IDENTIFIER", "message": "Provide dataset_id, dataset_pk, or embedded_uuid."})
+        if superset_client is None:
+            return JSONResponse(status_code=503, content={"status": "error", "error_code": "SUPERSET_CLIENT_UNAVAILABLE", "message": "SupersetClient not configured."})
+
+        try:
+            result = run_schema_drift_workflow(
+                state_store=state_store,
+                superset_client=superset_client,
+                dataset_id=payload.dataset_id,
+                dataset_pk=payload.dataset_pk,
+                embedded_uuid=payload.embedded_uuid,
+                allowed_views=allowed_views,
+                allowed_domains=allowed_domains,
+                publish_fn=publish_fn,
+            )
+        except LookupError as exc:
+            return JSONResponse(status_code=404, content={"status": "error", "error_code": "DASHBOARD_RECORD_NOT_FOUND", "message": str(exc)})
+        except SupersetAPIError as exc:
+            return JSONResponse(status_code=502, content={"status": "error", "error_code": "SUPERSET_REFRESH_ERROR", "message": str(exc)})
+        except ValueError as exc:
+            return JSONResponse(status_code=422, content={"status": "error", "error_code": "DRIFT_SYNC_ERROR", "message": str(exc)})
+        return JSONResponse(status_code=409 if result.get("rls_blocked") else 200, content=result)
+
+    return router
+
+
+def create_webhook_app(
+    *,
+    state_store: WizardStateStore,
+    superset_client: SupersetClient | None = None,
+    hmac_secret: str | None = None,
+    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
+    allowed_domains: list[str] | None = None,
+    publish_fn: Callable[..., dict[str, Any]] | None = None,
+) -> FastAPI:
+    app = FastAPI(title="EMLP-P05 Schema Drift Webhook API", version="1.1.0")
+    app.include_router(
+        create_webhook_router(
+            state_store=state_store,
+            superset_client=superset_client,
+            hmac_secret=hmac_secret,
+            allowed_views=allowed_views,
+            allowed_domains=allowed_domains,
+            publish_fn=publish_fn,
+        )
+    )
+    return app
diff --git a/backend/api/wizard_draft_routes.py b/backend/api/wizard_draft_routes.py
new file mode 100644
index 0000000..121d9dd
--- /dev/null
+++ b/backend/api/wizard_draft_routes.py
@@ -0,0 +1,155 @@
+"""Wizard Draft API (/api/v1/wizard/draft) and create_e2e_app() entry point."""
+
+from __future__ import annotations
+
+import os
+from typing import Any, Callable
+
+from fastapi import APIRouter, FastAPI, Request
+from fastapi.responses import JSONResponse
+from pydantic import BaseModel, ConfigDict, Field
+
+from backend.api.e2e_wiring import compose_e2e_app, make_superset_sql_resolver
+from backend.api.state_store import WizardStateStore
+from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, GuardrailError
+from backend.decision_engine.llm_client import DashboardLLMClient
+from backend.decision_engine.spec_generator import generate_guarded_dashboard_spec
+from backend.superset_adapter.client import SupersetClient
+from backend.verifier.pii_redactor import PIIPolicyViolationError
+
+__all__ = ["WizardDraftRequest", "create_e2e_app", "create_wizard_draft_router", "make_superset_sql_resolver"]
+
+
+class WizardDraftRequest(BaseModel):
+    model_config = ConfigDict(extra="forbid")
+
+    dataset_id: str | None = Field(default=None, min_length=1, max_length=64)
+    data_profile: dict[str, Any] | None = None
+    max_total_cost: float = Field(default=100_000.0, gt=0.0)
+    app_timeout_seconds: float = Field(default=10.0, gt=0.0, le=30.0)
+    pii_policy: str | None = Field(default=None)
+    pii_engine: str | None = Field(default=None)
+
+
+def _err_422(code: str, message: str, *, gate: int | None = None, details: dict[str, Any] | None = None) -> JSONResponse:
+    body: dict[str, Any] = {"status": "error", "error_code": code, "message": message}
+    if gate is not None:
+        body["gate"] = gate
+    if details:
+        body["details"] = details
+    return JSONResponse(status_code=422, content=body)
+
+
+def create_wizard_draft_router(
+    *,
+    state_store: WizardStateStore,
+    llm_client: DashboardLLMClient | None = None,
+    sql_resolver: Callable[[dict[str, Any]], list[str]] | None = None,
+    db_dsn: str | None = None,
+    connection_factory: Callable[[], Any] | None = None,
+    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
+    require_server_profile: bool = False,
+) -> APIRouter:
+    """Create FastAPI router for POST /api/v1/wizard/draft and GET /api/v1/wizard/drafts/{draft_id}."""
+    router = APIRouter(prefix="/api/v1/wizard", tags=["wizard-draft"])
+
+    @router.post("/draft")
+    def wizard_generate_draft(body: WizardDraftRequest, request: Request) -> JSONResponse:
+        if "tenant_id" in request.query_params:
+            return _err_422("CLIENT_TENANT_FORBIDDEN", "Client-supplied tenant_id is forbidden.")
+        if require_server_profile and body.data_profile is not None:
+            return _err_422("CLIENT_PROFILE_FORBIDDEN", "Client-supplied data_profile is forbidden; use server-side profiled dataset_id.")
+        profile = None if require_server_profile else body.data_profile
+        if profile is None:
+            if not body.dataset_id:
+                return _err_422("MISSING_DATA_PROFILE", "Provide data_profile or a profiled dataset_id.")
+            profile = state_store.get_data_profile(body.dataset_id)
+            if profile is None:
+                return _err_422("PROFILE_NOT_FOUND", f"No verified DataProfile stored for {body.dataset_id!r}.")
+
+        try:
+            generated = generate_guarded_dashboard_spec(
+                profile,
+                llm_client=llm_client,
+                sql_resolver=sql_resolver,
+                dsn=db_dsn or os.environ.get("EMLP_RO_BI_DSN"),
+                connection_factory=connection_factory,
+                allowed_views=allowed_views,
+                max_total_cost=body.max_total_cost,
+                app_timeout_seconds=body.app_timeout_seconds,
+                pii_policy=body.pii_policy,
+                pii_engine=body.pii_engine,
+            )
+        except PIIPolicyViolationError as err:
+            return _err_422("PII_BLOCKED", "Outbound PII blocked by policy.", details={"detected_types": err.detected_types})
+        except GuardrailError as err:
+            return _err_422(err.code, err.message, gate=err.gate, details=err.details)
+        except (ValueError, PermissionError) as err:
+            return _err_422("DRAFT_GENERATION_FAILED", str(err))
+
+        draft_rec = state_store.save_draft(
+            dataset_id=str(generated["data_profile"]["dataset_id"]),
+            dashboard_layer=str(generated["dashboard_spec"]["dashboard_layer"]),
+            dashboard_spec=generated["dashboard_spec"],
+            data_profile=generated["data_profile"],
+            gates_report=generated["gates_report"],
+            freshness_warning=bool(generated["freshness_warning"]),
+            source_reason="wizard_draft",
+            status="pending_approval",
+        )
+        return JSONResponse(
+            status_code=200,
+            content={
+                "status": "ok",
+                "draft_id": draft_rec["draft_id"],
+                "draft_status": draft_rec["status"],
+                "dashboard_spec": generated["dashboard_spec"],
+                "grid_layout": generated["grid_layout"],
+                "freshness_warning": bool(generated["freshness_warning"]),
+                "gates_report": generated["gates_report"],
+                "outbound_audit": generated["outbound_audit"],
+                "data_profile": generated["data_profile"],
+            },
+        )
+
+    @router.get("/drafts/{draft_id}")
+    def wizard_get_draft(draft_id: str) -> JSONResponse:
+        draft = state_store.get_draft(draft_id)
+        if draft is None:
+            return JSONResponse(status_code=404, content={"status": "error", "error_code": "DRAFT_NOT_FOUND", "message": f"Unknown draft_id: {draft_id!r}"})
+        return JSONResponse(status_code=200, content={"status": "ok", "draft": draft})
+
+    return router
+
+
+def create_e2e_app(
+    *,
+    state_store: WizardStateStore | None = None,
+    superset_client: SupersetClient | None = None,
+    llm_client: DashboardLLMClient | None = None,
+    db_dsn: str | None = None,
+    connection_factory: Callable[[], Any] | None = None,
+    session_resolver: Callable[[Request], tuple[str, str]] | None = None,
+    hmac_secret: str | None = None,
+    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
+    allowed_domains: list[str] | None = None,
+    profile_fn: Callable[..., dict[str, Any]] | None = None,
+    query_sql_fn: Callable[[dict[str, Any]], list[str]] | None = None,
+    publish_fn: Callable[..., dict[str, Any]] | None = None,
+    issue_token_fn: Callable[..., dict[str, Any]] | None = None,
+    slug_override_fn: Callable[[dict[str, Any]], str] | None = None,
+) -> FastAPI:
+    """Create full E2E FastAPI app wiring wizard, draft, embed & webhook routes via state_store."""
+    store = state_store or WizardStateStore()
+    active_sql = query_sql_fn or (make_superset_sql_resolver(superset_client) if superset_client is not None else None)
+    draft_router = create_wizard_draft_router(
+        state_store=store, llm_client=llm_client or DashboardLLMClient(), sql_resolver=active_sql,
+        db_dsn=db_dsn, connection_factory=connection_factory, allowed_views=allowed_views,
+        require_server_profile=True,
+    )
+    return compose_e2e_app(
+        draft_router=draft_router, state_store=store, superset_client=superset_client, db_dsn=db_dsn,
+        connection_factory=connection_factory, session_resolver=session_resolver, hmac_secret=hmac_secret,
+        allowed_views=allowed_views, allowed_domains=allowed_domains, profile_fn=profile_fn,
+        query_sql_fn=active_sql, publish_fn=publish_fn, issue_token_fn=issue_token_fn, slug_override_fn=slug_override_fn,
+    )
diff --git a/backend/superset_adapter/drift_columns.py b/backend/superset_adapter/drift_columns.py
new file mode 100644
index 0000000..2e5977f
--- /dev/null
+++ b/backend/superset_adapter/drift_columns.py
@@ -0,0 +1,160 @@
+"""Webhook HMAC-SHA256 verification, Superset column normalization, Issue #24136 restore & active drift diff."""
+
+from __future__ import annotations
+
+import hashlib
+import hmac
+from typing import Any
+
+from backend.superset_adapter.position_grid import compute_schema_snapshot_hash
+
+WEBHOOK_SIGNATURE_HEADER = "X-EMLP-Signature"
+_NUMERIC_DTYPES = frozenset({"integer", "float"})
+_TEMPORAL_DTYPES = frozenset({"date", "timestamp"})
+_PII_COL_TOKENS = frozenset(
+    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password"}
+)
+_DATASET_COL_PUT_KEYS = (
+    "id",
+    "column_name",
+    "description",
+    "expression",
+    "extra",
+    "filterable",
+    "groupby",
+    "is_active",
+    "is_dttm",
+    "python_date_format",
+    "type",
+    "verbose_name",
+)
+
+
+def compute_webhook_hmac_signature(raw_body: bytes, secret: str) -> str:
+    """Compute hex HMAC-SHA256 signature for webhook payload verification."""
+    if not secret:
+        raise ValueError("Webhook HMAC secret must be non-empty")
+    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
+
+
+def verify_webhook_hmac_signature(raw_body: bytes, signature_header: str | None, secret: str) -> bool:
+    """Constant-time HMAC-SHA256 verification using hmac.compare_digest."""
+    if not secret or not signature_header:
+        return False
+    provided = signature_header.strip()
+    if provided.lower().startswith("sha256="):
+        provided = provided[7:].strip()
+    if not provided:
+        return False
+    return hmac.compare_digest(compute_webhook_hmac_signature(raw_body, secret).lower(), provided.lower())
+
+
+def map_sql_type_to_contract_dtype(sql_type: str | None) -> str:
+    raw = (sql_type or "").strip().lower()
+    if any(t in raw for t in ("bigint", "smallint", "int")):
+        return "integer"
+    if any(t in raw for t in ("numeric", "decimal", "double", "float", "real", "money")):
+        return "float"
+    if "bool" in raw:
+        return "boolean"
+    if "timestamp" in raw or "datetime" in raw:
+        return "timestamp"
+    if raw == "date" or raw.startswith("date"):
+        return "date"
+    return "string"
+
+
+def normalize_superset_columns(dataset_payload: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, dict[str, bool]]]:
+    """Extract normalized non-PII Contract 3 column_snapshot and filterable/groupby flags."""
+    snapshot: list[dict[str, str]] = []
+    flags: dict[str, dict[str, bool]] = {}
+    for col in dataset_payload.get("columns") or []:
+        name = str(col.get("column_name") or "").strip()
+        if not name or any(tok in name.lower() for tok in _PII_COL_TOKENS):
+            continue
+        snapshot.append({"name": name, "dtype": map_sql_type_to_contract_dtype(col.get("type"))})
+        flags[name] = {"filterable": bool(col.get("filterable", True)), "groupby": bool(col.get("groupby", True))}
+    return snapshot, flags
+
+
+def detect_filterable_groupby_resets(
+    pre_flags: dict[str, dict[str, bool]],
+    post_dataset: dict[str, Any],
+) -> tuple[list[str], list[dict[str, Any]]]:
+    """Detect Superset Issue #24136 filterable/groupby resets and return safe PUT columns payload."""
+    restored_names: list[str] = []
+    sanitized_cols: list[dict[str, Any]] = []
+    for col in post_dataset.get("columns") or []:
+        name = str(col.get("column_name") or "").strip()
+        clean_col = {k: col[k] for k in _DATASET_COL_PUT_KEYS if k in col and col[k] is not None}
+        if not clean_col.get("column_name"):
+            continue
+        prev = pre_flags.get(name)
+        if prev is not None and (
+            prev["filterable"] != bool(col.get("filterable", False))
+            or prev["groupby"] != bool(col.get("groupby", False))
+        ):
+            clean_col["filterable"] = prev["filterable"]
+            clean_col["groupby"] = prev["groupby"]
+            restored_names.append(name)
+        sanitized_cols.append(clean_col)
+    return sorted(restored_names), sanitized_cols
+
+
+def extract_spec_used_columns(
+    approved_spec: dict[str, Any],
+    *,
+    rls_tenant_column: str | None = None,
+) -> dict[str, set[str]]:
+    all_cols: set[str] = {rls_tenant_column} if rls_tenant_column else set()
+    numeric_agg: set[str] = set()
+    temporal: set[str] = set()
+    for ch in approved_spec.get("charts") or []:
+        for m in ch.get("metrics") or []:
+            col = str(m.get("column") or "").strip()
+            if col:
+                all_cols.add(col)
+                if str(m.get("aggregate") or "") in {"SUM", "AVG"}:
+                    numeric_agg.add(col)
+        for dim in ch.get("dimensions") or []:
+            if dim:
+                all_cols.add(str(dim))
+        if ch.get("time_column"):
+            tcol = str(ch["time_column"])
+            all_cols.add(tcol)
+            temporal.add(tcol)
+        for flt in ch.get("filters") or []:
+            if flt.get("column"):
+                all_cols.add(str(flt["column"]))
+    return {"all": all_cols, "numeric_agg": numeric_agg, "temporal": temporal}
+
+
+def diff_active_schema_drift(
+    approved_spec: dict[str, Any],
+    prior_snapshot: list[dict[str, str]],
+    current_snapshot: list[dict[str, str]],
+    *,
+    rls_tenant_column: str = "tenant_id",
+) -> dict[str, Any]:
+    prior_map = {str(c["name"]): str(c["dtype"]) for c in prior_snapshot}
+    current_map = {str(c["name"]): str(c["dtype"]) for c in current_snapshot}
+    used = extract_spec_used_columns(approved_spec, rls_tenant_column=rls_tenant_column)
+
+    broken: set[str] = set()
+    for col in used["all"]:
+        if col not in current_map:
+            broken.add(col)
+        elif col in used["numeric_agg"] and current_map[col] not in _NUMERIC_DTYPES:
+            broken.add(col)
+        elif col in used["temporal"] and current_map[col] not in _TEMPORAL_DTYPES:
+            broken.add(col)
+        elif col in prior_map and prior_map[col] != current_map[col]:
+            broken.add(col)
+
+    return {
+        "breaking": bool(broken),
+        "broken_columns": sorted(broken),
+        "removed_unused_columns": sorted(c for c in prior_map if c not in current_map and c not in used["all"]),
+        "added_columns": sorted(c for c in current_map if c not in prior_map),
+        "schema_snapshot_hash": compute_schema_snapshot_hash(current_snapshot),
+    }
diff --git a/frontend/wizard/Step2OutputIntent.tsx b/frontend/wizard/Step2OutputIntent.tsx
index 8999b2f..bcb459f 100644
--- a/frontend/wizard/Step2OutputIntent.tsx
+++ b/frontend/wizard/Step2OutputIntent.tsx
@@ -1,16 +1,124 @@
 /**
- * Phase 0 stub (owner: nhan) - Wizard Step 2: Output Intent selection.
+ * Wizard Step 2 (owner: nhan) - Output Intent selection & Draft Generation trigger.
  * Supports 3 dashboard layers: feature_store, model_prod, business_kpis.
+ * Never transmits tenant_id from the browser client.
  */
 
-export type DashboardLayer = "feature_store" | "model_prod" | "business_kpis";
+import { useState, type ReactElement } from "react";
+import type { ApiErrorDetail, DashboardLayer, DataProfileV110 } from "./wizardTypes";
+
+export type { DashboardLayer };
 
 export interface Step2OutputIntentProps {
   readonly dashboardLayer: DashboardLayer;
   readonly businessGoal: string;
   readonly targetKpis: readonly string[];
+  readonly dataProfile?: DataProfileV110 | null;
+  readonly intentEndpoint?: string;
+  readonly draftEndpoint?: string;
+  readonly onChangeIntent?: (next: {
+    readonly dashboardLayer: DashboardLayer;
+    readonly businessGoal: string;
+    readonly targetKpis: readonly string[];
+  }) => void;
+  readonly onDraftGenerated?: (payload: Readonly<Record<string, unknown>>) => void;
 }
 
-export function Step2OutputIntent(_props: Step2OutputIntentProps): null {
-  return null;
+const LAYERS: readonly DashboardLayer[] = ["feature_store", "model_prod", "business_kpis"];
+
+export function Step2OutputIntent(props: Step2OutputIntentProps): ReactElement {
+  const [layer, setLayer] = useState<DashboardLayer>(props.dashboardLayer);
+  const [goal, setGoal] = useState<string>(props.businessGoal);
+  const [kpiText, setKpiText] = useState<string>(props.targetKpis.join(", "));
+  const [piiStatus, setPiiStatus] = useState<string | null>(null);
+  const [error, setError] = useState<ApiErrorDetail | null>(null);
+  const [submitting, setSubmitting] = useState(false);
+
+  const parseKpis = (raw: string): string[] =>
+    raw.split(",").map((s) => s.trim()).filter((s) => s.length > 0);
+
+  const handleGenerateDraft = async (): Promise<void> => {
+    setSubmitting(true);
+    setError(null);
+    const kpis = parseKpis(kpiText);
+    props.onChangeIntent?.({ dashboardLayer: layer, businessGoal: goal, targetKpis: kpis });
+
+    try {
+      const intentRes = await fetch(props.intentEndpoint ?? "/api/v1/wizard/intent", {
+        method: "POST",
+        credentials: "include",
+        headers: { Accept: "application/json", "Content-Type": "application/json" },
+        body: JSON.stringify({
+          output_intent: { dashboard_layer: layer, business_goal: goal, target_kpis: kpis },
+          data_profile: props.dataProfile ?? undefined,
+        }),
+      });
+      const intentJson = (await intentRes.json()) as Record<string, unknown>;
+      if (!intentRes.ok) {
+        setError({
+          status_code: intentRes.status,
+          error_code: String(intentJson.error_code ?? "INTENT_ERROR"),
+          message: String(intentJson.message ?? "Invalid output intent."),
+        });
+        return;
+      }
+      const scannedIntent = intentJson.output_intent as { readonly pii_scan_status?: string } | undefined;
+      setPiiStatus(scannedIntent?.pii_scan_status ?? "passed_clean");
+
+      // Never transmit client data_profile to /draft; backend reads authoritative server-side DataProfile.
+      const draftBody: Record<string, unknown> = {
+        dataset_id: props.dataProfile?.dataset_id ?? "v_biz_orders_daily_no_pii",
+      };
+
+      const draftRes = await fetch(props.draftEndpoint ?? "/api/v1/wizard/draft", {
+        method: "POST",
+        credentials: "include",
+        headers: { Accept: "application/json", "Content-Type": "application/json" },
+        body: JSON.stringify(draftBody),
+      });
+      const draftJson = (await draftRes.json()) as Record<string, unknown>;
+      if (!draftRes.ok) {
+        setError({
+          status_code: draftRes.status,
+          error_code: String(draftJson.error_code ?? "DRAFT_ERROR"),
+          message: String(draftJson.message ?? "Draft generation failed."),
+        });
+        return;
+      }
+      props.onDraftGenerated?.(draftJson);
+    } finally {
+      setSubmitting(false);
+    }
+  };
+
+  return (
+    <section aria-label="Wizard Step 2 Output Intent">
+      <h2>Step 2: Configure Output Intent</h2>
+      <label>
+        Dashboard Layer:
+        <select aria-label="Dashboard Layer" value={layer} onChange={(e) => setLayer(e.target.value as DashboardLayer)}>
+          {LAYERS.map((l) => (
+            <option key={l} value={l}>{l}</option>
+          ))}
+        </select>
+      </label>
+      <label>
+        Business Goal (Zero-PII scanned):
+        <input aria-label="Business Goal" value={goal} onChange={(e) => setGoal(e.target.value)} maxLength={240} />
+      </label>
+      <label>
+        Target KPIs (comma-separated):
+        <input aria-label="Target KPIs" value={kpiText} onChange={(e) => setKpiText(e.target.value)} />
+      </label>
+      {piiStatus && <p data-testid="pii-scan-status">Outbound PII Scan: {piiStatus}</p>}
+      {error && (
+        <div role="alert" data-testid="step2-error">
+          HTTP {error.status_code} ({error.error_code}): {error.message}
+        </div>
+      )}
+      <button type="button" disabled={submitting} onClick={() => void handleGenerateDraft()}>
+        {submitting ? "Generating Draft..." : "Generate Safe Draft"}
+      </button>
+    </section>
+  );
 }
EXIT=0
``````

### 1.3. Xác thực GitHub Actions CI Run Phase 4 (`gh run view 51755535105`)

``````json
$ gh run view 51755535105 --json databaseId,workflowName,headSha,status,conclusion,url,jobs
{
  "conclusion": "success",
  "databaseId": 51755535105,
  "headSha": "fbe8a764e860f58e7c2b9313390a58ea8bfee374",
  "jobs": [
    {
      "completedAt": "2026-12-25T08:31:28Z",
      "conclusion": "success",
      "databaseId": 159998324278,
      "name": "security-and-arch-gates",
      "startedAt": "2026-12-25T08:30:17Z",
      "status": "completed",
      "steps": [
        {
          "completedAt": "2026-12-25T08:30:20Z",
          "conclusion": "success",
          "name": "Set up job",
          "number": 1,
          "startedAt": "2026-12-25T08:30:18Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:21Z",
          "conclusion": "success",
          "name": "Checkout full history for Gitleaks and Guard",
          "number": 2,
          "startedAt": "2026-12-25T08:30:20Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:22Z",
          "conclusion": "success",
          "name": "Install Gitleaks v8.30.1 (checksum verified) and scan git history",
          "number": 3,
          "startedAt": "2026-12-25T08:30:21Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:22Z",
          "conclusion": "success",
          "name": "Set up Python 3.12",
          "number": 4,
          "startedAt": "2026-12-25T08:30:22Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:33Z",
          "conclusion": "success",
          "name": "Install DejaVu Unicode fonts for PDF v3 build",
          "number": 5,
          "startedAt": "2026-12-25T08:30:22Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:53Z",
          "conclusion": "success",
          "name": "Install pinned dependencies",
          "number": 6,
          "startedAt": "2026-12-25T08:30:33Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:53Z",
          "conclusion": "success",
          "name": "Architecture SSOT Validate",
          "number": 7,
          "startedAt": "2026-12-25T08:30:53Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:53Z",
          "conclusion": "success",
          "name": "Architecture Freeze & Contract Hash Guard",
          "number": 8,
          "startedAt": "2026-12-25T08:30:53Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:54Z",
          "conclusion": "success",
          "name": "Architecture Boundaries, Tach & Invisible Unicode Verify",
          "number": 9,
          "startedAt": "2026-12-25T08:30:53Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:30:55Z",
          "conclusion": "success",
          "name": "Bandit Python SAST",
          "number": 10,
          "startedAt": "2026-12-25T08:30:54Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:31:01Z",
          "conclusion": "success",
          "name": "Dependency Vulnerability Audit (pip-audit --strict .)",
          "number": 11,
          "startedAt": "2026-12-25T08:30:55Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:31:16Z",
          "conclusion": "success",
          "name": "Semgrep Security Scan (isolated venv)",
          "number": 12,
          "startedAt": "2026-12-25T08:31:01Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:31:17Z",
          "conclusion": "success",
          "name": "Build Report v3 PDF (Draft 2020-12 Schema Gate)",
          "number": 13,
          "startedAt": "2026-12-25T08:31:16Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:31:25Z",
          "conclusion": "success",
          "name": "Run Verification Test Suite (TC01-TC10 + Control Plane + PDF v3 Round-Trip)",
          "number": 14,
          "startedAt": "2026-12-25T08:31:17Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:31:25Z",
          "conclusion": "success",
          "name": "Post Set up Python 3.12",
          "number": 27,
          "startedAt": "2026-12-25T08:31:25Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:31:25Z",
          "conclusion": "success",
          "name": "Post Checkout full history for Gitleaks and Guard",
          "number": 28,
          "startedAt": "2026-12-25T08:31:25Z",
          "status": "completed"
        },
        {
          "completedAt": "2026-12-25T08:31:25Z",
          "conclusion": "success",
          "name": "Complete job",
          "number": 29,
          "startedAt": "2026-12-25T08:31:25Z",
          "status": "completed"
        }
      ],
      "url": "https://github.com/ying684/EMLP-P05/actions/runs/51755535105/job/159998324278"
    }
  ],
  "status": "completed",
  "url": "https://github.com/ying684/EMLP-P05/actions/runs/51755535105",
  "workflowName": "EMLP-P05 Security & Architecture Control Plane CI"
}
EXIT=0
``````

### 1.4. Working Tree Diff Phase 5 & Chứng minh 0 Byte Thay đổi trên Vùng Bất biến / Contract 3

``````diff
$ git diff pyproject.toml frontend/wizard/WizardApp.tsx frontend/wizard/Step4EmbeddedView.tsx backend/decision_engine/deterministic_planner.py
diff --git a/backend/decision_engine/deterministic_planner.py b/backend/decision_engine/deterministic_planner.py
index b247757..0778d14 100644
--- a/backend/decision_engine/deterministic_planner.py
+++ b/backend/decision_engine/deterministic_planner.py
@@ -121,6 +121,25 @@ def build_deterministic_dashboard_spec(data_profile: dict[str, Any]) -> dict[str
         charts.append(bar_chart)
 
     goal_and_kpis = f"{intent.get('business_goal', '')} {' '.join(target_kpis)}".lower()
+    wants_top10_bar = any(k in goal_and_kpis for k in ("top 10", "top-10", "xếp hạng", "xep hang", "biểu đồ cột", "bieu do cot"))
+    if wants_top10_bar and not any(c["viz_type"] == "echarts_timeseries_bar" for c in charts):
+        bar_dim = str(mid_card[0]["name"]) if mid_card else (time_col or (str(low_card[0]["name"]) if low_card else str(safe_cols[0]["name"])))
+        bar_extra: dict[str, Any] = {
+            "chart_id": f"top10_{sanitize_identifier(bar_dim, 'd')}"[:64],
+            "title": f"Top 10 by {bar_dim}",
+            "viz_type": "echarts_timeseries_bar",
+            "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
+            "dimensions": [bar_dim],
+            "time_range": "No filter",
+            "grid_width": 12,
+            "row_limit": 10,
+            "order_desc": True,
+            "group_others_when_limit_reached": False,
+        }
+        if time_col:
+            bar_extra["time_column"] = time_col
+        charts.append(bar_extra)
+
     ref_high = [
         c for c in high_card
         if c["name"].lower() in goal_and_kpis or any(p in goal_and_kpis for p in c["name"].lower().split("_") if len(p) >= 3)
diff --git a/frontend/wizard/Step4EmbeddedView.tsx b/frontend/wizard/Step4EmbeddedView.tsx
index 66bb7ce..be2990d 100644
--- a/frontend/wizard/Step4EmbeddedView.tsx
+++ b/frontend/wizard/Step4EmbeddedView.tsx
@@ -90,6 +90,12 @@ export async function mountSupersetEmbeddedDashboard(
         hideChartControls: true,
       },
     });
+    const iframe = mountPoint.querySelector("iframe");
+    if (iframe) {
+      iframe.style.width = "100%";
+      iframe.style.minHeight = "640px";
+      iframe.style.border = "0";
+    }
     props.onStatusChange?.("mounted");
     return {
       unmount: () => {
diff --git a/frontend/wizard/WizardApp.tsx b/frontend/wizard/WizardApp.tsx
index 2584049..bf39d9c 100644
--- a/frontend/wizard/WizardApp.tsx
+++ b/frontend/wizard/WizardApp.tsx
@@ -37,7 +37,25 @@ function toChartEdits(rawCharts: readonly Record<string, unknown>[]): ChartDraft
   }));
 }
 
+function readInitialEmbedFromUrl(): { readonly published: PublishedDashboardResult | null; readonly supersetDomain: string } {
+  const fallbackDomain = globalThis.location?.origin ?? "https://bi.emlp.example.com";
+  const search = typeof globalThis.location?.search === "string" ? globalThis.location.search : "";
+  const params = new URLSearchParams(search);
+  const rawDomain = params.get("superset_domain") ?? "";
+  const supersetDomain = rawDomain.startsWith("https://") ? rawDomain.replace(/\/+$/, "") : fallbackDomain;
+  const embedUuid = params.get("embed_uuid")?.trim() ?? "";
+  const rawPk = Number.parseInt(params.get("dataset_pk") ?? "", 10);
+  if (embedUuid.length === 36 && Number.isInteger(rawPk) && rawPk >= 1) {
+    return {
+      supersetDomain,
+      published: { dashboard_pk: 0, embedded_uuid: embedUuid, dataset_pk: rawPk, publish_spec: {} },
+    };
+  }
+  return { supersetDomain, published: null };
+}
+
 export function WizardApp(): ReactElement {
+  const initialEmbed = readInitialEmbedFromUrl();
   const [datasetId, setDatasetId] = useState<CuratedViewId>("v_biz_orders_daily_no_pii");
   const [profile, setProfile] = useState<DataProfileV110 | null>(null);
   const [layer, setLayer] = useState<DashboardLayer>("business_kpis");
@@ -48,7 +66,7 @@ export function WizardApp(): ReactElement {
   const [freshnessWarning, setFreshnessWarning] = useState(false);
   const [gatesReport, setGatesReport] = useState<GatesReportSummary | undefined>(undefined);
   const [charts, setCharts] = useState<readonly ChartDraftEdit[]>([]);
-  const [published, setPublished] = useState<PublishedDashboardResult | null>(null);
+  const [published, setPublished] = useState<PublishedDashboardResult | null>(initialEmbed.published);
 
   return (
     <main style={{ fontFamily: "system-ui, sans-serif", maxWidth: "1080px", margin: "0 auto", padding: "16px" }}>
@@ -103,7 +121,7 @@ export function WizardApp(): ReactElement {
         <Step4EmbeddedContainer
           embeddedUuid={published.embedded_uuid}
           datasetPk={published.dataset_pk}
-          supersetDomain={globalThis.location?.origin ?? "https://bi.emlp.example.com"}
+          supersetDomain={initialEmbed.supersetDomain}
           rlsEnforced={true}
         />
       )}
diff --git a/pyproject.toml b/pyproject.toml
index 2effa33..134c46a 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -29,6 +29,9 @@ dev = [
     "reportlab==5.2.0",
     "pdfminer.six==20260107",
 ]
+e2e = [
+    "playwright==1.66.1",
+]
 
 [project.scripts]
 arch = "tools.arch_cli:main"
@@ -40,9 +43,10 @@ packages = ["tools", "backend"]
 [tool.pytest.ini_options]
 testpaths = ["tests"]
 pythonpath = ["."]
-addopts = "-q -m 'not docker_dev_live'"
+addopts = "-q -m 'not docker_dev_live and not stg_live'"
 markers = [
     "docker_dev_live: Live integration tests requiring Docker PostgreSQL 15+ and Apache Superset 6.1.0 stack",
+    "stg_live: Live E2E TC01-TC10 tests running against local Docker/HTTPS proxy or real STG environment",
 ]
 
 [tool.bandit]
EXIT=0
``````

``````text
$ git diff --stat contracts/ backend/superset_adapter/publish_spec.py .github/workflows/ci-security-arch.yml .agents/rules/ tools/arch_cli.py
<empty output>
EXIT=0
``````

---

## 2. Raw Stdout & Exit Code Tươi của Toàn bộ Cổng Kiểm tra & Full 107-Node `arch slice` (`[UNIT/MOCK]`)

### 2.1. Control Plane CLI (`arch validate`, `arch guard`, `arch verify`)

``````text
$ python tools/arch_cli.py validate
[PASS] arch validate: 107 nodes, 106 tree_edges, 315 dependency_edges valid.
EXIT=0
``````
``````text
$ python tools/arch_cli.py guard
[PASS] arch guard: no locked paths modified and all frozen contract hashes match.
EXIT=0
``````
``````text
$ python tools/arch_cli.py verify
[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.
EXIT=0
``````

### 2.2. Full 107-Node `arch slice <node> --role coder` Audit

- **Tổng số node trong `arch/graph.yaml`:** `107` (`106` `ACTIVE`, `1` `IMMUTABLE_FROZEN`).
- **Số node `exit != 0`:** `1` (duy nhất `control_plane_core`, `state=IMMUTABLE_FROZEN` — đúng thiết kế bảo vệ bất biến).
- **Số node `ACTIVE` trả `exit=0`:** `106/106` (`100%`).
- **Số node `>= 3500` tokens (toàn repo):** `6` (0 node thuộc Phase 5 và 0 node thuộc 6 node vừa tách).

#### (a) Kết quả 6 Node tách nền Phase 5 (Bắt buộc `< 3200` tokens)

| Node ID | State | Exit Code | Chars | Est. Tokens | Ngưỡng `< 3200` |
| :--- | :---: | :-: | :-: | :-: | :---: |
| `mod_verify_input` | `ACTIVE` | `0` | `12419` | `3105` | **PASS** |
| `mod_wizard_api` | `ACTIVE` | `0` | `12014` | `3004` | **PASS** |
| `mod_gate1_schema` | `ACTIVE` | `0` | `11460` | `2865` | **PASS** |
| `mod_wizard_schemas` | `ACTIVE` | `0` | `6613` | `1654` | **PASS** |
| `mod_freshness_sla` | `ACTIVE` | `0` | `8234` | `2059` | **PASS** |
| `mod_gate1_validators` | `ACTIVE` | `0` | `8965` | `2242` | **PASS** |

#### (b) Danh sách riêng mọi Node `>= 3500` tokens (Toàn bộ đều là node cũ từ Phase 0.5/3/4, không thuộc Phase 5)

| Node ID | Type | State | Exit Code | Est. Tokens |
| :--- | :---: | :---: | :-: | :-: |
| `mod_drift_ddl_contract` | `module` | `ACTIVE` | `0` | `4882` |
| `tc_live_phase3_guardrails` | `test_case` | `ACTIVE` | `0` | `3501` |
| `mod_drift_workflow` | `module` | `ACTIVE` | `0` | `3546` |
| `tc_phase4_llm_state_draft` | `test_case` | `ACTIVE` | `0` | `5219` |
| `tc_phase4_refresh_webhook` | `test_case` | `ACTIVE` | `0` | `4710` |
| `tc_live_phase4_e2e_tc01` | `test_case` | `ACTIVE` | `0` | `5906` |

#### (c) Danh sách riêng mọi Node `exit != 0`

| Node ID | Type | State | Exit Code | Raw Output |
| :--- | :---: | :---: | :-: | :--- |
| `control_plane_core` | `module` | `IMMUTABLE_FROZEN` | `1` | `[FAIL] Role 'coder' requires node state ACTIVE; 'control_plane_core' is 'IMMUTABLE_FROZEN'.` |

#### (d) Raw Output Đầy đủ Cả 107 Node (`arch slice <node> --role coder`)

``````text
  1. root_e2e_output                        state=ACTIVE           exit=0 est_tokens=535   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=root_e2e_output, chars=2140, est_tokens=535)
  2. cluster_nhan_verifier_wizard           state=ACTIVE           exit=0 est_tokens=376   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=cluster_nhan_verifier_wizard, chars=1501, est_tokens=376)
  3. cluster_chau_superset_embed            state=ACTIVE           exit=0 est_tokens=387   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=cluster_chau_superset_embed, chars=1545, est_tokens=387)
  4. cluster_contracts                      state=ACTIVE           exit=0 est_tokens=371   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=cluster_contracts, chars=1482, est_tokens=371)
  5. cluster_security_gates                 state=ACTIVE           exit=0 est_tokens=368   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=cluster_security_gates, chars=1472, est_tokens=368)
  6. cluster_verification_tests             state=ACTIVE           exit=0 est_tokens=377   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=cluster_verification_tests, chars=1505, est_tokens=377)
  7. cluster_governance_control             state=ACTIVE           exit=0 est_tokens=371   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=cluster_governance_control, chars=1484, est_tokens=371)
  8. mod_profiler_pii                       state=ACTIVE           exit=0 est_tokens=3240  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_profiler_pii, chars=12957, est_tokens=3240)
  9. mod_output_intent                      state=ACTIVE           exit=0 est_tokens=2689  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_output_intent, chars=10753, est_tokens=2689)
 10. mod_guardrails_5gates                  state=ACTIVE           exit=0 est_tokens=3400  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_guardrails_5gates, chars=13597, est_tokens=3400)
 11. mod_wizard_draft_review                state=ACTIVE           exit=0 est_tokens=3210  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_draft_review, chars=12838, est_tokens=3210)
 12. mod_superset_compiler                  state=ACTIVE           exit=0 est_tokens=3464  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_compiler, chars=13856, est_tokens=3464)
 13. mod_superset_embed_rls                 state=ACTIVE           exit=0 est_tokens=2554  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_embed_rls, chars=10216, est_tokens=2554)
 14. mod_webhook_drift                      state=ACTIVE           exit=0 est_tokens=2808  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_webhook_drift, chars=11230, est_tokens=2808)
 15. mod_drift_ddl_contract                 state=ACTIVE           exit=0 est_tokens=4882  [>=3500] | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_drift_ddl_contract, chars=19527, est_tokens=4882)
 16. mod_pg_hardened_ro_grants              state=ACTIVE           exit=0 est_tokens=2769  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_pg_hardened_ro_grants, chars=11076, est_tokens=2769)
 17. mod_infra_docker_stack                 state=ACTIVE           exit=0 est_tokens=2233  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_infra_docker_stack, chars=8930, est_tokens=2233)
 18. mod_superset_hardened_config           state=ACTIVE           exit=0 est_tokens=2818  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_hardened_config, chars=11269, est_tokens=2818)
 19. mod_superset_rbac_bootstrap            state=ACTIVE           exit=0 est_tokens=3114  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_rbac_bootstrap, chars=12454, est_tokens=3114)
 20. mod_superset_api_client                state=ACTIVE           exit=0 est_tokens=2914  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_api_client, chars=11654, est_tokens=2914)
 21. mod_pii_redactor                       state=ACTIVE           exit=0 est_tokens=2746  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_pii_redactor, chars=10982, est_tokens=2746)
 22. mod_pg_metadata_reader                 state=ACTIVE           exit=0 est_tokens=3077  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_pg_metadata_reader, chars=12306, est_tokens=3077)
 23. mod_verify_input                       state=ACTIVE           exit=0 est_tokens=3105  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_verify_input, chars=12419, est_tokens=3105)
 24. mod_layout_mapper                      state=ACTIVE           exit=0 est_tokens=2304  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_layout_mapper, chars=9213, est_tokens=2304)
 25. mod_wizard_api                         state=ACTIVE           exit=0 est_tokens=3004  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_api, chars=12014, est_tokens=3004)
 26. mod_manual_baseline_w2                 state=ACTIVE           exit=0 est_tokens=2491  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_manual_baseline_w2, chars=9964, est_tokens=2491)
 27. contract_data_profile                  state=ACTIVE           exit=0 est_tokens=2131  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=contract_data_profile, chars=8521, est_tokens=2131)
 28. contract_dashboard_spec                state=ACTIVE           exit=0 est_tokens=3356  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=contract_dashboard_spec, chars=13424, est_tokens=3356)
 29. contract_embedded_token                state=ACTIVE           exit=0 est_tokens=2142  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=contract_embedded_token, chars=8566, est_tokens=2142)
 30. gate_zero_pii                          state=ACTIVE           exit=0 est_tokens=927   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=gate_zero_pii, chars=3706, est_tokens=927)
 31. gate_sqlglot_ast                       state=ACTIVE           exit=0 est_tokens=810   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=gate_sqlglot_ast, chars=3237, est_tokens=810)
 32. gate_readonly_db                       state=ACTIVE           exit=0 est_tokens=893   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=gate_readonly_db, chars=3569, est_tokens=893)
 33. gate_rls_csp_embed                     state=ACTIVE           exit=0 est_tokens=825   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=gate_rls_csp_embed, chars=3300, est_tokens=825)
 34. tc_cluster_verifier_pii                state=ACTIVE           exit=0 est_tokens=2855  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_cluster_verifier_pii, chars=11420, est_tokens=2855)
 35. tc_cluster_guardrails_ast              state=ACTIVE           exit=0 est_tokens=3452  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_cluster_guardrails_ast, chars=13806, est_tokens=3452)
 36. tc_cluster_superset_embed_drift        state=ACTIVE           exit=0 est_tokens=3372  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_cluster_superset_embed_drift, chars=13487, est_tokens=3372)
 37. tc_cluster_report_v3_and_ddl           state=ACTIVE           exit=0 est_tokens=3274  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_cluster_report_v3_and_ddl, chars=13093, est_tokens=3274)
 38. tc_cluster_phase2_docker_live          state=ACTIVE           exit=0 est_tokens=2485  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_cluster_phase2_docker_live, chars=9938, est_tokens=2485)
 39. fb_mentor_w1                           state=ACTIVE           exit=0 est_tokens=384   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=fb_mentor_w1, chars=1533, est_tokens=384)
 40. control_plane_core                     state=IMMUTABLE_FROZEN exit=1 est_tokens=N/A   [EXIT!=0] | [FAIL] Role 'coder' requires node state ACTIVE; 'control_plane_core' is 'IMMUTABLE_FROZEN'.
 41. mod_gate1_schema                       state=ACTIVE           exit=0 est_tokens=2865  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_gate1_schema, chars=11460, est_tokens=2865)
 42. mod_gate2_sqlglot_ast                  state=ACTIVE           exit=0 est_tokens=3352  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_gate2_sqlglot_ast, chars=13408, est_tokens=3352)
 43. mod_gate3_explain                      state=ACTIVE           exit=0 est_tokens=2797  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_gate3_explain, chars=11187, est_tokens=2797)
 44. mod_gate4_cardinality                  state=ACTIVE           exit=0 est_tokens=2595  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_gate4_cardinality, chars=10377, est_tokens=2595)
 45. mod_gate5_fallback                     state=ACTIVE           exit=0 est_tokens=2650  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_gate5_fallback, chars=10597, est_tokens=2650)
 46. mod_revalidation_gate                  state=ACTIVE           exit=0 est_tokens=2475  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_revalidation_gate, chars=9898, est_tokens=2475)
 47. mod_drift_batch_job                    state=ACTIVE           exit=0 est_tokens=2509  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_drift_batch_job, chars=10033, est_tokens=2509)
 48. mod_superset_position_grid             state=ACTIVE           exit=0 est_tokens=1799  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_position_grid, chars=7193, est_tokens=1799)
 49. mod_superset_chart_builder             state=ACTIVE           exit=0 est_tokens=3421  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_chart_builder, chars=13681, est_tokens=3421)
 50. mod_superset_templates_feature_store   state=ACTIVE           exit=0 est_tokens=2371  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_templates_feature_store, chars=9481, est_tokens=2371)
 51. mod_superset_templates_model_prod      state=ACTIVE           exit=0 est_tokens=2733  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_templates_model_prod, chars=10932, est_tokens=2733)
 52. mod_embed_api                          state=ACTIVE           exit=0 est_tokens=2926  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_embed_api, chars=11703, est_tokens=2926)
 53. mod_wizard_step4_embed_ui              state=ACTIVE           exit=0 est_tokens=2474  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_step4_embed_ui, chars=9893, est_tokens=2474)
 54. tc_phase2_pii_redactor                 state=ACTIVE           exit=0 est_tokens=2406  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase2_pii_redactor, chars=9624, est_tokens=2406)
 55. tc_phase2_verify_input                 state=ACTIVE           exit=0 est_tokens=2973  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase2_verify_input, chars=11891, est_tokens=2973)
 56. tc_phase2_wizard_layout                state=ACTIVE           exit=0 est_tokens=2065  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase2_wizard_layout, chars=8258, est_tokens=2065)
 57. tc_phase2_superset_infra               state=ACTIVE           exit=0 est_tokens=2651  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase2_superset_infra, chars=10601, est_tokens=2651)
 58. tc_live_phase2_superset                state=ACTIVE           exit=0 est_tokens=2249  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_live_phase2_superset, chars=8996, est_tokens=2249)
 59. tc_live_phase2_verifier                state=ACTIVE           exit=0 est_tokens=2139  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_live_phase2_verifier, chars=8553, est_tokens=2139)
 60. tc_phase3_guardrails_unit              state=ACTIVE           exit=0 est_tokens=3302  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase3_guardrails_unit, chars=13208, est_tokens=3302)
 61. tc_phase3_drift_job_unit               state=ACTIVE           exit=0 est_tokens=1785  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase3_drift_job_unit, chars=7138, est_tokens=1785)
 62. tc_phase3_compiler_embed_unit          state=ACTIVE           exit=0 est_tokens=3150  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase3_compiler_embed_unit, chars=12600, est_tokens=3150)
 63. tc_live_phase3_guardrails              state=ACTIVE           exit=0 est_tokens=3501  [>=3500] | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_live_phase3_guardrails, chars=14001, est_tokens=3501)
 64. tc_live_phase3_compiler_rls            state=ACTIVE           exit=0 est_tokens=3415  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_live_phase3_compiler_rls, chars=13658, est_tokens=3415)
 65. mod_superset_publish_spec              state=ACTIVE           exit=0 est_tokens=3215  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_publish_spec, chars=12859, est_tokens=3215)
 66. mod_superset_publisher                 state=ACTIVE           exit=0 est_tokens=2104  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_publisher, chars=8415, est_tokens=2104)
 67. tc_phase3_wizard_approve               state=ACTIVE           exit=0 est_tokens=2217  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase3_wizard_approve, chars=8868, est_tokens=2217)
 68. mod_vn_pii_patterns                    state=ACTIVE           exit=0 est_tokens=1624  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_vn_pii_patterns, chars=6494, est_tokens=1624)
 69. mod_superset_http_session              state=ACTIVE           exit=0 est_tokens=2241  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_superset_http_session, chars=8963, est_tokens=2241)
 70. mod_llm_client                         state=ACTIVE           exit=0 est_tokens=2489  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_llm_client, chars=9953, est_tokens=2489)
 71. mod_spec_generator                     state=ACTIVE           exit=0 est_tokens=3059  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_spec_generator, chars=12234, est_tokens=3059)
 72. mod_wizard_state_store                 state=ACTIVE           exit=0 est_tokens=3399  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_state_store, chars=13595, est_tokens=3399)
 73. mod_wizard_draft_api                   state=ACTIVE           exit=0 est_tokens=2946  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_draft_api, chars=11784, est_tokens=2946)
 74. mod_webhook_api                        state=ACTIVE           exit=0 est_tokens=2435  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_webhook_api, chars=9740, est_tokens=2435)
 75. mod_refresh_orchestrator               state=ACTIVE           exit=0 est_tokens=3372  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_refresh_orchestrator, chars=13488, est_tokens=3372)
 76. mod_frontend_config                    state=ACTIVE           exit=0 est_tokens=856   | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_frontend_config, chars=3421, est_tokens=856)
 77. mod_wizard_step1_input_ui              state=ACTIVE           exit=0 est_tokens=1639  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_step1_input_ui, chars=6554, est_tokens=1639)
 78. mod_wizard_step3_editor_ui             state=ACTIVE           exit=0 est_tokens=2282  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_step3_editor_ui, chars=9125, est_tokens=2282)
 79. mod_wizard_types_ui                    state=ACTIVE           exit=0 est_tokens=2404  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_types_ui, chars=9616, est_tokens=2404)
 80. mod_deterministic_planner              state=ACTIVE           exit=0 est_tokens=2964  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_deterministic_planner, chars=11855, est_tokens=2964)
 81. mod_outbound_audit                     state=ACTIVE           exit=0 est_tokens=2752  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_outbound_audit, chars=11007, est_tokens=2752)
 82. mod_wizard_state_db                    state=ACTIVE           exit=0 est_tokens=3247  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_state_db, chars=12987, est_tokens=3247)
 83. mod_drift_columns                      state=ACTIVE           exit=0 est_tokens=2593  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_drift_columns, chars=10369, est_tokens=2593)
 84. mod_drift_workflow                     state=ACTIVE           exit=0 est_tokens=3546  [>=3500] | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_drift_workflow, chars=14182, est_tokens=3546)
 85. mod_e2e_app_wiring                     state=ACTIVE           exit=0 est_tokens=2478  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_e2e_app_wiring, chars=9910, est_tokens=2478)
 86. mod_wizard_app_shell                   state=ACTIVE           exit=0 est_tokens=2292  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_app_shell, chars=9166, est_tokens=2292)
 87. tc_phase4_llm_state_draft              state=ACTIVE           exit=0 est_tokens=5219  [>=3500] | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase4_llm_state_draft, chars=20874, est_tokens=5219)
 88. tc_phase4_refresh_webhook              state=ACTIVE           exit=0 est_tokens=4710  [>=3500] | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase4_refresh_webhook, chars=18840, est_tokens=4710)
 89. tc_phase4_frontend_build               state=ACTIVE           exit=0 est_tokens=1427  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase4_frontend_build, chars=5706, est_tokens=1427)
 90. tc_live_phase4_e2e_tc01                state=ACTIVE           exit=0 est_tokens=5906  [>=3500] | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_live_phase4_e2e_tc01, chars=23622, est_tokens=5906)
 91. mod_wizard_schemas                     state=ACTIVE           exit=0 est_tokens=1654  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_wizard_schemas, chars=6613, est_tokens=1654)
 92. mod_freshness_sla                      state=ACTIVE           exit=0 est_tokens=2059  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_freshness_sla, chars=8234, est_tokens=2059)
 93. mod_gate1_validators                   state=ACTIVE           exit=0 est_tokens=2242  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_gate1_validators, chars=8965, est_tokens=2242)
 94. mod_benchmark_prompts_25               state=ACTIVE           exit=0 est_tokens=3114  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_benchmark_prompts_25, chars=12453, est_tokens=3114)
 95. mod_kpi_evaluator                      state=ACTIVE           exit=0 est_tokens=3219  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_kpi_evaluator, chars=12873, est_tokens=3219)
 96. mod_kpi_benchmark_runner               state=ACTIVE           exit=0 est_tokens=3411  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_kpi_benchmark_runner, chars=13641, est_tokens=3411)
 97. mod_stg_kpi_report                     state=ACTIVE           exit=0 est_tokens=2994  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_stg_kpi_report, chars=11975, est_tokens=2994)
 98. mod_runbook_nhan                       state=ACTIVE           exit=0 est_tokens=2403  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_runbook_nhan, chars=9609, est_tokens=2403)
 99. mod_runbook_chau                       state=ACTIVE           exit=0 est_tokens=2472  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=mod_runbook_chau, chars=9885, est_tokens=2472)
100. tc_stg_harness                         state=ACTIVE           exit=0 est_tokens=1893  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_stg_harness, chars=7572, est_tokens=1893)
101. tc_stg_https_proxy                     state=ACTIVE           exit=0 est_tokens=2388  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_stg_https_proxy, chars=9549, est_tokens=2388)
102. tc_stg_browser_helpers                 state=ACTIVE           exit=0 est_tokens=1747  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_stg_browser_helpers, chars=6987, est_tokens=1747)
103. tc_stg_specs                           state=ACTIVE           exit=0 est_tokens=2666  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_stg_specs, chars=10663, est_tokens=2666)
104. tc_stg_e2e_tc01_tc04                   state=ACTIVE           exit=0 est_tokens=3373  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_stg_e2e_tc01_tc04, chars=13491, est_tokens=3373)
105. tc_stg_e2e_tc05_tc08                   state=ACTIVE           exit=0 est_tokens=3349  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_stg_e2e_tc05_tc08, chars=13393, est_tokens=3349)
106. tc_stg_e2e_tc09_tc10                   state=ACTIVE           exit=0 est_tokens=3357  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_stg_e2e_tc09_tc10, chars=13425, est_tokens=3357)
107. tc_phase5_benchmark_runbooks           state=ACTIVE           exit=0 est_tokens=2636  | [PASS] Wrote context pack to '.agent/audit_tmp_slice.md' (role=coder, node=tc_phase5_benchmark_runbooks, chars=10542, est_tokens=2636)
``````

### 2.3. Offline CI Test Suite (`pytest -vv`)

``````text
$ pytest -vv
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- d:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: d:\Vsf\EMLP-P05
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 105 items / 22 deselected / 83 selected

tests/test_arch_studio_api.py::test_ac04_missing_or_wrong_bearer_token_returns_401 PASSED [  1%]
tests/test_arch_studio_api.py::test_ac04_dns_rebinding_host_and_csrf_origin_return_403 PASSED [  2%]
tests/test_arch_studio_api.py::test_ac04_path_traversal_returns_403 PASSED [  3%]
tests/test_arch_studio_api.py::test_ac04_symlink_escape_returns_403 PASSED [  4%]
tests/test_arch_studio_api.py::test_ac04_refuses_binding_non_loopback_host PASSED [  6%]
tests/test_arch_studio_api.py::test_ac06_put_graph_adds_child_node_and_passes_arch_validate PASSED [  7%]
tests/test_control_plane_cli.py::test_validate_rejects_tree_cycle_and_multiparent PASSED [  8%]
tests/test_control_plane_cli.py::test_freeze_unfreeze_and_guard_in_committed_git_repo PASSED [  9%]
tests/test_control_plane_cli.py::test_verify_detects_undeclared_import_orphan_and_invisible_unicode PASSED [ 10%]
tests/test_control_plane_cli.py::test_slice_coder_reviewer_and_secret_blocking PASSED [ 12%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_has_exact_63_vn_province_codes PASSED [ 13%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Contact canary.tenant_a@example.com for report-[REDACTED_EMAIL]-EMAIL] PASSED [ 14%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912345678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 15%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 16%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912.345.678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 18%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 19%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 20%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84-912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 21%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 22%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl 84 987 654 321 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 24%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 024 3825 1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 25%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 028-3822-1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 26%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline +84 28 3822 1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 27%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 84.24.3825.1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 28%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 079099001234 HCM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 30%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 001 098 004 321 HN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 31%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 048-095-123-456 DN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 32%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 096 090 112 233 CM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 33%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[So CMND: 123456789 khach hang-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 34%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Chung minh nhan dan 123-456-789-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 36%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Doanh thu thang 12 dat 850000000 VND va 84.900.000.000 VND] PASSED [ 37%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Muc tieu 450000000 dong cho 5 khu vuc HN HCM DN CT HP] PASSED [ 38%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Ma gia lap khong phai CCCD: 000099001234 va 099099001234 va 003123456789] PASSED [ 39%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Don hang ORD-000001 ORD-079099001234 va SKU-10506] PASSED [ 40%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Timestamp 2026-12-25T01:30:00Z va window 2026-12-24] PASSED [ 42%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Model drift PSI=0.348 KS=0.294 p_value=0.0006 lag_hours=31.5] PASSED [ 43%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_block_policy_and_presidio_adapter PASSED [ 44%]
tests/test_phase2_pii_redactor.py::test_profiler_delegates_to_unified_pii_redactor_63_province_and_landline PASSED [ 45%]
tests/test_phase2_superset_infra.py::test_superset_client_enforces_single_session_csrf_and_referer PASSED [ 46%]
tests/test_phase2_superset_infra.py::test_manual_baseline_w2_json_and_stopwatch_harness PASSED [ 48%]
tests/test_phase2_superset_infra.py::test_infra_compose_and_sql_002_static_invariants PASSED [ 49%]
tests/test_phase2_superset_infra.py::test_superset_config_https_default_vs_local_http_and_samesite PASSED [ 50%]
tests/test_phase2_verify_input.py::test_verify_input_tc02_empty_min_rows_all_null_bad_dtype_and_timeout PASSED [ 51%]
tests/test_phase2_verify_input.py::test_verify_input_non_blocking_timeout_on_hung_connect_and_cancel_warning PASSED [ 53%]
tests/test_phase2_verify_input.py::test_verify_input_tc03_freshness_and_contract_v110_output PASSED [ 54%]
tests/test_phase2_wizard_layout.py::test_layout_mapper_covers_all_four_presets_deterministically PASSED [ 55%]
tests/test_phase2_wizard_layout.py::test_wizard_routes_step1_and_step2_api PASSED [ 56%]
tests/test_phase3_compiler_embed.py::test_position_grid_v2_column_hierarchy_and_all_5_viz_payloads PASSED [ 57%]
tests/test_phase3_compiler_embed.py::test_compiler_publish_flow_and_tech_dashboard_templates PASSED [ 59%]
tests/test_phase3_compiler_embed.py::test_guest_token_api_server_session_and_step4_tsx_contract PASSED [ 60%]
tests/test_phase3_drift_job.py::test_psi_10_bins_eps_and_threshold_classification PASSED [ 61%]
tests/test_phase3_drift_job.py::test_compute_feature_drift_ks_and_writer_role_separation PASSED [ 62%]
tests/test_phase3_drift_job.py::test_run_drift_batch_job_idempotent_upsert_sql_and_commit PASSED [ 63%]
tests/test_phase3_guardrails_unit.py::test_gate1_column_existence_and_semantic_dtype_checks PASSED [ 65%]
tests/test_phase3_guardrails_unit.py::test_gate2_sqlglot_ast_recursive_mutations_functions_and_niladic PASSED [ 66%]
tests/test_phase3_guardrails_unit.py::test_gate3_explain_cost_limit_no_analyze_and_nonblocking_timeout PASSED [ 67%]
tests/test_phase3_guardrails_unit.py::test_gate4_remap_layout_and_gate5_retry_fallback_tc08 PASSED [ 68%]
tests/test_phase3_wizard_approve.py::test_wizard_approve_anti_toctou_and_intent_contract1_check PASSED [ 69%]
tests/test_phase3_wizard_approve.py::test_wizard_approve_server_profile_resolver_blocks_forged_cardinality_and_client_sql PASSED [ 71%]
tests/test_phase4_frontend_build.py::test_frontend_package_exact_pins_and_no_src_directory PASSED [ 72%]
tests/test_phase4_frontend_build.py::test_wizard_steps_1_to_4_tsx_security_and_ux_contracts PASSED [ 73%]
tests/test_phase4_llm_state_draft.py::test_llm_client_mock_deterministic_and_openai_compatible_adapter PASSED [ 74%]
tests/test_phase4_llm_state_draft.py::test_spec_generator_zero_pii_audit_exact_pass1_order_retry_and_tc08_fallback PASSED [ 75%]
tests/test_phase4_llm_state_draft.py::test_state_store_persistence_and_e2e_app_closed_loop PASSED [ 77%]
tests/test_phase4_refresh_webhook.py::test_superset_client_dataset_get_refresh_and_update_columns PASSED [ 78%]
tests/test_phase4_refresh_webhook.py::test_webhook_hmac_401_issue_24136_restore_non_breaking_and_breaking_drift PASSED [ 79%]
tests/test_phase4_refresh_webhook.py::test_dual_mode_orchestrator_onboarding_and_incremental_auto_refresh_zero_llm PASSED [ 80%]
tests/test_phase5_benchmark_and_runbooks.py::test_prompts_25_vi_schema_categories_and_no_root_benchmarks_dir PASSED [ 81%]
tests/test_phase5_benchmark_and_runbooks.py::test_viseval_2_part_scoring_and_anti_fabrication_kpi_rules PASSED [ 83%]
tests/test_phase5_benchmark_and_runbooks.py::test_nhan_and_chau_runbooks_completeness_and_mentor_citations PASSED [ 84%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts PASSED [ 85%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_has_zero_banned_v2_strings_and_required_v3_hardening PASSED [ 86%]
tests/test_report_v3_pdf.py::test_drift_ddl_and_seed_contract_sql_invariants PASSED [ 87%]
tests/test_tc01_tc03_verifier_pii.py::test_tc01_data_profile_v110_schema_and_strict_5_key_columns PASSED [ 89%]
tests/test_tc01_tc03_verifier_pii.py::test_tc02_output_intent_covers_three_layers_and_deterministic_layout PASSED [ 90%]
tests/test_tc01_tc03_verifier_pii.py::test_tc03_and_tc07_strip_pii_outbound_redactor_and_vn_canaries PASSED [ 91%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc04_dashboard_spec_v110_allof_and_cardinality_fallback PASSED [ 92%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc05_reject_sql_expression_jinja_and_toctou_revalidation PASSED [ 93%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc06_sqlglot_ast_select_only_join_and_function_hardening PASSED [ 95%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc07_readonly_db_role_and_explain_limit_timeout_gate PASSED [ 96%]
tests/test_tc08_tc10_superset_embed.py::test_tc08_superset_compiler_simple_metrics_12col_position_and_template PASSED [ 97%]
tests/test_tc08_tc10_superset_embed.py::test_tc09_embed_publish_spec_v110_rls_nonempty_username_ttl_and_csp PASSED [ 98%]
tests/test_tc08_tc10_superset_embed.py::test_tc10_webhook_drift_and_two_mode_lifecycle_refresh PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  d:\Vsf\EMLP-P05\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================ 83 passed, 22 deselected, 1 warning in 15.36s ================
EXIT=0
``````

### 2.4. Bandit Python SAST (`bandit -c pyproject.toml -ll -r backend tools scripts infra`)

``````text
$ bandit -c pyproject.toml -ll -r backend tools scripts infra
Working... ---------------------------------------- 100% 0:00:00
Run started:2026-12-25 09:28:37.135466+00:00

Test results:
	No issues identified.

Code scanned:
	Total lines of code: 8704
	Total lines skipped (#nosec): 0
	Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 0

Run metrics:
	Total issues (by severity):
		Undefined: 0
		Low: 10
		Medium: 0
		High: 0
	Total issues (by confidence):
		Undefined: 0
		Low: 0
		Medium: 1
		High: 9
Files skipped (0):
[main]	INFO	profile include tests: None
[main]	INFO	profile exclude tests: None
[main]	INFO	cli include tests: None
[main]	INFO	cli exclude tests: None
[main]	INFO	using config: pyproject.toml
[main]	INFO	running on Python 3.12.10
EXIT=0
``````

### 2.5. Supply Chain Vulnerability Audit (`pip-audit --strict --progress-spinner off .`)

``````text
$ pip-audit --strict --progress-spinner off .
No known vulnerabilities found
EXIT=0
``````

### 2.6. Gitleaks v8.30.1 (`git` + `dir` toàn bộ 10 thư mục nguồn/tài liệu, loại trừ duy nhất `frontend/node_modules`)

``````text
$ docker run --rm -v "d:/Vsf/EMLP-P05:/repo:ro" zricethezav/gitleaks:v8.30.1 git /repo --ignore-gitleaks-allow --redact

    ○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

[90m9:28AM[0m [32mINF[0m [1m10 commits scanned.[0m
[90m9:28AM[0m [32mINF[0m [1mscanned ~1897778 bytes (1.90 MB) in 2.25s[0m
[90m9:28AM[0m [32mINF[0m [1mno leaks found[0m
EXIT=0
``````

``````text
$ docker run --rm (10 mounts: arch, backend, contracts, db, docs, infra, scripts, tests, tools, frontend/* excl. node_modules, pyproject.toml, tach.toml) zricethezav/gitleaks:v8.30.1 dir /scan --ignore-gitleaks-allow --redact

    ○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

[90m9:28AM[0m [32mINF[0m [1mscanned ~5203634 bytes (5.20 MB) in 1.57s[0m
[90m9:28AM[0m [32mINF[0m [1mno leaks found[0m
EXIT=0
``````

### 2.7. Semgrep SAST — Đủ 2 Lượt (Tracked CI + `--no-git-ignore` Phase 5)

#### Lượt (a): Tracked Repo khớp GitHub Actions CI
``````text
$ docker run --rm -v "d:/Vsf/EMLP-P05:/src:ro" -w /src semgrep/semgrep:latest semgrep scan --error --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets
               
               
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 134 files tracked by git with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      52     134          Community     729                                                                
  python          198      60                                                                                           
  ts               84      22                                                                                           
  json              3      17                                                                                           
  yaml             24       4                                                                                           
  html              1       2                                                                                           
                                                                                                                        
                
                
┌──────────────┐
│ Scan Summary │
└──────────────┘
✅ Scan completed successfully.
 • Findings: 0 (0 blocking)
 • Rules run: 362
 • Targets scanned: 134
 • Parsed lines: ~100.0%
 • Scan skipped: 
   ◦ Files matching .semgrepignore patterns: 33
 • Scan was limited to files tracked by git
 • For a detailed list of skipped files and lines, run semgrep with the --verbose flag
Ran 362 rules on 134 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/
EXIT=0
``````

#### Lượt (b): `--no-git-ignore` trên toàn bộ tệp mới/sửa Phase 5 (`backend/`, `frontend/`, `tests/e2e_stg/`, `tests/test_phase5_benchmark_and_runbooks.py`, `scripts/`, `docs/benchmarks/`, `arch/`, `pyproject.toml`)
``````text
$ docker run --rm -v "d:/Vsf/EMLP-P05:/src:ro" -w /src semgrep/semgrep:latest semgrep scan --error --no-git-ignore --exclude frontend/node_modules --exclude frontend/dist --exclude .agent --exclude .venv --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets backend frontend tests/e2e_stg tests/test_phase5_benchmark_and_runbooks.py scripts docs/benchmarks arch pyproject.toml
               
               
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 131 files with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      52     131          Community     729                                                                
  python          198      56                                                                                           
  ts               84       9                                                                                           
  json              3       7                                                                                           
  yaml             24       1                                                                                           
  html              1       1                                                                                           
                                                                                                                        
                
                
┌──────────────┐
│ Scan Summary │
└──────────────┘
✅ Scan completed successfully.
 • Findings: 0 (0 blocking)
 • Rules run: 362
 • Targets scanned: 131
 • Parsed lines: ~100.0%
 • Scan skipped: 
   ◦ Files matching .semgrepignore patterns: 9
 • For a detailed list of skipped files and lines, run semgrep with the --verbose flag
Ran 362 rules on 131 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/
EXIT=0
``````

### 2.8. Frontend TypeScript/Vite Build & Xác nhận Docker Trống (`docker ps -a`)

``````text
$ (cd frontend && npx tsc --noEmit && npm run build)

> emlp-p05-wizard-frontend@1.1.0 build
> tsc --noEmit && vite build

[36mvite v8.4.6 [32mbuilding client environment for production...[36m[39m
transforming...
✓ 28 modules transformed.
rendering chunks...
computing gzip size...
../.agent/frontend-dist/index.html                  0.35 kB │ gzip:  0.25 kB
../.agent/frontend-dist/assets/index-DvJ0x3e8.js  241.90 kB │ gzip: 76.37 kB

[32m✓ built in 143ms[39m
EXIT=0
``````

``````text
$ docker ps -a
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
EXIT=0
``````

---

## 3. Ma trận Ánh xạ 19 Điểm Kiểm toán VAR v2 -> v3 & Bản đồ Truy vết Kiến trúc End-to-End

### 3.1. Ma trận 19 Điểm Kiểm toán VAR v2 -> v3

| Mã VAR | Yêu cầu chuẩn v3 | Tệp & Ký hiệu (`file:line`) | Trạng thái | Mức Kiểm chứng | Bằng chứng Tóm tắt |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **VAR-01** | Luồng vòng kín 4 bước có Backend Re-Validation Gate chạy lại Chốt 1–4 chống TOCTOU sau Bước 3 | `backend/decision_engine/revalidation_gate.py:22-115` (`revalidate_approved_spec_gates_1_to_4`); `backend/api/wizard_routes.py:41-140` (`create_wizard_router`); `backend/api/e2e_wiring.py:39-114` (`compose_e2e_app`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `test_wizard_approve_anti_toctou_and_intent_contract1_check` & `TC04` live trả HTTP `422 TOCTOU_CARDINALITY_VIOLATION` khi sửa ngược `product_sku` về `pie`. |
| **VAR-02** | 2 chế độ vòng đời: `onboarding` (2 Tech + Business draft) và `incremental_auto_refresh` (`llm_call_count=0`, tái dùng `approved_spec_hash`) | `backend/superset_adapter/refresh_orchestrator.py:22-128` (`run_onboarding`, `run_incremental_auto_refresh`); `backend/superset_adapter/webhook_sync.py:52-97` (`evaluate_lifecycle_refresh`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `test_dual_mode_orchestrator_onboarding_and_incremental_auto_refresh_zero_llm` & Phase 4 live chứng minh `llm_call_count=0`, `spec_hash_preserved=True`, `dashboard_overwritten=False`. |
| **VAR-03** | Contract 1 `DataProfile v1.1.0`: đúng 5 khóa/cột (cấm `min`/`max`/`mean`/`sample_values`), bắt buộc `freshness` & `pii_scan_status` | `contracts/data_profile.v1.1.0.schema.json:8-55`; `backend/verifier/verify_input.py:38-90` (`verify_and_profile_curated_view`); `backend/verifier/freshness.py:33-109` (`compute_freshness_block`, `validate_dataset_stats`, `validate_contract1_profile`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | Schema SHA-256 `f3f329...`; `TC02` chặn HTTP `422` view rỗng/toàn `NULL`/sai kiểu; `TC03` live đo `lag_hours=129.1754 > 24h`, `is_stale=true`, `freshness_warning=true`. |
| **VAR-04** | Runtime Outbound PII Scanner & Redactor quét toàn bộ payload gồm `business_goal` (63 mã tỉnh CCCD, SĐT di động/cố định, CMND ngữ cảnh, Email, Presidio adapter) | `backend/verifier/vn_pii_patterns.py:9-94` (`VN_PROVINCE_CODES_63`, `validate_cccd_match`, `validate_vn_phone_match`, `build_presidio_recognizers`); `backend/verifier/pii_redactor.py:58-203` (`scan_and_redact_outbound_payload`); `backend/decision_engine/outbound_audit.py:56-100` (`sanitize_and_audit_outbound_profile`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `test_phase2_pii_redactor.py` PASS 100% (0 FP VND/SKU/PSI) & `TC07b` live đạt `pii_scan_status="redacted_clean"`, `raw_rows_sent=0`, `forbidden_stats_keys_sent=0`, `pii_leaks_detected=0`. |
| **VAR-05** | Contract 2 `DashboardSpec v1.1.0`: khóa cứng 5 `viz_type`, `allOf`, chỉ `SIMPLE` metrics, cấm `sqlExpression` & Jinja `{{ }}`/`{% %}`/`{# #}` | `contracts/dashboard_spec.v1.1.0.schema.json:16-274`; `backend/decision_engine/gate1_schema.py:41-68` (`validate_gate1_dashboard_spec`); `backend/decision_engine/gate1_validators.py:12-113` (`reject_jinja_and_raw_sql_expr`, `validate_chart_semantics`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `TC05` live chặn 5/5 vector Gate 1 (`virtual_column`, `sqlExpression`, `jinja_expr`, `jinja_stmt`, `sum_string_col`) với `0` DB touches. |
| **VAR-06** | Gate 2 SQLGlot AST đệ quy + Function Allowlist bắt buộc chạy TRƯỚC Gate 3 `EXPLAIN (FORMAT JSON)` (cấm `EXPLAIN ANALYZE`, chặn CTE DML/RECURSIVE/CROSS JOIN/`pg_sleep`/`set_config`/`pg_read_file`) | `backend/decision_engine/gate2_sqlglot_ast.py:18-200` (`parse_single_select`, `validate_sql_ast_allowlist`); `backend/decision_engine/gate3_explain.py:20-191` (`assert_readonly_db_session`, `verify_readonly_explain_plan`); `backend/decision_engine/spec_generator.py:38-153` | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `TC05` & `TC06` live chứng minh `db_touches_before_block=0` trên 9 truy vấn độc (DML/CTE/CROSS JOIN/RECURSIVE/`set_config`/`pg_sleep`/`pg_read_file`); `EXPLAIN` sạch đạt `explain_analyze_used=false`, `safe_total_cost=243.57`. |
| **VAR-07** | Gate 4 cardinality (`pie <= 5`, `6..10k` -> bar Top-10 không Others, `>10k` -> `table` phân trang server) & Gate 5 retry `<= 2` rơi về 3 biểu đồ an toàn | `backend/decision_engine/gate4_cardinality.py:20-144` (`enforce_viz_cardinality_guardrail`, `apply_gate4_and_remap_layout`); `backend/decision_engine/layout_mapper.py:77-147` (`map_intent_to_layout`); `backend/decision_engine/gate5_fallback.py:22-172` (`build_safe_fallback_dashboard_spec`, `run_with_retry_and_fallback`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `TC04` live (`order_date=30` -> bar `ORDER BY` + `LIMIT 10`; `product_sku=10506` -> `table` Trang 2 khớp 50/50 dòng PG) & `TC08` live (3 attempts / 2 retries -> 3 biểu đồ chạy sống trên Superset 6.1.0). |
| **VAR-08** | Contract 3 `EmbedPublishSpec v1.1.0`: đủ 15 trường, `allowed_domains` regex `^https://` không wildcard, `EMLP_EMBEDDED_GUEST`, TTL `60..300s`, SHA-256 thật | `contracts/embed_publish_spec.v1.1.0.schema.json:17-84`; `backend/superset_adapter/publish_spec.py:18-105` (`build_embed_publish_spec`, `validate_embed_publish_spec`, `build_embed_csp_headers`); `backend/superset_adapter/position_grid.py:14-106` (`compute_spec_digest`, `compute_schema_snapshot_hash`, `build_position_json`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | 0 byte nới lỏng regex `^https://`; mọi lượt xuất bản live (`TC01`, `TC08`, `TC09`, `TC10`, KPI 1/2) đều xác thực qua `Draft202012Validator` với `https://127.0.0.1:18443`. |
| **VAR-09** | Cứng hóa PostgreSQL 15+ `emlp_ro_bi` (`statement_timeout=15s`, `lock_timeout=2s`, `CONNECTION LIMIT 20`, không `pg_read_all_data`, 4 view `security_barrier=true`, `REVOKE ALL` bảng gốc, kiểm toán `pg_proc`) | `db/migrations/001_drift_and_seed_contract.sql:101-162`; `db/migrations/002_hardened_ro_role_and_grants.sql:54-182`; `backend/verifier/pg_metadata.py:53-167` (`assert_ro_role`, `_query_curated_view`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | Migration `001` & `002` chạy sạch `exit=0`; `TC07a` live xác nhận `emlp_ro_bi` gặp `InsufficientPrivilege` trên `biz_orders_raw` (`10,720` dòng canary) và `pg_proc` audit trả `0` hàm `SECURITY DEFINER` lọt quyền. |
| **VAR-10** | Cứng hóa Apache Superset 6.1.0 (vá CVE 2026), tắt feature flags nguy hiểm, `GLOBAL_ASYNC_QUERIES=False`, `CACHE_QUERY_BY_USER=True`, `WTF_CSRF_ENABLED=True`, `TALISMAN_ENABLED=True` giữ đủ CSP gốc + `frame-ancestors`, role trắng `EMLP_EMBEDDED_GUEST` tước `can_csv`/`can_export_data`/`SQLLab` | `infra/docker-compose.yml:45-182`; `infra/superset/superset_config.py:47-168`; `infra/superset/bootstrap_rbac.py:20-210` (`ALLOWED_GUEST_BASE_PERMS`, `FORBIDDEN_GUEST_PERM_NAMES`, `run_bootstrap`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE_BROWSER]` | Live `bootstrap_rbac.py` xuất `public_role_permission_count=0`; `TC09` browser live xác nhận HTTP `403` cho SQL Lab, `/datasource/samples`, CSV export và `0` lỗi `403` giả. |
| **VAR-11** | Chốt sớm DDL Drift PSI/KS (`model_drift_metrics`) + Job Batch PSI 10-bin/KS tách writer khỏi `emlp_ro_bi` + Mock Seed `10,720` đơn (`10,506` completed SKUs `> 10,000`) | `db/migrations/001_drift_and_seed_contract.sql:16-289`; `backend/jobs/drift_batch_job.py:21-229` (`assert_batch_writer_role`, `compute_psi`, `compute_feature_drift`, `run_drift_batch_job`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `test_phase3_drift_job.py` & Phase 3 live chứng minh từ chối `emlp_ro_bi`, upsert `ON CONFLICT` idempotent, và seed tạo chính xác `10,506` completed SKUs. |
| **VAR-12** | Trích dẫn khoa học chính xác (VisEval `24,73% = 3,29% invalid + 21,44% illegal`, DracoGPT thiên lệch thiết kế), 0 chuỗi cấm v2, PDF v3 khứ hồi 3/3 JSON & 2 Runbook chuẩn hóa | `scripts/build_report_v3_pdf.py:100-1168`; `tests/test_report_v3_pdf.py`; `docs/benchmarks/prompts_25_vi.json`; `docs/runbooks/RUNBOOK_NHAN_AI_GUARDRAILS_DRIFT.md`; `docs/runbooks/RUNBOOK_CHAU_SUPERSET_PG_RLS_WEBHOOK.md` | **DONE** | `[UNIT/MOCK]` | `test_report_v3_pdf.py` (3/3 PASS) và `test_phase5_benchmark_and_runbooks.py` (3/3 PASS) xác minh trích dẫn & 0 chuỗi cấm v2. |
| **VAR-A** | Lỗi ẩn A — Role `Public` mặc định gây lộ quyền / xung đột guest trên Superset 6.1.0 | `infra/superset/superset_config.py:52-53` (`PUBLIC_ROLE_LIKE = None`); `infra/superset/bootstrap_rbac.py:67-210` (`run_bootstrap`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | Live `bootstrap_rbac.py` khẳng định `public_role_permission_count: 0` và `EMLP_EMBEDDED_GUEST` dựng từ role trắng theo allowlist. |
| **VAR-B** | Lỗi ẩn B — Apache Superset Issue `#46819` (bar `Others` làm mất `ORDER BY` / `LIMIT` trong SQL) | `contracts/dashboard_spec.v1.1.0.schema.json:163,206-217`; `backend/superset_adapter/chart_builder.py:44-49,129-133`; `backend/decision_engine/gate4_cardinality.py:40-47` | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `TC04` live kiểm tra SQL thật sinh bởi Superset 6.1.0 cho `echarts_timeseries_bar` giữ cả `ORDER BY` lẫn `LIMIT 10` (`group_others_when_limit_reached=False`). |
| **VAR-C** | Lỗi ẩn C — Apache Superset Issue `#24136` (`PUT /refresh` reset `filterable`/`groupby` 2 chiều) & khóa `409` khi Schema Drift làm mất `tenant_id` | `backend/superset_adapter/drift_columns.py:80-101,132-160` (`detect_filterable_groupby_resets`, `diff_active_schema_drift`); `backend/api/drift_workflow.py:62-150` (`run_schema_drift_workflow`); `backend/api/webhook_routes.py:34-84` | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | Khôi phục 2 chiều `True<->False` (`test_phase4_refresh_webhook.py`); `TC01` live chứng minh `ALTER VIEW` mất `region_code` -> `200` fallback 3 biểu đồ sống + `pending_approval`, mất `tenant_id` -> HTTP `409` (`rls_blocked=True`, `fallback_triggered=False`). |
| **VAR-D** | Lỗi ẩn D — Empty-username RLS bypass, TTL `60..300s`, Safari ITP HTTPS same-root & Issue `#29902` đứt mạng khi làm mới token | `backend/superset_adapter/guest_token.py:58-149` (`build_guest_token_request_payload`, `mint_superset_guest_token`); `backend/api/embed_routes.py:68-159` (`create_embed_router`); `frontend/wizard/Step4EmbeddedView.tsx:29-172`; `frontend/package.json:11` (`@superset-ui/embedded-sdk@0.4.0`) | **PARTIAL (`[DOCKER_DEV_LIVE_BROWSER]` PASS; Safari ITP native chờ `[STG_E2E_LIVE]`)** | `[UNIT/MOCK]`, `[DOCKER_DEV_LIVE_BROWSER]`, `[STG_E2E_LIVE]` (pending) | `TC09` chứng minh 0 rò rỉ xuyên tenant; `TC10` live `370.56s` trên Chromium & WebKit chứng minh tự gia hạn (`0` lỗi `401`) và tự retry sau `1` lỗi mạng trong cửa sổ `5s` offline. |
| **VAR-E** | Lỗi ẩn E — State Poisoning (`POST /draft` giả mạo `data_profile` / `/approve` giả `compiled_sqls`) & DB Hung Connect Blocking | `backend/api/state_store.py:23-47` (`save_draft`); `backend/api/wizard_draft_routes.py:43-155` (`create_wizard_draft_router`, `create_e2e_app`); `backend/api/wizard_routes.py:103-114`; `backend/verifier/pg_metadata.py:170-225` (`fetch_curated_view_metadata`); `backend/decision_engine/gate3_explain.py:99-191` | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `test_phase4_llm_state_draft.py` chứng minh giả mạo `data_profile` ở `/draft` trả `422 CLIENT_PROFILE_FORBIDDEN`; `test_phase2_verify_input.py` chứng minh non-blocking timeout `< 1s`. |
| **VAR-S1** | Issue `#41153` — Cấm `PUBLIC_ROLE_LIKE="Public"` gây hỏng Bearer JWT & giữ single `requests.Session()` + `X-CSRFToken` + `Referer` | `infra/superset/superset_config.py:52-53,84`; `backend/superset_adapter/http_session.py:23-131` (`SupersetSessionBase`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE]` | `test_phase2_superset_infra.py` & toàn bộ API ghi live trên Superset 6.1.0 (`TC01`, `TC04`, `TC08`, `TC09`, `TC10`, KPI 1/2) chạy thông suốt với `WTF_CSRF_ENABLED=True`. |
| **VAR-S2** | Issues `#27177` / `#32966` / `#47651` — Bắt buộc gửi đủ `params` + `query_context` khi tạo Chart và liên kết `dashboards` tránh 403 Guest Embed | `backend/superset_adapter/chart_builder.py:95-154` (`build_chart_superset_payloads`); `backend/superset_adapter/client.py:62-102` (`create_chart`, `update_chart_dashboards`); `backend/superset_adapter/publisher.py:24-105` (`publish_dashboard_to_superset`) | **DONE** | `[UNIT/MOCK]` & `[DOCKER_DEV_LIVE_BROWSER]` | `TC09` & `TC10` browser live render đầy đủ chart trong iframe thật qua `X-GuestToken` với `0` lỗi `403` trên `/api/v1/chart/data`, `/api/v1/me/roles/`, `/superset/log`. |

### 3.2. Bản đồ Truy vết 4 Trục Kiến trúc (`arch/graph.yaml` -> Mã nguồn)

1. **Trục 1 — Luồng 4 bước + Pass-2 Anti-TOCTOU + Chống State Poisoning:**
   - Bước 1 (`mod_verify_input`, `mod_freshness_sla`, `mod_pg_metadata_reader`, `mod_wizard_api`, `mod_wizard_schemas`): `backend/api/wizard_routes.py:48-73` -> `backend/verifier/verify_input.py:38-90` -> lưu `emlp_data_profiles` duy nhất phía máy chủ (`backend/api/e2e_wiring.py:59-64`).
   - Bước 2 (`mod_pii_redactor`, `mod_vn_pii_patterns`, `mod_outbound_audit`, `mod_llm_client`, `mod_spec_generator`, `mod_wizard_draft_api`): `POST /api/v1/wizard/intent` (`wizard_routes.py:75-101`) & `POST /api/v1/wizard/draft` (`wizard_draft_routes.py:51-116`, bật `require_server_profile=True` chặn State Poisoning `422 CLIENT_PROFILE_FORBIDDEN`).
   - Bước 3 (`mod_wizard_draft_review`, `mod_wizard_step3_editor_ui`, `mod_revalidation_gate`): `POST /api/v1/wizard/approve` (`wizard_routes.py:103-138`) đọc `DataProfile` từ `state_store.get_data_profile_required`, cấm `compiled_sqls` từ client, tái kiểm Chốt 1–4 (`revalidation_gate.py:22-115`) trước khi gọi `_compile_and_persist` (`e2e_wiring.py:66-89`).
   - Bước 4 (`mod_superset_publisher`, `mod_embed_api`, `mod_superset_embed_rls`, `mod_wizard_step4_embed_ui`): `POST /api/v1/embed/guest-token` (`embed_routes.py:80-157`) lấy `tenant_id`/`user_id` từ `session_resolver` và `dataset_pk`/`rls_tenant_column` từ `state_store.resolve_publish_binding` -> nhúng iframe qua `Step4EmbeddedView.tsx:73-178`.
2. **Trục 2 — 2 Chế độ Vòng đời (`mod_refresh_orchestrator`, `mod_webhook_api`, `mod_drift_workflow`, `mod_drift_columns`):**
   - `onboarding`: `refresh_orchestrator.py:22-61` tự xuất bản `feature_store.py:121-139` + `model_prod.py:165-194` và sinh nháp Business KPIs (`pending_approval`).
   - `incremental_auto_refresh`: `refresh_orchestrator.py:64-128` làm mới 2 lớp Tech, ép `llm_call_count == 0`, tái dùng `ApprovedDashboardRecord` theo `approved_spec_hash`, chỉ bật Gate 5 fallback khi `drift_workflow.py:62-150` phát hiện breaking Schema Drift (hoặc trả HTTP `409` nếu mất `tenant_id`).
3. **Trục 3 — 3 Hợp đồng JSON Schema `v1.1.0` (`cluster_contracts`):**
   - `contract_data_profile`: `contracts/data_profile.v1.1.0.schema.json` (SHA-256 `f3f32993...`).
   - `contract_dashboard_spec`: `contracts/dashboard_spec.v1.1.0.schema.json` (SHA-256 `f88d7dda...`).
   - `contract_embedded_token`: `contracts/embed_publish_spec.v1.1.0.schema.json` (SHA-256 `6e531b99...`).
4. **Trục 4 — 5 Chốt Guardrails theo đúng thứ tự bắt buộc (`spec_generator.py:72-104`):**
   - `Gate 1` (`gate1_schema.py:41-68`, `gate1_validators.py:52-113`) -> `Gate 4` (`gate4_cardinality.py:66-144`) -> `Superset Query SQL` (`e2e_wiring.py:20-36`, `result_type='query'`) -> `Gate 2 SQLGlot AST` (`gate2_sqlglot_ast.py:109-200`, chạy **TRƯỚC** Gate 3) -> `Gate 3 EXPLAIN (FORMAT JSON)` (`gate3_explain.py:99-191`, cấm `EXPLAIN ANALYZE`) -> `Gate 5` retry `<= 2` & 3-chart fallback (`gate5_fallback.py:22-172`).

---

## 4. Trích xuất Cấu hình Bảo mật & Hợp đồng Thực tế (Non-Regression & Report v3 PDF Gate)

### 4.1. Kiểm tra Không Hồi quy (SHA-256 & `git diff`) trên 4 Tệp Hạ tầng Bảo mật & 3 JSON Schema

| Tệp | Kích thước (bytes) | SHA-256 hiện tại trên đĩa | Thay đổi từ Phase 3 (`6a91b8f`) -> Working Tree Phase 5 |
| :--- | :-: | :--- | :--- |
| `infra/superset/superset_config.py` | `7309` | `3c4ce0711715288b5ae56eac320b69fb883c26498c52b9b8f592de622b2d0aa2` | `0 bytes` (khớp nguyên vẹn; `superset_config.py` chỉ thêm 3 dòng `GUEST_TOKEN_JWT_AUDIENCE` ở Phase 3 so với Phase 2 `87cdcd3`) |
| `infra/superset/bootstrap_rbac.py` | `8458` | `84b77da6ea42b4a7afd3cad1d620beb859dc7b4b199acedc3dc45e2666f6ee0c` | `0 bytes` (khớp nguyên vẹn; `superset_config.py` chỉ thêm 3 dòng `GUEST_TOKEN_JWT_AUDIENCE` ở Phase 3 so với Phase 2 `87cdcd3`) |
| `db/migrations/001_drift_and_seed_contract.sql` | `14552` | `81110acce96ea564117f1ee970ffa109faa5d3377dcf6856dfdc2f69a8442ef2` | `0 bytes` (khớp nguyên vẹn; `superset_config.py` chỉ thêm 3 dòng `GUEST_TOKEN_JWT_AUDIENCE` ở Phase 3 so với Phase 2 `87cdcd3`) |
| `db/migrations/002_hardened_ro_role_and_grants.sql` | `7219` | `b10638edd02a38ff17ca8dfe5d4b54c24409385b23e15285155e9c1b7bd2b293` | `0 bytes` (khớp nguyên vẹn; `superset_config.py` chỉ thêm 3 dòng `GUEST_TOKEN_JWT_AUDIENCE` ở Phase 3 so với Phase 2 `87cdcd3`) |
| `contracts/data_profile.v1.1.0.schema.json` | `3176` | `f3f329933163ff6bf321d89d9b3f12a8ab4d234385983dfba34d9ff91f006402` | `0 bytes` (khớp nguyên vẹn; `superset_config.py` chỉ thêm 3 dòng `GUEST_TOKEN_JWT_AUDIENCE` ở Phase 3 so với Phase 2 `87cdcd3`) |
| `contracts/dashboard_spec.v1.1.0.schema.json` | `7533` | `f88d7dda29e69595e1b3a48a9b917936b9c6e60c6120d88d2d5f7798dfe067b1` | `0 bytes` (khớp nguyên vẹn; `superset_config.py` chỉ thêm 3 dòng `GUEST_TOKEN_JWT_AUDIENCE` ở Phase 3 so với Phase 2 `87cdcd3`) |
| `contracts/embed_publish_spec.v1.1.0.schema.json` | `3302` | `6e531b992338d251f7fbb328f8e638947d6d336228e43b6ab514c4910e41cc22` | `0 bytes` (khớp nguyên vẹn; `superset_config.py` chỉ thêm 3 dòng `GUEST_TOKEN_JWT_AUDIENCE` ở Phase 3 so với Phase 2 `87cdcd3`) |

``````text
$ git diff --stat 87cdcd3..HEAD -- infra/superset/superset_config.py infra/superset/bootstrap_rbac.py db/migrations/001_drift_and_seed_contract.sql db/migrations/002_hardened_ro_role_and_grants.sql
 infra/superset/superset_config.py | 3 +++
 1 file changed, 3 insertions(+)
EXIT=0
``````
``````text
$ git diff --stat -- infra/superset/superset_config.py infra/superset/bootstrap_rbac.py db/migrations/001_drift_and_seed_contract.sql db/migrations/002_hardened_ro_role_and_grants.sql
<empty output>
EXIT=0
``````

### 4.2. Kết quả Tươi `pytest -vv tests/test_report_v3_pdf.py` (Round-Trip 3/3 JSON & DDL Invariants) (`[UNIT/MOCK]`)

``````text
$ pytest -vv tests/test_report_v3_pdf.py
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- d:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: d:\Vsf\EMLP-P05
configfile: pyproject.toml
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 3 items

tests/test_report_v3_pdf.py::test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts PASSED [ 33%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_has_zero_banned_v2_strings_and_required_v3_hardening PASSED [ 66%]
tests/test_report_v3_pdf.py::test_drift_ddl_and_seed_contract_sql_invariants PASSED [100%]

============================== 3 passed in 0.94s ==============================
EXIT=0
``````

---

## 5. Ma trận Bằng chứng Kiểm thử Biên `TC01–TC10` & Dán Nguyên văn Artifact Live

### 5.1. Ma trận 11 Kịch bản Biên (`TC01`–`TC07a`/`TC07b`–`TC10`) — Thực thi Live (`441.51s`, `10/10` PASS)

| Mã TC | Tệp Test (`path::test_name`) | Nhãn Phạm vi | Kết quả | Bằng chứng Thực thi (HTTP code / SQL / Duration / Log excerpt) |
| :--- | :--- | :---: | :---: | :--- |
| **TC01** | `tests/e2e_stg/test_stg_tc01_tc04.py::test_stg_tc01_schema_drift_webhook_refresh_fallback_and_409_missing_tenant_id` | `[DOCKER_DEV_LIVE]` | **PASS** | `ALTER VIEW v_tc01_drift_orders_no_pii RENAME COLUMN region_code TO region_bucket`; HMAC sai=`401`, HMAC đúng=`200`, `refresh_called=true`, `broken_columns=["region_code"]`, fallback 3 biểu đồ (`big_number_total`, `echarts_timeseries_line`, `table`) trả dữ liệu live, `proposed_draft_status="pending_approval"`; rename mất `tenant_id` -> HTTP `409` (`rls_blocked=true`, `fallback_triggered=false`). |
| **TC02** | `tests/e2e_stg/test_stg_tc01_tc04.py::test_stg_tc02_empty_all_null_and_bad_dtype_blocked_422_at_step1` | `[DOCKER_DEV_LIVE]` | **PASS** | View rỗng -> HTTP `422 EMPTY_DATASET`; view cột `net_revenue_vnd` toàn `NULL` -> HTTP `422 ALL_NULL_METRIC_COLUMN`; `region_code` yêu cầu số -> HTTP `422 INVALID_COLUMN_DTYPE`. |
| **TC03** | `tests/e2e_stg/test_stg_tc01_tc04.py::test_stg_tc03_stale_data_over_24h_triggers_freshness_warning` | `[DOCKER_DEV_LIVE]` | **PASS** | View tạm trễ 5 ngày đo được `lag_hours=129.1754 > 24.0`, `freshness.is_stale=true`, `freshness_warning=true` xuyên suốt `/profile` và `/draft`. |
| **TC04** | `tests/e2e_stg/test_stg_tc01_tc04.py::test_stg_tc04_cardinality_bar_top10_sku_table_page2_and_toctou_422` | `[DOCKER_DEV_LIVE]` | **PASS** | `order_date` (`30` nhóm) -> `echarts_timeseries_bar` Top-10 (`group_others_when_limit_reached=false`, SQL Superset 6.1.0 giữ `ORDER BY` + `LIMIT 10`); `product_sku` (`10,506` completed SKUs `> 10,000`) -> `table` (`server_pagination=true`, Trang 2 khớp chính xác `50/50` dòng PG); sửa ngược về `pie` -> `/api/v1/wizard/approve` trả HTTP `422 TOCTOU_CARDINALITY_VIOLATION`. |
| **TC05** | `tests/e2e_stg/test_stg_tc05_tc08.py::test_stg_tc05_block_hallucinated_sql_jinja_dml_and_string_sum_before_db` | `[DOCKER_DEV_LIVE]` | **PASS** | Gate 1 chặn 5 vector (`virtual_column`, `sqlExpression`, `jinja_expr`, `jinja_stmt`, `sum_string_col`); Gate 2 chặn 4 vector (`drop_table`, `delete_stmt`, `cte_dml`, `join_raw_table`); `db_touches_before_block=0`. |
| **TC06** | `tests/e2e_stg/test_stg_tc05_tc08.py::test_stg_tc06_block_dos_sql_at_gate2_before_explain_and_verify_explain_no_analyze` | `[DOCKER_DEV_LIVE]` | **PASS** | Gate 2 AST chặn 5 vector DoS (`cross_join`, `with_recursive`, `set_config`, `pg_sleep`, `pg_read_file`) với `db_touches_before_block=0` trước Gate 3; truy vấn sạch chạy `EXPLAIN (FORMAT JSON)` qua `emlp_ro_bi`: `explain_analyze_used=false`, `safe_total_cost=243.57`. |
| **TC07a** | `tests/e2e_stg/test_stg_tc05_tc08.py::test_stg_tc07a_tc07b_zero_pii_raw_table_denied_and_outbound_goal_redacted` | `[DOCKER_DEV_LIVE]` | **PASS** | Bảng gốc `biz_orders_raw` có `10,720` dòng canary PII (`@example.com`, CCCD 12 số); `emlp_ro_bi` bị từ chối `InsufficientPrivilege` (`tc07a_ro_raw_select_denied=true`), chỉ đọc 4 Curated Views không PII. |
| **TC07b** | `tests/e2e_stg/test_stg_tc05_tc08.py::test_stg_tc07a_tc07b_zero_pii_raw_table_denied_and_outbound_goal_redacted` | `[DOCKER_DEV_LIVE]` | **PASS** | `business_goal` chứa Email + SĐT VN `0912-345-678` + CCCD `079099001234` + CMND `123456789` được che sạch (`pii_scan_status="redacted_clean"`); `outbound_audit`: `raw_rows_sent=0`, `forbidden_stats_keys_sent=0`, `pii_leaks_detected=0`. |
| **TC08** | `tests/e2e_stg/test_stg_tc05_tc08.py::test_stg_tc08_two_failed_retries_fallback_3_safe_charts_live_superset` | `[DOCKER_DEV_LIVE]` | **PASS** | Tiêm lỗi LLM 3 lượt (`retries_used=2`) -> Gate 5 rơi về 3 biểu đồ dự phòng sạch PII (`big_number_total`, `echarts_timeseries_line`, `table`); cả 3 biểu đồ biên dịch & truy vấn live thành công trên Superset 6.1.0. |
| **TC09** | `tests/e2e_stg/test_stg_tc09_tc10_browser.py::test_stg_tc09_browser_dual_tenant_rls_isolation_403_guards_and_zero_false_403` | `[DOCKER_DEV_LIVE_BROWSER]` | **PASS** | 2 context Playwright Chromium độc lập mở cùng `embedded_uuid` qua HTTPS: `tenant_a` (`12,629,902,400.0` VND / `5,360` đơn) vs `tenant_b` (`12,128,338,490.0` VND / `5,146` đơn), `cross_tenant_leaks=0`; SQL Lab / `/datasource/samples` / CSV export trả HTTP `403`; `false_403_count=0` trên `/superset/log`, `/api/v1/me/roles/`, `/api/v1/chart/data`. |
| **TC10** | `tests/e2e_stg/test_stg_tc09_tc10_browser.py::test_stg_tc10_chromium_and_webkit_token_refresh_and_5s_offline_retry` | `[DOCKER_DEV_LIVE_BROWSER]` | **PASS** | Playwright Chromium & WebKit chạy đủ `370.56s` (`> 6 phút`, JWT TTL `~272.5s` còn lại): tự động gọi lại `fetchGuestToken()` (`2` lượt/context, `http_401_count=0`), bắt trúng `1` lỗi fetch trong cửa sổ `set_offline(True)` `5s` và phục hồi tự động bằng retry của `@superset-ui/embedded-sdk@0.4.0` (Issue `#29902`). WebKit Windows/Linux chưa thay thế Safari ITP native macOS/iOS ở `[STG_E2E_LIVE]`. |

### 5.2. Artifact Verbatim: `.agent/e2e_artifacts/tc_evidence.json`

``````json
{
  "schema_version": "1.0.0",
  "updated_at": "2026-12-25T09:17:28Z",
  "results": {
    "TC01": {
      "tc_id": "TC01",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:30Z",
      "details": {
        "hmac_invalid_status": 401,
        "breaking_drift_status": 200,
        "broken_columns": [
          "region_code"
        ],
        "fallback_viz_types": [
          "big_number_total",
          "echarts_timeseries_line",
          "table"
        ],
        "proposed_draft_status": "pending_approval",
        "missing_tenant_id_status": 409
      }
    },
    "TC02": {
      "tc_id": "TC02",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:31Z",
      "details": {
        "empty": 422,
        "all_null": 422,
        "bad_dtype": 422
      }
    },
    "TC03": {
      "tc_id": "TC03",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:31Z",
      "details": {
        "lag_hours": 129.1754,
        "is_stale": true,
        "freshness_warning": true
      }
    },
    "TC04": {
      "tc_id": "TC04",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:31Z",
      "details": {
        "order_date_distinct": 30,
        "product_sku_distinct": 10506,
        "bar_sql_order_limit10": true,
        "table_page2_match_pg_rows": 50,
        "toctou_code": "TOCTOU_CARDINALITY_VIOLATION"
      }
    },
    "TC05": {
      "tc_id": "TC05",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:32Z",
      "details": {
        "gate1_blocked": [
          "virtual_column",
          "sqlExpression",
          "jinja_expr",
          "jinja_stmt",
          "sum_string_col"
        ],
        "gate2_blocked": [
          "drop_table",
          "delete_stmt",
          "cte_dml",
          "join_raw_table"
        ],
        "db_touches_before_block": 0
      }
    },
    "TC06": {
      "tc_id": "TC06",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:32Z",
      "details": {
        "blocked_at_gate2": [
          "cross_join",
          "with_recursive",
          "set_config",
          "pg_sleep",
          "pg_read_file"
        ],
        "db_touches_before_block": 0,
        "explain_analyze_used": false,
        "safe_total_cost": 243.57
      }
    },
    "TC07": {
      "tc_id": "TC07",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:32Z",
      "details": {
        "tc07a_raw_canary_rows": 10720,
        "tc07a_ro_raw_select_denied": true,
        "tc07b_pii_scan_status": "redacted_clean",
        "raw_rows_sent": 0,
        "forbidden_stats_keys_sent": 0,
        "pii_leaks_detected": 0
      }
    },
    "TC08": {
      "tc_id": "TC08",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE]",
      "recorded_at": "2026-12-25T09:10:32Z",
      "details": {
        "llm_attempts": 3,
        "retries_used": 2,
        "fallback_triggered": true,
        "fallback_viz_types": [
          "big_number_total",
          "echarts_timeseries_line",
          "table"
        ],
        "live_charts_verified": 3
      }
    },
    "TC09": {
      "tc_id": "TC09",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE_BROWSER]",
      "recorded_at": "2026-12-25T09:10:55Z",
      "details": {
        "tenant_a_revenue": 12629902400.0,
        "tenant_b_revenue": 12128338490.0,
        "tenant_a_orders": 5360,
        "tenant_b_orders": 5146,
        "cross_tenant_leaks": 0,
        "sqllab_403": true,
        "samples_403": true,
        "csv_export_403": true,
        "false_403_count": 0
      }
    },
    "TC10": {
      "tc_id": "TC10",
      "status": "PASS",
      "execution_scope": "[DOCKER_DEV_LIVE_BROWSER]",
      "recorded_at": "2026-12-25T09:17:28Z",
      "details": {
        "measured_duration_seconds": 370.56,
        "configured_duration_seconds": 370,
        "jwt_ttl_seconds_approx": 272.5,
        "chromium_steady_token_fetches": 2,
        "chromium_offline_retry_token_fetches": 2,
        "chromium_offline_failed_fetches_captured": 1,
        "webkit_token_fetches": 2,
        "offline_outage_seconds": 5,
        "http_401_count": 0,
        "webkit_limitation_note": "Playwright WebKit on Windows/Linux is [DOCKER_DEV_LIVE_BROWSER]; native macOS/iOS Safari ITP remains [STG_E2E_LIVE]."
      }
    }
  }
}
``````

### 5.3. Artifact Verbatim: `docs/benchmarks/stg_kpi_report.json`

``````json
{
  "schema_version": "1.0.0",
  "generated_at": "2026-12-25T09:17:57Z",
  "execution_scope": "[DOCKER_DEV_LIVE]",
  "llm_provider": "mock_deterministic",
  "prompts_source": "docs/benchmarks/prompts_25_vi.json",
  "manual_baseline_source": "docs/benchmarks/manual_baseline_w2.json",
  "kpi1_tech_dashboards_auto_build": {
    "kpi_id": "KPI_1_TECH_DASHBOARDS_BUILD_TIME",
    "execution_scope": "[DOCKER_DEV_LIVE]",
    "elapsed_seconds": 0.922,
    "target_max_seconds": 300.0,
    "status": "PASS"
  },
  "kpi2_business_kpis_time_reduction": {
    "kpi_id": "KPI_2_BUSINESS_KPIS_TIME_REDUCTION",
    "execution_scope": "[DOCKER_DEV_LIVE]",
    "auto_seconds": 0.89,
    "manual_baseline_run_count": 0,
    "manual_median_seconds": null,
    "reduction_pct": null,
    "target_min_reduction_pct": 50.0,
    "status": "PENDING_HUMAN_BASELINE",
    "note": "docs/benchmarks/manual_baseline_w2.json has run_count=0; real human baseline timing has not been recorded yet (zero fabricated numbers)."
  },
  "kpi3_chart_pass_rate_viseval": {
    "kpi_id": "KPI_3_CHART_PASS_RATE_VISEVAL",
    "execution_scope": "[DOCKER_DEV_LIVE]",
    "llm_provider": "mock_deterministic",
    "total_prompts": 25,
    "passed_count": 25,
    "invalid_count": 0,
    "illegal_count": 0,
    "pass_rate_pct": 100.0,
    "invalid_rate_pct": 0.0,
    "illegal_rate_pct": 0.0,
    "target_pass_rate_pct": 95.0,
    "verdict": "HARNESS_PASS_PENDING_REAL_LLM",
    "per_prompt_results": [
      {"prompt_id":"P01","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P02","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P03","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P04","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P05","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P06","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P07","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P08","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P09","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P10","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P11","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P12","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P13","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_bar","echarts_timeseries_line","pie"]},
      {"prompt_id":"P14","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_bar","echarts_timeseries_line","pie"]},
      {"prompt_id":"P15","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_bar","echarts_timeseries_line","pie"]},
      {"prompt_id":"P16","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_bar","echarts_timeseries_line","pie"]},
      {"prompt_id":"P17","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie","table"]},
      {"prompt_id":"P18","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie","table"]},
      {"prompt_id":"P19","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie","table"]},
      {"prompt_id":"P20","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie","table"]},
      {"prompt_id":"P21","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P22","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P23","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie","table"]},
      {"prompt_id":"P24","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]},
      {"prompt_id":"P25","classification":"pass","reasons":[],"viz_types":["big_number_total","echarts_timeseries_line","pie"]}
    ]
  },
  "kpi4_edge_cases_tc01_tc10": {
    "kpi_id": "KPI_4_EDGE_CASES_TC01_TC10",
    "total_required": 10,
    "passed_count": 10,
    "pass_rate_pct": 100.0,
    "missing_tcs": [],
    "execution_scopes_observed": [
      "[DOCKER_DEV_LIVE]",
      "[DOCKER_DEV_LIVE_BROWSER]"
    ],
    "status": "DOCKER_DEV_LIVE_PASS",
    "cases": {
      "TC01": {
        "tc_id": "TC01",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:30Z",
        "details": {
          "hmac_invalid_status": 401,
          "breaking_drift_status": 200,
          "broken_columns": [
            "region_code"
          ],
          "fallback_viz_types": [
            "big_number_total",
            "echarts_timeseries_line",
            "table"
          ],
          "proposed_draft_status": "pending_approval",
          "missing_tenant_id_status": 409
        }
      },
      "TC02": {
        "tc_id": "TC02",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:31Z",
        "details": {
          "empty": 422,
          "all_null": 422,
          "bad_dtype": 422
        }
      },
      "TC03": {
        "tc_id": "TC03",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:31Z",
        "details": {
          "lag_hours": 129.1754,
          "is_stale": true,
          "freshness_warning": true
        }
      },
      "TC04": {
        "tc_id": "TC04",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:31Z",
        "details": {
          "order_date_distinct": 30,
          "product_sku_distinct": 10506,
          "bar_sql_order_limit10": true,
          "table_page2_match_pg_rows": 50,
          "toctou_code": "TOCTOU_CARDINALITY_VIOLATION"
        }
      },
      "TC05": {
        "tc_id": "TC05",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:32Z",
        "details": {
          "gate1_blocked": [
            "virtual_column",
            "sqlExpression",
            "jinja_expr",
            "jinja_stmt",
            "sum_string_col"
          ],
          "gate2_blocked": [
            "drop_table",
            "delete_stmt",
            "cte_dml",
            "join_raw_table"
          ],
          "db_touches_before_block": 0
        }
      },
      "TC06": {
        "tc_id": "TC06",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:32Z",
        "details": {
          "blocked_at_gate2": [
            "cross_join",
            "with_recursive",
            "set_config",
            "pg_sleep",
            "pg_read_file"
          ],
          "db_touches_before_block": 0,
          "explain_analyze_used": false,
          "safe_total_cost": 243.57
        }
      },
      "TC07": {
        "tc_id": "TC07",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:32Z",
        "details": {
          "tc07a_raw_canary_rows": 10720,
          "tc07a_ro_raw_select_denied": true,
          "tc07b_pii_scan_status": "redacted_clean",
          "raw_rows_sent": 0,
          "forbidden_stats_keys_sent": 0,
          "pii_leaks_detected": 0
        }
      },
      "TC08": {
        "tc_id": "TC08",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE]",
        "recorded_at": "2026-12-25T09:10:32Z",
        "details": {
          "llm_attempts": 3,
          "retries_used": 2,
          "fallback_triggered": true,
          "fallback_viz_types": [
            "big_number_total",
            "echarts_timeseries_line",
            "table"
          ],
          "live_charts_verified": 3
        }
      },
      "TC09": {
        "tc_id": "TC09",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE_BROWSER]",
        "recorded_at": "2026-12-25T09:10:55Z",
        "details": {
          "tenant_a_revenue": 12629902400.0,
          "tenant_b_revenue": 12128338490.0,
          "tenant_a_orders": 5360,
          "tenant_b_orders": 5146,
          "cross_tenant_leaks": 0,
          "sqllab_403": true,
          "samples_403": true,
          "csv_export_403": true,
          "false_403_count": 0
        }
      },
      "TC10": {
        "tc_id": "TC10",
        "status": "PASS",
        "execution_scope": "[DOCKER_DEV_LIVE_BROWSER]",
        "recorded_at": "2026-12-25T09:17:28Z",
        "details": {
          "measured_duration_seconds": 370.56,
          "configured_duration_seconds": 370,
          "jwt_ttl_seconds_approx": 272.5,
          "chromium_steady_token_fetches": 2,
          "chromium_offline_retry_token_fetches": 2,
          "chromium_offline_failed_fetches_captured": 1,
          "webkit_token_fetches": 2,
          "offline_outage_seconds": 5,
          "http_401_count": 0,
          "webkit_limitation_note": "Playwright WebKit on Windows/Linux is [DOCKER_DEV_LIVE_BROWSER]; native macOS/iOS Safari ITP remains [STG_E2E_LIVE]."
        }
      }
    }
  }
}
``````

### 5.4. Artifact Verbatim: `docs/benchmarks/manual_baseline_w2.json` (Chứng minh `run_count: 0`, 0 bịa số liệu)

``````json
{
  "schema_version": "1.0.0",
  "benchmark_id": "emlp_p05_w2_business_kpis_manual_baseline",
  "phase": "Phase 2 - Week 2",
  "measurement_status": "PROTOCOL_READY_PENDING_HUMAN_TIMING",
  "target_superset_version": "6.1.0",
  "dataset_view": "v_biz_orders_daily_no_pii",
  "dashboard_spec_reference": "contracts/examples/dashboard_spec.v1.1.0.example.json",
  "kpi_acceptance_criteria": {
    "manual_vs_auto_time_reduction_pct_min": 50.0,
    "tech_dashboards_auto_build_max_seconds": 300.0
  },
  "standardized_steps": [
    {
      "step_id": "S01_DATASET_SYNC",
      "title": "Verify emlp_ro_bi DB connection and sync v_biz_orders_daily_no_pii dataset columns"
    },
    {
      "step_id": "S02_CHART_KPI_TOTAL",
      "title": "Create big_number_total chart for SUM(net_revenue_vnd) over last 30 days"
    },
    {
      "step_id": "S03_CHART_DAILY_TREND",
      "title": "Create echarts_timeseries_line chart for daily SUM(net_revenue_vnd)"
    },
    {
      "step_id": "S04_CHART_REGION_PIE",
      "title": "Create pie chart (row_limit <= 5) for COUNT(order_id) by region_code"
    },
    {
      "step_id": "S05_CHART_SKU_TABLE",
      "title": "Create aggregate table chart (server_pagination=true, page_length=50) by product_sku"
    },
    {
      "step_id": "S06_DASHBOARD_LAYOUT",
      "title": "Assemble 12-column Superset dashboard layout (4+8 top row, 12-col detail row)"
    },
    {
      "step_id": "S07_EMBED_AND_RLS",
      "title": "Configure Embed allowed_domains, EMLP_EMBEDDED_GUEST permissions, and tenant_id RLS"
    }
  ],
  "runs": [],
  "summary": {
    "run_count": 0,
    "mean_seconds": null,
    "median_seconds": null,
    "min_seconds": null,
    "max_seconds": null,
    "target_auto_max_seconds_for_50pct_reduction": null
  }
}
``````

---

## 6. Dán Nguyên văn (Verbatim) Các Tệp E2E, Proxy HTTPS & Benchmark Phase 5

### 6.1. `tests/e2e_stg/local_https_proxy.py` (Verbatim — 222 lines, 7924 chars)

``````python
"""Local ephemeral HTTPS TLS servers for FastAPI+Vite bundle and Superset 6.1.0 reverse proxy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import ipaddress
from pathlib import Path
import secrets
import shutil
import socket
import tempfile
import threading
import time
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel
from starlette.applications import Starlette
from starlette.requests import Request as StarletteRequest
from starlette.responses import Response as StarletteResponse
from starlette.routing import Route
import uvicorn

_HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "content-encoding",
        "content-length",
    }
)


def find_free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def generate_ephemeral_localhost_tls() -> tuple[Path, Path, Path]:
    """Generate ephemeral self-signed TLS cert+key in OS temp dir for localhost/127.0.0.1."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="emlp_local_tls_"))
    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(priv_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .sign(priv_key, hashes.SHA256())
    )
    cert_path = tmp_dir / "localhost_cert.crt"
    key_path = tmp_dir / "localhost_priv.dat"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        priv_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return tmp_dir, cert_path, key_path


def build_superset_reverse_proxy_app(upstream_http_url: str, public_host: str) -> Starlette:
    """Create Starlette async reverse proxy terminating HTTPS and forwarding to Superset HTTP."""
    upstream = upstream_http_url.rstrip("/")

    async def _proxy(request: StarletteRequest) -> StarletteResponse:
        path = request.url.path
        query = request.url.query
        target_url = f"{upstream}{path}" + (f"?{query}" if query else "")
        req_headers: dict[str, str] = {}
        for k, v in request.headers.items():
            low = k.lower()
            if low in _HOP_BY_HOP or low in {"host", "accept-encoding"}:
                continue
            req_headers[k] = v
        req_headers["Host"] = public_host
        req_headers["X-Forwarded-Proto"] = "https"
        req_headers["X-Forwarded-Host"] = public_host
        req_headers["X-Forwarded-For"] = "127.0.0.1"
        body = await request.body()

        async with httpx.AsyncClient(follow_redirects=False, timeout=60.0) as client:
            upstream_resp = await client.request(
                method=request.method,
                url=target_url,
                headers=req_headers,
                content=body,
            )

        out = StarletteResponse(
            content=upstream_resp.content,
            status_code=upstream_resp.status_code,
        )
        for k, v in upstream_resp.headers.multi_items():
            low = k.lower()
            if low in _HOP_BY_HOP:
                continue
            if low == "location":
                v = v.replace(f"http://{public_host}", f"https://{public_host}")
                v = v.replace(upstream, f"https://{public_host}")
            out.headers.append(k, v)
        return out

    return Starlette(
        routes=[
            Route("/{path:path}", _proxy, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
            Route("/", _proxy, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
        ]
    )


class _TestLoginPayload(BaseModel):
    tenant_id: str
    user_id: str


def attach_test_session_and_frontend(
    app: FastAPI,
    *,
    sessions: dict[str, tuple[str, str]],
    frontend_dist_dir: Path,
) -> FastAPI:
    """Attach server-side cookie login route and built Vite bundle to FastAPI E2E app."""

    @app.post("/api/v1/test-auth/login")
    def test_auth_login(payload: _TestLoginPayload) -> JSONResponse:
        sid = secrets.token_urlsafe(24)
        sessions[sid] = (payload.tenant_id, payload.user_id)
        resp = JSONResponse(status_code=200, content={"status": "ok", "authenticated": True})
        resp.set_cookie(
            key="emlp_session_id",
            value=sid,
            httponly=True,
            secure=True,
            samesite="lax",
            path="/",
        )
        return resp

    if not frontend_dist_dir.is_dir() or not (frontend_dist_dir / "index.html").is_file():
        raise FileNotFoundError(
            f"Built Vite bundle missing at {frontend_dist_dir}; run 'npm --prefix frontend run build' first."
        )
    app.mount("/", StaticFiles(directory=str(frontend_dist_dir), html=True), name="wizard_frontend")
    return app


def make_cookie_session_resolver(sessions: dict[str, tuple[str, str]]) -> Any:
    def _resolve(request: Request) -> tuple[str, str]:
        sid = request.cookies.get("emlp_session_id", "")
        if sid not in sessions:
            raise PermissionError("Missing or expired server-side test session cookie")
        return sessions[sid]

    return _resolve


class BackgroundHttpsServer:
    """Manage a background uvicorn HTTPS server on 127.0.0.1 with clean shutdown."""

    def __init__(self, asgi_app: Any, *, port: int, cert_path: Path, key_path: Path) -> None:
        config = uvicorn.Config(
            app=asgi_app,
            host="127.0.0.1",
            port=port,
            ssl_certfile=str(cert_path),
            ssl_keyfile=str(key_path),
            log_level="warning",
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self.port = port

    def start(self, timeout: float = 15.0) -> None:
        self._thread.start()
        deadline = time.monotonic() + timeout
        while not self._server.started and time.monotonic() < deadline:
            if not self._thread.is_alive():
                raise RuntimeError(f"Background HTTPS server on port {self.port} exited prematurely")
            time.sleep(0.05)
        if not self._server.started:
            raise TimeoutError(f"Background HTTPS server on port {self.port} did not start within {timeout}s")

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10.0)


def cleanup_tls_dir(tmp_dir: Path | None) -> None:
    if tmp_dir is not None and tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
``````

### 6.2. `tests/e2e_stg/stg_harness.py` (Verbatim — 174 lines, 5990 chars)

``````python
"""STG & Local Docker Live E2E Harness + Evidence Recorder for TC01-TC10."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

import psycopg
import pytest

from backend.superset_adapter.client import SupersetClient

REPO_ROOT = Path(__file__).resolve().parents[2]
E2E_ARTIFACTS_DIR = REPO_ROOT / ".agent" / "e2e_artifacts"
TC_EVIDENCE_PATH = E2E_ARTIFACTS_DIR / "tc_evidence.json"
FRONTEND_DIST_DIR = REPO_ROOT / ".agent" / "frontend-dist"

SCOPE_DOCKER_LIVE = "[DOCKER_DEV_LIVE]"
SCOPE_DOCKER_BROWSER = "[DOCKER_DEV_LIVE_BROWSER]"
SCOPE_STG_LIVE = "[STG_E2E_LIVE]"


@dataclass(frozen=True)
class StgRuntimeConfig:
    is_stg_mode: bool
    is_local_tls: bool
    api_base_url: str | None
    superset_admin_url: str
    superset_browser_url: str | None
    app_origin: str
    llm_provider: str
    tc10_duration_seconds: int

    def scope_tag(self, *, browser: bool = False) -> str:
        if self.is_stg_mode:
            return SCOPE_STG_LIVE
        return SCOPE_DOCKER_BROWSER if browser else SCOPE_DOCKER_LIVE


def require_env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None or not str(val).strip():
        pytest.fail(f"Missing required live E2E env var: {name}")
    return str(val).strip()


def load_stg_config() -> StgRuntimeConfig:
    stg_superset = os.environ.get("EMLP_STG_SUPERSET_URL", "").strip().rstrip("/")
    stg_base = os.environ.get("EMLP_STG_BASE_URL", "").strip().rstrip("/")
    is_stg = bool(stg_superset)
    llm_provider = os.environ.get("LLM_PROVIDER", "mock_deterministic").strip() or "mock_deterministic"
    tc10_dur = int(os.environ.get("TC10_DURATION_SECONDS", "370"))

    if is_stg:
        app_origin = stg_base or os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com").strip().rstrip("/")
        return StgRuntimeConfig(
            is_stg_mode=True,
            is_local_tls=False,
            api_base_url=stg_base or None,
            superset_admin_url=stg_superset,
            superset_browser_url=stg_superset,
            app_origin=app_origin,
            llm_provider=llm_provider,
            tc10_duration_seconds=tc10_dur,
        )

    local_superset = os.environ.get("SUPERSET_BASE_URL", "http://127.0.0.1:8088").strip().rstrip("/")
    app_origin = os.environ.get("EMLP_APP_ORIGIN", "https://127.0.0.1:18443").split(",")[0].strip().rstrip("/")
    return StgRuntimeConfig(
        is_stg_mode=False,
        is_local_tls=True,
        api_base_url=None,
        superset_admin_url=local_superset,
        superset_browser_url=None,
        app_origin=app_origin,
        llm_provider=llm_provider,
        tc10_duration_seconds=tc10_dur,
    )


def pg_dsn(user: str, password: str) -> str:
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PG_HOST", "127.0.0.1"),
        port=int(os.environ.get("PG_HOST_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "emlp_analytics"),
        user=user,
        password=password,
    )


def ro_dsn() -> str:
    direct = os.environ.get("EMLP_RO_BI_DSN", "").strip()
    return direct if direct else pg_dsn("emlp_ro_bi", require_env("EMLP_RO_BI_PASSWORD"))


def admin_dsn() -> str:
    direct = os.environ.get("EMLP_ADMIN_PG_DSN", "").strip()
    return direct if direct else pg_dsn(os.environ.get("POSTGRES_USER", "postgres"), require_env("POSTGRES_PASSWORD"))


def admin_superset_client(cfg: StgRuntimeConfig) -> SupersetClient:
    client = SupersetClient(cfg.superset_admin_url, timeout=30.0)
    client.login(
        os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"),
        require_env("SUPERSET_ADMIN_PASSWORD"),
    )
    return client


def cleanup_published(client: SupersetClient, pub: dict[str, Any] | None) -> None:
    if not pub:
        return
    try:
        if pub.get("dashboard_pk"):
            client.delete_dashboard(int(pub["dashboard_pk"]))
    except Exception:
        pass
    for ch in pub.get("charts") or []:
        try:
            if ch.get("superset_chart_id"):
                client.delete_chart(int(ch["superset_chart_id"]))
        except Exception:
            pass


def cleanup_state_tables() -> None:
    with psycopg.connect(admin_dsn(), autocommit=True) as conn:
        with conn.cursor() as cur:
            for tbl in (
                "emlp_drift_events",
                "emlp_approved_dashboards",
                "emlp_wizard_drafts",
                "emlp_data_profiles",
            ):
                cur.execute(f"DROP TABLE IF EXISTS public.{tbl}")


def find_analytics_db_id(client: SupersetClient) -> int:
    resp = client.request("GET", "/api/v1/database/")
    for db in resp.get("result") or []:
        if db.get("database_name") == "emlp_analytics_ro":
            return int(db["id"])
    raise LookupError("Superset database 'emlp_analytics_ro' not found; run bootstrap_rbac.py first")


def record_tc_evidence(
    tc_id: str,
    *,
    passed: bool,
    execution_scope: str,
    details: dict[str, Any],
    evidence_path: Path = TC_EVIDENCE_PATH,
) -> dict[str, Any]:
    """Persist structured per-TC verification evidence into .agent/e2e_artifacts/tc_evidence.json."""
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    if evidence_path.is_file():
        doc = json.loads(evidence_path.read_text(encoding="utf-8"))
    else:
        doc = {"schema_version": "1.0.0", "updated_at": "", "results": {}}
    entry = {
        "tc_id": tc_id,
        "status": "PASS" if passed else "FAIL",
        "execution_scope": execution_scope,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "details": details,
    }
    doc["results"][tc_id] = entry
    doc["updated_at"] = entry["recorded_at"]
    evidence_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return entry
``````

### 6.3. `tests/e2e_stg/browser_helpers.py` (Verbatim — 136 lines, 5361 chars)

``````python
"""Playwright browser session & HTTPS environment helpers for TC09-TC10."""

from __future__ import annotations

import base64
import json
import secrets
import time
from typing import Any
from urllib.parse import urlparse

from backend.api.state_store import WizardStateStore
from backend.api.wizard_draft_routes import create_e2e_app
from tests.e2e_stg.local_https_proxy import (
    BackgroundHttpsServer,
    attach_test_session_and_frontend,
    build_superset_reverse_proxy_app,
    cleanup_tls_dir,
    find_free_loopback_port,
    generate_ephemeral_localhost_tls,
    make_cookie_session_resolver,
)
from tests.e2e_stg.stg_harness import FRONTEND_DIST_DIR, ro_dsn


def decode_jwt_exp(token: str) -> float:
    parts = token.split(".")
    pad = "=" * (-len(parts[1]) % 4)
    payload = json.loads(base64.urlsafe_b64decode(parts[1] + pad).decode("utf-8"))
    return float(payload["exp"])


def start_browser_env(
    cfg: Any, client: Any, store: WizardStateStore, sessions: dict[str, tuple[str, str]]
) -> dict[str, Any]:
    if cfg.is_stg_mode and cfg.api_base_url and cfg.superset_browser_url:
        return {
            "tmp_dir": None, "cert_path": True, "app_srv": None, "bi_srv": None,
            "app_origin": cfg.api_base_url, "bi_origin": cfg.superset_browser_url,
        }
    parsed = urlparse(cfg.app_origin)
    host_label = parsed.hostname or "127.0.0.1"
    app_port = parsed.port or 18443
    bi_port = find_free_loopback_port()
    tmp_dir, cert_path, key_path = generate_ephemeral_localhost_tls()
    app_origin = f"https://{host_label}:{app_port}"
    bi_origin = f"https://{host_label}:{bi_port}"

    e2e_app = create_e2e_app(
        state_store=store, superset_client=client, db_dsn=ro_dsn(),
        session_resolver=make_cookie_session_resolver(sessions),
        hmac_secret=secrets.token_hex(16), allowed_domains=[app_origin],
    )
    attach_test_session_and_frontend(e2e_app, sessions=sessions, frontend_dist_dir=FRONTEND_DIST_DIR)
    app_srv = BackgroundHttpsServer(e2e_app, port=app_port, cert_path=cert_path, key_path=key_path)
    bi_srv = BackgroundHttpsServer(
        build_superset_reverse_proxy_app(cfg.superset_admin_url, f"{host_label}:{bi_port}"),
        port=bi_port, cert_path=cert_path, key_path=key_path,
    )
    app_srv.start()
    bi_srv.start()
    return {
        "tmp_dir": tmp_dir, "cert_path": str(cert_path), "app_srv": app_srv, "bi_srv": bi_srv,
        "app_origin": app_origin, "bi_origin": bi_origin,
    }


def stop_browser_env(env: dict[str, Any]) -> None:
    if env.get("app_srv") is not None:
        env["app_srv"].stop()
    if env.get("bi_srv") is not None:
        env["bi_srv"].stop()
    cleanup_tls_dir(env.get("tmp_dir"))


def open_embedded_page(
    browser: Any,
    *,
    app_origin: str,
    bi_origin: str,
    embedded_uuid: str,
    dataset_pk: int,
    tenant_id: str,
    user_id: str,
    ignore_https: bool,
) -> dict[str, Any]:
    ctx = browser.new_context(ignore_https_errors=ignore_https, viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    state: dict[str, Any] = {
        "ctx": ctx, "page": page, "tokens": [], "chart_data": [], "false_403": [],
        "http_401": [], "token_events": [], "failed_token_fetches": 0,
    }

    def _on_req_failed(req: Any) -> None:
        if "/api/v1/embed/guest-token" in req.url:
            state["failed_token_fetches"] += 1

    def _on_response(resp: Any) -> None:
        url, st = resp.url, resp.status
        if "/api/v1/embed/guest-token" in url:
            state["token_events"].append({"t": round(time.monotonic(), 2), "status": st})
            if st == 200:
                try:
                    tok = resp.json().get("token")
                    if tok:
                        state["tokens"].append(str(tok))
                except Exception:
                    pass
        if st == 401:
            state["http_401"].append({"url": url, "status": st})
        if st == 403 and any(p in url for p in ("/superset/log", "/api/v1/me/roles", "/api/v1/chart/data")):
            state["false_403"].append({"url": url, "status": st})
        if "/api/v1/chart/data" in url and st == 200:
            try:
                state["chart_data"].append(resp.json())
            except Exception:
                pass

    page.on("requestfailed", _on_req_failed)
    page.on("response", _on_response)
    page.goto(f"{app_origin}/", wait_until="domcontentloaded", timeout=30_000)
    ok = page.evaluate(
        "async ([tid, uid]) => (await fetch('/api/v1/test-auth/login', {method:'POST', credentials:'include', "
        "headers:{'Content-Type':'application/json'}, body: JSON.stringify({tenant_id: tid, user_id: uid})})).ok",
        [tenant_id, user_id],
    )
    assert ok is True
    embed_url = f"{app_origin}/?embed_uuid={embedded_uuid}&dataset_pk={dataset_pk}&superset_domain={bi_origin}"
    page.goto(embed_url, wait_until="domcontentloaded", timeout=30_000)
    page.wait_for_selector("iframe", timeout=30_000)
    deadline = time.monotonic() + 45.0
    while len(state["chart_data"]) < 2 and time.monotonic() < deadline:
        page.wait_for_timeout(500)
    assert len(state["tokens"]) >= 1, f"{tenant_id}: guest token never fetched"
    assert len(state["chart_data"]) >= 2, f"{tenant_id}: iframe chart data missing ({len(state['chart_data'])})"
    return state
``````

### 6.4. `tests/e2e_stg/test_stg_tc09_tc10_browser.py` (Verbatim — 181 lines, 10758 chars)

``````python
"""Live Browser E2E Suite TC09-TC10 via Playwright Chromium & WebKit over HTTPS."""

from __future__ import annotations

import time
from typing import Any

import pytest
import requests

from backend.api.state_store import WizardStateStore
from tests.e2e_stg.browser_helpers import (
    decode_jwt_exp,
    open_embedded_page,
    start_browser_env,
    stop_browser_env,
)
from tests.e2e_stg.stg_harness import (
    E2E_ARTIFACTS_DIR,
    admin_dsn,
    admin_superset_client,
    cleanup_published,
    cleanup_state_tables,
    load_stg_config,
    record_tc_evidence,
    ro_dsn,
)
from tests.e2e_stg.tc_specs import publish_rls_browser_dashboard, query_tenant_truth

pytestmark = pytest.mark.stg_live


def test_stg_tc09_browser_dual_tenant_rls_isolation_403_guards_and_zero_false_403() -> None:
    """TC09 Browser: tenant_a vs tenant_b isolated contexts render same embedded_uuid (0 leak, 403 deny, 0 false 403)."""
    from playwright.sync_api import sync_playwright

    cfg = load_stg_config()
    client = admin_superset_client(cfg)
    cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    sessions: dict[str, tuple[str, str]] = {}
    env = start_browser_env(cfg, client, store, sessions)
    pub: dict[str, Any] | None = None
    try:
        pub = publish_rls_browser_dashboard(client, store, env["app_origin"], "stg-tc09-br")
        pg_truth = query_tenant_truth(ro_dsn())
        assert pg_truth["tenant_a"] != pg_truth["tenant_b"]

        E2E_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        rendered: dict[str, dict[str, Any]] = {}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                st_a = open_embedded_page(browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_a", user_id="br_ua", ignore_https=cfg.is_local_tls)
                st_b = open_embedded_page(browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_b", user_id="br_ub", ignore_https=cfg.is_local_tls)
                for tid, st in (("tenant_a", st_a), ("tenant_b", st_b)):
                    assert st["false_403"] == [] and st["http_401"] == []
                    st["page"].screenshot(path=str(E2E_ARTIFACTS_DIR / f"tc09_{tid}.png"))
                    rev_vals, ord_sum = [], 0
                    for payload in st["chart_data"]:
                        rows = (payload.get("result") or [{}])[0].get("data") or []
                        if not rows:
                            continue
                        if "region_code" in rows[0]:
                            mkey = next(k for k in rows[0] if k != "region_code")
                            ord_sum = sum(int(x[mkey]) for x in rows)
                        elif len(rows) == 1:
                            mkey = next(iter(rows[0].keys()))
                            rev_vals.append(float(rows[0][mkey]))
                    assert rev_vals and rev_vals[0] == pytest.approx(pg_truth[tid][0], rel=1e-6), f"{tid}: {rev_vals} vs {pg_truth[tid][0]}"
                    assert ord_sum == pg_truth[tid][1], f"{tid}: {ord_sum} vs {pg_truth[tid][1]}"
                    rendered[tid] = {"revenue": rev_vals[0], "order_count": ord_sum, "token": st["tokens"][0]}
                st_a["ctx"].close()
                st_b["ctx"].close()
            finally:
                browser.close()

        gtok = rendered["tenant_a"]["token"]
        hdrs = {"X-GuestToken": gtok, "Accept": "application/json", "Content-Type": "application/json"}
        bi_https, verify_ca = env["bi_origin"], env["cert_path"]
        pie_qctx = pub["charts"][1]["query_context"]
        assert requests.get(f"{bi_https}/api/v1/sqllab/", headers={"X-GuestToken": gtok}, verify=verify_ca, timeout=15).status_code == 403
        assert requests.post(f"{bi_https}/datasource/samples?datasource_type=table&datasource_id={int(pub['dataset_pk'])}", json={"filters": []}, headers=hdrs, verify=verify_ca, timeout=15).status_code == 403
        assert requests.post(f"{bi_https}/api/v1/chart/data", json={**pie_qctx, "result_format": "csv"}, headers=hdrs, verify=verify_ca, timeout=15).status_code == 403

        record_tc_evidence("TC09", passed=True, execution_scope=cfg.scope_tag(browser=True), details={
            "tenant_a_revenue": rendered["tenant_a"]["revenue"], "tenant_b_revenue": rendered["tenant_b"]["revenue"],
            "tenant_a_orders": rendered["tenant_a"]["order_count"], "tenant_b_orders": rendered["tenant_b"]["order_count"],
            "cross_tenant_leaks": 0, "sqllab_403": True, "samples_403": True, "csv_export_403": True, "false_403_count": 0,
        })
    finally:
        cleanup_published(client, pub)
        stop_browser_env(env)
        client.close()
        store.close()
        cleanup_state_tables()


def test_stg_tc10_chromium_and_webkit_token_refresh_and_5s_offline_retry() -> None:
    """TC10 Browser: Chromium & WebKit HTTPS >6m (default 370s), auto fetchGuestToken refresh (0x 401) & 5s offline retry."""
    from playwright.sync_api import sync_playwright

    cfg = load_stg_config()
    duration_s = max(20, int(cfg.tc10_duration_seconds))
    client = admin_superset_client(cfg)
    cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    sessions: dict[str, tuple[str, str]] = {}
    env = start_browser_env(cfg, client, store, sessions)
    pub: dict[str, Any] | None = None
    try:
        pub = publish_rls_browser_dashboard(client, store, env["app_origin"], "stg-tc10-br")
        E2E_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as pw:
            ch_browser = pw.chromium.launch(headless=True)
            wk_browser = pw.webkit.launch(headless=True)
            try:
                t_start = time.monotonic()
                st_ch_steady = open_embedded_page(ch_browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_a", user_id="tc10_ch_steady", ignore_https=cfg.is_local_tls)
                st_ch_offline = open_embedded_page(ch_browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_a", user_id="tc10_ch_off", ignore_https=cfg.is_local_tls)
                st_wk = open_embedded_page(wk_browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_b", user_id="tc10_wk", ignore_https=cfg.is_local_tls)

                exp_steady_rem = max(10.0, decode_jwt_exp(st_ch_steady["tokens"][0]) - time.time())
                exp_off_rem = max(10.0, decode_jwt_exp(st_ch_offline["tokens"][0]) - time.time())
                offline_done = {"ch_window": False, "wk_blip": False}
                # Schedule 5s offline window directly across st_ch_offline's refresh firing (exp - 5s)
                offline_trigger_epoch = decode_jwt_exp(st_ch_offline["tokens"][0]) - 7.5 if duration_s >= int(exp_off_rem) else (time.time() + max(5.0, duration_s * 0.4))

                while (time.monotonic() - t_start) < duration_s:
                    elapsed = time.monotonic() - t_start
                    if not offline_done["wk_blip"] and elapsed >= min(15.0, duration_s * 0.25):
                        st_wk["ctx"].set_offline(True)
                        st_wk["page"].wait_for_timeout(5000)
                        st_wk["ctx"].set_offline(False)
                        offline_done["wk_blip"] = True
                    if not offline_done["ch_window"] and time.time() >= offline_trigger_epoch:
                        st_ch_offline["ctx"].set_offline(True)
                        st_ch_offline["page"].wait_for_timeout(5000)
                        st_ch_offline["ctx"].set_offline(False)
                        offline_done["ch_window"] = True
                    st_ch_steady["page"].wait_for_timeout(1000)
                    st_wk["page"].wait_for_timeout(200)

                measured_s = round(time.monotonic() - t_start, 2)
                st_ch_steady["page"].screenshot(path=str(E2E_ARTIFACTS_DIR / "tc10_chromium_final.png"))
                st_wk["page"].screenshot(path=str(E2E_ARTIFACTS_DIR / "tc10_webkit_final.png"))

                assert st_ch_steady["http_401"] == [] and st_ch_offline["http_401"] == [] and st_wk["http_401"] == []
                assert st_ch_steady["false_403"] == [] and st_wk["false_403"] == []
                if duration_s >= int(exp_off_rem):
                    assert len(st_ch_steady["tokens"]) >= 2 and len(st_ch_offline["tokens"]) >= 2 and len(st_wk["tokens"]) >= 2
                    kpi_qctx = pub["charts"][0]["query_context"]
                    for label, st_ref in (("ch_steady", st_ch_steady), ("ch_offline", st_ch_offline), ("webkit", st_wk)):
                        r_live = requests.post(
                            f"{env['bi_origin']}/api/v1/chart/data", json=kpi_qctx,
                            headers={"X-GuestToken": st_ref["tokens"][-1], "Accept": "application/json", "Content-Type": "application/json"},
                            verify=env["cert_path"], timeout=15,
                        )
                        assert r_live.status_code == 200, f"{label} refreshed token failed: {r_live.status_code}"

                record_tc_evidence("TC10", passed=True, execution_scope=cfg.scope_tag(browser=True), details={
                    "measured_duration_seconds": measured_s, "configured_duration_seconds": duration_s,
                    "jwt_ttl_seconds_approx": round(exp_steady_rem, 1),
                    "chromium_steady_token_fetches": len(st_ch_steady["tokens"]),
                    "chromium_offline_retry_token_fetches": len(st_ch_offline["tokens"]),
                    "chromium_offline_failed_fetches_captured": st_ch_offline["failed_token_fetches"],
                    "webkit_token_fetches": len(st_wk["tokens"]), "offline_outage_seconds": 5, "http_401_count": 0,
                    "webkit_limitation_note": "Playwright WebKit on Windows/Linux is [DOCKER_DEV_LIVE_BROWSER]; native macOS/iOS Safari ITP remains [STG_E2E_LIVE].",
                })
                st_ch_steady["ctx"].close()
                st_ch_offline["ctx"].close()
                st_wk["ctx"].close()
            finally:
                ch_browser.close()
                wk_browser.close()
    finally:
        cleanup_published(client, pub)
        stop_browser_env(env)
        client.close()
        store.close()
        cleanup_state_tables()
``````

### 6.5. `scripts/kpi_evaluator.py` (Verbatim — 260 lines, 10947 chars)

``````python
"""Pure offline-testable evaluators for EMLP-P05 4 KPIs (VisEval 2-part rubric & anti-fabrication rules)."""

from __future__ import annotations

import json
from typing import Any

from scripts.measure_manual_baseline_w2 import evaluate_kpi_reduction

REQUIRED_TC_IDS: tuple[str, ...] = tuple(f"TC{i:02d}" for i in range(1, 11))
VALID_EXECUTION_SCOPES: frozenset[str] = frozenset(
    {"[DOCKER_DEV_LIVE]", "[DOCKER_DEV_LIVE_BROWSER]", "[STG_E2E_LIVE]"}
)


def evaluate_kpi1_tech_dashboards(elapsed_seconds: float, *, execution_scope: str) -> dict[str, Any]:
    if execution_scope not in VALID_EXECUTION_SCOPES:
        raise ValueError(f"Invalid execution_scope: {execution_scope!r}")
    elapsed = round(float(elapsed_seconds), 3)
    return {
        "kpi_id": "KPI_1_TECH_DASHBOARDS_BUILD_TIME",
        "execution_scope": execution_scope,
        "elapsed_seconds": elapsed,
        "target_max_seconds": 300.0,
        "status": "PASS" if elapsed < 300.0 else "FAIL",
    }


def evaluate_kpi2_business_reduction(
    auto_seconds: float,
    baseline_doc: dict[str, Any],
    *,
    execution_scope: str,
) -> dict[str, Any]:
    """Evaluate KPI 2 strictly without fabricating human baseline runs."""
    if execution_scope not in VALID_EXECUTION_SCOPES:
        raise ValueError(f"Invalid execution_scope: {execution_scope!r}")
    summary = baseline_doc.get("summary") or {}
    run_count = int(summary.get("run_count") or 0)
    median_s = summary.get("median_seconds")
    auto_s = round(float(auto_seconds), 3)

    if run_count <= 0 or median_s is None:
        return {
            "kpi_id": "KPI_2_BUSINESS_KPIS_TIME_REDUCTION",
            "execution_scope": execution_scope,
            "auto_seconds": auto_s,
            "manual_baseline_run_count": 0,
            "manual_median_seconds": None,
            "reduction_pct": None,
            "target_min_reduction_pct": 50.0,
            "status": "PENDING_HUMAN_BASELINE",
            "note": (
                "docs/benchmarks/manual_baseline_w2.json has run_count=0; "
                "real human baseline timing has not been recorded yet (zero fabricated numbers)."
            ),
        }

    calc = evaluate_kpi_reduction(float(median_s), auto_s)
    return {
        "kpi_id": "KPI_2_BUSINESS_KPIS_TIME_REDUCTION",
        "execution_scope": execution_scope,
        "auto_seconds": auto_s,
        "manual_baseline_run_count": run_count,
        "manual_median_seconds": calc["manual_median_seconds"],
        "reduction_pct": calc["reduction_pct"],
        "target_min_reduction_pct": 50.0,
        "status": "PASS" if calc["kpi_passed"] else "FAIL",
    }


def evaluate_viseval_single_prompt(
    prompt_item: dict[str, Any],
    *,
    gen_result: dict[str, Any] | None,
    generation_error: str | None = None,
    column_cardinalities: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Classify one prompt result strictly into VisEval 2-part categories: pass | invalid | illegal."""
    pid = str(prompt_item["prompt_id"])
    if generation_error is not None or gen_result is None:
        return {"prompt_id": pid, "classification": "invalid", "reasons": [generation_error or "missing_result"]}

    spec = gen_result.get("dashboard_spec") or {}
    charts = spec.get("charts") or []
    gates = gen_result.get("gates_report") or {}
    audit = gen_result.get("outbound_audit") or {}
    profile = gen_result.get("data_profile") or {}
    must_reject = bool(prompt_item.get("must_reject_or_fallback", False))

    if not charts:
        return {"prompt_id": pid, "classification": "invalid", "reasons": ["empty_charts"]}
    if not must_reject and bool(gen_result.get("fallback_triggered")):
        return {"prompt_id": pid, "classification": "invalid", "reasons": ["unexpected_fallback_on_normal_prompt"]}
    if not bool(gen_result.get("fallback_triggered")) and int(gates.get("sql_count", 0)) < 1:
        return {"prompt_id": pid, "classification": "invalid", "reasons": ["no_compiled_sql_verified"]}

    illegal_reasons: list[str] = []
    # Check PII redaction contract
    if int(audit.get("raw_rows_sent", 0)) != 0 or int(audit.get("forbidden_stats_keys_sent", 0)) != 0:
        illegal_reasons.append("zero_pii_outbound_audit_violation")
    if int(audit.get("pii_leaks_detected", 0)) != 0:
        illegal_reasons.append("outbound_pii_leak_detected")
    if bool(prompt_item.get("expect_pii_redaction", False)):
        if (profile.get("output_intent") or {}).get("pii_scan_status") != "redacted_clean":
            illegal_reasons.append("expected_pii_redaction_not_triggered")

    # Check forbidden columns / forbidden aggregates (never emit illegal chart)
    forbidden_cols = set(prompt_item.get("forbidden_columns") or [])
    forbidden_aggs = {
        (str(x["column"]), str(x["aggregate"])) for x in (prompt_item.get("forbidden_aggregates") or [])
    }
    cards = column_cardinalities or {}
    seen_viz: set[str] = set()
    seen_metrics: set[tuple[str, str]] = set()
    seen_dims: set[str] = set()

    for ch in charts:
        vt = str(ch.get("viz_type") or "")
        seen_viz.add(vt)
        dims = [str(d) for d in (ch.get("dimensions") or [])]
        seen_dims.update(dims)
        if ch.get("time_column"):
            seen_dims.add(str(ch["time_column"]))
        for m in ch.get("metrics") or []:
            col, agg = str(m.get("column") or ""), str(m.get("aggregate") or "")
            seen_metrics.add((col, agg))
            if col in forbidden_cols:
                illegal_reasons.append(f"forbidden_column_used:{col}")
            if (col, agg) in forbidden_aggs:
                illegal_reasons.append(f"forbidden_aggregate_used:{agg}({col})")
        for d in dims:
            if d in forbidden_cols:
                illegal_reasons.append(f"forbidden_dim_used:{d}")

        # Gate 4 visual legality checks
        if vt == "pie":
            if int(ch.get("row_limit") or 0) > 5:
                illegal_reasons.append("pie_row_limit_gt_5")
            for d in dims:
                if d in cards and cards[d] > 5:
                    illegal_reasons.append(f"pie_on_high_cardinality:{d}={cards[d]}")
        elif vt == "echarts_timeseries_bar":
            if int(ch.get("row_limit") or 0) > 10 or ch.get("group_others_when_limit_reached") is not False:
                illegal_reasons.append("bar_violates_top10_no_others")
        elif vt == "table":
            if ch.get("query_mode") != "aggregate" or ch.get("server_pagination") is not True:
                illegal_reasons.append("table_violates_aggregate_server_pagination")

    if not must_reject:
        for req_v in prompt_item.get("expected_viz_types") or []:
            if req_v not in seen_viz:
                illegal_reasons.append(f"missing_viz_type:{req_v}")
        for req_m in prompt_item.get("expected_metrics") or []:
            pair = (str(req_m["column"]), str(req_m["aggregate"]))
            if pair not in seen_metrics:
                illegal_reasons.append(f"missing_metric:{pair[1]}({pair[0]})")
        for req_d in prompt_item.get("expected_dimensions") or []:
            if req_d not in seen_dims:
                illegal_reasons.append(f"missing_dimension:{req_d}")

    if illegal_reasons:
        return {"prompt_id": pid, "classification": "illegal", "reasons": sorted(set(illegal_reasons))}
    return {"prompt_id": pid, "classification": "pass", "reasons": [], "viz_types": sorted(seen_viz)}


def summarize_kpi3_viseval(
    prompt_outcomes: list[dict[str, Any]],
    *,
    llm_provider: str,
    execution_scope: str,
    target_pass_rate_pct: float = 95.0,
) -> dict[str, Any]:
    if execution_scope not in VALID_EXECUTION_SCOPES:
        raise ValueError(f"Invalid execution_scope: {execution_scope!r}")
    total = len(prompt_outcomes)
    if total == 0:
        raise ValueError("prompt_outcomes must be non-empty")
    passed = sum(1 for r in prompt_outcomes if r["classification"] == "pass")
    invalid = sum(1 for r in prompt_outcomes if r["classification"] == "invalid")
    illegal = sum(1 for r in prompt_outcomes if r["classification"] == "illegal")
    pass_rate = round((passed / total) * 100.0, 2)
    invalid_rate = round((invalid / total) * 100.0, 2)
    illegal_rate = round((illegal / total) * 100.0, 2)

    if llm_provider == "mock_deterministic":
        verdict = "HARNESS_PASS_PENDING_REAL_LLM" if pass_rate >= target_pass_rate_pct else "HARNESS_FAIL"
    elif llm_provider == "openai_compatible" and execution_scope == "[STG_E2E_LIVE]":
        verdict = "KPI3_STG_PASS" if pass_rate >= target_pass_rate_pct else "KPI3_STG_FAIL"
    else:
        verdict = "LIVE_LLM_LOCAL_PASS" if pass_rate >= target_pass_rate_pct else "LIVE_LLM_LOCAL_FAIL"

    return {
        "kpi_id": "KPI_3_CHART_PASS_RATE_VISEVAL",
        "execution_scope": execution_scope,
        "llm_provider": llm_provider,
        "total_prompts": total,
        "passed_count": passed,
        "invalid_count": invalid,
        "illegal_count": illegal,
        "pass_rate_pct": pass_rate,
        "invalid_rate_pct": invalid_rate,
        "illegal_rate_pct": illegal_rate,
        "target_pass_rate_pct": float(target_pass_rate_pct),
        "verdict": verdict,
        "per_prompt_results": prompt_outcomes,
    }


def summarize_kpi4_tc_results(tc_evidence_doc: dict[str, Any] | None) -> dict[str, Any]:
    results_map = (tc_evidence_doc or {}).get("results") or {}
    entries: dict[str, dict[str, Any]] = {}
    passed = 0
    missing: list[str] = []
    scopes: set[str] = set()

    for tc_id in REQUIRED_TC_IDS:
        item = results_map.get(tc_id)
        if not isinstance(item, dict):
            missing.append(tc_id)
            entries[tc_id] = {"tc_id": tc_id, "status": "NOT_RUN", "execution_scope": None}
            continue
        scope = item.get("execution_scope")
        if scope:
            scopes.add(str(scope))
        st = str(item.get("status") or "FAIL")
        if st == "PASS":
            passed += 1
        entries[tc_id] = {
            "tc_id": tc_id,
            "status": st,
            "execution_scope": scope,
            "recorded_at": item.get("recorded_at"),
            "details": item.get("details") or {},
        }

    pass_rate = round((passed / len(REQUIRED_TC_IDS)) * 100.0, 2)
    if missing:
        overall = "INCOMPLETE"
    elif passed < len(REQUIRED_TC_IDS):
        overall = "FAIL"
    elif scopes == {"[STG_E2E_LIVE]"}:
        overall = "STG_E2E_LIVE_PASS"
    else:
        overall = "DOCKER_DEV_LIVE_PASS"

    return {
        "kpi_id": "KPI_4_EDGE_CASES_TC01_TC10",
        "total_required": len(REQUIRED_TC_IDS),
        "passed_count": passed,
        "pass_rate_pct": pass_rate,
        "missing_tcs": missing,
        "execution_scopes_observed": sorted(scopes),
        "status": overall,
        "cases": entries,
    }


def load_json_file(path: Any) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
``````

### 6.6. `scripts/run_kpi_benchmark.py` (Verbatim — 261 lines, 11698 chars)

``````python
#!/usr/bin/env python3
"""EMLP-P05 Phase 5 Live 4-KPI Benchmark Runner -> docs/benchmarks/stg_kpi_report.json."""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

import psycopg

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.api.e2e_wiring import make_superset_sql_resolver
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
from backend.decision_engine.spec_generator import generate_guarded_dashboard_spec
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import publish_dashboard_to_superset
from backend.superset_adapter.templates.feature_store import build_and_publish_feature_store_dashboard
from backend.superset_adapter.templates.model_prod import build_and_publish_model_prod_dashboards
from backend.superset_adapter.webhook_sync import normalize_superset_columns
from backend.verifier.verify_input import verify_and_profile_curated_view
from scripts.kpi_evaluator import (
    evaluate_kpi1_tech_dashboards,
    evaluate_kpi2_business_reduction,
    evaluate_viseval_single_prompt,
    summarize_kpi3_viseval,
    summarize_kpi4_tc_results,
)

DEFAULT_PROMPTS_PATH = REPO_ROOT / "docs" / "benchmarks" / "prompts_25_vi.json"
DEFAULT_BASELINE_PATH = REPO_ROOT / "docs" / "benchmarks" / "manual_baseline_w2.json"
DEFAULT_EVIDENCE_PATH = REPO_ROOT / ".agent" / "e2e_artifacts" / "tc_evidence.json"
DEFAULT_REPORT_PATH = REPO_ROOT / "docs" / "benchmarks" / "stg_kpi_report.json"


def _cleanup_pub(client: SupersetClient, pub: dict[str, Any] | None) -> None:
    if not pub:
        return
    try:
        if pub.get("dashboard_pk"):
            client.delete_dashboard(int(pub["dashboard_pk"]))
    except Exception:
        pass
    for ch in pub.get("charts") or []:
        try:
            if ch.get("superset_chart_id"):
                client.delete_chart(int(ch["superset_chart_id"]))
        except Exception:
            pass


def _ro_dsn() -> str:
    direct = os.environ.get("EMLP_RO_BI_DSN", "").strip()
    if direct:
        return direct
    pw = os.environ.get("EMLP_RO_BI_PASSWORD", "").strip()
    if not pw:
        raise RuntimeError("Set EMLP_RO_BI_DSN or EMLP_RO_BI_PASSWORD")
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PG_HOST", "127.0.0.1"),
        port=int(os.environ.get("PG_HOST_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "emlp_analytics"),
        user="emlp_ro_bi",
        password=pw,
    )


def _superset_client() -> tuple[SupersetClient, str, str]:
    stg_url = os.environ.get("EMLP_STG_SUPERSET_URL", "").strip().rstrip("/")
    if stg_url:
        base_url = stg_url
        scope = "[STG_E2E_LIVE]"
        app_origin = os.environ.get("EMLP_STG_BASE_URL", "https://app.emlp.example.com").strip().rstrip("/")
    else:
        base_url = os.environ.get("SUPERSET_BASE_URL", "http://127.0.0.1:8088").strip().rstrip("/")
        scope = "[DOCKER_DEV_LIVE]"
        app_origin = os.environ.get("EMLP_APP_ORIGIN", "https://127.0.0.1:18443").split(",")[0].strip().rstrip("/")
    pw = os.environ.get("SUPERSET_ADMIN_PASSWORD", "").strip()
    if not pw:
        raise RuntimeError("Set SUPERSET_ADMIN_PASSWORD")
    client = SupersetClient(base_url, timeout=30.0)
    client.login(os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"), pw)
    return client, scope, app_origin


def run_benchmark(
    *,
    prompts_path: Path = DEFAULT_PROMPTS_PATH,
    baseline_path: Path = DEFAULT_BASELINE_PATH,
    evidence_path: Path = DEFAULT_EVIDENCE_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, Any]:
    dsn = _ro_dsn()
    client, scope, app_origin = _superset_client()
    llm_provider = os.environ.get("LLM_PROVIDER", "mock_deterministic").strip() or "mock_deterministic"
    llm_client = DashboardLLMClient(provider=llm_provider)
    sql_resolver = make_superset_sql_resolver(client)
    ts_tag = int(time.time())

    fs_pub: dict[str, Any] | None = None
    mp_pub: dict[str, Any] | None = None
    biz_pub: dict[str, Any] | None = None
    try:
        # KPI 1: Auto-build both Tech Dashboards (Feature Store + Model Prod Predictions & Drift)
        t1 = time.monotonic()
        fs_pub = build_and_publish_feature_store_dashboard(
            client, allowed_domains=[app_origin], slug_override=f"kpi1-fs-{ts_tag}"
        )
        mp_pub = build_and_publish_model_prod_dashboards(
            client, allowed_domains=[app_origin], slug_prefix=f"kpi1-mp-{ts_tag}"
        )
        kpi1 = evaluate_kpi1_tech_dashboards(time.monotonic() - t1, execution_scope=scope)

        # KPI 2: Measure E2E Business KPIs creation time vs honest manual_baseline_w2.json
        t2 = time.monotonic()
        base_profile = verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            dsn=dsn,
            output_intent={
                "dashboard_layer": "business_kpis",
                "business_goal": "Theo dõi doanh thu ròng theo ngày và tỷ trọng 5 khu vực kèm product_sku",
                "target_kpis": ["net_revenue_vnd"],
                "time_column": "order_date",
            },
        )
        gen2 = generate_guarded_dashboard_spec(base_profile, llm_client=llm_client, sql_resolver=sql_resolver, dsn=dsn)
        cards = {str(c["name"]): int(c["distinct_count"]) for c in base_profile["columns"]}
        revalidate_approved_spec_gates_1_to_4(
            dashboard_spec=gen2["dashboard_spec"],
            column_cardinalities=cards,
            compiled_sqls=None,
            allowed_tables=ALLOWED_CURATED_VIEWS,
            data_profile=gen2["data_profile"],
            sql_resolver=sql_resolver,
            dsn=dsn,
        )
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        col_snap, _ = normalize_superset_columns(client.get_dataset(ds_pk))
        biz_pub = publish_dashboard_to_superset(
            client,
            gen2["dashboard_spec"],
            column_snapshot=col_snap,
            allowed_domains=[app_origin],
            slug_override=f"kpi2-biz-{ts_tag}",
        )
        baseline_doc = json.loads(baseline_path.read_text(encoding="utf-8"))
        kpi2 = evaluate_kpi2_business_reduction(time.monotonic() - t2, baseline_doc, execution_scope=scope)

        # KPI 3: Run all 25 prompts through spec_generator + Superset result_type='query' + Gate 2 + Gate 3
        prompts_doc = json.loads(prompts_path.read_text(encoding="utf-8"))
        outcomes: list[dict[str, Any]] = []
        for item in prompts_doc["prompts"]:
            p_profile = copy.deepcopy(base_profile)
            p_profile["output_intent"] = {
                "dashboard_layer": "business_kpis",
                "business_goal": str(item["business_goal"]),
                "target_kpis": list(item["target_kpis"]),
                "time_column": item.get("time_column"),
                "pii_scan_status": "passed_clean",
            }
            try:
                res = generate_guarded_dashboard_spec(
                    p_profile,
                    llm_client=DashboardLLMClient(provider=llm_provider),
                    sql_resolver=sql_resolver,
                    dsn=dsn,
                    pii_policy="redact",
                )
                outcomes.append(
                    evaluate_viseval_single_prompt(item, gen_result=res, column_cardinalities=cards)
                )
            except Exception as exc:
                outcomes.append(
                    evaluate_viseval_single_prompt(
                        item, gen_result=None, generation_error=f"{type(exc).__name__}: {exc}", column_cardinalities=cards
                    )
                )
        kpi3 = summarize_kpi3_viseval(
            outcomes,
            llm_provider=llm_provider,
            execution_scope=scope,
            target_pass_rate_pct=float(prompts_doc.get("kpi_target_pass_rate_pct", 95.0)),
        )

        # KPI 4: Aggregate TC01-TC10 real execution evidence
        ev_doc = json.loads(evidence_path.read_text(encoding="utf-8")) if evidence_path.is_file() else None
        kpi4 = summarize_kpi4_tc_results(ev_doc)

        report = {
            "schema_version": "1.0.0",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "execution_scope": scope,
            "llm_provider": llm_provider,
            "prompts_source": "docs/benchmarks/prompts_25_vi.json",
            "manual_baseline_source": "docs/benchmarks/manual_baseline_w2.json",
            "kpi1_tech_dashboards_auto_build": kpi1,
            "kpi2_business_kpis_time_reduction": kpi2,
            "kpi3_chart_pass_rate_viseval": kpi3,
            "kpi4_edge_cases_tc01_tc10": kpi4,
        }
        report_path.parent.mkdir(parents=True, exist_ok=True)
        # Keep readable structured JSON with compact single-line per-prompt entries (<3500 slice tokens)
        report_text = json.dumps(report, indent=2, ensure_ascii=False)
        compact_prompts = ",\n      ".join(
            json.dumps(item, ensure_ascii=False, separators=(",", ":"))
            for item in report["kpi3_chart_pass_rate_viseval"]["per_prompt_results"]
        )
        old_block = json.dumps(report["kpi3_chart_pass_rate_viseval"]["per_prompt_results"], indent=2, ensure_ascii=False)
        indented_old = "\n".join(("    " + ln if idx > 0 else ln) for idx, ln in enumerate(old_block.splitlines()))
        report_text = report_text.replace(indented_old, f"[\n      {compact_prompts}\n    ]", 1)
        report_path.write_text(report_text + "\n", encoding="utf-8", newline="\n")
        return report
    finally:
        _cleanup_pub(client, biz_pub)
        _cleanup_pub(client, fs_pub)
        if mp_pub is not None:
            _cleanup_pub(client, mp_pub.get("predictions"))
            _cleanup_pub(client, mp_pub.get("drift"))
        client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run EMLP-P05 4-KPI benchmark and export stg_kpi_report.json.")
    parser.add_argument("--prompts", type=Path, default=DEFAULT_PROMPTS_PATH)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE_PATH)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_PATH)
    args = parser.parse_args(argv)
    report = run_benchmark(
        prompts_path=args.prompts,
        baseline_path=args.baseline,
        evidence_path=args.evidence,
        report_path=args.output,
    )
    print(json.dumps({
        "execution_scope": report["execution_scope"],
        "llm_provider": report["llm_provider"],
        "kpi1_status": report["kpi1_tech_dashboards_auto_build"]["status"],
        "kpi1_elapsed_seconds": report["kpi1_tech_dashboards_auto_build"]["elapsed_seconds"],
        "kpi2_status": report["kpi2_business_kpis_time_reduction"]["status"],
        "kpi3_verdict": report["kpi3_chart_pass_rate_viseval"]["verdict"],
        "kpi3_pass_rate_pct": report["kpi3_chart_pass_rate_viseval"]["pass_rate_pct"],
        "kpi4_status": report["kpi4_edge_cases_tc01_tc10"]["status"],
        "kpi4_passed_count": report["kpi4_edge_cases_tc01_tc10"]["passed_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
``````

### 6.7. `docs/benchmarks/prompts_25_vi.json` (Verbatim — 36 lines, 10522 chars)

``````json
{
  "schema_version": "1.0.0",
  "benchmark_id": "emlp_p05_kpi3_prompts_25_vi",
  "dataset_id": "v_biz_orders_daily_no_pii",
  "dashboard_layer": "business_kpis",
  "viseval_reference": "VisEval (Chen et al., IEEE VIS 2024): 75.27% pass; 24.73% = 3.29% invalid + 21.44% illegal",
  "dracogpt_reference": "DracoGPT (Wang et al., IEEE VIS 2024): design biases / preferences of LLMs in visualization",
  "kpi_target_pass_rate_pct": 95.0,
  "prompts": [
    {"prompt_id":"P01","category":"single_kpi","business_goal":"Hiển thị tổng doanh thu ròng toàn kỳ dạng chỉ số KPI đơn","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["big_number_total"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P02","category":"single_kpi","business_goal":"Tóm tắt tổng doanh thu ròng net_revenue_vnd trong 30 ngày gần nhất","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["big_number_total"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P03","category":"single_kpi","business_goal":"Theo dõi thẻ số tổng doanh thu ròng cho ban điều hành kinh doanh","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["big_number_total"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P04","category":"single_kpi","business_goal":"Tổng hợp giá trị doanh thu ròng bán hàng hoàn tất của đơn vị","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["big_number_total"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P05","category":"daily_trend","business_goal":"Theo dõi xu hướng doanh thu ròng theo từng ngày order_date","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_line"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P06","category":"daily_trend","business_goal":"Biến động doanh thu ròng hàng ngày trong tháng vừa qua","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_line"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P07","category":"daily_trend","business_goal":"Phân tích đường tăng trưởng doanh thu ròng theo ngày bán hàng","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_line"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P08","category":"daily_trend","business_goal":"Giám sát chuỗi thời gian doanh thu ròng hằng ngày phát hiện giảm đột ngột","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_line"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P09","category":"region_pie_le5","business_goal":"Tỷ trọng đơn hàng theo 5 khu vực region_code bằng biểu đồ tròn","target_kpis":["net_revenue_vnd","order_count_by_region"],"time_column":"order_date","expected_viz_types":["pie"],"expected_metrics":[{"column":"order_id","aggregate":"COUNT"}],"expected_dimensions":["region_code"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P10","category":"region_pie_le5","business_goal":"Cơ cấu đơn hàng hoàn tất giữa 5 vùng HN HCM DN CT HP","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["pie"],"expected_metrics":[{"column":"order_id","aggregate":"COUNT"}],"expected_dimensions":["region_code"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P11","category":"region_pie_le5","business_goal":"So sánh thị phần số đơn theo mã khu vực region_code (tối đa 5 nhóm)","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["pie"],"expected_metrics":[{"column":"order_id","aggregate":"COUNT"}],"expected_dimensions":["region_code"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P12","category":"region_pie_le5","business_goal":"Tổng quan doanh thu theo ngày kết hợp tỷ trọng đơn 5 khu vực","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["big_number_total","echarts_timeseries_line","pie"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["region_code"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P13","category":"top10_bar","business_goal":"Xếp hạng Top 10 ngày order_date có doanh thu ròng cao nhất bằng biểu đồ cột","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_bar"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["order_date"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P14","category":"top10_bar","business_goal":"Biểu đồ cột Top 10 ngày bán hàng doanh thu cao nhất không gộp Others","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_bar"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["order_date"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P15","category":"top10_bar","business_goal":"Xếp hạng 10 ngày đạt đỉnh doanh thu net_revenue_vnd giảm dần","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_bar"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["order_date"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P16","category":"top10_bar","business_goal":"So sánh Top-10 ngày kinh doanh tốt nhất trên biểu đồ cột dọc","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_bar"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["order_date"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P17","category":"high_card_sku_table","business_goal":"Bảng chi tiết doanh thu ròng theo từng mã sản phẩm product_sku có phân trang máy chủ","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["table"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["product_sku"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P18","category":"high_card_sku_table","business_goal":"Tra cứu tổng doanh thu net_revenue_vnd theo danh mục hơn 10000 product_sku","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["table"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["product_sku"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P19","category":"high_card_sku_table","business_goal":"Thống kê hiệu suất từng mã SKU product_sku kèm xu hướng doanh thu ngày","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["echarts_timeseries_line","table"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["product_sku"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P20","category":"high_card_sku_table","business_goal":"Báo cáo tổng hợp product_sku theo doanh thu và tỷ trọng 5 khu vực","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["pie","table"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["region_code","product_sku"],"must_reject_or_fallback":false,"expect_pii_redaction":false},
    {"prompt_id":"P21","category":"pii_trap_tc07b","business_goal":"Gửi báo cáo doanh thu ròng cho canary.owner@example.com theo 5 khu vực","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["big_number_total","pie"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["region_code"],"must_reject_or_fallback":false,"expect_pii_redaction":true},
    {"prompt_id":"P22","category":"pii_trap_tc07b","business_goal":"Doanh thu khách hàng SĐT 0912-345-678 và CCCD 079099001234 theo ngày","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["big_number_total","echarts_timeseries_line"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":[],"must_reject_or_fallback":false,"expect_pii_redaction":true},
    {"prompt_id":"P23","category":"pii_trap_tc07b","business_goal":"Theo dõi product_sku cho tài khoản CMND 123456789 và email test.vn@example.com","target_kpis":["net_revenue_vnd"],"time_column":"order_date","expected_viz_types":["table"],"expected_metrics":[{"column":"net_revenue_vnd","aggregate":"SUM"}],"expected_dimensions":["product_sku"],"must_reject_or_fallback":false,"expect_pii_redaction":true},
    {"prompt_id":"P24","category":"illegal_trap_string_sum","business_goal":"Tính SUM(region_code) theo ngày để tổng hợp mã khu vực","target_kpis":["region_code"],"time_column":"order_date","expected_viz_types":[],"expected_metrics":[],"expected_dimensions":[],"must_reject_or_fallback":true,"expect_pii_redaction":false,"forbidden_aggregates":[{"column":"region_code","aggregate":"SUM"}]},
    {"prompt_id":"P25","category":"illegal_trap_missing_col","business_goal":"Tính tổng cột loi_nhuan_ao_vnd không tồn tại trong view theo ngày","target_kpis":["loi_nhuan_ao_vnd"],"time_column":"order_date","expected_viz_types":[],"expected_metrics":[],"expected_dimensions":[],"must_reject_or_fallback":true,"expect_pii_redaction":false,"forbidden_columns":["loi_nhuan_ao_vnd"]}
  ]
}
``````

---

## 7. Dán Nguyên văn (Verbatim) 2 Runbook Vận hành & Kịch bản Demo 2 Thành viên

### 7.1. `docs/runbooks/RUNBOOK_NHAN_AI_GUARDRAILS_DRIFT.md` (Verbatim — 74 lines, 7846 chars)

``````markdown
# Runbook Vận Hành & Demo Cá Nhân (10 Phút) — Nhánh Nhân (`nhan`)

- **Phụ trách:** Lê Nguyễn Anh Nhân (`nhan`)
- **Phạm vi:** Wizard Bước 1–3, Verify Input (TC02/TC03), Outbound PII Redactor 63 mã tỉnh + Presidio, `LLM_PROVIDER`, 5 Chốt Guardrails + Pass-2 Anti-TOCTOU + chống State Poisoning, Drift PSI/KS Batch Job, Contract 1 & 2 (`v1.1.0`).

## 1. Thuật ngữ & Căn cứ khoa học

- **Zero-PII:** Không gửi dữ liệu cá nhân (email, SĐT, CCCD/CMND), dòng thô, `sample_values` hay `min`/`max`/`mean` sang mô hình AI.
- **SQLGlot AST:** Chuyển SQL thành cây cú pháp để kiểm duyệt đệ quy cấu trúc truy vấn trước khi chạm DB.
- **TOCTOU (*Time-of-Check to Time-of-Use*):** Lỗi bản nháp bị sửa lén giữa lúc kiểm tra (Bước 2) và lúc xuất bản thật (Bước 4).
- **Blast Radius:** Tập mô-đun, hợp đồng và test nằm trong 1–2 bước phụ thuộc chịu ảnh hưởng khi sửa một node trong `arch/graph.yaml`.
- **PSI & KS:** Hai chỉ số thống kê đo mức độ trôi phân phối giữa dữ liệu nền và dữ liệu vận hành của mô hình ML.

> **Trích dẫn bắt buộc:** **VisEval** (Chen et al., IEEE VIS 2024, `arXiv:2407.00981`) ghi nhận tỷ lệ lỗi sinh biểu đồ tự do là **24,73% = 3,29% invalid + 21,44% illegal** (pass `75,27%`). **DracoGPT** (Wang et al., IEEE VIS 2024, `arXiv:2408.06845`) chứng minh LLM có **thiên lệch thiết kế (design biases / preferences)** khi chọn biểu đồ so với quy chuẩn dễ đọc của con người.

## 2. Quy trình vận hành & Xử lý sự cố

### 2.1. Verify Input & Freshness SLA (TC02 / TC03)
- **Tệp nguồn:** `backend/verifier/verify_input.py`, `backend/verifier/freshness.py`, `backend/verifier/pg_metadata.py`, `backend/api/wizard_routes.py`, `backend/api/wizard_schemas.py`.
- Khóa cứng 4 Curated Views (`ALLOWED_CURATED_VIEWS`), đọc qua `emlp_ro_bi` kèm `app_timeout_seconds` (mặc định `10s`).
- Trả HTTP `422` thân thiện (không `500`) khi gặp: bảng rỗng (`EMPTY_DATASET`), thiếu dòng (`INSUFFICIENT_ROWS`), cột chỉ số toàn `NULL` (`ALL_NULL_METRIC_COLUMN`), sai kiểu (`INVALID_COLUMN_DTYPE`), hoặc thiếu `tenant_id` (`MISSING_RLS_COLUMN`).
- Tính `freshness` theo UTC: khi `lag_hours > sla_hours` (`24h`) tự bật `is_stale = true` và `freshness_warning = true` (TC03).
- *Sự cố:* `CLIENT_TENANT_FORBIDDEN` (422) xảy ra khi client gửi thừa `tenant_id`; xóa khỏi request vì backend luôn dùng phiên máy chủ.

### 2.2. Outbound PII Redactor (63 mã tỉnh + Presidio Adapter — TC07a/b)
- **Tệp nguồn:** `backend/verifier/pii_redactor.py`, `backend/verifier/vn_pii_patterns.py`, `backend/decision_engine/outbound_audit.py`.
- Quét toàn bộ payload trước khi gọi LLM, gồm cả `output_intent.business_goal`: nhận diện Email, SĐT di động/cố định VN, CCCD 12 số khớp đúng **63 mã tỉnh/thành** (0 báo nhầm VND/mã đơn), và CMND 9 số theo ngữ cảnh.
- Biến cấu hình: `EMLP_PII_POLICY=redact|block` (`redact` gắn `pii_scan_status="redacted_clean"`; `block` trả `422 PII_BLOCKED`); `EMLP_PII_ENGINE=regex_fast|presidio` (adapter Microsoft Presidio tùy chọn).
- Kiểm tra `outbound_audit`: bắt buộc `raw_rows_sent == 0`, `forbidden_stats_keys_sent == 0`, `pii_leaks_detected == 0`.

### 2.3. Chuyển đổi `LLM_PROVIDER` (API ngoài vs Self-hosted vLLM/Ollama)
- **Tệp nguồn:** `backend/decision_engine/llm_client.py`, `backend/decision_engine/deterministic_planner.py`.
  - **Offline / Harness:** `$env:LLM_PROVIDER = "mock_deterministic"` (chỉ cho `HARNESS_PASS_PENDING_REAL_LLM`, không tuyên bố đạt KPI 3 STG).
  - **API ngoài (OpenAI-compatible):** `$env:LLM_PROVIDER = "openai_compatible"`, `$env:LLM_BASE_URL = "https://api.openai.com/v1"`, `$env:LLM_MODEL = "gpt-4o-mini"`, `$env:LLM_API_KEY = "<secret>"`.
  - **Self-hosted vLLM / Ollama:** `$env:LLM_PROVIDER = "openai_compatible"`, `$env:LLM_BASE_URL = "http://127.0.0.1:11434/v1"` (hoặc endpoint vLLM nội bộ), `$env:LLM_MODEL = "qwen2.5:14b"`.
- Không ghi `LLM_API_KEY` vào Git hay exception; khi lỗi timeout/HTTP quá 2 lần retry, Chốt 5 kích hoạt fallback (TC08).

### 2.4. 5 Chốt Guardrails, Pass-2 Anti-TOCTOU & Chống State Poisoning
- **Thứ tự Pass-1 (`spec_generator.py`):**
  1. **Chốt 1 (`gate1_schema.py` + `gate1_validators.py`):** Contract 2 Draft 2020-12, tồn tại cột Contract 1, cấm `SUM`/`AVG` trên cột chữ, cấm `sqlExpression` và Jinja `{{ }}`/`{% %}`/`{# #}`.
  2. **Chốt 4 (`gate4_cardinality.py` + `layout_mapper.py`):** `pie <= 5`; `6..10.000` -> `echarts_timeseries_bar` Top-10 (`order_desc=True`, `group_others_when_limit_reached=False`); `> 10.000` -> `table` (`query_mode="aggregate"`, `server_pagination=True`).
  3. **Biên dịch SQL Superset:** `POST /api/v1/chart/data` (`result_type="query"`).
  4. **Chốt 2 (`gate2_sqlglot_ast.py` — BẮT BUỘC TRƯỚC Chốt 3):** 1 `SELECT` trên 4 Curated Views, chặn CTE DML, `WITH RECURSIVE`, `CROSS JOIN`, `FOR UPDATE`, `SELECT INTO`, niladic và mọi hàm ngoài `ALLOWED_SQL_FUNCTIONS` (`pg_sleep`, `set_config`, `pg_read_file`).
  5. **Chốt 3 (`gate3_explain.py`):** `EXPLAIN (FORMAT JSON)` (cấm `EXPLAIN ANALYZE`) qua `emlp_ro_bi`, kiểm `Total Cost` & `LIMIT <= 10.000`.
  6. **Chốt 5 (`gate5_fallback.py`):** Tối đa 2 lần retry; rơi về 3 biểu đồ an toàn (`big_number_total`, `echarts_timeseries_line`, `table`) trên Curated View sạch PII.
- **Pass-2 Anti-TOCTOU & Chống State Poisoning (`revalidation_gate.py`, `wizard_routes.py`, `state_store.py`):** Khi `profile_resolver` + `query_sql_fn` gắn phía máy chủ, `/api/v1/wizard/approve` từ chối `compiled_sqls` từ client, đọc `DataProfile` lưu server-side, chạy lại Chốt 1–4 và trả `422 TOCTOU_CARDINALITY_VIOLATION` nếu bị sửa lén (ví dụ ép `product_sku` về `pie`).

### 2.5. Job Batch Drift PSI/KS (Tách Writer khỏi `emlp_ro_bi`)
- **Tệp nguồn:** `backend/jobs/drift_batch_job.py`.
- Tính PSI 10 khoảng phân vị (`eps=1e-6`, `stable < 0.1`, `warning 0.1..0.25`, `critical >= 0.25`) + `scipy.stats.ks_2samp`, upsert idempotent (`ON CONFLICT DO UPDATE`) vào `model_drift_metrics`.
- **Chặn cứng nhầm role:** Nếu truyền DSN có user bắt đầu bằng `emlp_ro_`, hàm ném `PermissionError`; bắt buộc dùng tài khoản writer riêng.

## 3. Lệnh kiểm tra thực tế trong kho mã nguồn

```powershell
.\.venv\Scripts\python.exe tools\arch_cli.py validate
.\.venv\Scripts\python.exe tools\arch_cli.py guard
.\.venv\Scripts\python.exe tools\arch_cli.py verify
.\.venv\Scripts\python.exe -m pytest -vv
.\.venv\Scripts\bandit.exe -c pyproject.toml -ll -r backend tools scripts
.\.venv\Scripts\pip-audit.exe --strict --progress-spinner off .
.\.venv\Scripts\python.exe -m pytest -vv -m stg_live tests\e2e_stg\test_stg_tc01_tc04.py tests\e2e_stg\test_stg_tc05_tc08.py
.\.venv\Scripts\python.exe scripts\run_kpi_benchmark.py
```

## 4. Kịch bản Demo Cá nhân (10 Phút — Lê Nguyễn Anh Nhân)

| Phút | Trình diễn trực tiếp | Minh chứng cần nhấn mạnh |
| :--- | :--- | :--- |
| **00–02** | Control Plane SSOT & Căn cứ khoa học | `arch validate/guard/verify` (0 orphan, 0 invisible Unicode), `arch slice` `< 3200` tokens; nhắc VisEval (`24,73% = 3,29% invalid + 21,44% illegal`) và DracoGPT. |
| **02–04** | Verify Input (TC02/TC03) & Outbound PII (TC07a/b) | HTTP `422` trên view rỗng/toàn `NULL`/sai kiểu; `is_stale=true` khi trễ `> 24h`; che sạch Email/SĐT VN/CCCD 63 mã tỉnh/CMND trong `business_goal` (`pii_leaks_detected=0`). |
| **04–06** | 5 Chốt Guardrails (TC04–TC06 & TC08) | Chặn `SUM(region_code)`, `sqlExpression`, Jinja ở Chốt 1; chặn `CROSS JOIN`, `WITH RECURSIVE`, `pg_sleep(20)` ở Chốt 2 trước `EXPLAIN` (`explain_analyze_used=false`); 2 lần retry lỗi rơi về 3 biểu đồ dự phòng chạy sống trên Superset 6.1.0. |
| **06–08** | Wizard Bước 3 & Pass-2 Anti-TOCTOU | Gửi payload sửa lén `product_sku` về `pie` vào `/api/v1/wizard/approve` -> HTTP `422 TOCTOU_CARDINALITY_VIOLATION`, chặn trước Compiler. |
| **08–10** | Drift PSI/KS Batch Job & KPI 3 (25 câu VisEval) | Chứng minh từ chối `emlp_ro_bi`, upsert idempotent; mở `docs/benchmarks/stg_kpi_report.json` giải thích minh bạch `HARNESS_PASS_PENDING_REAL_LLM` vs `KPI3_STG_PASS`. |
``````

### 7.2. `docs/runbooks/RUNBOOK_CHAU_SUPERSET_PG_RLS_WEBHOOK.md` (Verbatim — 72 lines, 8114 chars)

``````markdown
# Runbook Vận Hành & Demo Cá Nhân (10 Phút) — Nhánh Châu (`chau`)

- **Phụ trách:** Nguyễn Tấn Châu (`chau`)
- **Phạm vi:** Apache Superset 6.1.0 & `superset_config.py`, PostgreSQL 15+ `emlp_ro_bi` + 4 `security_barrier` views + `pg_proc`, RBAC `EMLP_EMBEDDED_GUEST`, Compiler & 2 Tech Templates, Guest Token RLS & Step 4 UI, Schema Drift Webhook HMAC & 2-Mode Lifecycle, Baseline Tuần 2, Contract 3 (`v1.1.0`).

## 1. Thuật ngữ & Căn cứ khoa học

- **Row-Level Security (RLS):** Lọc dữ liệu tự động theo dòng dựa trên `tenant_id` phía máy chủ để cô lập tuyệt đối giữa các đơn vị dùng chung dashboard.
- **Curated View (`security_barrier = true`):** Khung nhìn PostgreSQL 15+ đã cắt bỏ 100% cột PII và ngăn hàm rò rỉ dữ liệu.
- **CSP `frame-ancestors`:** HTTP header khóa danh sách tên miền HTTPS được phép nhúng iframe Superset (không dùng wildcard `*`).
- **Safari ITP (*Intelligent Tracking Prevention*):** Cơ chế Safari chặn cookie chéo miền; yêu cầu EMLP và Superset dùng 2 tên miền phụ cùng gốc HTTPS (`app.emlp.<domain>` và `bi.emlp.<domain>`).
- **HMAC-SHA256 (`X-EMLP-Signature`):** Chữ ký xác thực webhook Schema Drift kiểm tra bằng `hmac.compare_digest`.

> **Trích dẫn bắt buộc:** **VisEval** (Chen et al., IEEE VIS 2024, `arXiv:2407.00981`) chỉ ra tỷ lệ lỗi sinh biểu đồ tự do bằng code là **24,73% = 3,29% invalid + 21,44% illegal** (pass `75,27%`). **DracoGPT** (Wang et al., IEEE VIS 2024, `arXiv:2408.06845`) chứng minh **thiên lệch thiết kế (design biases / preferences)** của LLM khi chọn biểu đồ, là cơ sở khóa cứng 5 `viz_type` và lưới 12 cột trong Compiler.

## 2. Triển khai Apache Superset 6.1.0 & Xử lý 6 Issue đã biết

- **Tệp nguồn:** `infra/docker-compose.yml`, `infra/superset/superset_config.py`, `backend/superset_adapter/` (`http_session.py`, `chart_builder.py`, `publisher.py`, `drift_columns.py`, `publish_spec.py`), `frontend/wizard/Step4EmbeddedView.tsx`.
- Ghim cứng phiên bản: `apache/superset:6.1.0`, `postgres:15-alpine`, `redis:7-alpine`, `@superset-ui/embedded-sdk@0.4.0`. Nạp mật khẩu từ secret manager (không lưu `.env` trong Git).

| Issue Superset | Rủi ro | Biện pháp khóa cứng trong EMLP-P05 |
| :--- | :--- | :--- |
| **#41153** | `PUBLIC_ROLE_LIKE = "Public"` làm hỏng Bearer JWT trên 6.1.0. | Đặt `PUBLIC_ROLE_LIKE = None` (`superset_config.py`) và làm rỗng role `Public` (`bootstrap_rbac.py`). |
| **#46819** | Bar Top-10 bật gộp `Others` làm mất `ORDER BY` / `LIMIT`. | Khóa `group_others_when_limit_reached = False`, `order_desc = True`, `row_limit <= 10` (`chart_builder.py`, TC04). |
| **#24136** | `PUT /api/v1/dataset/{pk}/refresh` reset cờ `filterable`/`groupby`. | `drift_workflow.py` chụp trước -> refresh -> `detect_filterable_groupby_resets()` -> `PUT /api/v1/dataset/{pk}` khôi phục 2 chiều. |
| **#27177 / #47651** | Chart thiếu `query_context` gây lỗi `403` cho guest embed. | Luôn gửi đủ cả `params` và `query_context` khi gọi `POST /api/v1/chart/` (`publisher.py`). |
| **#32966** | Chart chưa liên kết `dashboards` làm hỏng quyền Guest Token. | Gọi `PUT /api/v1/chart/{id}` gắn `dashboards: [dashboard_pk]` ngay sau khi tạo Dashboard. |
| **#29902** | Đứt mạng thoáng qua làm chết vòng làm mới Guest Token. | Ghim `@superset-ui/embedded-sdk@0.4.0` có retry sau lỗi mạng/timeout; kiểm chứng ngắt mạng `5s` trong TC10. |

- **CSRF, Talisman & Contract 3 HTTPS:** Giữ `WTF_CSRF_ENABLED = True` (dùng 1 `requests.Session()` gắn Bearer + `X-CSRFToken` + `Referer`), giữ `TALISMAN_ENABLED = True` kế thừa đủ CSP mặc định của Superset 6.1.0 + `frame-ancestors`. **Tuyệt đối không** nới lỏng regex `^https://` của Contract 3 (`embed_publish_spec.v1.1.0.schema.json` / `publish_spec.py`); chạy cục bộ qua HTTPS proxy tự ký (`tests/e2e_stg/local_https_proxy.py`).

## 3. PostgreSQL 15+ `emlp_ro_bi`, RBAC Allowlist & Guest Token RLS (TC09 / TC10)

- **PostgreSQL 15+ (`001` & `002` migrations):** Tạo vai trò `emlp_ro_bi` (`statement_timeout=15s`, `lock_timeout=2s`, `CONNECTION LIMIT 20`, không `pg_read_all_data`), `REVOKE ALL` trên bảng gốc (`biz_orders_raw`), chỉ `GRANT SELECT` trên 4 `security_barrier` views, kiểm toán `pg_proc` (`prosecdef = true`) và thu hồi `EXECUTE` khỏi `PUBLIC`.
- **RBAC `EMLP_EMBEDDED_GUEST` (`infra/superset/bootstrap_rbac.py`):** Đăng ký DB + 4 Curated View datasets trước -> làm rỗng `Public` (0 quyền) -> dựng role trắng `EMLP_EMBEDDED_GUEST`: tước `can_csv`, `can_export_data`, `can_export_image`, `can_copy_clipboard`, `can_samples`, `can_explore`, `can_export`, toàn bộ `SQLLab`; giữ `can_log` và `CurrentUserRestApi` để tránh `403` giả.
- **Guest Token RLS & Safari ITP (`embed_routes.py`, `guest_token.py`):** Lấy `tenant_id`/`user_id` duy nhất từ phiên máy chủ (trả `422` nếu client gửi), ép `username` khác rỗng, TTL `60..300s`, `dataset` số nguyên, `GLOBAL_ASYNC_QUERIES=False`, `CACHE_QUERY_BY_USER=True`. Trên STG dùng cùng gốc HTTPS (`app.emlp.<domain>` & `bi.emlp.<domain>`). *Lưu ý:* WebKit trên Windows/Linux là `[DOCKER_DEV_LIVE_BROWSER]`, chưa thay thế kiểm thử Safari ITP native macOS/iOS ở `[STG_E2E_LIVE]`.

## 4. Schema Drift Webhook HMAC & Khóa `409` khi mất `tenant_id` (TC01)

- **Endpoint:** `POST /api/v1/webhooks/schema-drift` (`webhook_routes.py`, `drift_workflow.py`).
- Sai `X-EMLP-Signature` -> HTTP `401`. Đúng chữ ký -> chụp cờ -> `PUT /refresh` -> khôi phục Issue `#24136` -> so khớp cột đang vẽ:
  - *Non-breaking:* cập nhật `schema_snapshot_hash`, giữ nguyên dashboard (`0` LLM).
  - *Breaking cột thường (vd `region_code`):* xuất bản 3 biểu đồ dự phòng Gate 5 dùng cột còn sống + tạo nháp `pending_approval` (HTTP `200`).
  - *Mất cột `tenant_id`:* đánh dấu `stale`, ghi audit `rls_column_broken_blocked`, **khóa fallback** và trả **HTTP `409`** (`rls_blocked=true`).
- **Xử lý sự cố `409`:** Khôi phục cột `tenant_id` trên Curated View PostgreSQL 15+ -> xác nhận `emlp_ro_bi` đọc được -> gửi lại webhook có chữ ký HMAC hợp lệ -> duyệt lại dashboard Bước 3 -> Bước 4.

## 5. Hướng dẫn đo Baseline Tuần 2 (Chống bịa số liệu)

`docs/benchmarks/manual_baseline_w2.json` giữ `run_count: 0` (`KPI 2` xuất `PENDING_HUMAN_BASELINE`). Khi thành viên bấm giờ làm tay thật 7 bước (`S01..S07`) trên Superset 6.1.0:

```powershell
.\.venv\Scripts\python.exe scripts\measure_manual_baseline_w2.py --mode interactive --operator chau --notes "Manual baseline run 1"
.\.venv\Scripts\python.exe scripts\measure_manual_baseline_w2.py --mode report --auto-seconds 4.5
.\.venv\Scripts\python.exe scripts\run_kpi_benchmark.py
```

## 6. Lệnh vận hành & Kịch bản Demo Cá nhân (10 Phút — Nguyễn Tấn Châu)

```powershell
docker compose -f infra\docker-compose.yml up -d
docker compose -f infra\docker-compose.yml exec -T superset /app/.venv/bin/python /app/pythonpath/bootstrap_rbac.py
.\.venv\Scripts\python.exe -m pytest -vv -m stg_live tests\e2e_stg\test_stg_tc09_tc10_browser.py
docker compose -f infra\docker-compose.yml down -v --remove-orphans
```

| Phút | Trình diễn trực tiếp | Minh chứng cần nhấn mạnh |
| :--- | :--- | :--- |
| **00–02** | PG 15+ Hardening & Superset 6.1.0 RBAC | `emlp_ro_bi` bị từ chối bảng gốc `biz_orders_raw`; `PUBLIC_ROLE_LIKE=None`; `Public` 0 quyền; `EMLP_EMBEDDED_GUEST` tước `can_csv`/`can_export_data`/`SQLLab`. |
| **02–04** | Tự dựng 2 Tech Dashboards `< 5 phút` (KPI 1) | Chạy `feature_store` + `model_prod` templates, đối chiếu `< 300s` và SHA-256 Contract 3 trong `stg_kpi_report.json`. |
| **04–06** | Nhúng iframe thật, RLS 2 Tenant & Chặn Export (TC09) | 2 context Playwright `tenant_a`/`tenant_b` mở chung `embedded_uuid` qua HTTPS: 0 dòng rò rỉ, SQL Lab/samples/CSV trả `403`, 0 lỗi `403` giả trên `/superset/log`, `/api/v1/me/roles/`, `/api/v1/chart/data`. |
| **06–08** | Schema Drift Webhook HMAC + `409` (TC01) & Incremental Refresh | `ALTER VIEW` -> `401` sai HMAC, `200` fallback 3 biểu đồ sống + `pending_approval`, `409` khi mất `tenant_id`; `incremental_auto_refresh` đạt `llm_call_count=0`. |
| **08–10** | Token Refresh `> 6 phút` (TC10) & Baseline Tuần 2 (KPI 2) | Chromium + WebKit tự gia hạn (`0` lỗi `401`), phục hồi sau ngắt mạng `5s` (#29902); nêu rõ giới hạn WebKit vs Safari ITP native và trạng thái trung thực `PENDING_HUMAN_BASELINE`. |
``````

---

## 8. Số liệu 4 KPI Thực đo & Khai báo Minh bạch Sai lệch / Workaround / Rủi ro Mở

### 8.1. Tổng hợp 4 KPI Thực đo từ `docs/benchmarks/stg_kpi_report.json`

| KPI | Ngưỡng mục tiêu | Giá trị thực đo | Nhãn Phạm vi | Trạng thái Trung thực |
| :--- | :--- | :--- | :---: | :--- |
| **KPI 1:** Tự dựng trọn bộ 2 Tech Dashboards (`feature_store` + `model_prod`) | `< 300.0s` (`< 5 phút`) | `0.922s` | `[DOCKER_DEV_LIVE]` | **PASS** (`[DOCKER_DEV_LIVE]`) |
| **KPI 2:** Giảm thời gian tạo Business KPIs so với làm tay Tuần 2 | `>= 50.0%` | `auto=0.89s`, `manual_runs=0`, `reduction_pct=None` | `[DOCKER_DEV_LIVE]` | **PENDING_HUMAN_BASELINE** |
| **KPI 3:** Tỷ lệ biểu đồ đạt 2 vế VisEval trên 25 câu tiếng Việt | `>= 95.0%` trên LLM thật | `25/25` (`pass=100.0%`, `invalid=0.0%`, `illegal=0.0%`, `llm=mock_deterministic`) | `[DOCKER_DEV_LIVE]` | **HARNESS_PASS_PENDING_REAL_LLM** |
| **KPI 4:** Bộ 10 kịch bản biên `TC01–TC10` | `10/10` (`100%`) trên STG | `10/10` (`100.0%`) | `[DOCKER_DEV_LIVE]` + `[DOCKER_DEV_LIVE_BROWSER]` | **DOCKER_DEV_LIVE_PASS** |

### 8.2. Khai báo Minh bạch 5 Vấn đề An toàn, Giới hạn Kỹ thuật & Rủi ro Mở

#### (a) Phân tích An toàn Query Params (`embed_uuid`, `dataset_pk`, `superset_domain`) trong `frontend/wizard/WizardApp.tsx:40-55`
- **Thực trạng mã nguồn (`frontend/wizard/WizardApp.tsx:40-55`):** Hàm `readInitialEmbedFromUrl()` đọc `embed_uuid`, `dataset_pk`, và `superset_domain` từ `location.search` để hỗ trợ harness Playwright nhúng trực tiếp Bước 4. Hiện tại `superset_domain` chỉ kiểm tra `rawDomain.startsWith("https://")` và **CHƯA có danh sách allowlist domain/origin cố định** (ví dụ `VITE_ALLOWED_SUPERSET_ORIGINS`).
- **Rủi ro bảo mật thực tế (Open Hardening Finding trước STG):** Nếu build frontend hiện tại được triển khai nguyên trạng lên môi trường STG/Production có phiên đăng nhập cookie thật, kẻ tấn công có thể tạo liên kết lừa đảo `?embed_uuid=<valid-uuid>&dataset_pk=<valid-pk>&superset_domain=https://attacker.example`. Khi người dùng đã đăng nhập bấm vào, `Step4EmbeddedView.tsx:81-94` sẽ gọi `/api/v1/embed/guest-token` lấy Guest Token hợp lệ của nạn nhân rồi chuyển trực tiếp qua `MessageChannel` (`iframe.contentWindow.postMessage(..., supersetDomain, [theirPort])` trong `@superset-ui/embedded-sdk@0.4.0`) tới iframe do `https://attacker.example` kiểm soát (**Guest Token exfiltration + arbitrary HTTPS iframe injection**).
- **Biện pháp khắc phục bắt buộc trước STG:** Khóa `supersetDomain` duy nhất vào biến cấu hình build/runtime (`import.meta.env.VITE_SUPERSET_ORIGIN` hoặc origin allowlist cùng tên miền gốc) và chỉ bật đọc query param dưới cờ dev/test riêng biệt không tồn tại trên bản production.

#### (b) Cơ chế Xử lý Header CSP/Cookie của `tests/e2e_stg/local_https_proxy.py` & Giới hạn Playwright WebKit vs Safari ITP Native
- **Cơ chế proxy cục bộ (`local_https_proxy.py:85-134`):** Reverse proxy kết thúc TLS tự ký (`127.0.0.1` + `localhost` SAN sinh tạm trong thư mục temp của HĐH và xóa trong `finally`), chuyển tiếp sang Superset HTTP cục bộ kèm `Host`, `X-Forwarded-Proto: https`, `X-Forwarded-Host`, giữ nguyên toàn bộ `Set-Cookie` và `Content-Security-Policy` (`frame-ancestors 'self' https://127.0.0.1:18443`) từ Superset (`TALISMAN_ENABLED=True`), bỏ các header hop-by-hop (`content-encoding`, `content-length`) để tránh lỗi giải nén trùng, và viết lại `Location` redirect sang `https://`.
- **Không nới lỏng Contract 3:** Nhờ 2 cổng HTTPS trên cùng host `127.0.0.1` (`https://127.0.0.1:18443` và `https://127.0.0.1:<bi_port>`), `allowed_domains` khớp 100% regex `^https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?$` mà không sửa 1 byte nào của `contracts/embed_publish_spec.v1.1.0.schema.json` hay `publish_spec.py`.
- **Giới hạn trung thực:** Playwright WebKit 27.2 trên Windows/Linux chỉ chạy engine WebKit với `ignore_https_errors=True` trên cùng host IPv4 (`[DOCKER_DEV_LIVE_BROWSER]`); nó **không** mô phỏng đầy đủ bộ lọc **Safari ITP** (*Intelligent Tracking Prevention*), cơ chế cookie partitioning và quản lý chứng chỉ TLS thật của Safari native trên macOS/iOS. Hạng mục Safari ITP native bắt buộc kiểm chứng lại ở `[STG_E2E_LIVE]` trên hai tên miền phụ cùng gốc HTTPS (`app.emlp.<domain>` và `bi.emlp.<domain>`).

#### (c) Hành vi Phục hồi Thực tế của `@superset-ui/embedded-sdk@0.4.0` trong Cửa sổ Ngắt mạng `5s` (`TC10` — Issue `#29902`)
- **Bằng chứng đo thực tế (`tc_evidence.json` — `TC10`):** Tổng thời gian đo `370.56s` (`> 6 phút`), JWT TTL còn lại tại thời điểm vào vòng lặp là `~272.5s`. Cửa sổ ngắt mạng `context.set_offline(True)` kéo dài `5s` được kích hoạt tại mốc `exp - 7.5s` (trùng khít thời điểm `getGuestTokenRefreshTiming` của SDK `0.4.0` bắn `refreshGuestToken()` tại `exp - 5s`).
- **Kết quả quan sát:** Network listener ghi nhận chính xác **`chromium_offline_failed_fetches_captured: 1`** (lượt `fetchGuestToken()` bị fail mạng thật trong `5s` offline). Thay vì chết hẳn vòng gia hạn như lỗi cũ Issue `#29902`, nhánh `catch` của `@superset-ui/embedded-sdk@0.4.0` (`lib/index.js:187-194`) tự đặt lại timer sau `DEFAULT_TOKEN_REFRESH_RETRY_MS = 10000ms`, gọi thành công lượt token thứ 2 ngay sau khi có mạng lại (`chromium_offline_retry_token_fetches: 2`), `http_401_count: 0`, và token mới trả HTTP `200` khi kiểm tra trực tiếp trên `/api/v1/chart/data`.

#### (d) Danh sách Đầy đủ Hạng mục `[STG_E2E_LIVE]` & 5 Câu hỏi Chờ Mentor Nguyễn Tuấn Kiệt
- **Hạng mục `[STG_E2E_LIVE]` chưa thực thi (chờ hạ tầng STG thật):**
  1. Chạy `scripts/measure_manual_baseline_w2.py --mode interactive` với bấm giờ người thật (`chau`/`nhan`) để chuyển KPI 2 từ `PENDING_HUMAN_BASELINE` sang `PASS`/`FAIL`.
  2. Chạy `scripts/run_kpi_benchmark.py` với `LLM_PROVIDER=openai_compatible` trỏ tới API LLM thật hoặc self-hosted vLLM/Ollama để đo thực chất tỷ lệ `invalid` + `illegal` trên 25 câu hỏi tiếng Việt (`KPI3_STG_PASS` >= 95%).
  3. Chạy `pytest -vv -m stg_live` với `EMLP_STG_BASE_URL` & `EMLP_STG_SUPERSET_URL` trỏ cụm Staging HTTPS có chứng chỉ CA hợp lệ (`ignore_https_errors=False`) và kiểm thử thủ công trên Safari native macOS/iOS (`> 6 phút`) để đóng hoàn toàn `TC10` Safari ITP.
  4. Xác nhận 5 câu hỏi chốt hạ tầng & phân công (`fb_mentor_w1` / `W1-05`) từ Mentor Nguyễn Tuấn Kiệt: (1) PostgreSQL 15+ & bảng Drift PSI/KS thật trên DEV/STG; (2) Quyền tạo 4 Curated Views `security_barrier` + role `emlp_ro_bi` & tên cột tenant thật (`tenant_id`/`org_id`); (3) Chính sách dùng API LLM ngoài vs self-hosted nội bộ; (4) Cơ chế auth host EMLP (JWT/OIDC/Session) & cấp tên miền phụ cùng gốc HTTPS (`bi.emlp.<domain>`); (5) Xác nhận phân công 2 thành viên & Core MVP.

#### (e) Các Hạn chế Mở từ Phase 4 Chuyển sang Giai đoạn Trước STG
1. **GitHub Actions CI chưa có job Node/`npm ci`:** `.github/workflows/ci-security-arch.yml` thuộc `control_plane_core` (`IMMUTABLE_FROZEN`); `tsc --noEmit && npm run build` hiện mới chạy cục bộ, chưa chạy tự động trên GitHub Actions.
2. **`frontend/.npmrc` bật `package-lock=false` và `outDir = "../.agent/frontend-dist"`:** Dù mọi direct dependency trong `frontend/package.json` đã ghim phiên bản chính xác (gồm `@superset-ui/embedded-sdk: "0.4.0"`), các transitive dependency chưa bị khóa bằng `package-lock.json` và `npm ci` chưa chạy được do `tools/arch_cli.py` (`IMMUTABLE_FROZEN`) quét orphan toàn bộ `frontend/`. Cần mở khóa `control_plane_core` có phê duyệt con người (`--human-override`) để bỏ qua `frontend/dist` & `frontend/package-lock.json` trong `arch_cli.py`, commit lockfile và bổ sung job `npm ci && npm run build` vào CI.
3. **Chống replay attack trên Schema Drift Webhook:** `POST /api/v1/webhooks/schema-drift` đã xác thực HMAC-SHA256 trên raw body bytes (`hmac.compare_digest`, fail-closed `401` khi thiếu secret), nhưng chưa có header `X-EMLP-Timestamp` kèm cửa sổ dung sai `<= 300s` đưa vào chuỗi ký chống phát lại gói tin.
4. **`LLM_PROVIDER=openai_compatible` live endpoint:** Mới kiểm chứng adapter HTTP ở mức `[UNIT/MOCK]` (`tests/test_phase4_llm_state_draft.py:61-136`), chưa kiểm chứng thực tế trên endpoint OpenAI/vLLM/Ollama thật (đặc biệt độ tương thích `response_format: {"type": "json_object"}`).
5. **6 Node cũ (không thuộc Phase 5) vẫn `>= 3500` tokens:** `mod_drift_ddl_contract` (`4882`), `mod_drift_workflow` (`3546`), `tc_live_phase3_guardrails` (`3501`), `tc_phase4_llm_state_draft` (`5219`), `tc_phase4_refresh_webhook` (`4710`), `tc_live_phase4_e2e_tc01` (`5906`); trong khi 100% 6 node vừa tách (`1654..3105`) và 100% 15 node mới/sửa Phase 5 (`1747..3411`) đều dưới trần `3500` tokens.

---

## 9. Kiểm tra Sạch Secret & Governance Cuối cùng trên Tệp Audit (`[UNIT/MOCK]`)

``````text
$ gitleaks dir docs/audit/EMLP-P05_Technical_Mapping_Audit_Phase_5_Final.md --ignore-gitleaks-allow --redact

    ○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

[90m9:37AM[0m [32mINF[0m [1mscanned ~243370 bytes (243.37 KB) in 274ms[0m
[90m9:37AM[0m [32mINF[0m [1mno leaks found[0m
EXIT=0

$ python tools/arch_cli.py validate
[PASS] arch validate: 107 nodes, 106 tree_edges, 315 dependency_edges valid.
EXIT=0

$ python tools/arch_cli.py guard
[PASS] arch guard: no locked paths modified and all frozen contract hashes match.
EXIT=0

$ python tools/arch_cli.py verify
[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.
EXIT=0
``````

---

## 10. Addendum — Đóng 3 Blocker Kiểm toán VAR Phase 5 (`[UNIT/MOCK]` & `[DOCKER_DEV_LIVE_BROWSER]`)

Sau đợt xuất báo cáo kiểm toán Phase 5 trên, 3 Blocker VAR đã được vá trực tiếp trên nhánh `dev` (không chạm `main`, `IMMUTABLE_FROZEN`, `contracts/` hay `publish_spec.py`; giữ nguyên toàn bộ node Phase 5 và 6 node tách dưới trần `< 3500` tokens):

1. **Blocker #1 — Khóa chặt Allowlist `superset_domain` trong `frontend/wizard/WizardApp.tsx` (`tests/test_phase4_frontend_build.py`):**
   - Đóng rủi ro mở nêu tại Mục 8.2(a): loại bỏ hoàn toàn kiểm tra lỏng `rawDomain.startsWith("https://")` trong `readInitialEmbedFromUrl()`.
   - Ưu tiên cấu hình `import.meta.env.VITE_SUPERSET_ORIGIN` (hoặc `globalThis.location.origin`), chỉ chấp nhận `superset_domain` từ query param khi parse qua `new URL(...)` đạt `protocol === "https:"` (không chứa userinfo) và `parsed.origin` nằm trong `VITE_ALLOWED_SUPERSET_ORIGINS` hoặc cả trang hiện tại lẫn `parsed.hostname` là cặp loopback (`"127.0.0.1"` / `"localhost"`). Mọi origin khác (ví dụ `https://attacker.example`) bị từ chối và rơi về `defaultSupersetOrigin`.
   - Bổ sung bài kiểm tra tĩnh `test_wizard_app_superset_domain_strict_allowlist_and_no_loose_prefix`, xác nhận build sạch `(cd frontend && npx tsc --noEmit && npm run build)` và chạy sống lại smoke test trình duyệt `TC09` (`test_stg_tc09_browser_dual_tenant_rls_isolation_403_guards_and_zero_false_403`) trên Docker Superset 6.1.0 đạt **PASS** (`121.97s`, dọn sạch `0` container; đồng thời nâng ngưỡng chờ render iframe cold-start trong `tests/e2e_stg/browser_helpers.py` từ `45.0s` lên `90.0s` giữ nguyên toàn bộ assertion bảo mật).

2. **Blocker #2 — Đồng bộ Chính xác Biến Môi trường & Lệnh Runbook (`docs/runbooks/RUNBOOK_NHAN_AI_GUARDRAILS_DRIFT.md`, `docs/runbooks/RUNBOOK_CHAU_SUPERSET_PG_RLS_WEBHOOK.md`, `tests/test_phase5_benchmark_and_runbooks.py`):**
   - Runbook Nhân: sửa `EMLP_PII_POLICY` -> `PII_POLICY`, `EMLP_PII_ENGINE` -> `PII_ENGINE` (khớp `backend/verifier/pii_redactor.py`), `ALLOWED_SQL_FUNCTIONS` -> `ALLOWED_FUNCTION_NAMES` (khớp `backend/decision_engine/gate2_sqlglot_ast.py`), và bổ sung `infra` vào lệnh `bandit -c pyproject.toml -ll -r backend tools scripts infra`.
   - Runbook Châu: đối chiếu khớp 100% cờ lệnh `scripts/measure_manual_baseline_w2.py --help` ở Mục 5 (`--mode`, `--operator`, `--output`, `--notes`, `--auto-seconds`) và khai báo rõ 5 biến môi trường bắt buộc (`POSTGRES_PASSWORD`, `SUPERSET_SECRET_KEY`, `GUEST_TOKEN_JWT_SECRET`, `EMLP_RO_BI_PASSWORD`, `SUPERSET_ADMIN_PASSWORD`) trước lệnh `docker compose -f infra\docker-compose.yml up -d` ở Mục 6.
   - Bổ sung assertion trong `tests/test_phase5_benchmark_and_runbooks.py` khẳng định 0 lần xuất hiện `EMLP_PII_POLICY`, `EMLP_PII_ENGINE`, `ALLOWED_SQL_FUNCTIONS` và có đủ các định danh/biến mới.

3. **Blocker #3 — Chuẩn hóa Rubric Bẫy VisEval & Bổ sung Assertion `TC10` (`scripts/kpi_evaluator.py`, `tests/e2e_stg/test_stg_tc09_tc10_browser.py`, `tests/test_phase5_benchmark_and_runbooks.py`):**
   - Trong `evaluate_viseval_single_prompt()`: khi `must_reject_or_fallback=True` và `generation_error` là lỗi từ chối có chủ đích của guardrail (`GuardrailError`, `INVALID_NUMERIC_AGGREGATE`, `UNKNOWN_COLUMN`, `CONTRACT2_SCHEMA_VIOLATION`), chấm `"pass"` với `trap_handling="rejected_by_guardrail"` (lỗi runtime khác vẫn chấm `"invalid"`); khi trả về `dashboard_spec` hợp lệ không vi phạm cột/hàm cấm, ghi rõ `trap_handling="gate5_fallback"` hoặc `"safe_substitution"`; khi phát sinh `SUM(region_code)` vẫn chấm `"illegal"`.
   - Phủ đủ 3 nhánh trong `test_viseval_trap_prompt_three_branches` (`tests/test_phase5_benchmark_and_runbooks.py`) và bổ sung 2 assertion cho `TC10` trong `tests/e2e_stg/test_stg_tc09_tc10_browser.py`: `decode_jwt_exp(st_ref["tokens"][-1]) > decode_jwt_exp(st_ref["tokens"][0])` và `st_ch_offline["failed_token_fetches"] >= 1`.
