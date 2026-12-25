"""Gate 1 Draft 2020-12 schema validators, constants, semantics & anti-Jinja/sqlExpression guard."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from jsonschema import Draft202012Validator, ValidationError

ALLOWED_CURATED_VIEWS: frozenset[str] = frozenset(
    {
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    }
)
SAFE_VIZ_TYPES: frozenset[str] = frozenset(
    {"big_number_total", "echarts_timeseries_line", "echarts_timeseries_bar", "pie", "table"}
)
SAFE_AGGREGATES: frozenset[str] = frozenset({"SUM", "AVG", "COUNT", "MIN", "MAX"})
NUMERIC_DTYPES: frozenset[str] = frozenset({"integer", "float"})
TEMPORAL_DTYPES: frozenset[str] = frozenset({"date", "timestamp"})
JINJA_TOKEN_PATTERN = re.compile(r"\{\{|\}\}|\{%|%\}|\{#|#\}")

_CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
_C1_VALIDATOR = Draft202012Validator(
    json.loads((_CONTRACTS / "data_profile.v1.1.0.schema.json").read_text(encoding="utf-8"))
)
_C2_VALIDATOR = Draft202012Validator(
    json.loads((_CONTRACTS / "dashboard_spec.v1.1.0.schema.json").read_text(encoding="utf-8"))
)


class GuardrailError(ValueError):
    """Structured guardrail violation (subclasses ValueError for backward compatibility)."""

    def __init__(self, gate: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.gate = gate
        self.code = code
        self.message = message
        self.details = details or {}


def _fmt_path(err: ValidationError) -> str:
    return ".".join(str(p) for p in err.path) or "<root>"


def validate_data_profile_v110(data_profile: dict[str, Any]) -> dict[str, Any]:
    try:
        _C1_VALIDATOR.validate(data_profile)
    except ValidationError as exc:
        loc = _fmt_path(exc)
        raise GuardrailError(
            1, "INVALID_DATA_PROFILE", f"Contract 1 error at '{loc}': {exc.message}", {"path": loc}
        ) from exc
    return data_profile


def validate_contract2_schema(dashboard_spec: dict[str, Any]) -> None:
    try:
        _C2_VALIDATOR.validate(dashboard_spec)
    except ValidationError as exc:
        loc = _fmt_path(exc)
        raise GuardrailError(
            1, "CONTRACT2_SCHEMA_VIOLATION", f"Gate 1 Contract 2 error at '{loc}': {exc.message}", {"path": loc}
        ) from exc


def reject_jinja_and_raw_sql_expr(dashboard_spec: dict[str, Any]) -> None:
    def _walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {"sqlExpression", "sql_expression"}:
                    raise GuardrailError(
                        1, "FORBIDDEN_SQL_EXPRESSION", f"Forbidden key '{key}' at {path}", {"path": path}
                    )
                _walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                _walk(item, f"{path}[{idx}]")
        elif isinstance(node, str) and JINJA_TOKEN_PATTERN.search(node):
            raise GuardrailError(1, "FORBIDDEN_JINJA", f"Jinja delimiter detected at {path}", {"path": path})

    _walk(dashboard_spec, "$")


def validate_chart_semantics(chart: dict[str, Any], col_types: dict[str, str]) -> None:
    cid = str(chart.get("chart_id", ""))
    for m in chart.get("metrics", []):
        col, agg = str(m["column"]), str(m["aggregate"])
        if col not in col_types:
            raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} unknown metric {col!r}", {"column": col})
        dt = col_types[col]
        if agg in {"SUM", "AVG"} and dt not in NUMERIC_DTYPES:
            raise GuardrailError(1, "INVALID_NUMERIC_AGGREGATE", f"Gate 1: {agg} forbidden on {col!r} ({dt})", {"column": col, "aggregate": agg})
        if agg in {"MIN", "MAX"} and dt not in (NUMERIC_DTYPES | TEMPORAL_DTYPES):
            raise GuardrailError(1, "INVALID_ORDERABLE_AGGREGATE", f"Gate 1: {agg} forbidden on {col!r} ({dt})")
    for dim in chart.get("dimensions", []) or []:
        if dim not in col_types:
            raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} unknown dim {dim!r}", {"column": dim})
    tcol = chart.get("time_column")
    if tcol is not None:
        if tcol not in col_types:
            raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} unknown time_column {tcol!r}")
        if col_types[tcol] not in TEMPORAL_DTYPES:
            raise GuardrailError(1, "INVALID_TIME_COLUMN_DTYPE", f"Gate 1: time_column {tcol!r} not temporal ({col_types[tcol]})")
    for flt in chart.get("filters", []) or []:
        if str(flt["column"]) not in col_types:
            raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} filter unknown col {flt['column']!r}")


__all__ = [
    "ALLOWED_CURATED_VIEWS",
    "JINJA_TOKEN_PATTERN",
    "NUMERIC_DTYPES",
    "SAFE_AGGREGATES",
    "SAFE_VIZ_TYPES",
    "TEMPORAL_DTYPES",
    "GuardrailError",
    "_C1_VALIDATOR",
    "_C2_VALIDATOR",
    "_fmt_path",
    "reject_jinja_and_raw_sql_expr",
    "validate_chart_semantics",
    "validate_contract2_schema",
    "validate_data_profile_v110",
]
