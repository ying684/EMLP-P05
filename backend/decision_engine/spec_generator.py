"""Zero-PII Spec Generator orchestrating Outbound PII Audit + Pass-1 5-Gate Pipeline + TC08 Fallback."""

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
    verify_readonly_explain_plan,
)
from backend.decision_engine.gate4_cardinality import apply_gate4_and_remap_layout
from backend.decision_engine.gate5_fallback import MAX_RETRY_ROUNDS, run_with_retry_and_fallback
from backend.decision_engine.layout_mapper import PRESET_GRID_BLUEPRINTS
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.decision_engine.outbound_audit import (
    build_ast_preview_sqls,
    build_contract2_prompts,
    compute_12col_grid_rows,
    sanitize_and_audit_outbound_profile,
)
from backend.verifier.pii_redactor import scan_and_redact_outbound_payload

__all__ = [
    "build_contract2_prompts",
    "compute_12col_grid_rows",
    "generate_guarded_dashboard_spec",
    "sanitize_and_audit_outbound_profile",
]


def generate_guarded_dashboard_spec(
    data_profile: dict[str, Any],
    *,
    llm_client: DashboardLLMClient | None = None,
    sql_resolver: Callable[[dict[str, Any]], list[str]] | None = None,
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    max_retries: int = MAX_RETRY_ROUNDS,
    max_total_cost: float = DEFAULT_MAX_TOTAL_COST,
    app_timeout_seconds: float = DEFAULT_APP_TIMEOUT_SECONDS,
    pii_policy: str | None = None,
    pii_engine: str | None = None,
) -> dict[str, Any]:
    """Pass-1: Outbound PII Audit -> LLM Draft -> Gate 1 -> Gate 4 -> Query SQL -> Gate 2 -> Gate 3 -> Retry(<=2) -> Gate 5."""
    client = llm_client or DashboardLLMClient()
    clean_profile, outbound_audit = sanitize_and_audit_outbound_profile(
        data_profile, pii_policy=pii_policy, pii_engine=pii_engine, provider=client.provider
    )

    last_pass_meta: dict[str, Any] = {
        "pipeline_order": [],
        "gate4_adjustments": [],
        "compiled_sqls": [],
        "explain_plans": [],
        "sql_source": "superset_query_api" if sql_resolver is not None else "deterministic_preview",
    }

    def _generate(attempt_idx: int, last_error: str | None) -> dict[str, Any]:
        clean_error: str | None = None
        if last_error:
            redacted_err, _ = scan_and_redact_outbound_payload({"error": str(last_error)[:400]}, policy="redact")
            clean_error = str(redacted_err["error"])
        sys_prompt, usr_prompt = build_contract2_prompts(clean_profile, feedback_error=clean_error)
        return client.generate_dashboard_spec_draft(
            clean_profile,
            system_prompt=sys_prompt,
            user_prompt=usr_prompt,
            feedback_error=clean_error,
            attempt=attempt_idx,
        )

    def _validate_pass1(candidate: dict[str, Any]) -> dict[str, Any]:
        trace: list[str] = []
        validate_gate1_dashboard_spec(candidate, data_profile=clean_profile, allowed_views=allowed_views)
        trace.append("gate1_schema")

        rewritten, adjustments = apply_gate4_and_remap_layout(candidate, clean_profile)
        validate_gate1_dashboard_spec(rewritten, data_profile=clean_profile, allowed_views=allowed_views)
        trace.append("gate4_cardinality")

        sqls = sql_resolver(rewritten) if sql_resolver is not None else build_ast_preview_sqls(rewritten)
        if not sqls:
            raise GuardrailError(2, "MISSING_COMPILED_SQL", "SQL compilation returned 0 statements")
        trace.append("superset_query_sql")

        safe_sqls = [validate_sql_ast_allowlist(stmt, allowed_tables=allowed_views) for stmt in sqls]
        trace.append("gate2_sqlglot_ast")

        plans = [
            verify_readonly_explain_plan(
                stmt,
                max_rows=10000,
                statement_timeout_ms=15000,
                dsn=dsn,
                connection_factory=connection_factory,
                max_total_cost=max_total_cost,
                app_timeout_seconds=app_timeout_seconds,
            )
            for stmt in safe_sqls
        ]
        trace.append("gate3_explain")

        last_pass_meta.update(
            {"pipeline_order": trace, "gate4_adjustments": adjustments, "compiled_sqls": safe_sqls, "explain_plans": plans}
        )
        return rewritten

    result = run_with_retry_and_fallback(
        generate_fn=_generate,
        validate_fn=_validate_pass1,
        data_profile=clean_profile,
        max_retries=max_retries,
        allowed_views=allowed_views,
    )
    spec = result["dashboard_spec"]
    spec["freshness_warning"] = bool(clean_profile["freshness"]["is_stale"])
    preset = str(spec["layout_preset"])
    gates_report: dict[str, Any] = {
        "pass": 1,
        "pipeline_order": ["gate5_safe_fallback"] if result["fallback_triggered"] else last_pass_meta["pipeline_order"],
        "gates_passed": [1, 5] if result["fallback_triggered"] else [1, 4, 2, 3],
        "fallback_triggered": bool(result["fallback_triggered"]),
        "attempts": int(result["attempts"]),
        "retries_used": int(result["retries_used"]),
        "errors": list(result["errors"]),
        "gate4_adjustments": list(last_pass_meta["gate4_adjustments"]),
        "sql_source": last_pass_meta["sql_source"],
        "sql_count": len(last_pass_meta["compiled_sqls"]),
        "explain_plans": list(last_pass_meta["explain_plans"]),
        "outbound_audit": outbound_audit,
    }
    return {
        "dashboard_spec": spec,
        "data_profile": clean_profile,
        "freshness_warning": bool(spec["freshness_warning"]),
        "grid_layout": {
            "layout_preset": preset,
            "preset_blueprint": [list(r) for r in PRESET_GRID_BLUEPRINTS[preset]],
            "rows": compute_12col_grid_rows(spec),
        },
        "gates_report": gates_report,
        "outbound_audit": outbound_audit,
        "fallback_triggered": bool(result["fallback_triggered"]),
        "llm_call_count": int(client.call_count),
    }
