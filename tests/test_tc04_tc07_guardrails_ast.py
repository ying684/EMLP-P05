"""TC04-TC07 Verification Suite: DashboardSpec Schema, Anti-Jinja, SQLGlot AST, Read-Only DB."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
from jsonschema import Draft202012Validator
import pytest

from backend.decision_engine.guardrails import (
    assert_readonly_db_session,
    reject_jinja_and_raw_sql_expr,
    validate_sql_ast_allowlist,
    verify_readonly_explain_plan,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_json(rel_path: str) -> dict:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def test_tc04_dashboard_spec_schema_and_safe_viz_allowlist() -> None:
    """TC04: Valid DashboardSpec passes; unsafe viz_type or aggregate fails."""
    schema = _load_json("contracts/dashboard_spec.schema.json")
    sample = _load_json("contracts/examples/dashboard_spec_sample.json")
    validator = Draft202012Validator(schema)

    validator.validate(sample)
    reject_jinja_and_raw_sql_expr(sample)

    unsafe_viz = copy.deepcopy(sample)
    unsafe_viz["charts"][0]["viz_type"] = "handlebars_raw_html"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(unsafe_viz)

    unsafe_agg = copy.deepcopy(sample)
    unsafe_agg["charts"][0]["metrics"][0]["aggregate"] = "EXEC"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(unsafe_agg)


def test_tc05_reject_sql_expression_and_jinja_injection() -> None:
    """TC05: Schema and guardrail reject sqlExpression and {{ / }} Jinja tokens."""
    schema = _load_json("contracts/dashboard_spec.schema.json")
    sample = _load_json("contracts/examples/dashboard_spec_sample.json")
    validator = Draft202012Validator(schema)

    with_sql_expr = copy.deepcopy(sample)
    with_sql_expr["charts"][0]["metrics"][0]["sqlExpression"] = "SUM(latency_ms); DROP TABLE users"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(with_sql_expr)
    with pytest.raises(ValueError, match="sqlExpression"):
        reject_jinja_and_raw_sql_expr(with_sql_expr)

    with_jinja = copy.deepcopy(sample)
    with_jinja["charts"][0]["title"] = "Latency {{ current_username() }}"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(with_jinja)
    with pytest.raises(ValueError, match="Jinja"):
        reject_jinja_and_raw_sql_expr(with_jinja)


def test_tc06_sqlglot_ast_select_only_and_table_allowlist() -> None:
    """TC06: Allow SELECT on allowlisted tables; block DDL/DML/stacked/unlisted tables."""
    allowed = frozenset({"ml_prod_predictions_daily"})
    safe_sql = "SELECT event_date, AVG(latency_ms) FROM ml_prod_predictions_daily GROUP BY event_date LIMIT 500"
    assert validate_sql_ast_allowlist(safe_sql, allowed) == safe_sql

    for bad_sql in (
        "DROP TABLE ml_prod_predictions_daily",
        "SELECT * FROM ml_prod_predictions_daily; DELETE FROM ml_prod_predictions_daily",
        "SELECT * FROM pg_shadow LIMIT 10",
        "SELECT '{{ user }}' FROM ml_prod_predictions_daily LIMIT 10",
    ):
        with pytest.raises(ValueError):
            validate_sql_ast_allowlist(bad_sql, allowed)


def test_tc07_readonly_db_role_and_explain_limit_gate() -> None:
    """TC07: Enforce read-only DB role and bounded EXPLAIN (FORMAT JSON) + LIMIT."""
    assert_readonly_db_session("emlp_ro_verifier")
    with pytest.raises(PermissionError):
        assert_readonly_db_session("postgres_superuser")

    plan = verify_readonly_explain_plan(
        "SELECT event_date FROM ml_prod_predictions_daily LIMIT 1000"
    )
    assert plan["explain_format"] == "JSON"
    assert plan["limit"] == 1000
    assert plan["readonly_verified"] is True

    with pytest.raises(ValueError, match="LIMIT"):
        verify_readonly_explain_plan("SELECT event_date FROM ml_prod_predictions_daily")
    with pytest.raises(ValueError, match="LIMIT"):
        verify_readonly_explain_plan(
            "SELECT event_date FROM ml_prod_predictions_daily LIMIT 50000"
        )
