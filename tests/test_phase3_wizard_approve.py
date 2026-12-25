"""Phase 3 Unit Suite: Wizard /approve Anti-TOCTOU, Gate Order & /intent Contract 1 Validation."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from backend.api.wizard_routes import create_wizard_app
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, GuardrailError
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(rel: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def test_wizard_approve_anti_toctou_and_intent_contract1_check() -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    c2 = _load("contracts/examples/dashboard_spec.v1.1.0.example.json")
    safe_sqls = [
        "SELECT SUM(net_revenue_vnd) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT order_date, SUM(net_revenue_vnd) FROM v_biz_orders_daily_no_pii GROUP BY order_date LIMIT 1000",
        "SELECT region_code, COUNT(order_id) FROM v_biz_orders_daily_no_pii GROUP BY region_code LIMIT 5",
    ]
    compiler_called = False
    explain_called = False

    def _compile(spec: dict[str, Any], _prof: dict[str, Any]) -> dict[str, Any]:
        nonlocal compiler_called
        compiler_called = True
        return {"dashboard_id": spec["dashboard_id"], "status": "compiled"}

    def _fake_conn_factory() -> Any:
        nonlocal explain_called
        explain_called = True
        raise AssertionError("Gate 3 EXPLAIN must NOT run when Gate 2 AST fails")

    # Gate 2 BEFORE Gate 3 check
    with pytest.raises(GuardrailError) as e_order:
        revalidate_approved_spec_gates_1_to_4(
            dashboard_spec=c2,
            column_cardinalities={"region_code": 5},
            compiled_sqls=["SELECT pg_sleep(5) FROM v_biz_orders_daily_no_pii LIMIT 1"],
            allowed_tables=ALLOWED_CURATED_VIEWS,
            data_profile=c1,
            connection_factory=_fake_conn_factory,
        )
    assert e_order.value.gate == 2
    assert explain_called is False

    app = create_wizard_app(compile_fn=_compile)
    client = TestClient(app)

    # /approve TOCTOU attack (pie on product_sku with 10506 distinct values) -> HTTP 422, compiler NOT called
    toctou_spec = copy.deepcopy(c2)
    toctou_spec["charts"][2]["dimensions"] = ["product_sku"]
    resp_toctou = client.post(
        "/api/v1/wizard/approve",
        json={"dashboard_spec": toctou_spec, "data_profile": c1, "compiled_sqls": safe_sqls},
    )
    assert resp_toctou.status_code == 422
    assert resp_toctou.json()["error_code"] == "TOCTOU_CARDINALITY_VIOLATION"
    assert compiler_called is False

    # /approve valid spec -> HTTP 200, compiler called
    resp_ok = client.post(
        "/api/v1/wizard/approve",
        json={"dashboard_spec": c2, "data_profile": c1, "compiled_sqls": safe_sqls},
    )
    assert resp_ok.status_code == 200
    assert compiler_called is True

    # /intent with tampered Contract 1 data_profile (forbidden 'max' key) -> HTTP 422
    bad_c1 = copy.deepcopy(c1)
    bad_c1["columns"][3]["max"] = 85000000.0
    resp_bad_c1 = client.post(
        "/api/v1/wizard/intent",
        json={"output_intent": {"dashboard_layer": "business_kpis", "business_goal": "Check", "target_kpis": ["net_revenue_vnd"]}, "data_profile": bad_c1},
    )
    assert resp_bad_c1.status_code == 422
    assert resp_bad_c1.json()["error_code"] == "INVALID_DATA_PROFILE"


def test_wizard_approve_server_profile_resolver_blocks_forged_cardinality_and_client_sql() -> None:
    """Blocker #3: Server profile_resolver overrides client-forged distinct_count=3 and blocks client compiled_sqls."""
    real_c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    c2 = _load("contracts/examples/dashboard_spec.v1.1.0.example.json")

    # Client forges product_sku.distinct_count = 3 in request body trying to smuggle a pie chart on 10,500 SKUs
    forged_c1 = copy.deepcopy(real_c1)
    for col in forged_c1["columns"]:
        if col["name"] == "product_sku":
            col["distinct_count"] = 3
    sku_pie = copy.deepcopy(c2)
    sku_pie["charts"][2]["dimensions"] = ["product_sku"]

    compiler_called = False
    safe_sqls = [
        "SELECT SUM(net_revenue_vnd) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT order_date, SUM(net_revenue_vnd) FROM v_biz_orders_daily_no_pii GROUP BY order_date LIMIT 1000",
        "SELECT product_sku, COUNT(order_id) FROM v_biz_orders_daily_no_pii GROUP BY product_sku LIMIT 5",
    ]
    def _compile_flag(s: dict[str, Any], _p: dict[str, Any]) -> dict[str, Any]:
        nonlocal compiler_called
        compiler_called = True
        return {"dashboard_id": s["dashboard_id"]}

    client = TestClient(
        create_wizard_app(
            profile_resolver=lambda _ds: real_c1,
            query_sql_fn=lambda _spec: safe_sqls,
            compile_fn=_compile_flag,
        )
    )

    # 1. Forged distinct_count=3 MUST still fail 422 TOCTOU_CARDINALITY_VIOLATION using server profile
    r_forged = client.post(
        "/api/v1/wizard/approve",
        json={"dashboard_spec": sku_pie, "data_profile": forged_c1},
    )
    assert r_forged.status_code == 422
    assert r_forged.json()["error_code"] == "TOCTOU_CARDINALITY_VIOLATION"
    assert compiler_called is False

    # 2. Client attempting to pass compiled_sqls when server query_sql_fn is set MUST fail 422 CLIENT_SQL_FORBIDDEN
    r_client_sql = client.post(
        "/api/v1/wizard/approve",
        json={"dashboard_spec": c2, "data_profile": real_c1, "compiled_sqls": safe_sqls},
    )
    assert r_client_sql.status_code == 422
    assert r_client_sql.json()["error_code"] == "CLIENT_SQL_FORBIDDEN"
    assert compiler_called is False

    # 3. Clean spec without client compiled_sqls succeeds using server profile_resolver & query_sql_fn
    r_valid = client.post("/api/v1/wizard/approve", json={"dashboard_spec": c2})
    assert r_valid.status_code == 200
    assert compiler_called is True
