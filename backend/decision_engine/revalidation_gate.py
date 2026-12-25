"""Mandatory Backend Re-Validation Gate (Pass-2 anti-TOCTOU running Gates 1 -> 4 after Step 3)."""

from __future__ import annotations

from typing import Any, Callable

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    validate_gate1_dashboard_spec,
)
from backend.decision_engine.gate2_sqlglot_ast import validate_sql_ast_allowlist
from backend.decision_engine.gate3_explain import (
    DEFAULT_APP_TIMEOUT_SECONDS,
    DEFAULT_MAX_TOTAL_COST,
    assert_readonly_db_session,
    verify_readonly_explain_plan,
)
from backend.decision_engine.gate4_cardinality import enforce_viz_cardinality_guardrail


def revalidate_approved_spec_gates_1_to_4(
    dashboard_spec: dict[str, Any],
    column_cardinalities: dict[str, int],
    compiled_sqls: list[str] | None,
    allowed_tables: frozenset[str] = ALLOWED_CURATED_VIEWS,
    connection_role: str = "emlp_ro_bi",
    max_rows: int = 10000,
    statement_timeout_ms: int = 15000,
    *,
    data_profile: dict[str, Any] | None = None,
    sql_resolver: Callable[[dict[str, Any]], list[str]] | None = None,
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    max_total_cost: float = DEFAULT_MAX_TOTAL_COST,
    app_timeout_seconds: float = DEFAULT_APP_TIMEOUT_SECONDS,
) -> dict[str, object]:
    """Backend Re-Validation Gate executed AFTER Step 3 Draft Approval (anti-TOCTOU).

    Strictly enforces:
      1. Gate 1: Contract 2 v1.1.0 schema, anti-Jinja, no sqlExpression, column existence & SUM/AVG semantics.
      2. Gate 4: Live cardinality check (pie <= 5, 6..10000 bar Top-10 no-others, > 10000 aggregate paginated table).
      3. Gate 2 (MUST run BEFORE Gate 3): Recursive SQLGlot Postgres AST allowlist on every compiled SQL.
      4. Gate 3 (ONLY after Gate 2 PASS): Read-only role + LIMIT <= max_rows + EXPLAIN (FORMAT JSON) cost/timeout.
    """
    # Gate 1: Contract 2 schema + anti-Jinja/sqlExpression + column existence & numeric semantics
    validate_gate1_dashboard_spec(
        dashboard_spec,
        data_profile=data_profile,
        allowed_views=allowed_tables,
    )

    merged_cardinalities: dict[str, int] = dict(column_cardinalities)
    if data_profile is not None:
        for col in data_profile.get("columns", []):
            merged_cardinalities.setdefault(str(col["name"]), int(col["distinct_count"]))

    charts = dashboard_spec.get("charts") or []
    # Gate 4: Cardinality anti-TOCTOU check across all chart dimensions
    for chart in charts:
        viz_type = str(chart.get("viz_type", ""))
        row_limit = int(chart.get("row_limit", 0))
        if row_limit > max_rows:
            raise GuardrailError(
                1,
                "ROW_LIMIT_EXCEEDED",
                f"Backend Re-Validation Gate (Gate 1): row_limit {row_limit} exceeds {max_rows}",
            )
        for dim in chart.get("dimensions", []) or []:
            if dim in merged_cardinalities:
                verdict = enforce_viz_cardinality_guardrail(viz_type, int(merged_cardinalities[dim]))
                if verdict["fallback_applied"]:
                    raise GuardrailError(
                        4,
                        "TOCTOU_CARDINALITY_VIOLATION",
                        f"Backend Re-Validation Gate (Gate 4 TOCTOU): chart {chart.get('chart_id')!r} "
                        f"dimension {dim!r} violates cardinality guardrail ({verdict['reason']})",
                        {"chart_id": chart.get("chart_id"), "dimension": dim, "viz_type": viz_type},
                    )

    # Gate 2 MUST run BEFORE Gate 3 on every compiled SQL (resolve SQL only after Gates 1 & 4 pass)
    assert_readonly_db_session(connection_role)
    resolved_sqls = sql_resolver(dashboard_spec) if sql_resolver is not None else list(compiled_sqls or [])
    if not resolved_sqls:
        raise GuardrailError(
            2, "MISSING_COMPILED_SQL", "Backend Re-Validation Gate (Gate 2/3): compiled_sqls must be non-empty"
        )

    validated_sqls: list[str] = []
    for sql_stmt in resolved_sqls:
        validated_sqls.append(validate_sql_ast_allowlist(sql_stmt, allowed_tables=allowed_tables))

    # Gate 3 runs ONLY after ALL SQL statements pass Gate 2 AST
    explain_results: list[dict[str, object]] = []
    for safe_sql in validated_sqls:
        explain_results.append(
            verify_readonly_explain_plan(
                safe_sql,
                max_rows=max_rows,
                statement_timeout_ms=statement_timeout_ms,
                dsn=dsn,
                connection_factory=connection_factory,
                max_total_cost=max_total_cost,
                app_timeout_seconds=app_timeout_seconds,
            )
        )

    return {
        "revalidated": True,
        "anti_toctou": True,
        "gates_passed": [1, 2, 3, 4],
        "chart_count": len(charts),
        "sql_count": len(validated_sqls),
        "explain_plans": explain_results,
    }
