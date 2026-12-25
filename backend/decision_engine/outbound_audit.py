"""Outbound Zero-PII Audit Log, Contract 2 Prompt Builder, SQLGlot AST Preview & 12-Col Grid Helper."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from typing import Any

from sqlglot import exp

from backend.decision_engine.gate1_schema import GuardrailError, validate_data_profile_v110
from backend.verifier.pii_redactor import scan_and_redact_outbound_payload

logger = logging.getLogger(__name__)

FORBIDDEN_OUTBOUND_KEYS: frozenset[str] = frozenset(
    {"min", "max", "mean", "sample_values", "raw_rows", "pii_samples"}
)
STRICT_5_COLUMN_KEYS: frozenset[str] = frozenset(
    {"name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"}
)
SYSTEM_PROMPT_CONTRACT2_V110 = (
    "Return ONLY one JSON object matching EMLP-P05 DashboardSpec Contract v1.1.0: "
    "schema_version='1.1.0', viz_type in [big_number_total, echarts_timeseries_line, "
    "echarts_timeseries_bar, pie, table], SIMPLE {column, aggregate, label} metrics only, "
    "NO sqlExpression/raw SQL/Jinja ({{ }}, {% %}), pie row_limit<=5, bar row_limit<=10 "
    "order_desc=true group_others_when_limit_reached=false, table aggregate server_pagination=true."
)
_AGG_BUILDERS: dict[str, type[exp.Expression]] = {
    "SUM": exp.Sum,
    "AVG": exp.Avg,
    "COUNT": exp.Count,
    "MIN": exp.Min,
    "MAX": exp.Max,
}


def _find_forbidden_keys(node: Any) -> list[str]:
    hits: list[str] = []

    def _walk(curr: Any) -> None:
        if isinstance(curr, dict):
            for key, val in curr.items():
                if key in FORBIDDEN_OUTBOUND_KEYS and key not in hits:
                    hits.append(str(key))
                _walk(val)
        elif isinstance(curr, list):
            for item in curr:
                _walk(item)

    _walk(node)
    return sorted(hits)


def sanitize_and_audit_outbound_profile(
    data_profile: dict[str, Any],
    *,
    pii_policy: str | None = None,
    pii_engine: str | None = None,
    provider: str = "mock_deterministic",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run Runtime Outbound PII Redactor + Contract 1 check and emit PII-free outbound audit log."""
    forbidden_hits = _find_forbidden_keys(data_profile)
    if forbidden_hits:
        raise GuardrailError(
            1,
            "FORBIDDEN_OUTBOUND_KEYS",
            f"Outbound LLM payload contains forbidden keys: {forbidden_hits}",
            {"forbidden_keys": forbidden_hits},
        )
    cleaned_profile, detected_pii = scan_and_redact_outbound_payload(
        data_profile, policy=pii_policy, engine=pii_engine
    )
    validated_profile = validate_data_profile_v110(cleaned_profile)
    for col in validated_profile.get("columns", []):
        if set(col.keys()) != STRICT_5_COLUMN_KEYS or col.get("is_pii_dropped") is not False:
            raise GuardrailError(1, "INVALID_COLUMN_METADATA", "Column metadata must have strictly 5 safe keys")

    _, residual_pii = scan_and_redact_outbound_payload(validated_profile, policy="block", engine="regex_fast")
    outbound_audit: dict[str, Any] = {
        "dataset_id": str(validated_profile["dataset_id"]),
        "dashboard_layer": str(validated_profile["output_intent"]["dashboard_layer"]),
        "provider": provider,
        "pii_scan_status": str(validated_profile["output_intent"]["pii_scan_status"]),
        "redacted_pii_types": sorted(detected_pii),
        "raw_rows_sent": 0,
        "forbidden_stats_keys_sent": 0,
        "pii_leaks_detected": len(residual_pii),
        "column_count": len(validated_profile["columns"]),
        "column_keys_verified": sorted(STRICT_5_COLUMN_KEYS),
        "audited_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    logger.info(
        "llm_outbound_audit dataset=%s provider=%s pii_scan_status=%s raw_rows=0 forbidden_stats=0 pii_leaks=0",
        outbound_audit["dataset_id"],
        outbound_audit["provider"],
        outbound_audit["pii_scan_status"],
    )
    return validated_profile, outbound_audit


def build_contract2_prompts(
    clean_profile: dict[str, Any],
    *,
    feedback_error: str | None = None,
) -> tuple[str, str]:
    """Assemble Zero-PII system/user prompts with PII-redacted retry feedback."""
    clean_feedback: str | None = None
    if feedback_error:
        redacted, _ = scan_and_redact_outbound_payload({"error": str(feedback_error)[:400]}, policy="redact")
        clean_feedback = str(redacted["error"])
    parts = [
        "Generate a valid DashboardSpec v1.1.0 JSON strictly from this metadata-only DataProfile:",
        json.dumps(clean_profile, sort_keys=True),
    ]
    if clean_feedback:
        parts.append(f"Previous draft failed validation. Fix strictly without SQL/Jinja: {clean_feedback}")
    return SYSTEM_PROMPT_CONTRACT2_V110, "\n\n".join(parts)


def build_ast_preview_sqls(dashboard_spec: dict[str, Any]) -> list[str]:
    """Build parameterized SQLGlot AST SELECT preview statements (zero string interpolation)."""
    dataset = str(dashboard_spec["dataset_id"])
    sqls: list[str] = []
    for ch in dashboard_spec.get("charts", []):
        dims = [str(d) for d in (ch.get("dimensions") or [])]
        tcol = ch.get("time_column")
        select_exprs: list[exp.Expression] = []
        group_exprs: list[exp.Expression] = []
        if ch["viz_type"] == "echarts_timeseries_line" and tcol and tcol not in dims:
            col_e = exp.column(str(tcol), quoted=True)
            select_exprs.append(col_e)
            group_exprs.append(col_e)
        for dim in dims:
            col_e = exp.column(dim, quoted=True)
            select_exprs.append(col_e)
            group_exprs.append(col_e)
        for idx, m in enumerate(ch.get("metrics", [])):
            agg_cls = _AGG_BUILDERS[str(m["aggregate"])]
            agg_expr = agg_cls(this=exp.column(str(m["column"]), quoted=True))
            select_exprs.append(exp.alias_(agg_expr, f"m_{idx}"))
        limit = int(ch.get("server_page_length") if ch["viz_type"] == "table" else ch["row_limit"])
        query = exp.select(*select_exprs).from_(exp.table_(dataset, db="public", quoted=True))
        if group_exprs:
            query = query.group_by(*group_exprs)
        if ch["viz_type"] in {"echarts_timeseries_bar", "pie", "table"}:
            query = query.order_by(exp.Ordered(this=exp.column("m_0"), desc=True))
        query = query.limit(limit)
        sqls.append(query.sql(dialect="postgres"))
    return sqls


def compute_12col_grid_rows(dashboard_spec: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """Compute deterministic 12-column row breakdown for Wizard Step 3 visual preview."""
    rows: list[list[dict[str, Any]]] = []
    current_row: list[dict[str, Any]] = []
    current_width = 0
    for ch in dashboard_spec.get("charts", []):
        width = int(ch.get("grid_width", 12))
        if current_width + width > 12 and current_row:
            rows.append(current_row)
            current_row, current_width = [], 0
        current_row.append(
            {"chart_id": str(ch["chart_id"]), "title": str(ch["title"]), "viz_type": str(ch["viz_type"]), "grid_width": width}
        )
        current_width += width
    if current_row:
        rows.append(current_row)
    for row in rows:
        total = sum(int(item["grid_width"]) for item in row)
        if total < 12:
            row[-1]["grid_width"] = int(row[-1]["grid_width"]) + (12 - total)
    return rows
