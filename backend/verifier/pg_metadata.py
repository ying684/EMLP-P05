"""Read-only PostgreSQL 15+ Curated View metadata reader with independent app-layer timeout."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import date, datetime
import logging
import re
from typing import Any, Callable
from urllib.parse import urlparse

import psycopg
from psycopg import sql

logger = logging.getLogger(__name__)

READONLY_ROLE_PREFIXES = ("emlp_ro_", "ro_", "readonly_")
IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
PII_COL_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password"}
)
TEMPORAL_DTYPES = frozenset({"date", "timestamp"})
DEFAULT_TIME_COLS = ("computed_at", "order_date", "event_date", "window_date", "snapshot_date")


class MetadataQueryError(ValueError):
    """Structured error raised during Curated View metadata inspection."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = 422
        self.details = details or {}


def map_pg_type_to_contract_dtype(pg_data_type: str) -> str:
    """Map PostgreSQL information_schema data_type to Contract 1 v1.1.0 dtype enum."""
    norm = pg_data_type.strip().lower()
    if norm in {"smallint", "integer", "bigint", "int2", "int4", "int8"}:
        return "integer"
    if norm in {"real", "double precision", "numeric", "decimal", "float4", "float8"}:
        return "float"
    if norm in {"boolean", "bool"}:
        return "boolean"
    if norm == "date":
        return "date"
    if "timestamp" in norm:
        return "timestamp"
    return "string"


def assert_ro_role(role_name: str) -> None:
    clean = role_name.strip().lower()
    if not clean.startswith(READONLY_ROLE_PREFIXES):
        raise PermissionError(f"Role {role_name!r} is not an approved read-only BI role.")


def validate_ident(name: str, label: str) -> str:
    if not IDENT_RE.match(name):
        raise MetadataQueryError("INVALID_IDENTIFIER", f"Invalid {label}: {name!r}")
    return name


def _query_curated_view(
    conn: Any,
    dataset_id: str,
    schema_name: str,
    requested_time_col: str | None,
) -> tuple[str, int, list[dict[str, Any]], datetime | date | None]:
    with conn.cursor() as cur:
        cur.execute("SELECT current_user")
        db_user = str(cur.fetchone()[0])
        assert_ro_role(db_user)

        cur.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (schema_name, dataset_id),
        )
        col_defs = [(str(r[0]), map_pg_type_to_contract_dtype(str(r[1]))) for r in cur.fetchall()]
        if not col_defs:
            raise MetadataQueryError(
                "VIEW_NOT_FOUND",
                f"Curated View '{dataset_id}' not found or has no readable columns.",
                {"dataset_id": dataset_id},
            )

        view_ref = sql.SQL("{}.{}").format(sql.Identifier(schema_name), sql.Identifier(dataset_id))
        cur.execute(sql.SQL("SELECT COUNT(*)::BIGINT FROM {}").format(view_ref))
        row_count = int(cur.fetchone()[0])

        safe_defs = [
            (cname, dtype)
            for cname, dtype in col_defs
            if not any(tok in cname.lower() for tok in PII_COL_TOKENS)
        ]
        columns: list[dict[str, Any]] = []
        if row_count > 0:
            exprs: list[sql.Composable] = []
            for cname, _dtype in safe_defs:
                ident = sql.Identifier(cname)
                exprs.append(sql.SQL("COUNT({})::BIGINT").format(ident))
                exprs.append(sql.SQL("COUNT(DISTINCT {})::BIGINT").format(ident))
            cur.execute(sql.SQL("SELECT {} FROM {}").format(sql.SQL(", ").join(exprs), view_ref))
            stats_row = cur.fetchone()
            for idx, (cname, dtype) in enumerate(safe_defs):
                non_null = int(stats_row[idx * 2])
                distinct_cnt = int(stats_row[idx * 2 + 1])
                null_pct = round(((row_count - non_null) / row_count) * 100.0, 4)
                columns.append(
                    {
                        "name": cname,
                        "dtype": dtype,
                        "null_pct": null_pct,
                        "distinct_count": distinct_cnt,
                        "is_pii_dropped": False,
                    }
                )
        else:
            for cname, dtype in safe_defs:
                columns.append(
                    {
                        "name": cname,
                        "dtype": dtype,
                        "null_pct": 100.0,
                        "distinct_count": 0,
                        "is_pii_dropped": False,
                    }
                )

        col_types = {c["name"]: c["dtype"] for c in columns}
        time_col = requested_time_col
        if time_col is None:
            time_col = next(
                (c for c in DEFAULT_TIME_COLS if c in col_types and col_types[c] in TEMPORAL_DTYPES),
                next((c["name"] for c in columns if c["dtype"] in TEMPORAL_DTYPES), None),
            )
        elif time_col not in col_types or col_types[time_col] not in TEMPORAL_DTYPES:
            raise MetadataQueryError(
                "INVALID_TIME_COLUMN",
                f"Time column '{time_col}' is missing or not a date/timestamp column.",
                {"time_column": time_col, "dtype": col_types.get(time_col)},
            )

        max_event: datetime | date | None = None
        if row_count > 0 and time_col is not None:
            cur.execute(sql.SQL("SELECT MAX({}) FROM {}").format(sql.Identifier(time_col), view_ref))
            max_event = cur.fetchone()[0]

    return db_user, row_count, columns, max_event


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


def fetch_curated_view_metadata(
    *,
    dataset_id: str,
    schema_name: str,
    requested_time_col: str | None,
    dsn: str | None,
    connection_factory: Callable[[], Any] | None,
    app_timeout_seconds: float,
) -> tuple[str, int, list[dict[str, Any]], datetime | date | None]:
    """Execute read-only Curated View profiling under an independent Python wall-clock timeout."""
    if connection_factory is None:
        if not dsn:
            raise MetadataQueryError("MISSING_DB_CONFIG", "Database DSN is required.")
        dsn_user = _extract_dsn_username(dsn)
        if dsn_user:
            assert_ro_role(dsn_user)

        def _default_connect() -> Any:
            return psycopg.connect(dsn, connect_timeout=max(1, int(app_timeout_seconds)), autocommit=True)

        connection_factory = _default_connect

    conn_holder: dict[str, Any] = {}

    def _run() -> tuple[str, int, list[dict[str, Any]], datetime | date | None]:
        conn = connection_factory()
        conn_holder["conn"] = conn
        try:
            return _query_curated_view(conn, dataset_id, schema_name, requested_time_col)
        finally:
            conn.close()

    pool = ThreadPoolExecutor(max_workers=1)
    try:
        fut = pool.submit(_run)
        try:
            return fut.result(timeout=app_timeout_seconds)
        except FutureTimeoutError as exc:
            active = conn_holder.get("conn")
            if active is not None and hasattr(active, "cancel"):
                try:
                    active.cancel()
                except Exception as cancel_exc:
                    logger.warning(
                        "Failed to cancel timed-out DB connection for '%s': %s",
                        dataset_id,
                        cancel_exc,
                        exc_info=True,
                    )
            raise MetadataQueryError(
                "QUERY_TIMEOUT",
                f"Profiling '{dataset_id}' exceeded application timeout ({app_timeout_seconds}s).",
                {"dataset_id": dataset_id, "timeout_seconds": app_timeout_seconds},
            ) from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
