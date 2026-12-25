"""Phase 3 Unit Suite: Superset Compiler v2 Grid, 5 Viz Builders, Tech Templates, Guest Token & Step 4 UI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
import pytest
import requests

from backend.api.embed_routes import create_embed_app
from backend.superset_adapter.chart_builder import build_chart_superset_payloads
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import compile_dashboard_spec, publish_dashboard_to_superset
from backend.superset_adapter.guest_token import (
    build_guest_token_request_payload,
    validate_tenant_id,
)
from backend.superset_adapter.templates.feature_store import (
    build_and_publish_feature_store_dashboard,
    build_feature_store_dashboard_spec,
)
from backend.superset_adapter.templates.model_prod import (
    build_and_publish_model_prod_dashboards,
    build_model_prod_drift_spec,
    build_model_prod_predictions_spec,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(rel: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def test_position_grid_v2_column_hierarchy_and_all_5_viz_payloads() -> None:
    c2 = _load("contracts/examples/dashboard_spec.v1.1.0.example.json")
    compiled = compile_dashboard_spec(c2)
    pos = compiled["position_json"]

    assert pos["DASHBOARD_VERSION_KEY"] == "v2"
    assert pos["ROOT_ID"]["children"] == ["GRID_ID"]
    for row_id in pos["GRID_ID"]["children"]:
        col_ids = pos[row_id]["children"]
        assert all(cid.startswith("COLUMN-") and pos[cid]["type"] == "COLUMN" for cid in col_ids)
        assert sum(pos[cid]["meta"]["width"] for cid in col_ids) == 12
        for cid in col_ids:
            chart_nodes = pos[cid]["children"]
            assert len(chart_nodes) == 1 and pos[chart_nodes[0]]["type"] == "CHART"

    # All 5 viz_types produce non-empty SIMPLE params AND query_context
    specs = [
        build_feature_store_dashboard_spec(),
        build_model_prod_predictions_spec(),
        build_model_prod_drift_spec(),
    ]
    c2_validator = Draft202012Validator(_load("contracts/dashboard_spec.v1.1.0.schema.json"))
    seen_viz: set[str] = set()
    for spec in specs:
        c2_validator.validate(spec)
        for chart in spec["charts"]:
            seen_viz.add(chart["viz_type"])
            params, qctx = build_chart_superset_payloads(chart, datasource_id=12)
            assert params["viz_type"] == chart["viz_type"]
            assert qctx["datasource"] == {"id": 12, "type": "table"}
            assert len(qctx["queries"]) == 1
            assert "sqlExpression" not in json.dumps(params)
            assert "sqlExpression" not in json.dumps(qctx)
    assert seen_viz == {"big_number_total", "echarts_timeseries_line", "echarts_timeseries_bar", "pie", "table"}


def test_compiler_publish_flow_and_tech_dashboard_templates() -> None:
    calls: list[tuple[str, str, Any]] = []
    next_id = {"chart": 100, "dash": 10}

    class _FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self.status_code = 200
            self.ok = True
            self.reason = "OK"
            self._p = payload
            self.text = json.dumps(payload)

        def json(self) -> dict[str, Any]:
            return self._p

    class _FakeSession(requests.Session):
        def post(self, url: Any, **kwargs: Any) -> Any:
            return _FakeResp({"access_token": "tok-1"})

        def get(self, url: Any, **kwargs: Any) -> Any:
            return _FakeResp({"result": "csrf-1"})

        def request(self, method: Any, url: Any, **kwargs: Any) -> Any:
            path = str(url).replace("http://127.0.0.1:8088", "")
            calls.append((str(method), path, kwargs.get("json")))
            if path.startswith("/api/v1/dataset/"):
                q = json.loads(kwargs["params"]["q"])
                tname = q["filters"][0]["value"]
                return _FakeResp({"result": [{"id": 42, "table_name": tname}]})
            if path == "/api/v1/chart/" and method == "POST":
                next_id["chart"] += 1
                return _FakeResp({"id": next_id["chart"]})
            if path == "/api/v1/dashboard/" and method == "POST":
                next_id["dash"] += 1
                return _FakeResp({"id": next_id["dash"]})
            if path.endswith("/embedded"):
                return _FakeResp({"result": {"uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6"}})
            if path == "/api/v1/chart/data":
                return _FakeResp({"result": [{"query": "SELECT 1 FROM public.v_biz_orders_daily_no_pii LIMIT 1"}]})
            return _FakeResp({"result": "ok"})

    client = SupersetClient("http://127.0.0.1:8088", session=_FakeSession())
    client.login("admin", "not-a-real-pwd")

    fs_pub = build_and_publish_feature_store_dashboard(client, allowed_domains=["https://app.emlp.example.com"])
    mp_pub = build_and_publish_model_prod_dashboards(client, allowed_domains=["https://app.emlp.example.com"])

    c3_validator = Draft202012Validator(_load("contracts/embed_publish_spec.v1.1.0.schema.json"))
    c3_validator.validate(fs_pub["publish_spec"])
    c3_validator.validate(mp_pub["predictions"]["publish_spec"])
    c3_validator.validate(mp_pub["drift"]["publish_spec"])
    assert fs_pub["elapsed_seconds"] < 300.0
    assert mp_pub["elapsed_seconds"] < 300.0
    # Verify PUT /api/v1/chart/{id} was called to attach dashboards (Issue #32966)
    put_charts = [c for c in calls if c[0] == "PUT" and c[1].startswith("/api/v1/chart/")]
    assert len(put_charts) == 4 + 4 + 3
    assert all("dashboards" in c[2] for c in put_charts)

    # Verify query_chart_sql uses result_type='query'
    sqls = client.query_chart_sql({"datasource": {"id": 42, "type": "table"}, "queries": []})
    assert len(sqls) == 1
    assert calls[-1][2]["result_type"] == "query"


def test_guest_token_api_server_session_and_step4_tsx_contract() -> None:
    payload = build_guest_token_request_payload(
        tenant_id="tenant_a",
        user_id="user_01",
        embedded_uuid="3fa85f64-5717-4562-b3fc-2c963f66afa6",
        dataset_pk=42,
    )
    assert payload["user"]["username"] == "emlp_ttenant_a_uuser_01"
    assert payload["resources"] == [{"type": "dashboard", "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"}]
    assert payload["rls"] == [{"dataset": 42, "clause": "tenant_id = 'tenant_a'"}]

    for bad_tid in ("", "tenant' OR '1'='1", "tenant;DROP", "a" * 65):
        with pytest.raises(ValueError):
            validate_tenant_id(bad_tid)

    # Embed FastAPI route derives tenant strictly from server session & rejects client tenant_id (HTTP 422)
    issued_calls: list[dict[str, Any]] = []
    app = create_embed_app(
        session_resolver=lambda _req: ("tenant_a", "u42"),
        issue_token_fn=lambda **kw: (issued_calls.append(kw) or {"token": "guest-jwt-sample"}),
    )
    api = TestClient(app)

    r_body_tid = api.post(
        "/api/v1/embed/guest-token",
        json={"embedded_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6", "dataset_pk": 42, "tenant_id": "tenant_b"},
    )
    assert r_body_tid.status_code == 422

    r_query_tid = api.post(
        "/api/v1/embed/guest-token?tenant_id=tenant_b",
        json={"embedded_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6", "dataset_pk": 42},
    )
    assert r_query_tid.status_code == 422

    # Blocker #1: client-supplied rls_tenant_column in body or query MUST return HTTP 422
    r_rls_col_body = api.post(
        "/api/v1/embed/guest-token",
        json={
            "embedded_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
            "dataset_pk": 42,
            "rls_tenant_column": "tenant_id",
        },
    )
    assert r_rls_col_body.status_code == 422

    r_rls_col_query = api.post(
        "/api/v1/embed/guest-token?rls_tenant_column=region_code",
        json={"embedded_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6", "dataset_pk": 42},
    )
    assert r_rls_col_query.status_code == 422

    r_ok = api.post(
        "/api/v1/embed/guest-token",
        json={"embedded_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6", "dataset_pk": 42},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["token"] == "guest-jwt-sample"
    assert issued_calls[-1]["tenant_id"] == "tenant_a"
    assert issued_calls[-1]["rls_tenant_column"] == "tenant_id"

    # Server-side publish_resolver maps embedded_uuid -> (dataset_pk, rls_tenant_column) and blocks mismatched dataset_pk
    bound_calls: list[dict[str, Any]] = []
    bound_api = TestClient(
        create_embed_app(
            session_resolver=lambda _req: ("tenant_a", "u42"),
            publish_resolver=lambda _uuid: (99, "tenant_id"),
            issue_token_fn=lambda **kw: (bound_calls.append(kw) or {"token": "bound-guest-jwt"}),
        )
    )
    assert bound_api.post(
        "/api/v1/embed/guest-token",
        json={"embedded_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6", "dataset_pk": 42},
    ).status_code == 422
    r_bound = bound_api.post(
        "/api/v1/embed/guest-token",
        json={"embedded_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6"},
    )
    assert r_bound.status_code == 200
    assert bound_calls[-1]["dataset_pk"] == 99 and bound_calls[-1]["rls_tenant_column"] == "tenant_id"

    # Step4EmbeddedView.tsx contract & superset_config GUEST_TOKEN_JWT_AUDIENCE check
    tsx = (REPO_ROOT / "frontend/wizard/Step4EmbeddedView.tsx").read_text(encoding="utf-8")
    for token in ("@superset-ui/embedded-sdk", "hideTitle: false", "hideChartControls: true", "AbortController", "payload.token"):
        assert token in tsx
    cfg_txt = (REPO_ROOT / "infra/superset/superset_config.py").read_text(encoding="utf-8")
    assert "GUEST_TOKEN_JWT_AUDIENCE" in cfg_txt
