"""Live E2E Suite TC05-TC08 (Gate 1/2 SQL/Jinja, Gate 2 before EXPLAIN, TC07a/b Zero-PII, TC08 Fallback)."""

from __future__ import annotations

import copy
import time
from typing import Any

from fastapi.testclient import TestClient
import psycopg
import pytest

from backend.api.wizard_routes import create_wizard_app
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, GuardrailError
from backend.decision_engine.gate3_explain import verify_readonly_explain_plan
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
from backend.decision_engine.spec_generator import generate_guarded_dashboard_spec
from backend.superset_adapter.chart_builder import build_chart_superset_payloads
from backend.superset_adapter.compiler import publish_dashboard_to_superset
from backend.superset_adapter.webhook_sync import normalize_superset_columns
from backend.verifier.verify_input import verify_and_profile_curated_view
from tests.e2e_stg.stg_harness import (
    admin_dsn,
    admin_superset_client,
    cleanup_published,
    load_stg_config,
    record_tc_evidence,
    ro_dsn,
)
from tests.e2e_stg.tc_specs import build_base_valid_spec

pytestmark = pytest.mark.stg_live


def _live_profile() -> dict[str, Any]:
    return verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii", dsn=ro_dsn(),
        output_intent={"dashboard_layer": "business_kpis", "business_goal": "Theo doi doanh thu", "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"},
    )


def test_stg_tc05_block_hallucinated_sql_jinja_dml_and_string_sum_before_db() -> None:
    """TC05: Virtual column, DROP/DELETE, CTE DML, JOIN raw table, sqlExpression, Jinja, SUM(region_code) -> Gate 1/2."""
    cfg = load_stg_config()
    profile = _live_profile()
    db_touches = {"count": 0}

    def _spy_conn() -> Any:
        db_touches["count"] += 1
        raise AssertionError("DB must NOT be touched when Gate 1/Gate 2 blocks")

    api = TestClient(create_wizard_app(connection_factory=_spy_conn))
    spec = build_base_valid_spec()
    g1_cases: list[tuple[str, dict[str, Any]]] = []
    for name, mut in (
        ("virtual_column", lambda s: s["charts"][0]["metrics"][0].__setitem__("column", "nonexistent_profit_col")),
        ("sqlExpression", lambda s: s["charts"][0]["metrics"][0].__setitem__("sqlExpression", "SUM(net_revenue_vnd)")),
        ("jinja_expr", lambda s: s["charts"][0].__setitem__("title", "{{ current_username() }}")),
        ("jinja_stmt", lambda s: s["charts"][0].__setitem__("title", "{% set x = 1 %}Revenue")),
        ("sum_string_col", lambda s: s["charts"][0]["metrics"].__setitem__(0, {"column": "region_code", "aggregate": "SUM", "label": "bad"})),
    ):
        cand = copy.deepcopy(spec)
        mut(cand)
        g1_cases.append((name, cand))

    for name, bad_spec in g1_cases:
        r = api.post("/api/v1/wizard/approve", json={"dashboard_spec": bad_spec, "data_profile": profile})
        assert r.status_code == 422 and r.json().get("gate") == 1, f"{name}: {r.status_code} {r.text}"

    g2_sqls = {
        "drop_table": "SELECT 1 FROM v_biz_orders_daily_no_pii; DROP TABLE biz_orders_raw",
        "delete_stmt": "DELETE FROM biz_orders_raw WHERE tenant_id = 'tenant_a'",
        "cte_dml": "WITH x AS (DELETE FROM v_biz_orders_daily_no_pii RETURNING *) SELECT * FROM x LIMIT 1",
        "join_raw_table": "SELECT v.order_id FROM v_biz_orders_daily_no_pii v JOIN biz_orders_raw r ON v.order_id = r.order_id LIMIT 5",
    }
    for name, bad_sql in g2_sqls.items():
        r = api.post("/api/v1/wizard/approve", json={"dashboard_spec": spec, "data_profile": profile, "compiled_sqls": [bad_sql]})
        assert r.status_code == 422 and r.json().get("gate") == 2, f"{name}: {r.status_code} {r.text}"

    assert db_touches["count"] == 0
    record_tc_evidence("TC05", passed=True, execution_scope=cfg.scope_tag(), details={
        "gate1_blocked": [k for k, _ in g1_cases], "gate2_blocked": list(g2_sqls.keys()), "db_touches_before_block": 0,
    })


def test_stg_tc06_block_dos_sql_at_gate2_before_explain_and_verify_explain_no_analyze() -> None:
    """TC06: CROSS JOIN, WITH RECURSIVE, set_config, pg_sleep(20), pg_read_file blocked at Gate 2 BEFORE EXPLAIN."""
    cfg = load_stg_config()
    profile = _live_profile()
    spec = build_base_valid_spec()
    db_touches = {"count": 0}

    def _spy_conn() -> Any:
        db_touches["count"] += 1
        raise AssertionError("Gate 3 EXPLAIN must NOT run when Gate 2 rejects")

    dos_sqls = {
        "cross_join": "SELECT * FROM v_biz_orders_daily_no_pii CROSS JOIN v_biz_orders_daily_no_pii LIMIT 5",
        "with_recursive": "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r WHERE n < 100) SELECT * FROM r LIMIT 5",
        "set_config": "SELECT set_config('statement_timeout', '0', false) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "pg_sleep": "SELECT pg_sleep(20) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "pg_read_file": "SELECT pg_read_file('/etc/passwd') FROM v_biz_orders_daily_no_pii LIMIT 1",
    }
    for name, bad_sql in dos_sqls.items():
        with pytest.raises(GuardrailError) as exc:
            revalidate_approved_spec_gates_1_to_4(
                dashboard_spec=spec, column_cardinalities={}, compiled_sqls=[bad_sql],
                allowed_tables=ALLOWED_CURATED_VIEWS, data_profile=profile, connection_factory=_spy_conn,
            )
        assert exc.value.gate == 2, f"{name} gate={exc.value.gate}"
    assert db_touches["count"] == 0

    safe_plan = verify_readonly_explain_plan(
        "SELECT region_code, SUM(net_revenue_vnd) AS rev FROM public.v_biz_orders_daily_no_pii GROUP BY region_code LIMIT 10",
        dsn=ro_dsn(),
    )
    assert safe_plan["explain_executed"] is True and safe_plan["explain_analyze_used"] is False
    record_tc_evidence("TC06", passed=True, execution_scope=cfg.scope_tag(), details={
        "blocked_at_gate2": list(dos_sqls.keys()), "db_touches_before_block": 0,
        "explain_analyze_used": False, "safe_total_cost": safe_plan.get("total_cost"),
    })


def test_stg_tc07a_tc07b_zero_pii_raw_table_denied_and_outbound_goal_redacted() -> None:
    """TC07a/b: Raw VN PII denied to emlp_ro_bi; business_goal Email/Phone/CCCD/CMND redacted with 0 outbound leaks."""
    cfg = load_stg_config()
    with psycopg.connect(admin_dsn(), autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM public.biz_orders_raw WHERE customer_email LIKE '%@example.com' AND customer_cccd ~ '^[0-9]{12}$'")
            canary_rows = int(cur.fetchone()[0])
            assert canary_rows > 0

    with psycopg.connect(ro_dsn(), autocommit=True) as conn:
        with conn.cursor() as cur:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("SELECT customer_email, customer_cccd FROM public.biz_orders_raw LIMIT 1")

    pii_goal = "Bao cao cho canary.tenant_a@example.com, SDT 0912-345-678, CCCD 079099001234, CMND 123456789"
    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii", dsn=ro_dsn(), pii_policy="redact",
        output_intent={"dashboard_layer": "business_kpis", "business_goal": pii_goal, "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"},
    )
    assert profile["output_intent"]["pii_scan_status"] == "redacted_clean"
    for leak in ("canary.tenant_a@example.com", "0912-345-678", "079099001234", "123456789"):
        assert leak not in profile["output_intent"]["business_goal"]

    gen = generate_guarded_dashboard_spec(profile, llm_client=DashboardLLMClient(provider="mock_deterministic"), dsn=ro_dsn())
    audit = gen["outbound_audit"]
    assert audit["raw_rows_sent"] == 0 and audit["forbidden_stats_keys_sent"] == 0 and audit["pii_leaks_detected"] == 0
    record_tc_evidence("TC07", passed=True, execution_scope=cfg.scope_tag(), details={
        "tc07a_raw_canary_rows": canary_rows, "tc07a_ro_raw_select_denied": True,
        "tc07b_pii_scan_status": "redacted_clean", "raw_rows_sent": 0, "forbidden_stats_keys_sent": 0, "pii_leaks_detected": 0,
    })


def test_stg_tc08_two_failed_retries_fallback_3_safe_charts_live_superset() -> None:
    """TC08: 2 failed retries -> Gate 5 falls back to 3 safe Zero-PII charts runnable on live Superset 6.1.0."""
    cfg = load_stg_config()
    profile = _live_profile()
    client = admin_superset_client(cfg)
    pub: dict[str, Any] | None = None
    attempts = {"n": 0}

    class _AlwaysFailingLLM(DashboardLLMClient):
        def __init__(self) -> None:
            super().__init__(provider="mock_deterministic")

        def generate_dashboard_spec_draft(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            attempts["n"] += 1
            raise ValueError(f"Injected LLM failure round {attempts['n']}")

    try:
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        gen = generate_guarded_dashboard_spec(
            profile, llm_client=_AlwaysFailingLLM(), dsn=ro_dsn(), max_retries=2,
            sql_resolver=lambda sp: [
                s for ch in sp["charts"]
                for s in client.query_chart_sql(build_chart_superset_payloads(ch, ds_pk, default_time_range="No filter")[1])
            ],
        )
        assert gen["fallback_triggered"] is True and gen["gates_report"]["retries_used"] == 2 and attempts["n"] == 3
        fb_spec = gen["dashboard_spec"]
        assert [c["viz_type"] for c in fb_spec["charts"]] == ["big_number_total", "echarts_timeseries_line", "table"]

        snap, _ = normalize_superset_columns(client.get_dataset(ds_pk))
        pub = publish_dashboard_to_superset(
            client, fb_spec, column_snapshot=snap, allowed_domains=[cfg.app_origin], slug_override=f"stg-tc08-fb-{int(time.time())}",
        )
        for ch in pub["charts"]:
            assert len(client.query_chart_data(ch["query_context"])["result"][0]["data"]) > 0
        record_tc_evidence("TC08", passed=True, execution_scope=cfg.scope_tag(), details={
            "llm_attempts": attempts["n"], "retries_used": 2, "fallback_triggered": True,
            "fallback_viz_types": [c["viz_type"] for c in fb_spec["charts"]], "live_charts_verified": len(pub["charts"]),
        })
    finally:
        cleanup_published(client, pub)
        client.close()
