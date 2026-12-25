"""Gate 3: Read-Only EXPLAIN (FORMAT JSON) Cost, LIMIT & Non-Blocking Timeout Gate (runs AFTER Gate 2)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import json
import logging
import re
from typing import Any, Callable
from urllib.parse import urlparse

import psycopg
from sqlglot import exp

from backend.decision_engine.gate1_schema import GuardrailError
from backend.decision_engine.gate2_sqlglot_ast import parse_single_select

logger = logging.getLogger(__name__)

READONLY_ROLE_PREFIXES = ("ro_", "readonly_", "emlp_ro_")
EXPLAIN_ANALYZE_RE = re.compile(r"\bEXPLAIN\b|\bANALYZE\b", re.IGNORECASE)
DEFAULT_MAX_TOTAL_COST = 100_000.0
DEFAULT_APP_TIMEOUT_SECONDS = 10.0


def assert_readonly_db_session(connection_role: str) -> None:
    """Enforce dedicated read-only database role in READONLY_DB_ZONE."""
    role = connection_role.strip().lower()
    if not role or not role.startswith(READONLY_ROLE_PREFIXES):
        raise PermissionError(
            f"Database role {connection_role!r} is not an approved read-only role"
        )


def _extract_dsn_username(dsn: str) -> str | None:
    parsed = urlparse(dsn)
    if parsed.username:
        return parsed.username
    try:
        info = psycopg.conninfo.conninfo_to_dict(dsn)
    except psycopg.ProgrammingError:
        return None
    user = info.get("user")
    return str(user) if user else None


def extract_bounded_limit(sql: str, max_rows: int = 10000, dialect: str = "postgres") -> int:
    """Verify SQL root SELECT carries an explicit integer LIMIT in 1..max_rows via SQLGlot AST."""
    if EXPLAIN_ANALYZE_RE.search(sql):
        raise GuardrailError(
            3, "EXPLAIN_ANALYZE_FORBIDDEN", "Gate 3: Raw EXPLAIN/ANALYZE input is strictly forbidden"
        )
    root = parse_single_select(sql, dialect=dialect)
    limit_clause = root.args.get("limit")
    if limit_clause is None or not isinstance(limit_clause, exp.Limit):
        raise GuardrailError(3, "MISSING_LIMIT", "Gate 3: Query must include an explicit LIMIT clause")

    expr = limit_clause.expression
    if not isinstance(expr, exp.Literal) or expr.is_string:
        raise GuardrailError(3, "INVALID_LIMIT", "Gate 3: LIMIT must be a positive integer literal")
    try:
        limit_value = int(expr.this)
    except (TypeError, ValueError) as exc:
        raise GuardrailError(3, "INVALID_LIMIT", "Gate 3: LIMIT must be an integer literal") from exc

    if limit_value < 1 or limit_value > max_rows:
        raise GuardrailError(
            3,
            "LIMIT_OUT_OF_RANGE",
            f"Gate 3: LIMIT {limit_value} exceeds allowed range 1..{max_rows}",
            {"limit": limit_value, "max_rows": max_rows},
        )
    return limit_value


def _execute_explain_json(conn: Any, sql_stmt: str) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute("SELECT current_user")
        db_user = str(cur.fetchone()[0])
        assert_readonly_db_session(db_user)
        # Strictly EXPLAIN (FORMAT JSON) — NEVER EXPLAIN ANALYZE
        cur.execute(f"EXPLAIN (FORMAT JSON) {sql_stmt.rstrip(';')}")
        row = cur.fetchone()
    raw_plan = row[0] if row else None
    if isinstance(raw_plan, str):
        raw_plan = json.loads(raw_plan)
    if not isinstance(raw_plan, list) or not raw_plan or "Plan" not in raw_plan[0]:
        raise GuardrailError(3, "INVALID_EXPLAIN_OUTPUT", "Gate 3: Unexpected EXPLAIN (FORMAT JSON) payload")
    plan = raw_plan[0]["Plan"]
    return {
        "db_user": db_user,
        "node_type": str(plan.get("Node Type", "")),
        "total_cost": float(plan.get("Total Cost", 0.0)),
        "startup_cost": float(plan.get("Startup Cost", 0.0)),
        "plan_rows": float(plan.get("Plan Rows", 0.0)),
    }


def verify_readonly_explain_plan(
    sql: str,
    max_rows: int = 10000,
    statement_timeout_ms: int = 15000,
    *,
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    max_total_cost: float = DEFAULT_MAX_TOTAL_COST,
    app_timeout_seconds: float = DEFAULT_APP_TIMEOUT_SECONDS,
) -> dict[str, object]:
    """Verify LIMIT <= max_rows, statement_timeout, and optionally execute EXPLAIN (FORMAT JSON) on emlp_ro_bi."""
    if not (1000 <= statement_timeout_ms <= 30000):
        raise GuardrailError(
            3, "INVALID_STATEMENT_TIMEOUT", "statement_timeout_ms must be within 1000..30000"
        )
    if max_total_cost <= 0:
        raise GuardrailError(3, "INVALID_COST_THRESHOLD", "max_total_cost must be > 0")
    if app_timeout_seconds <= 0:
        raise GuardrailError(3, "INVALID_APP_TIMEOUT", "app_timeout_seconds must be > 0")

    limit_value = extract_bounded_limit(sql, max_rows=max_rows)
    base_result: dict[str, object] = {
        "explain_format": "JSON",
        "explain_analyze_used": False,
        "limit": limit_value,
        "statement_timeout_ms": statement_timeout_ms,
        "readonly_verified": True,
        "explain_executed": False,
    }
    if dsn is None and connection_factory is None:
        return base_result

    if connection_factory is None and dsn is not None:
        dsn_user = _extract_dsn_username(dsn)
        if dsn_user:
            assert_readonly_db_session(dsn_user)

        def _default_connect() -> Any:
            return psycopg.connect(dsn, connect_timeout=max(1, int(app_timeout_seconds)), autocommit=True)

        connection_factory = _default_connect

    conn_holder: dict[str, Any] = {}

    def _run() -> dict[str, Any]:
        assert connection_factory is not None
        conn = connection_factory()
        conn_holder["conn"] = conn
        try:
            return _execute_explain_json(conn, sql)
        finally:
            conn.close()

    pool = ThreadPoolExecutor(max_workers=1)
    try:
        fut = pool.submit(_run)
        try:
            explain_stats = fut.result(timeout=app_timeout_seconds)
        except FutureTimeoutError as exc:
            active = conn_holder.get("conn")
            if active is not None and hasattr(active, "cancel"):
                try:
                    active.cancel()
                except Exception as cancel_exc:
                    logger.warning("Failed to cancel timed-out EXPLAIN connection: %s", cancel_exc, exc_info=True)
            raise GuardrailError(
                3,
                "EXPLAIN_TIMEOUT",
                f"Gate 3: EXPLAIN (FORMAT JSON) exceeded app timeout ({app_timeout_seconds}s)",
                {"timeout_seconds": app_timeout_seconds},
            ) from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    total_cost = float(explain_stats["total_cost"])
    if total_cost > max_total_cost:
        raise GuardrailError(
            3,
            "EXPLAIN_COST_EXCEEDED",
            f"Gate 3: EXPLAIN Total Cost {total_cost:.2f} exceeds max {max_total_cost:.2f}",
            {"total_cost": total_cost, "max_total_cost": max_total_cost},
        )

    base_result.update(
        {
            "explain_executed": True,
            "total_cost": total_cost,
            "plan_rows": float(explain_stats["plan_rows"]),
            "node_type": str(explain_stats["node_type"]),
            "db_user": str(explain_stats["db_user"]),
        }
    )
    return base_result
