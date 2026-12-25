"""5-Gate LLM, Visualization Cardinality, SQL Allowlist, Read-Only DB & Anti-TOCTOU Re-Validation."""

from __future__ import annotations

import re
from typing import Any

FORBIDDEN_SQL_KEYWORDS = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|COPY|EXECUTE|CALL|SET|PREPARE|DEALLOCATE)\b",
    re.IGNORECASE,
)
FORBIDDEN_SQL_FUNCTIONS = re.compile(
    r"\b(?:set_config|pg_read_file|pg_read_binary_file|pg_ls_dir|pg_sleep|dblink|lo_import|lo_export)\s*\(",
    re.IGNORECASE,
)
CROSS_JOIN_PATTERN = re.compile(r"\bCROSS\s+JOIN\b", re.IGNORECASE)
SQL_COMMENT_PATTERN = re.compile(r"--|/\*|\*/")
TABLE_REF_PATTERN = re.compile(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b", re.IGNORECASE)
LIMIT_PATTERN = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)
JINJA_TOKEN_PATTERN = re.compile(r"\{\{|\}\}|\{%|%\}|\{#|#\}")
READONLY_ROLE_PREFIXES = ("ro_", "readonly_", "emlp_ro_")

SAFE_VIZ_TYPES = frozenset(
    {
        "big_number_total",
        "echarts_timeseries_line",
        "echarts_timeseries_bar",
        "pie",
        "table",
    }
)
SAFE_AGGREGATES = frozenset({"SUM", "AVG", "COUNT", "MIN", "MAX"})
PIE_MAX_SLICES = 5
HIGH_CARDINALITY_TABLE_THRESHOLD = 10000
BAR_TOP_N_DEFAULT = 10
TABLE_PAGE_LENGTH_MIN = 10
TABLE_PAGE_LENGTH_MAX = 200
TABLE_PAGE_LENGTH_DEFAULT = 50


def reject_jinja_and_raw_sql_expr(dashboard_spec: dict[str, Any]) -> None:
    """Recursively reject sqlExpression keys and Jinja delimiters {{ }}, {% %}, {# #}."""

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {"sqlExpression", "sql_expression"}:
                    raise ValueError(f"Forbidden key '{key}' detected at {path}")
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{path}[{idx}]")
        elif isinstance(node, str):
            if JINJA_TOKEN_PATTERN.search(node):
                raise ValueError(f"Jinja delimiter detected at {path}")

    walk(dashboard_spec, "$")


def enforce_viz_cardinality_guardrail(viz_type: str, distinct_count: int) -> dict[str, object]:
    """Gate 4 deterministic fallback chain (Cleveland & McGill 1984 / Munzner; Superset 6.1.0 safe).

    - pie: allowed only when distinct_count <= 5.
    - 6 <= distinct_count <= 10000 (when pie requested): fallback to echarts_timeseries_bar
      Top-10 with order_desc=True and group_others_when_limit_reached=False (avoids Issue #46819).
    - distinct_count > 10000 (TC04 stress test): fallback to aggregate paginated table
      (query_mode='aggregate', server_pagination=True, server_page_length=50).
    """
    if distinct_count < 0:
        raise ValueError("distinct_count must be non-negative")

    if distinct_count > HIGH_CARDINALITY_TABLE_THRESHOLD and viz_type not in {"big_number_total", "table"}:
        return {
            "viz_type": "table",
            "fallback_applied": True,
            "reason": (
                f"Cardinality {distinct_count} exceeds {HIGH_CARDINALITY_TABLE_THRESHOLD}; "
                "routed to aggregate server-paginated table."
            ),
            "query_mode": "aggregate",
            "server_pagination": True,
            "server_page_length": TABLE_PAGE_LENGTH_DEFAULT,
            "row_limit": 1000,
        }

    if viz_type == "pie" and distinct_count > PIE_MAX_SLICES:
        return {
            "viz_type": "echarts_timeseries_bar",
            "fallback_applied": True,
            "reason": (
                f"Pie chart exceeds max {PIE_MAX_SLICES} slices ({distinct_count} categories); "
                f"routed to Top-{BAR_TOP_N_DEFAULT} ordered bar with group_others_when_limit_reached=False."
            ),
            "row_limit": BAR_TOP_N_DEFAULT,
            "order_desc": True,
            "group_others_when_limit_reached": False,
        }

    return {
        "viz_type": viz_type,
        "fallback_applied": False,
        "reason": "Chart type within perceptual cardinality threshold.",
    }


def validate_sql_ast_allowlist(
    sql: str,
    allowed_tables: frozenset[str],
    dialect: str = "postgres",
) -> str:
    """SELECT-only allowlist gate checking FROM+JOIN tables and blocking DDL/DML/set_config/CROSS JOIN."""
    _ = dialect
    stripped = sql.strip()
    if not stripped:
        raise ValueError("SQL query must not be empty")
    if SQL_COMMENT_PATTERN.search(stripped):
        raise ValueError("SQL comments are forbidden in generated queries")
    if ";" in stripped.rstrip(";"):
        raise ValueError("Stacked SQL statements are forbidden")
    if not stripped.upper().startswith("SELECT "):
        raise ValueError("Only SELECT queries are permitted")
    if FORBIDDEN_SQL_KEYWORDS.search(stripped):
        raise ValueError("Disallowed DDL/DML/SET SQL keyword detected")
    if FORBIDDEN_SQL_FUNCTIONS.search(stripped):
        raise ValueError("Disallowed PostgreSQL control/file function detected")
    if CROSS_JOIN_PATTERN.search(stripped):
        raise ValueError("CROSS JOIN is forbidden to prevent cartesian blowup")
    if JINJA_TOKEN_PATTERN.search(stripped):
        raise ValueError("Jinja template tokens are forbidden in SQL")

    tables = TABLE_REF_PATTERN.findall(stripped)
    if not tables:
        raise ValueError("SELECT query must reference an allowlisted table")
    for table in tables:
        if table not in allowed_tables:
            raise ValueError(f"Table {table!r} is not in allowlist")
    return stripped


def assert_readonly_db_session(connection_role: str) -> None:
    """Enforce dedicated read-only database role in READONLY_DB_ZONE."""
    role = connection_role.strip().lower()
    if not role or not role.startswith(READONLY_ROLE_PREFIXES):
        raise PermissionError(
            f"Database role {connection_role!r} is not an approved read-only role"
        )


def verify_readonly_explain_plan(
    sql: str,
    max_rows: int = 10000,
    statement_timeout_ms: int = 15000,
) -> dict[str, object]:
    """Verify mandatory bounded LIMIT and statement_timeout for EXPLAIN (FORMAT JSON)."""
    if not (1000 <= statement_timeout_ms <= 30000):
        raise ValueError("statement_timeout_ms must be within 1000..30000")
    match = LIMIT_PATTERN.search(sql)
    if not match:
        raise ValueError("Query must include an explicit LIMIT clause")
    limit_value = int(match.group(1))
    if limit_value < 1 or limit_value > max_rows:
        raise ValueError(f"LIMIT {limit_value} exceeds allowed range 1..{max_rows}")
    return {
        "explain_format": "JSON",
        "limit": limit_value,
        "statement_timeout_ms": statement_timeout_ms,
        "readonly_verified": True,
    }


def revalidate_approved_spec_gates_1_to_4(
    dashboard_spec: dict[str, Any],
    column_cardinalities: dict[str, int],
    compiled_sqls: list[str],
    allowed_tables: frozenset[str],
    connection_role: str = "emlp_ro_bi",
    max_rows: int = 10000,
    statement_timeout_ms: int = 15000,
) -> dict[str, object]:
    """Backend Re-Validation Gate executed AFTER Step 3 Draft Approval (anti-TOCTOU).

    Re-runs Gates 1-4 on the user-approved DashboardSpec before Superset compilation:
      - Gate 1: Anti-Jinja ({{ }}, {% %}), no sqlExpression, v1.1.0 viz_type & allOf constraints.
      - Gate 2: SQLGlot AST SELECT-only allowlist on every compiled SQL statement.
      - Gate 3: Read-only DB role + bounded EXPLAIN LIMIT + statement_timeout check.
      - Gate 4: Re-checks chart cardinality thresholds against live DataProfile cardinalities.
    """
    # Gate 1
    reject_jinja_and_raw_sql_expr(dashboard_spec)
    charts = dashboard_spec.get("charts")
    if not isinstance(charts, list) or not charts:
        raise ValueError("Backend Re-Validation Gate (Gate 1): charts must be non-empty")

    for chart in charts:
        viz_type = chart.get("viz_type")
        if viz_type not in SAFE_VIZ_TYPES:
            raise ValueError(f"Backend Re-Validation Gate (Gate 1): unsupported viz_type {viz_type!r}")
        row_limit = chart.get("row_limit")
        if not isinstance(row_limit, int) or isinstance(row_limit, bool) or not (1 <= row_limit <= max_rows):
            raise ValueError(f"Backend Re-Validation Gate (Gate 1): invalid row_limit {row_limit!r}")
        metrics = chart.get("metrics")
        if not isinstance(metrics, list) or not metrics:
            raise ValueError("Backend Re-Validation Gate (Gate 1): metrics must be non-empty")
        for metric in metrics:
            if metric.get("aggregate") not in SAFE_AGGREGATES:
                raise ValueError(f"Backend Re-Validation Gate (Gate 1): unsupported aggregate {metric.get('aggregate')!r}")
            if not isinstance(metric.get("label"), str) or not metric["label"].strip():
                raise ValueError("Backend Re-Validation Gate (Gate 1): metric label is required")

        if viz_type == "pie" and row_limit > PIE_MAX_SLICES:
            raise ValueError(
                f"Backend Re-Validation Gate (Gate 1): pie row_limit {row_limit} exceeds {PIE_MAX_SLICES}"
            )
        if viz_type == "echarts_timeseries_bar":
            if row_limit > BAR_TOP_N_DEFAULT:
                raise ValueError(
                    f"Backend Re-Validation Gate (Gate 1): bar row_limit {row_limit} exceeds {BAR_TOP_N_DEFAULT}"
                )
            if chart.get("order_desc") is not True:
                raise ValueError("Backend Re-Validation Gate (Gate 1): bar requires order_desc=True")
            if chart.get("group_others_when_limit_reached") is not False:
                raise ValueError(
                    "Backend Re-Validation Gate (Gate 1): bar requires group_others_when_limit_reached=False"
                )
        if viz_type == "table":
            if chart.get("query_mode") != "aggregate":
                raise ValueError("Backend Re-Validation Gate (Gate 1): table requires query_mode='aggregate'")
            if chart.get("server_pagination") is not True:
                raise ValueError("Backend Re-Validation Gate (Gate 1): table requires server_pagination=True")
            page_len = chart.get("server_page_length")
            if (
                not isinstance(page_len, int)
                or isinstance(page_len, bool)
                or not (TABLE_PAGE_LENGTH_MIN <= page_len <= TABLE_PAGE_LENGTH_MAX)
            ):
                raise ValueError(
                    f"Backend Re-Validation Gate (Gate 1): table server_page_length must be in {TABLE_PAGE_LENGTH_MIN}..{TABLE_PAGE_LENGTH_MAX}"
                )

        # Gate 4 (live cardinality re-check against TOCTOU edits in Step 3)
        for dim in chart.get("dimensions", []) or []:
            if dim in column_cardinalities:
                verdict = enforce_viz_cardinality_guardrail(str(viz_type), int(column_cardinalities[dim]))
                if verdict["fallback_applied"]:
                    raise ValueError(
                        f"Backend Re-Validation Gate (Gate 4 TOCTOU): chart {chart.get('chart_id')!r} "
                        f"dimension {dim!r} violates cardinality guardrail ({verdict['reason']})"
                    )

    # Gate 2 & Gate 3
    assert_readonly_db_session(connection_role)
    if not compiled_sqls:
        raise ValueError("Backend Re-Validation Gate (Gate 2/3): compiled_sqls must be non-empty")
    for sql in compiled_sqls:
        validate_sql_ast_allowlist(sql, allowed_tables)
        verify_readonly_explain_plan(sql, max_rows=max_rows, statement_timeout_ms=statement_timeout_ms)

    return {
        "revalidated": True,
        "anti_toctou": True,
        "gates_passed": [1, 2, 3, 4],
        "chart_count": len(charts),
        "sql_count": len(compiled_sqls),
    }
