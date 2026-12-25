"""Phase 4 Unit Suite: Superset Client Refresh, Dual-Mode Orchestrator & HMAC Schema Drift Webhook (No Docker)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest
import requests

from backend.api.state_store import WizardStateStore
from backend.api.webhook_routes import create_webhook_app
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.position_grid import compute_spec_digest
from backend.superset_adapter.publish_spec import build_embed_publish_spec
from backend.superset_adapter.refresh_orchestrator import (
    run_incremental_auto_refresh,
    run_onboarding,
)
from backend.superset_adapter.webhook_sync import (
    WEBHOOK_SIGNATURE_HEADER,
    compute_webhook_hmac_signature,
    verify_webhook_hmac_signature,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(rel: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


class _MockSupersetSession(requests.Session):
    """Stateful fake Superset 6.1.0 REST session for unit testing refresh, Issue #24136 restore & publish."""

    def __init__(self, pre_cols: list[dict[str, Any]], post_cols: list[dict[str, Any]] | None = None) -> None:
        super().__init__()
        self.calls: list[tuple[str, str, Any]] = []
        self._pre_cols = copy.deepcopy(pre_cols)
        self._post_cols = copy.deepcopy(post_cols if post_cols is not None else pre_cols)
        self._refreshed = False
        self._next_chart = 200
        self._next_dash = 50
        self.updated_columns: list[dict[str, Any]] | None = None

    class _Resp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self.status_code = 200
            self.ok = True
            self.reason = "OK"
            self._p = payload
            self.text = json.dumps(payload)

        def json(self) -> dict[str, Any]:
            return self._p

    def post(self, url: Any, **kwargs: Any) -> Any:
        return self._Resp({"access_token": "tok-unit"})

    def get(self, url: Any, **kwargs: Any) -> Any:
        return self._Resp({"result": "csrf-unit"})

    def request(self, method: Any, url: Any, **kwargs: Any) -> Any:
        path = str(url).replace("http://127.0.0.1:8088", "")
        self.calls.append((str(method), path, kwargs.get("json")))
        if path == "/api/v1/dataset/" and method == "GET":
            q = json.loads(kwargs["params"]["q"])
            tname = q["filters"][0]["value"]
            pk_map = {
                "v_feature_store_health_no_pii": 11,
                "v_ml_prod_predictions_daily_no_pii": 12,
                "v_ml_prod_drift_no_pii": 13,
                "v_biz_orders_daily_no_pii": 42,
            }
            return self._Resp({"result": [{"id": pk_map.get(tname, 42), "table_name": tname}]})
        if path.startswith("/api/v1/dataset/") and path.endswith("/refresh") and method == "PUT":
            self._refreshed = True
            return self._Resp({"message": "Refreshed"})
        if path.startswith("/api/v1/dataset/") and method == "GET":
            cols = self._post_cols if self._refreshed else self._pre_cols
            return self._Resp({"id": 42, "result": {"id": 42, "table_name": "v_biz_orders_daily_no_pii", "columns": cols}})
        if path.startswith("/api/v1/dataset/") and method == "PUT":
            self.updated_columns = list(kwargs["json"]["columns"])
            self._post_cols = copy.deepcopy(self.updated_columns)
            return self._Resp({"id": 42, "result": {"columns": self.updated_columns}})
        if path == "/api/v1/chart/" and method == "POST":
            self._next_chart += 1
            return self._Resp({"id": self._next_chart})
        if path == "/api/v1/dashboard/" and method == "POST":
            self._next_dash += 1
            return self._Resp({"id": self._next_dash})
        if path.endswith("/embedded") and method == "POST":
            return self._Resp({"result": {"uuid": f"3fa85f64-5717-4562-b3fc-2c963f66a{self._next_dash:03d}"}})
        return self._Resp({"result": "ok"})


def _base_columns() -> list[dict[str, Any]]:
    return [
        {"id": 1, "column_name": "tenant_id", "type": "VARCHAR", "filterable": True, "groupby": True, "is_dttm": False},
        {"id": 2, "column_name": "order_date", "type": "DATE", "filterable": True, "groupby": True, "is_dttm": True},
        {"id": 3, "column_name": "order_id", "type": "VARCHAR", "filterable": True, "groupby": True, "is_dttm": False},
        {"id": 4, "column_name": "net_revenue_vnd", "type": "NUMERIC", "filterable": True, "groupby": False, "is_dttm": False},
        {"id": 5, "column_name": "region_code", "type": "VARCHAR", "filterable": True, "groupby": True, "is_dttm": False},
        {"id": 6, "column_name": "product_sku", "type": "VARCHAR", "filterable": True, "groupby": True, "is_dttm": False},
    ]


def test_superset_client_dataset_get_refresh_and_update_columns() -> None:
    sess = _MockSupersetSession(_base_columns())
    client = SupersetClient("http://127.0.0.1:8088", session=sess)
    client.login("admin", "not-a-real-pwd")

    ds = client.get_dataset(42)
    assert ds["id"] == 42 and len(ds["columns"]) == 6
    ref = client.refresh_dataset(42)
    assert ref["message"] == "Refreshed"
    client.update_dataset_columns(42, [{"id": 5, "column_name": "region_code", "filterable": True, "groupby": True}])
    assert sess.updated_columns is not None and sess.updated_columns[0]["filterable"] is True
    assert ("PUT", "/api/v1/dataset/42/refresh", None) in sess.calls

    with pytest.raises(ValueError, match="non-empty"):
        client.update_dataset_columns(42, [])


def test_webhook_hmac_401_issue_24136_restore_non_breaking_and_breaking_drift() -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    c2 = _load("contracts/examples/dashboard_spec.v1.1.0.example.json")
    c3 = _load("contracts/examples/embed_publish_spec.v1.1.0.example.json")
    secret = "unit-hmac-secret-for-tc01-testing"

    # Unit HMAC checks
    body = b'{"dataset_id":"v_biz_orders_daily_no_pii"}'
    sig = compute_webhook_hmac_signature(body, secret)
    assert verify_webhook_hmac_signature(body, sig, secret) is True
    assert verify_webhook_hmac_signature(body, f"sha256={sig}", secret) is True
    assert verify_webhook_hmac_signature(body, "deadbeef", secret) is False
    assert verify_webhook_hmac_signature(body, None, secret) is False

    # Case A: Non-breaking additive column + Issue #24136 2-way reset (True->False on region_code & False->True on net_revenue_vnd)
    pre_cols = _base_columns()
    post_non_breaking = copy.deepcopy(pre_cols)
    post_non_breaking[3]["groupby"] = True  # False -> True flip (Issue #24136)
    post_non_breaking[4]["filterable"] = False  # True -> False flip
    post_non_breaking[4]["groupby"] = False  # True -> False flip
    post_non_breaking.append(
        {"id": 7, "column_name": "promo_channel", "type": "VARCHAR", "filterable": True, "groupby": True, "is_dttm": False}
    )

    store = WizardStateStore()
    store.save_data_profile(c1)
    store.save_approved_record(approved_spec=c2, publish_spec=c3)
    sess = _MockSupersetSession(pre_cols, post_non_breaking)
    client = SupersetClient("http://127.0.0.1:8088", session=sess)
    client.login("admin", "not-a-real-pwd")
    api = TestClient(create_webhook_app(state_store=store, superset_client=client, hmac_secret=secret))

    # Missing & wrong signature MUST return HTTP 401
    assert api.post("/api/v1/webhooks/schema-drift", content=body, headers={"Content-Type": "application/json"}).status_code == 401
    assert api.post(
        "/api/v1/webhooks/schema-drift",
        content=body,
        headers={"Content-Type": "application/json", WEBHOOK_SIGNATURE_HEADER: "sha256=" + "0" * 64},
    ).status_code == 401

    r_nb = api.post(
        "/api/v1/webhooks/schema-drift",
        content=body,
        headers={"Content-Type": "application/json", WEBHOOK_SIGNATURE_HEADER: f"sha256={sig}"},
    )
    assert r_nb.status_code == 200, r_nb.text
    nb_json = r_nb.json()
    assert nb_json["drift_type"] == "non_breaking"
    assert nb_json["fallback_triggered"] is False
    assert nb_json["filterable_groupby_restored"] == ["net_revenue_vnd", "region_code"]
    assert sess.updated_columns is not None
    restored_region = next(c for c in sess.updated_columns if c["column_name"] == "region_code")
    restored_rev = next(c for c in sess.updated_columns if c["column_name"] == "net_revenue_vnd")
    assert restored_region["filterable"] is True and restored_region["groupby"] is True
    assert restored_rev["groupby"] is False and restored_rev["filterable"] is True
    updated_rec = store.get_approved_by_uuid(c3["embedded_uuid"])
    assert updated_rec is not None and updated_rec.approved_spec_hash == c3["approved_spec_hash"]
    assert updated_rec.schema_snapshot_hash != c3["schema_snapshot_hash"]

    # Case B: Breaking drift (region_code renamed to region_bucket) -> fallback 3-chart + pending_approval draft
    post_breaking = [c for c in pre_cols if c["column_name"] != "region_code"] + [
        {"id": 8, "column_name": "region_bucket", "type": "VARCHAR", "filterable": True, "groupby": True, "is_dttm": False}
    ]
    sess_b = _MockSupersetSession(pre_cols, post_breaking)
    client_b = SupersetClient("http://127.0.0.1:8088", session=sess_b)
    client_b.login("admin", "not-a-real-pwd")
    store_b = WizardStateStore()
    store_b.save_data_profile(c1)
    store_b.save_approved_record(approved_spec=c2, publish_spec=c3)
    api_b = TestClient(create_webhook_app(state_store=store_b, superset_client=client_b, hmac_secret=secret))

    r_brk = api_b.post(
        "/api/v1/webhooks/schema-drift",
        content=body,
        headers={"Content-Type": "application/json", WEBHOOK_SIGNATURE_HEADER: sig},
    )
    assert r_brk.status_code == 200, r_brk.text
    brk = r_brk.json()
    assert brk["drift_type"] == "breaking"
    assert brk["broken_columns"] == ["region_code"]
    assert brk["fallback_triggered"] is True
    assert brk["proposed_draft_status"] == "pending_approval"
    assert [c["viz_type"] for c in brk["fallback_spec"]["charts"]] == [
        "big_number_total",
        "echarts_timeseries_line",
        "table",
    ]
    assert "region_code" in brk["warning"]
    assert "region_code" not in json.dumps(brk["fallback_spec"]["charts"])
    draft = store_b.get_draft(brk["proposed_draft_id"])
    assert draft is not None and draft["status"] == "pending_approval" and draft["source_reason"] == "schema_drift_redraft"
    orig_rec = store_b.get_approved_by_uuid(c3["embedded_uuid"])
    fb_rec = store_b.get_approved_by_uuid(brk["fallback_publish"]["embedded_uuid"])
    assert orig_rec is not None and orig_rec.status == "stale"
    assert fb_rec is not None and fb_rec.status == "fallback_active"
    events = store_b.list_drift_events(dataset_id="v_biz_orders_daily_no_pii")
    assert any(e["event_type"] == "breaking_drift_fallback" and e["broken_columns"] == ["region_code"] for e in events)

    # Case C: RLS tenant column dropped -> HTTP 409 blocked, ZERO fallback publish, old record marked stale
    post_rls_dropped = [c for c in pre_cols if c["column_name"] != "tenant_id"]
    sess_c = _MockSupersetSession(pre_cols, post_rls_dropped)
    client_c = SupersetClient("http://127.0.0.1:8088", session=sess_c)
    client_c.login("admin", "not-a-real-pwd")
    store_c = WizardStateStore()
    store_c.save_data_profile(c1)
    store_c.save_approved_record(approved_spec=c2, publish_spec=c3)
    publish_called = {"count": 0}
    api_c = TestClient(
        create_webhook_app(
            state_store=store_c,
            superset_client=client_c,
            hmac_secret=secret,
            publish_fn=lambda *_a, **_kw: (publish_called.__setitem__("count", publish_called["count"] + 1) or {}),
        )
    )
    r_rls = api_c.post(
        "/api/v1/webhooks/schema-drift",
        content=body,
        headers={"Content-Type": "application/json", WEBHOOK_SIGNATURE_HEADER: sig},
    )
    assert r_rls.status_code == 409, r_rls.text
    rls_json = r_rls.json()
    assert rls_json["status"] == "blocked"
    assert rls_json["drift_type"] == "breaking_rls"
    assert rls_json["rls_blocked"] is True
    assert rls_json["fallback_triggered"] is False
    assert "tenant_id" in rls_json["broken_columns"]
    assert publish_called["count"] == 0
    assert not any(m == "POST" and p == "/api/v1/dashboard/" for m, p, _ in sess_c.calls)
    stale_orig = store_c.get_approved_by_uuid(c3["embedded_uuid"])
    assert stale_orig is not None and stale_orig.status == "stale"
    rls_events = store_c.list_drift_events(dataset_id="v_biz_orders_daily_no_pii")
    assert any(e["event_type"] == "rls_column_broken_blocked" and "tenant_id" in e["broken_columns"] for e in rls_events)


def test_dual_mode_orchestrator_onboarding_and_incremental_auto_refresh_zero_llm() -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    c2 = _load("contracts/examples/dashboard_spec.v1.1.0.example.json")
    c3 = _load("contracts/examples/embed_publish_spec.v1.1.0.example.json")

    store = WizardStateStore()
    sess = _MockSupersetSession(_base_columns())
    client = SupersetClient("http://127.0.0.1:8088", session=sess)
    client.login("admin", "not-a-real-pwd")
    llm = DashboardLLMClient(provider="mock_deterministic")

    # Mode 1: onboarding builds 2 Tech Dashboards + proposes pending_approval Business KPIs draft
    onboard = run_onboarding(
        superset_client=client,
        state_store=store,
        business_profile=c1,
        llm_client=llm,
        allowed_domains=["https://app.emlp.example.com"],
        slug_prefix="unit-onboard",
    )
    assert onboard["mode"] == "onboarding"
    assert onboard["business_draft"]["status"] == "pending_approval"
    assert onboard["llm_call_count"] == 1
    assert store.get_approved_by_dataset("v_feature_store_health_no_pii") is not None
    assert store.get_approved_by_dataset("v_ml_prod_predictions_daily_no_pii") is not None
    assert store.get_approved_by_dataset("v_ml_prod_drift_no_pii") is not None

    # Save approved Business KPIs dashboard record (as if Step 3 approved it)
    store.save_approved_record(approved_spec=c2, publish_spec=c3)
    calls_before_refresh = llm.call_count

    stale_profile = copy.deepcopy(c1)
    stale_profile["freshness"]["is_stale"] = True
    stale_profile["freshness"]["lag_hours"] = 36.0

    # Mode 2: incremental_auto_refresh MUST have llm_call_count == 0 & preserve approved_spec_hash
    ref = run_incremental_auto_refresh(
        superset_client=client,
        state_store=store,
        business_dataset_id="v_biz_orders_daily_no_pii",
        profile_fn=lambda **_kw: stale_profile,
        llm_client=llm,
        allowed_domains=["https://app.emlp.example.com"],
    )
    assert ref["mode"] == "incremental_auto_refresh"
    assert ref["llm_call_count"] == 0
    assert llm.call_count == calls_before_refresh
    assert ref["approved_spec_hash"] == compute_spec_digest(c2)
    assert ref["spec_hash_preserved"] is True
    assert ref["dashboard_overwritten"] is False
    assert ref["business_kpis_action"] == "REUSE_APPROVED_SPEC"
    assert ref["freshness_warning"] is True
    assert len(ref["tech_refreshed"]) == 3
    saved = store.get_approved_by_uuid(c3["embedded_uuid"])
    assert saved is not None and saved.freshness_warning is True and saved.approved_spec_hash == c3["approved_spec_hash"]
