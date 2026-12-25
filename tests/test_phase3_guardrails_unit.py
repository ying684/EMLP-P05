"""Phase 3 Unit Suite: 5 Deep Guardrails (SQLGlot AST + EXPLAIN), Anti-TOCTOU & Wizard /approve."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import threading
import time
from typing import Any

import pytest

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    validate_gate1_dashboard_spec,
)
from backend.decision_engine.gate2_sqlglot_ast import validate_sql_ast_allowlist
from backend.decision_engine.gate3_explain import verify_readonly_explain_plan
from backend.decision_engine.gate4_cardinality import apply_gate4_and_remap_layout
from backend.decision_engine.gate5_fallback import (
    build_safe_fallback_dashboard_spec,
    run_with_retry_and_fallback,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(rel: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def test_gate1_column_existence_and_semantic_dtype_checks() -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    c2 = _load("contracts/examples/dashboard_spec.v1.1.0.example.json")
    assert validate_gate1_dashboard_spec(c2, c1)["passed"] is True

    # Phantom column rejected
    bad_col = copy.deepcopy(c2)
    bad_col["charts"][0]["metrics"][0]["column"] = "non_existent_col"
    with pytest.raises(GuardrailError) as e_col:
        validate_gate1_dashboard_spec(bad_col, c1)
    assert e_col.value.code == "UNKNOWN_COLUMN"

    # SUM / AVG on string column rejected
    for agg in ("SUM", "AVG"):
        bad_agg = copy.deepcopy(c2)
        bad_agg["charts"][0]["metrics"][0] = {"column": "region_code", "aggregate": agg, "label": "Bad"}
        with pytest.raises(GuardrailError) as e_agg:
            validate_gate1_dashboard_spec(bad_agg, c1)
        assert e_agg.value.code == "INVALID_NUMERIC_AGGREGATE"

    # Non-allowlisted view rejected
    bad_view = copy.deepcopy(c2)
    bad_view["dataset_id"] = "biz_orders_raw"
    with pytest.raises(GuardrailError) as e_view:
        validate_gate1_dashboard_spec(bad_view)
    assert e_view.value.code == "DATASET_NOT_ALLOWLISTED"


def test_gate2_sqlglot_ast_recursive_mutations_functions_and_niladic() -> None:
    safe_sql = (
        "WITH agg AS ("
        "SELECT DATE_TRUNC('day', order_date) AS dt, COALESCE(region_code, 'NA') AS reg, "
        "SUM(CAST(net_revenue_vnd AS DOUBLE PRECISION)) AS rev, COUNT(order_id) AS cnt, "
        "AVG(net_revenue_vnd) AS a, MIN(net_revenue_vnd) AS mn, MAX(net_revenue_vnd) AS mx, "
        "NULLIF(SUM(net_revenue_vnd), 0) AS nz, "
        "CASE WHEN SUM(net_revenue_vnd) > 0 THEN 1 ELSE 0 END AS flag "
        "FROM public.v_biz_orders_daily_no_pii "
        "WHERE order_date >= TO_DATE('2026-11-25', 'YYYY-MM-DD') AND order_date < TO_DATE('2026-12-25', 'YYYY-MM-DD') "
        "GROUP BY 1, 2"
        ") SELECT dt, reg, rev FROM agg LIMIT 10"
    )
    assert validate_sql_ast_allowlist(safe_sql, ALLOWED_CURATED_VIEWS) == safe_sql

    bad_queries = [
        "WITH x AS (DELETE FROM v_biz_orders_daily_no_pii RETURNING *) SELECT * FROM x LIMIT 1",
        "WITH x AS (UPDATE v_biz_orders_daily_no_pii SET region_code='X' RETURNING *) SELECT * FROM x LIMIT 1",
        "WITH RECURSIVE t(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM t WHERE n < 5) SELECT * FROM t LIMIT 5",
        "SELECT * FROM v_biz_orders_daily_no_pii FOR UPDATE LIMIT 1",
        "SELECT * FROM v_biz_orders_daily_no_pii FOR SHARE LIMIT 1",
        "SELECT * INTO temp_leak FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT * FROM v_biz_orders_daily_no_pii CROSS JOIN v_biz_orders_daily_no_pii LIMIT 5",
        "SELECT * FROM v_biz_orders_daily_no_pii, v_biz_orders_daily_no_pii LIMIT 5",
        "SELECT pg_sleep(5) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT pg_read_file('/etc/passwd') FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT set_config('app.tenant_id', 'x', true) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT dblink('host=evil', 'SELECT 1') FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT lo_import('/etc/passwd') FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT pg_terminate_backend(1) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT pg_catalog.pg_sleep(1) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT USER FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT CURRENT_USER FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT CURRENT_ROLE FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT SESSION_USER FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT CURRENT_CATALOG FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT CURRENT_SCHEMA FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT * FROM biz_orders_raw JOIN (WITH biz_orders_raw AS (SELECT 1 AS x) SELECT x FROM v_biz_orders_daily_no_pii) s ON 1 = 1 LIMIT 5",
        "WITH biz_orders_raw AS (SELECT * FROM biz_orders_raw) SELECT * FROM biz_orders_raw LIMIT 5",
        "SELECT * FROM biz_orders_raw LIMIT 5",
        "SELECT * FROM pg_catalog.pg_roles LIMIT 5",
        "SELECT 1 LIMIT 1",
    ]
    for q in bad_queries:
        with pytest.raises(GuardrailError):
            validate_sql_ast_allowlist(q, ALLOWED_CURATED_VIEWS)

    # Blocker #2 explicit counterexample error-code check & valid chained top-level CTE check
    with pytest.raises(GuardrailError) as e_cte:
        validate_sql_ast_allowlist(
            "SELECT * FROM biz_orders_raw JOIN (WITH biz_orders_raw AS (SELECT 1 AS x) SELECT x FROM v_biz_orders_daily_no_pii) s ON 1 = 1 LIMIT 5",
            ALLOWED_CURATED_VIEWS,
        )
    assert e_cte.value.code in {"TABLE_NOT_ALLOWLISTED", "NESTED_CTE_FORBIDDEN"}

    chained_cte = (
        "WITH base AS (SELECT region_code, net_revenue_vnd FROM public.v_biz_orders_daily_no_pii), "
        "agg AS (SELECT region_code, SUM(net_revenue_vnd) AS rev FROM base GROUP BY region_code) "
        "SELECT region_code, rev FROM agg LIMIT 5"
    )
    assert validate_sql_ast_allowlist(chained_cte, ALLOWED_CURATED_VIEWS) == chained_cte


def test_gate3_explain_cost_limit_no_analyze_and_nonblocking_timeout() -> None:
    executed_sqls: list[str] = []

    class _FakeCur:
        def __init__(self, cost: float) -> None:
            self._cost = cost
            self._res: Any = None

        def __enter__(self) -> _FakeCur:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def execute(self, q: str) -> None:
            executed_sqls.append(q)
            if q == "SELECT current_user":
                self._res = ("emlp_ro_bi",)
            else:
                self._res = ([{"Plan": {"Node Type": "Limit", "Total Cost": self._cost, "Plan Rows": 10}}],)

        def fetchone(self) -> Any:
            return self._res

    class _FakeConn:
        def __init__(self, cost: float) -> None:
            self._cost = cost

        def cursor(self) -> _FakeCur:
            return _FakeCur(self._cost)

        def close(self) -> None:
            return None

    sql_ok = "SELECT region_code, COUNT(order_id) FROM v_biz_orders_daily_no_pii GROUP BY region_code LIMIT 5"
    res = verify_readonly_explain_plan(sql_ok, connection_factory=lambda: _FakeConn(125.5), max_total_cost=1000.0)
    assert res["explain_executed"] is True
    assert res["explain_analyze_used"] is False
    assert res["total_cost"] == 125.5
    assert any(q.startswith("EXPLAIN (FORMAT JSON) ") for q in executed_sqls)
    assert all("ANALYZE" not in q.upper() for q in executed_sqls)

    with pytest.raises(GuardrailError) as e_cost:
        verify_readonly_explain_plan(sql_ok, connection_factory=lambda: _FakeConn(500000.0), max_total_cost=1000.0)
    assert e_cost.value.code == "EXPLAIN_COST_EXCEEDED"

    with pytest.raises(GuardrailError) as e_an:
        verify_readonly_explain_plan(f"EXPLAIN ANALYZE {sql_ok}")
    assert e_an.value.code == "EXPLAIN_ANALYZE_FORBIDDEN"

    # Non-blocking timeout proof (< 1.0s on 5s hung connect)
    release = threading.Event()

    def _hung() -> Any:
        release.wait(timeout=5.0)
        return _FakeConn(10.0)

    t0 = time.monotonic()
    try:
        with pytest.raises(GuardrailError) as e_to:
            verify_readonly_explain_plan(sql_ok, connection_factory=_hung, app_timeout_seconds=0.15)
        elapsed = time.monotonic() - t0
    finally:
        release.set()
    assert e_to.value.code == "EXPLAIN_TIMEOUT"
    assert elapsed < 1.0


def test_gate4_remap_layout_and_gate5_retry_fallback_tc08() -> None:
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    c2 = _load("contracts/examples/dashboard_spec.v1.1.0.example.json")

    # Warning #1: unused >10000 column (product_sku) in data_profile MUST NOT force table_detail_focus
    preserved, preserved_adjs = apply_gate4_and_remap_layout(c2, c1)
    assert preserved_adjs == []
    assert preserved["layout_preset"] == "kpi_top_trend_grid"

    # Pie on product_sku (10506 > 10000) -> table paginated + table_detail_focus
    sku_pie = copy.deepcopy(c2)
    sku_pie["charts"][2]["dimensions"] = ["product_sku"]
    rewritten, adjs = apply_gate4_and_remap_layout(sku_pie, c1)
    assert rewritten["charts"][2]["viz_type"] == "table"
    assert rewritten["charts"][2]["query_mode"] == "aggregate"
    assert rewritten["charts"][2]["server_pagination"] is True
    assert rewritten["charts"][2]["server_page_length"] == 50
    assert rewritten["charts"][2]["row_limit"] == 10000
    assert rewritten["layout_preset"] == "table_detail_focus"
    assert len(adjs) == 1

    # Gate 5: 2 retries exhausted -> safe 3-chart Zero-PII fallback (TC08)
    calls: list[int] = []

    def _always_bad(attempt: int, _err: str | None) -> dict[str, Any]:
        calls.append(attempt)
        raise ValueError(f"bad attempt {attempt}")

    out = run_with_retry_and_fallback(
        generate_fn=_always_bad,
        validate_fn=lambda s: s,
        data_profile=c1,
        max_retries=2,
    )
    assert out["fallback_triggered"] is True
    assert out["retries_used"] == 2
    assert calls == [0, 1, 2]
    fb = out["dashboard_spec"]
    assert [c["viz_type"] for c in fb["charts"]] == ["big_number_total", "echarts_timeseries_line", "table"]
    assert fb["charts"][2]["server_pagination"] is True
    assert fb["dataset_id"] == "v_biz_orders_daily_no_pii"
    assert build_safe_fallback_dashboard_spec(c1)["charts"][0]["viz_type"] == "big_number_total"

