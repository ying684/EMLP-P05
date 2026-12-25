"""Gate 2: Recursive SQLGlot PostgreSQL AST Security Gate (MUST run BEFORE Gate 3 EXPLAIN)."""

from __future__ import annotations

import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.tokens import TokenType

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    JINJA_TOKEN_PATTERN,
)

SQL_COMMENT_PATTERN = re.compile(r"--|/\*|\*/")
ALLOWED_SCHEMAS: frozenset[str] = frozenset({"public"})

_MUTATION_CLASS_NAMES = (
    "Insert", "Update", "Delete", "Drop", "Alter", "TruncateTable", "Copy", "Grant", "Revoke",
    "Create", "Command", "Transaction", "Commit", "Rollback", "Execute", "Analyze", "Into",
    "Lock", "Set", "Merge", "Pragma", "Use",
)
FORBIDDEN_MUTATION_NODES: tuple[type[exp.Expression], ...] = tuple(
    c for n in _MUTATION_CLASS_NAMES if (c := getattr(exp, n, None)) is not None
)

# Strict function allowlist (PostgreSQL dialect via SQLGlot 30.x)
ALLOWED_FUNCTION_NAMES: frozenset[str] = frozenset(
    {"SUM", "COUNT", "AVG", "MIN", "MAX", "COALESCE", "DATE_TRUNC", "TIMESTAMP_TRUNC", "CAST", "CASE", "NULLIF"}
)
_ALLOWED_FUNC_CLASS_NAMES = (
    "Sum", "Count", "Avg", "Min", "Max", "Coalesce", "DateTrunc", "TimestampTrunc", "Cast", "Case", "Nullif"
)
ALLOWED_FUNC_CLASSES: tuple[type[exp.Expression], ...] = tuple(
    c for n in _ALLOWED_FUNC_CLASS_NAMES if (c := getattr(exp, n, None)) is not None
)
NILADIC_FORBIDDEN_KEYWORDS: frozenset[str] = frozenset(
    {"USER", "CURRENT_USER", "CURRENT_ROLE", "SESSION_USER", "CURRENT_CATALOG", "CURRENT_SCHEMA"}
)
_NILADIC_CLASS_NAMES = ("CurrentUser", "CurrentRole", "SessionUser", "CurrentCatalog", "CurrentSchema")
NILADIC_FORBIDDEN_CLASSES: tuple[type[exp.Expression], ...] = tuple(
    c for n in _NILADIC_CLASS_NAMES if (c := getattr(exp, n, None)) is not None
)


def _is_lexically_visible_cte(table_node: exp.Table) -> bool:
    """Check PostgreSQL lexical CTE visibility via ancestor Select/Union with_ clauses."""
    target = (table_node.name or "").strip().lower()
    if not target:
        return False
    prev: exp.Expression = table_node
    curr, own_cte = table_node.parent, None
    while curr is not None:
        if isinstance(curr, exp.CTE) and own_cte is None:
            own_cte = curr
        if isinstance(curr, (exp.Select, exp.Union)):
            with_clause = curr.args.get("with_")
            if isinstance(with_clause, exp.With):
                for cte in with_clause.expressions:
                    if prev is with_clause and cte is own_cte:
                        break
                    if (cte.alias_or_name or "").strip().lower() == target:
                        return True
            own_cte = None
        prev, curr = curr, curr.parent
    return False


def parse_single_select(sql: str, dialect: str = "postgres") -> exp.Select:
    """Parse SQL via SQLGlot and enforce single SELECT statement without comments or Jinja."""
    stripped = sql.strip()
    if not stripped:
        raise GuardrailError(2, "EMPTY_SQL", "Gate 2: SQL query must not be empty")
    if JINJA_TOKEN_PATTERN.search(stripped):
        raise GuardrailError(2, "FORBIDDEN_JINJA_SQL", "Gate 2: Jinja template tokens are forbidden in SQL")
    if SQL_COMMENT_PATTERN.search(stripped):
        raise GuardrailError(2, "SQL_COMMENT_FORBIDDEN", "Gate 2: SQL comments are forbidden in generated queries")

    try:
        tokens = sqlglot.tokenize(stripped, read=dialect)
    except SqlglotError as exc:
        raise GuardrailError(2, "SQL_TOKENIZE_ERROR", f"Gate 2: SQL tokenize failed: {exc}") from exc

    semi_indices = [i for i, tok in enumerate(tokens) if tok.token_type == TokenType.SEMICOLON]
    if len(semi_indices) > 1 or (len(semi_indices) == 1 and semi_indices[0] != len(tokens) - 1):
        raise GuardrailError(2, "MULTI_STATEMENT_SQL", "Gate 2: Stacked/multi-statement SQL is forbidden")

    try:
        statements = sqlglot.parse(stripped, read=dialect)
    except SqlglotError as exc:
        raise GuardrailError(2, "SQL_PARSE_ERROR", f"Gate 2: SQLGlot parse error: {exc}") from exc

    if len(statements) != 1 or statements[0] is None:
        raise GuardrailError(2, "MULTI_STATEMENT_SQL", "Gate 2: Exactly one SQL statement is required")

    root = statements[0]
    if not isinstance(root, exp.Select):
        raise GuardrailError(
            2,
            "NON_SELECT_ROOT",
            f"Gate 2: Only a single root SELECT statement is permitted (got {type(root).__name__})",
        )
    return root


def validate_sql_ast_allowlist(
    sql: str,
    allowed_tables: frozenset[str] = ALLOWED_CURATED_VIEWS,
    dialect: str = "postgres",
) -> str:
    """Gate 2: Recursively inspect entire SQLGlot Postgres AST for mutations, joins, views & functions."""
    root = parse_single_select(sql, dialect=dialect)
    allowed_norm = {tbl.strip().lower() for tbl in allowed_tables}

    for with_node in root.find_all(exp.With):
        if bool(with_node.args.get("recursive")):
            raise GuardrailError(
                2, "WITH_RECURSIVE_FORBIDDEN", "Gate 2: WITH RECURSIVE CTE is forbidden"
            )
        if with_node.parent is not root:
            raise GuardrailError(
                2, "NESTED_CTE_FORBIDDEN", "Gate 2: Nested WITH/CTE inside subqueries is forbidden"
            )

    real_tables_seen: set[str] = set()

    for node in root.walk():
        if getattr(node, "comments", None):
            raise GuardrailError(2, "SQL_COMMENT_FORBIDDEN", "Gate 2: AST comments are forbidden")

        if isinstance(node, FORBIDDEN_MUTATION_NODES):
            raise GuardrailError(
                2,
                "FORBIDDEN_AST_NODE",
                f"Gate 2: Disallowed mutation/lock/control AST node {type(node).__name__} detected",
                {"node_type": type(node).__name__},
            )

        if isinstance(node, exp.Join):
            kind = str(node.args.get("kind") or "").strip().upper()
            has_condition = bool(node.args.get("on") or node.args.get("using"))
            if kind == "CROSS" or (not kind and not has_condition):
                raise GuardrailError(
                    2, "CROSS_JOIN_FORBIDDEN", "Gate 2: CROSS JOIN / implicit cartesian join is forbidden"
                )

        if isinstance(node, exp.Table):
            if node.catalog:
                raise GuardrailError(2, "CROSS_DB_TABLE_FORBIDDEN", f"Gate 2: Cross-catalog table {node.sql(dialect)!r} forbidden")
            schema = (node.db or "").strip().lower()
            table_name = (node.name or "").strip().lower()
            if not table_name:
                raise GuardrailError(2, "INVALID_TABLE_REF", "Gate 2: Empty table reference")
            if not schema and _is_lexically_visible_cte(node):
                continue
            if schema and schema not in ALLOWED_SCHEMAS:
                raise GuardrailError(2, "DISALLOWED_SCHEMA", f"Gate 2: Schema {schema!r} not in allowlist")
            if table_name not in allowed_norm:
                raise GuardrailError(2, "TABLE_NOT_ALLOWLISTED", f"Gate 2: Table {table_name!r} not in Curated Views", {"table": table_name})
            real_tables_seen.add(table_name)

        if isinstance(node, NILADIC_FORBIDDEN_CLASSES):
            raise GuardrailError(2, "FORBIDDEN_NILADIC_FUNC", f"Gate 2: Niladic function {type(node).__name__} forbidden")

        if isinstance(node, exp.Column):
            ident = node.this
            col_upper = (node.name or "").strip().upper()
            is_quoted = bool(isinstance(ident, exp.Identifier) and ident.quoted)
            if not node.table and not is_quoted and col_upper in NILADIC_FORBIDDEN_KEYWORDS:
                raise GuardrailError(2, "FORBIDDEN_NILADIC_FUNC", f"Gate 2: Niladic keyword {col_upper!r} forbidden")

        if isinstance(node, exp.Dot) and isinstance(node.expression, exp.Func):
            raise GuardrailError(2, "SCHEMA_QUALIFIED_FUNC_FORBIDDEN", f"Gate 2: Schema-qualified call {node.sql(dialect)!r} forbidden")

        if isinstance(node, exp.Func):
            if isinstance(node, exp.Connector) or (isinstance(node, exp.If) and isinstance(node.parent, exp.Case)):
                continue
            if isinstance(node, (exp.StrToDate, exp.StrToTime)):
                args = [v for v in (node.this, node.args.get("format")) if v is not None]
                if args and all(isinstance(a, exp.Literal) and a.is_string for a in args):
                    continue
                raise GuardrailError(2, "FUNCTION_NOT_ALLOWLISTED", f"Gate 2: {type(node).__name__} requires constant date literals")
            if isinstance(node, exp.Anonymous):
                fname = (node.name or "").strip().upper()
                if fname not in ALLOWED_FUNCTION_NAMES:
                    raise GuardrailError(2, "FUNCTION_NOT_ALLOWLISTED", f"Gate 2: Function {fname!r} not in allowlist", {"function": fname})
            elif not isinstance(node, ALLOWED_FUNC_CLASSES):
                fname = (node.sql_name() or type(node).__name__).strip().upper()
                if fname not in ALLOWED_FUNCTION_NAMES:
                    raise GuardrailError(2, "FUNCTION_NOT_ALLOWLISTED", f"Gate 2: SQL function {fname!r} ({type(node).__name__}) not in allowlist", {"function": fname})

    if not real_tables_seen:
        raise GuardrailError(
            2, "NO_ALLOWLISTED_TABLE", "Gate 2: SELECT query must reference an allowlisted Curated View"
        )

    return sql.strip()
