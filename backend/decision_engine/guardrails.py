"""Phase 0 stub: 5-Gate LLM & SQL Guardrails (SQLGlot AST, Anti-Jinja, Read-Only DB)."""

from __future__ import annotations

import re
from typing import Any

FORBIDDEN_SQL_KEYWORDS = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|COPY|EXECUTE|CALL)\b",
    re.IGNORECASE,
)
FROM_TABLE_PATTERN = re.compile(r"\bFROM\s+([a-zA-Z_][a-zA-Z0-9_]*)\b", re.IGNORECASE)
LIMIT_PATTERN = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)
READONLY_ROLE_PREFIXES = ("ro_", "readonly_", "emlp_ro_")


def reject_jinja_and_raw_sql_expr(dashboard_spec: dict[str, Any]) -> None:
    """Recursively reject sqlExpression keys and Jinja delimiters {{ or }}."""

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "sqlExpression":
                    raise ValueError(f"Forbidden key 'sqlExpression' detected at {path}")
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{path}[{idx}]")
        elif isinstance(node, str):
            if "{{" in node or "}}" in node:
                raise ValueError(f"Jinja delimiter detected at {path}")

    walk(dashboard_spec, "$")


def validate_sql_ast_allowlist(
    sql: str,
    allowed_tables: frozenset[str],
    dialect: str = "postgres",
) -> str:
    """Phase 0 SELECT-only allowlist gate (SQLGlot AST parser plugged in Phase 1)."""
    _ = dialect
    stripped = sql.strip()
    if not stripped:
        raise ValueError("SQL query must not be empty")
    if ";" in stripped.rstrip(";"):
        raise ValueError("Stacked SQL statements are forbidden")
    if not stripped.upper().startswith("SELECT "):
        raise ValueError("Only SELECT queries are permitted")
    if FORBIDDEN_SQL_KEYWORDS.search(stripped):
        raise ValueError("Disallowed DDL/DML SQL keyword detected")
    if "{{" in stripped or "}}" in stripped:
        raise ValueError("Jinja template tokens are forbidden in SQL")

    tables = FROM_TABLE_PATTERN.findall(stripped)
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


def verify_readonly_explain_plan(sql: str, max_rows: int = 10000) -> dict[str, object]:
    """Verify mandatory bounded LIMIT and return stub EXPLAIN (FORMAT JSON) summary."""
    match = LIMIT_PATTERN.search(sql)
    if not match:
        raise ValueError("Query must include an explicit LIMIT clause")
    limit_value = int(match.group(1))
    if limit_value < 1 or limit_value > max_rows:
        raise ValueError(f"LIMIT {limit_value} exceeds allowed range 1..{max_rows}")
    return {
        "explain_format": "JSON",
        "limit": limit_value,
        "readonly_verified": True,
    }
