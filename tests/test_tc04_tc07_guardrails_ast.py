"""TC04-TC07 Verification Suite: DashboardSpec v1.1.0 allOf, Anti-Jinja {{ }}/{% %}, Anti-TOCTOU Gate, SQL & Read-Only DB."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
from jsonschema import Draft202012Validator
import pytest

from backend.decision_engine.guardrails import (
    assert_readonly_db_session,
    enforce_viz_cardinality_guardrail,
    reject_jinja_and_raw_sql_expr,
    revalidate_approved_spec_gates_1_to_4,
    validate_sql_ast_allowlist,
    verify_readonly_explain_plan,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_json(rel_path: str) -> dict:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def test_tc04_dashboard_spec_v110_allof_and_cardinality_fallback() -> None:
    """TC04: Enforce 5 viz_types, allOf pie<=5 / bar<=10 no-others / aggregate paginated table, and Gate 4 fallback."""
    schema = _load_json("contracts/dashboard_spec.v1.1.0.schema.json")
    sample = _load_json("contracts/examples/dashboard_spec.v1.1.0.example.json")
    validator = Draft202012Validator(schema)

    validator.validate(sample)
    reject_jinja_and_raw_sql_expr(sample)
    assert sample["schema_version"] == "1.1.0"
    assert sample["layout_preset"] == "kpi_top_trend_grid"
    assert sample["freshness_warning"] is False
    assert [c["grid_width"] for c in sample["charts"]] == [4, 8, 12]

    # Disallowed viz_types (including legacy & removed plugins) MUST fail
    for bad_viz in ("ag-grid-table", "dist_bar", "echarts_bar", "echarts_area", "pivot_table_v2", "handlebars_raw_html"):
        bad = copy.deepcopy(sample)
        bad["charts"][0]["viz_type"] = bad_viz
        with pytest.raises(jsonschema.ValidationError):
            validator.validate(bad)

    # allOf Rule 1: pie MUST have row_limit <= 5
    bad_pie = copy.deepcopy(sample)
    bad_pie["charts"][2]["row_limit"] = 6
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_pie)

    # allOf Rule 2: echarts_timeseries_bar MUST have row_limit<=10, order_desc=true, group_others_when_limit_reached=false
    valid_bar = copy.deepcopy(sample)
    valid_bar["charts"][2] = {
        "chart_id": "top_regions_bar",
        "title": "Top 10 Khu vực theo Đơn hàng",
        "viz_type": "echarts_timeseries_bar",
        "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "Số đơn hàng"}],
        "dimensions": ["region_code"],
        "grid_width": 12,
        "row_limit": 10,
        "order_desc": True,
        "group_others_when_limit_reached": False,
    }
    validator.validate(valid_bar)

    for field, bad_val in (
        ("row_limit", 11),
        ("order_desc", False),
        ("group_others_when_limit_reached", True),
    ):
        bad_bar = copy.deepcopy(valid_bar)
        bad_bar["charts"][2][field] = bad_val
        with pytest.raises(jsonschema.ValidationError):
            validator.validate(bad_bar)

    # allOf Rule 3: table MUST have query_mode="aggregate", server_pagination=true, server_page_length in 10..200
    valid_table = copy.deepcopy(sample)
    valid_table["charts"][2] = {
        "chart_id": "sku_detail_table",
        "title": "Bảng Tổng hợp Doanh thu theo SKU",
        "viz_type": "table",
        "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "Doanh thu"}],
        "dimensions": ["product_sku"],
        "grid_width": 12,
        "row_limit": 1000,
        "query_mode": "aggregate",
        "server_pagination": True,
        "server_page_length": 50,
    }
    validator.validate(valid_table)

    for field, bad_val in (
        ("query_mode", "raw"),
        ("server_pagination", False),
        ("server_page_length", 9),
        ("server_page_length", 201),
    ):
        bad_table = copy.deepcopy(valid_table)
        bad_table["charts"][2][field] = bad_val
        with pytest.raises(jsonschema.ValidationError):
            validator.validate(bad_table)

    # Gate 4 perceptual cardinality routing (pie <= 5, 6..10000 -> bar Top-10 no-others, >10000 -> table)
    pie_ok = enforce_viz_cardinality_guardrail("pie", 5)
    assert pie_ok["viz_type"] == "pie"
    assert pie_ok["fallback_applied"] is False

    pie_6 = enforce_viz_cardinality_guardrail("pie", 6)
    assert pie_6["viz_type"] == "echarts_timeseries_bar"
    assert pie_6["fallback_applied"] is True
    assert pie_6["row_limit"] == 10
    assert pie_6["order_desc"] is True
    assert pie_6["group_others_when_limit_reached"] is False

    stress_10001 = enforce_viz_cardinality_guardrail("echarts_timeseries_bar", 10001)
    assert stress_10001["viz_type"] == "table"
    assert stress_10001["fallback_applied"] is True
    assert stress_10001["query_mode"] == "aggregate"
    assert stress_10001["server_pagination"] is True
    assert 10 <= int(stress_10001["server_page_length"]) <= 200


def test_tc05_reject_sql_expression_jinja_and_toctou_revalidation() -> None:
    """TC05: Reject sqlExpression, Jinja {{ }}/{% %}, and TOCTOU tampering after Step 3 approval."""
    schema = _load_json("contracts/dashboard_spec.v1.1.0.schema.json")
    sample = _load_json("contracts/examples/dashboard_spec.v1.1.0.example.json")
    validator = Draft202012Validator(schema)

    with_sql_expr = copy.deepcopy(sample)
    with_sql_expr["charts"][0]["metrics"][0]["sqlExpression"] = "SUM(net_revenue_vnd); DROP TABLE users"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(with_sql_expr)
    with pytest.raises(ValueError, match="sqlExpression"):
        reject_jinja_and_raw_sql_expr(with_sql_expr)

    for jinja_payload in (
        "Revenue {{ current_username() }}",
        "Revenue {% if true %}pwn{% endif %}",
        "Revenue {# comment #}",
    ):
        with_jinja = copy.deepcopy(sample)
        with_jinja["charts"][0]["title"] = jinja_payload
        with pytest.raises(jsonschema.ValidationError):
            validator.validate(with_jinja)
        with pytest.raises(ValueError, match="Jinja"):
            reject_jinja_and_raw_sql_expr(with_jinja)

    # Backend Re-Validation Gate (anti-TOCTOU after Step 3 Draft Approval)
    safe_sqls = [
        "SELECT SUM(net_revenue_vnd) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SELECT order_date, SUM(net_revenue_vnd) FROM v_biz_orders_daily_no_pii GROUP BY order_date LIMIT 1000",
        "SELECT region_code, COUNT(order_id) FROM v_biz_orders_daily_no_pii GROUP BY region_code LIMIT 5",
    ]
    reval_ok = revalidate_approved_spec_gates_1_to_4(
        dashboard_spec=sample,
        column_cardinalities={"region_code": 5, "product_sku": 10500},
        compiled_sqls=safe_sqls,
        allowed_tables=frozenset({"v_biz_orders_daily_no_pii"}),
        connection_role="emlp_ro_bi",
    )
    assert reval_ok["revalidated"] is True
    assert reval_ok["anti_toctou"] is True
    assert reval_ok["gates_passed"] == [1, 2, 3, 4]

    # TOCTOU attack: region_code cardinality grew to 6 after Step 3 -> Gate 4 blocks pie
    with pytest.raises(ValueError, match="TOCTOU"):
        revalidate_approved_spec_gates_1_to_4(
            dashboard_spec=sample,
            column_cardinalities={"region_code": 6},
            compiled_sqls=safe_sqls,
            allowed_tables=frozenset({"v_biz_orders_daily_no_pii"}),
        )

    # TOCTOU attack: user tampered Step 3 draft to enable group_others_when_limit_reached=True
    tampered_bar = copy.deepcopy(sample)
    tampered_bar["charts"][2] = {
        "chart_id": "tampered_bar",
        "title": "Tampered Bar",
        "viz_type": "echarts_timeseries_bar",
        "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "Orders"}],
        "dimensions": ["region_code"],
        "grid_width": 12,
        "row_limit": 10,
        "order_desc": True,
        "group_others_when_limit_reached": True,
    }
    with pytest.raises(ValueError, match="group_others_when_limit_reached"):
        revalidate_approved_spec_gates_1_to_4(
            dashboard_spec=tampered_bar,
            column_cardinalities={"region_code": 8},
            compiled_sqls=safe_sqls,
            allowed_tables=frozenset({"v_biz_orders_daily_no_pii"}),
        )


def test_tc06_sqlglot_ast_select_only_join_and_function_hardening() -> None:
    """TC06: Allow safe SELECT; block DDL/DML/SET/JOIN unlisted table/CROSS JOIN/set_config/comments/Jinja."""
    allowed = frozenset({"v_biz_orders_daily_no_pii"})
    safe_sql = (
        "SELECT order_date, SUM(net_revenue_vnd) "
        "FROM v_biz_orders_daily_no_pii GROUP BY order_date LIMIT 500"
    )
    assert validate_sql_ast_allowlist(safe_sql, allowed) == safe_sql

    for bad_sql in (
        "DROP TABLE v_biz_orders_daily_no_pii",
        "SELECT * FROM v_biz_orders_daily_no_pii; DELETE FROM v_biz_orders_daily_no_pii",
        "SELECT * FROM pg_shadow LIMIT 10",
        "SELECT * FROM v_biz_orders_daily_no_pii JOIN pg_shadow ON true LIMIT 10",
        "SELECT * FROM v_biz_orders_daily_no_pii CROSS JOIN v_biz_orders_daily_no_pii LIMIT 10",
        "SELECT set_config('app.tenant_id', 'victim', true) FROM v_biz_orders_daily_no_pii LIMIT 1",
        "SET TRANSACTION READ WRITE",
        "SELECT * FROM v_biz_orders_daily_no_pii -- bypass",
        "SELECT '{{ user }}' FROM v_biz_orders_daily_no_pii LIMIT 10",
        "SELECT '{% if 1 %}1{% endif %}' FROM v_biz_orders_daily_no_pii LIMIT 10",
    ):
        with pytest.raises(ValueError):
            validate_sql_ast_allowlist(bad_sql, allowed)


def test_tc07_readonly_db_role_and_explain_limit_timeout_gate() -> None:
    """TC07: Enforce read-only DB role, bounded LIMIT, and statement_timeout."""
    assert_readonly_db_session("emlp_ro_bi")
    with pytest.raises(PermissionError):
        assert_readonly_db_session("postgres_superuser")

    plan = verify_readonly_explain_plan(
        "SELECT order_date FROM v_biz_orders_daily_no_pii LIMIT 1000",
        statement_timeout_ms=15000,
    )
    assert plan["explain_format"] == "JSON"
    assert plan["limit"] == 1000
    assert plan["statement_timeout_ms"] == 15000
    assert plan["readonly_verified"] is True

    with pytest.raises(ValueError, match="LIMIT"):
        verify_readonly_explain_plan("SELECT order_date FROM v_biz_orders_daily_no_pii")
    with pytest.raises(ValueError, match="LIMIT"):
        verify_readonly_explain_plan(
            "SELECT order_date FROM v_biz_orders_daily_no_pii LIMIT 50000"
        )
    with pytest.raises(ValueError, match="statement_timeout"):
        verify_readonly_explain_plan(
            "SELECT order_date FROM v_biz_orders_daily_no_pii LIMIT 10",
            statement_timeout_ms=999999,
        )
