"""Phase 4 Unit Suite: LLM Client, 5-Gate Spec Generator, State Store & E2E Draft API (No Docker)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
import pytest
import requests

from backend.api.state_store import WizardStateStore
from backend.api.wizard_draft_routes import create_e2e_app
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, GuardrailError
from backend.decision_engine.llm_client import DashboardLLMClient, LLMClientError
from backend.decision_engine.spec_generator import (
    generate_guarded_dashboard_spec,
    sanitize_and_audit_outbound_profile,
)
from backend.superset_adapter.publish_spec import build_embed_publish_spec

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(rel: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def _fake_explain_conn_factory(total_cost: float = 42.5) -> Any:
    class _FakeCur:
        def __init__(self) -> None:
            self._last_sql = ""

        def __enter__(self) -> "_FakeCur":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def execute(self, sql: str) -> None:
            self._last_sql = sql

        def fetchone(self) -> tuple[Any, ...]:
            if "current_user" in self._last_sql.lower():
                return ("emlp_ro_bi",)
            return ([{"Plan": {"Node Type": "Limit", "Total Cost": total_cost, "Startup Cost": 1.0, "Plan Rows": 10}}],)

    class _FakeConn:
        def cursor(self) -> _FakeCur:
            return _FakeCur()

        def close(self) -> None:
            return None

    return _FakeConn


def test_llm_client_mock_deterministic_and_openai_compatible_adapter() -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    c2_schema = _load("contracts/dashboard_spec.v1.1.0.schema.json")

    mock_client = DashboardLLMClient(provider="mock_deterministic")
    spec_a = mock_client.generate_dashboard_spec_draft(c1)
    spec_b = mock_client.generate_dashboard_spec_draft(c1)
    assert spec_a == spec_b
    assert mock_client.call_count == 2
    Draft202012Validator(c2_schema).validate(spec_a)
    assert any(ch["viz_type"] == "pie" for ch in spec_a["charts"])

    # High-cardinality column referenced in goal -> deterministic table_detail_focus
    sku_profile = copy.deepcopy(c1)
    sku_profile["output_intent"]["business_goal"] = "Track net_revenue_vnd across product_sku"
    sku_spec = mock_client.generate_dashboard_spec_draft(sku_profile)
    Draft202012Validator(c2_schema).validate(sku_spec)
    assert sku_spec["layout_preset"] == "table_detail_focus"
    assert any(ch["viz_type"] == "table" and ch["server_pagination"] is True for ch in sku_spec["charts"])

    # OpenAI-compatible adapter via pinned requests (supports external LLM + Ollama/vLLM)
    captured: list[dict[str, Any]] = []

    class _FakeResp:
        def __init__(self, status: int, body: dict[str, Any]) -> None:
            self.status_code = status
            self.ok = 200 <= status < 300
            self._body = body

        def json(self) -> dict[str, Any]:
            return self._body

    class _FakeSession(requests.Session):
        def __init__(self, mode: str = "ok") -> None:
            super().__init__()
            self._mode = mode

        def post(self, url: Any, **kwargs: Any) -> Any:
            captured.append({"url": str(url), "headers": kwargs.get("headers"), "json": kwargs.get("json"), "timeout": kwargs.get("timeout")})
            if self._mode == "timeout":
                raise requests.Timeout("timed out")
            if self._mode == "http500":
                return _FakeResp(500, {"error": "server err"})
            return _FakeResp(200, {"choices": [{"message": {"content": f"```json\n{json.dumps(spec_a)}\n```"}}]})

    secret_token = "unit-dummy-bearer-value-123456"
    oa_client = DashboardLLMClient(
        provider="openai_compatible",
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5:14b",
        api_key=secret_token,
        timeout_seconds=12.0,
        session=_FakeSession("ok"),
    )
    oa_spec = oa_client.generate_dashboard_spec_draft(c1, system_prompt="sys", user_prompt="usr")
    assert oa_spec == spec_a
    assert captured[-1]["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert captured[-1]["timeout"] == 12.0
    assert captured[-1]["headers"]["Authorization"] == f"Bearer {secret_token}"
    assert captured[-1]["json"]["response_format"] == {"type": "json_object"}

    # Timeout and HTTP error MUST NOT leak API key
    err_client = DashboardLLMClient(
        provider="openai_compatible",
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5:14b",
        api_key=secret_token,
        session=_FakeSession("timeout"),
    )
    with pytest.raises(LLMClientError) as exc_info:
        err_client.generate_dashboard_spec_draft(c1)
    assert exc_info.value.code == "LLM_TIMEOUT"
    assert secret_token not in str(exc_info.value)

    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        DashboardLLMClient(provider="unknown_vendor")


def test_spec_generator_zero_pii_audit_exact_pass1_order_retry_and_tc08_fallback() -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")

    # 1. Forbidden min/max/mean/sample_values rejected BEFORE calling LLM
    bad_profile = copy.deepcopy(c1)
    bad_profile["columns"][3]["min"] = 100.0
    spy_llm = DashboardLLMClient(provider="mock_deterministic")
    with pytest.raises(GuardrailError) as bad_err:
        generate_guarded_dashboard_spec(bad_profile, llm_client=spy_llm)
    assert bad_err.value.code == "FORBIDDEN_OUTBOUND_KEYS"
    assert spy_llm.call_count == 0

    # 2. Outbound PII in business_goal is redacted BEFORE LLM prompt & audit confirms 0 leaks
    pii_profile = copy.deepcopy(c1)
    pii_profile["output_intent"]["business_goal"] = "Bao cao cho user@example.com sdt 0912345678 cccd 079099001234"
    seen_prompts: list[str] = []

    class _CapturingLLM(DashboardLLMClient):
        def generate_dashboard_spec_draft(self, data_profile: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
            seen_prompts.append(str(kwargs.get("user_prompt", "")))
            spec = super().generate_dashboard_spec_draft(data_profile, **kwargs)
            # Emit pie on product_sku (>10000) to prove Gate 4 rewrites BEFORE SQL resolution
            spec["charts"].append(
                {
                    "chart_id": "pie_too_many_skus",
                    "title": "Pie on 10506 SKUs",
                    "viz_type": "pie",
                    "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                    "dimensions": ["product_sku"],
                    "grid_width": 6,
                    "row_limit": 5,
                }
            )
            return spec

    resolved_viz_types: list[list[str]] = []

    def _sql_resolver(spec: dict[str, Any]) -> list[str]:
        resolved_viz_types.append([c["viz_type"] for c in spec["charts"]])
        return [f'SELECT SUM("net_revenue_vnd") FROM public."{spec["dataset_id"]}" LIMIT 10']

    res = generate_guarded_dashboard_spec(
        pii_profile,
        llm_client=_CapturingLLM(provider="mock_deterministic"),
        sql_resolver=_sql_resolver,
        connection_factory=_fake_explain_conn_factory(),
    )
    assert "user@example.com" not in seen_prompts[0]
    assert "0912345678" not in seen_prompts[0]
    assert "079099001234" not in seen_prompts[0]
    assert "[REDACTED_EMAIL]" in seen_prompts[0]
    audit = res["outbound_audit"]
    assert audit["raw_rows_sent"] == 0
    assert audit["forbidden_stats_keys_sent"] == 0
    assert audit["pii_leaks_detected"] == 0
    assert audit["pii_scan_status"] == "redacted_clean"

    # Verify exact Pass-1 pipeline order & Gate 4 rewrite happened BEFORE sql_resolver
    assert res["gates_report"]["pipeline_order"] == [
        "gate1_schema",
        "gate4_cardinality",
        "superset_query_sql",
        "gate2_sqlglot_ast",
        "gate3_explain",
    ]
    assert "table" in resolved_viz_types[0]
    assert res["dashboard_spec"]["layout_preset"] == "table_detail_focus"
    assert res["fallback_triggered"] is False

    # 3. Retry <= 2 with PII-clean feedback succeeds on attempt 2
    retry_feedbacks: list[str] = []

    class _FlakyLLM(DashboardLLMClient):
        def generate_dashboard_spec_draft(self, data_profile: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
            fb = kwargs.get("feedback_error")
            if fb:
                retry_feedbacks.append(str(fb))
            if kwargs.get("attempt", 0) == 0:
                bad = super().generate_dashboard_spec_draft(data_profile, **kwargs)
                bad["charts"][0]["title"] = "Bad {{ current_username() }} phone 0912345678"
                return bad
            return super().generate_dashboard_spec_draft(data_profile, **kwargs)

    retried = generate_guarded_dashboard_spec(
        c1,
        llm_client=_FlakyLLM(provider="mock_deterministic"),
        sql_resolver=_sql_resolver,
        connection_factory=_fake_explain_conn_factory(),
    )
    assert retried["fallback_triggered"] is False
    assert retried["gates_report"]["retries_used"] == 1
    assert len(retry_feedbacks) == 1
    assert "0912345678" not in retry_feedbacks[0]

    # 4. All 3 attempts fail -> Gate 5 Safe 3-Chart Fallback (TC08)
    class _AlwaysBrokenLLM(DashboardLLMClient):
        def generate_dashboard_spec_draft(self, data_profile: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
            self.call_count += 1
            return {"schema_version": "1.1.0", "sqlExpression": "DROP TABLE biz_orders_raw"}

    broken_llm = _AlwaysBrokenLLM(provider="mock_deterministic")
    fb_res = generate_guarded_dashboard_spec(c1, llm_client=broken_llm)
    assert fb_res["fallback_triggered"] is True
    assert fb_res["gates_report"]["attempts"] == 3
    assert fb_res["gates_report"]["retries_used"] == 2
    assert [c["viz_type"] for c in fb_res["dashboard_spec"]["charts"]] == [
        "big_number_total",
        "echarts_timeseries_line",
        "table",
    ]


def test_state_store_persistence_and_e2e_app_closed_loop(tmp_path: Path) -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    for col in c1["columns"]:
        if col["name"] == "product_sku":
            col["distinct_count"] = 10506
    db_file = str(tmp_path / "wizard_state.sqlite3")
    store = WizardStateStore(sqlite_path=db_file)

    published_uuid = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
    issued_tokens: list[dict[str, Any]] = []

    def _fake_publish(
        dashboard_spec: dict[str, Any],
        *,
        column_snapshot: list[dict[str, str]],
        allowed_domains: list[str] | None = None,
        rls_tenant_column: str = "tenant_id",
        slug_override: str | None = None,
    ) -> dict[str, Any]:
        pub_spec = build_embed_publish_spec(
            dashboard_id=501,
            dashboard_slug=(slug_override or str(dashboard_spec["dashboard_id"])).lower(),
            dashboard_layer=str(dashboard_spec["dashboard_layer"]),
            embedded_uuid=published_uuid,
            dataset_pk=42,
            dataset_id=str(dashboard_spec["dataset_id"]),
            rls_tenant_column=rls_tenant_column,
            allowed_domains=allowed_domains or ["https://app.emlp.example.com"],
            approved_spec=dashboard_spec,
            column_snapshot=column_snapshot,
        )
        return {
            "publish_spec": pub_spec,
            "dashboard_pk": 501,
            "embedded_uuid": published_uuid,
            "dataset_pk": 42,
            "charts": [],
        }

    app = create_e2e_app(
        state_store=store,
        llm_client=DashboardLLMClient(provider="mock_deterministic"),
        connection_factory=_fake_explain_conn_factory(),
        session_resolver=lambda _req: ("tenant_a", "user_01"),
        profile_fn=lambda **_kw: copy.deepcopy(c1),
        query_sql_fn=lambda spec: [f'SELECT SUM("net_revenue_vnd") FROM public."{spec["dataset_id"]}" LIMIT 10'],
        publish_fn=_fake_publish,
        issue_token_fn=lambda **kw: (issued_tokens.append(kw) or {"token": "e2e-guest-jwt-123"}),
        hmac_secret="unit-test-hmac-secret-value",
    )
    api = TestClient(app)

    # Step 1: /profile saves authoritative DataProfile in state_store
    r_prof = api.post(
        "/api/v1/wizard/profile",
        json={
            "dataset_id": "v_biz_orders_daily_no_pii",
            "output_intent": {
                "dashboard_layer": "business_kpis",
                "business_goal": "Track revenue by region",
                "target_kpis": ["net_revenue_vnd"],
                "time_column": "order_date",
            },
        },
    )
    assert r_prof.status_code == 200, r_prof.text
    stored_prof = store.get_data_profile_required("v_biz_orders_daily_no_pii")
    assert next(c for c in stored_prof["columns"] if c["name"] == "product_sku")["distinct_count"] == 10506

    # Blocker #1: client-forged data_profile (distinct_count=3) to /draft MUST fail 422 & save_draft MUST NOT poison emlp_data_profiles
    forged_profile = copy.deepcopy(c1)
    for col in forged_profile["columns"]:
        if col["name"] == "product_sku":
            col["distinct_count"] = 3
    r_poison = api.post(
        "/api/v1/wizard/draft",
        json={"dataset_id": "v_biz_orders_daily_no_pii", "data_profile": forged_profile},
    )
    assert r_poison.status_code == 422
    assert r_poison.json()["error_code"] == "CLIENT_PROFILE_FORBIDDEN"

    # Step 2/3 Draft: /draft rejects client tenant_id, generates & persists pending_approval draft
    assert api.post("/api/v1/wizard/draft?tenant_id=tenant_b", json={"dataset_id": "v_biz_orders_daily_no_pii"}).status_code == 422
    r_draft = api.post("/api/v1/wizard/draft", json={"dataset_id": "v_biz_orders_daily_no_pii"})
    assert r_draft.status_code == 200, r_draft.text
    draft_payload = r_draft.json()
    assert draft_payload["draft_status"] == "pending_approval"
    assert draft_payload["outbound_audit"]["raw_rows_sent"] == 0
    assert draft_payload["gates_report"]["gates_passed"] == [1, 4, 2, 3]
    for row in draft_payload["grid_layout"]["rows"]:
        assert sum(item["grid_width"] for item in row) == 12

    # Direct save_draft() with forged profile MUST NOT mutate authoritative emlp_data_profiles
    store.save_draft(
        dataset_id="v_biz_orders_daily_no_pii",
        dashboard_layer="business_kpis",
        dashboard_spec=draft_payload["dashboard_spec"],
        data_profile=forged_profile,
        source_reason="poison_probe",
    )
    authoritative_after = store.get_data_profile_required("v_biz_orders_daily_no_pii")
    assert next(c for c in authoritative_after["columns"] if c["name"] == "product_sku")["distinct_count"] == 10506

    r_get = api.get(f"/api/v1/wizard/drafts/{draft_payload['draft_id']}")
    assert r_get.status_code == 200
    assert r_get.json()["draft"]["status"] == "pending_approval"

    # Step 3 Approve: TOCTOU tamper (pie on product_sku) STILL fails 422 TOCTOU_CARDINALITY_VIOLATION
    tampered = copy.deepcopy(draft_payload["dashboard_spec"])
    tampered["charts"][2] = {
        "chart_id": "bad_sku_pie",
        "title": "Tampered SKU Pie",
        "viz_type": "pie",
        "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
        "dimensions": ["product_sku"],
        "grid_width": 12,
        "row_limit": 5,
    }
    r_toctou = api.post("/api/v1/wizard/approve", json={"dashboard_spec": tampered})
    assert r_toctou.status_code == 422
    assert r_toctou.json()["error_code"] == "TOCTOU_CARDINALITY_VIOLATION"

    r_app = api.post("/api/v1/wizard/approve", json={"dashboard_spec": draft_payload["dashboard_spec"]})
    assert r_app.status_code == 200, r_app.text
    compiled = r_app.json()["compiled"]
    assert compiled["embedded_uuid"] == published_uuid
    assert store.get_draft(draft_payload["draft_id"])["status"] == "approved"

    # Step 4 Embed: server-side publish_resolver enforces dataset_pk & tenant_id
    assert api.post("/api/v1/embed/guest-token", json={"embedded_uuid": published_uuid, "dataset_pk": 999}).status_code == 422
    r_tok = api.post("/api/v1/embed/guest-token", json={"embedded_uuid": published_uuid})
    assert r_tok.status_code == 200, r_tok.text
    assert r_tok.json()["token"] == "e2e-guest-jwt-123"
    assert issued_tokens[-1]["dataset_pk"] == 42 and issued_tokens[-1]["tenant_id"] == "tenant_a"

    # Verify webhook route wired and enforces HMAC 401
    assert api.post("/api/v1/webhooks/schema-drift", json={"dataset_id": "v_biz_orders_daily_no_pii"}).status_code == 401

    # Verify persistence survives re-opening SQLite file
    store.close()
    reopened = WizardStateStore(sqlite_path=db_file)
    try:
        rec = reopened.get_approved_by_uuid(published_uuid)
        assert rec is not None and rec.dataset_pk == 42 and rec.rls_tenant_column == "tenant_id"
        assert len(rec.approved_spec_hash) == 64
        assert reopened.resolve_publish_binding(published_uuid)["dataset_pk"] == 42
    finally:
        reopened.close()
