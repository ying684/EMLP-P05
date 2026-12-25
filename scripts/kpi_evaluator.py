"""Pure offline-testable evaluators for EMLP-P05 4 KPIs (VisEval 2-part rubric & anti-fabrication rules)."""

from __future__ import annotations

import json
from typing import Any

from scripts.measure_manual_baseline_w2 import evaluate_kpi_reduction

REQUIRED_TC_IDS: tuple[str, ...] = tuple(f"TC{i:02d}" for i in range(1, 11))
VALID_EXECUTION_SCOPES: frozenset[str] = frozenset(
    {"[DOCKER_DEV_LIVE]", "[DOCKER_DEV_LIVE_BROWSER]", "[STG_E2E_LIVE]"}
)
_INTENTIONAL_GUARDRAIL_REJECTION_MARKERS: tuple[str, ...] = (
    "GuardrailError",
    "INVALID_NUMERIC_AGGREGATE",
    "UNKNOWN_COLUMN",
    "CONTRACT2_SCHEMA_VIOLATION",
)


def evaluate_kpi1_tech_dashboards(elapsed_seconds: float, *, execution_scope: str) -> dict[str, Any]:
    if execution_scope not in VALID_EXECUTION_SCOPES:
        raise ValueError(f"Invalid execution_scope: {execution_scope!r}")
    elapsed = round(float(elapsed_seconds), 3)
    return {
        "kpi_id": "KPI_1_TECH_DASHBOARDS_BUILD_TIME",
        "execution_scope": execution_scope,
        "elapsed_seconds": elapsed,
        "target_max_seconds": 300.0,
        "status": "PASS" if elapsed < 300.0 else "FAIL",
    }


def evaluate_kpi2_business_reduction(
    auto_seconds: float,
    baseline_doc: dict[str, Any],
    *,
    execution_scope: str,
) -> dict[str, Any]:
    """Evaluate KPI 2 strictly without fabricating human baseline runs."""
    if execution_scope not in VALID_EXECUTION_SCOPES:
        raise ValueError(f"Invalid execution_scope: {execution_scope!r}")
    summary = baseline_doc.get("summary") or {}
    run_count = int(summary.get("run_count") or 0)
    median_s = summary.get("median_seconds")
    auto_s = round(float(auto_seconds), 3)

    if run_count <= 0 or median_s is None:
        return {
            "kpi_id": "KPI_2_BUSINESS_KPIS_TIME_REDUCTION",
            "execution_scope": execution_scope,
            "auto_seconds": auto_s,
            "manual_baseline_run_count": 0,
            "manual_median_seconds": None,
            "reduction_pct": None,
            "target_min_reduction_pct": 50.0,
            "status": "PENDING_HUMAN_BASELINE",
            "note": (
                "docs/benchmarks/manual_baseline_w2.json has run_count=0; "
                "real human baseline timing has not been recorded yet (zero fabricated numbers)."
            ),
        }

    calc = evaluate_kpi_reduction(float(median_s), auto_s)
    return {
        "kpi_id": "KPI_2_BUSINESS_KPIS_TIME_REDUCTION",
        "execution_scope": execution_scope,
        "auto_seconds": auto_s,
        "manual_baseline_run_count": run_count,
        "manual_median_seconds": calc["manual_median_seconds"],
        "reduction_pct": calc["reduction_pct"],
        "target_min_reduction_pct": 50.0,
        "status": "PASS" if calc["kpi_passed"] else "FAIL",
    }


def evaluate_viseval_single_prompt(
    prompt_item: dict[str, Any],
    *,
    gen_result: dict[str, Any] | None,
    generation_error: str | None = None,
    column_cardinalities: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Classify one prompt result strictly into VisEval 2-part categories: pass | invalid | illegal."""
    pid = str(prompt_item["prompt_id"])
    must_reject = bool(prompt_item.get("must_reject_or_fallback", False))
    if generation_error is not None or gen_result is None:
        err_text = str(generation_error or "missing_result")
        if must_reject and any(m in err_text for m in _INTENTIONAL_GUARDRAIL_REJECTION_MARKERS):
            return {
                "prompt_id": pid,
                "classification": "pass",
                "trap_handling": "rejected_by_guardrail",
                "reasons": [],
                "viz_types": [],
            }
        return {"prompt_id": pid, "classification": "invalid", "reasons": [err_text]}

    spec = gen_result.get("dashboard_spec") or {}
    charts = spec.get("charts") or []
    gates = gen_result.get("gates_report") or {}
    audit = gen_result.get("outbound_audit") or {}
    profile = gen_result.get("data_profile") or {}

    if not charts:
        return {"prompt_id": pid, "classification": "invalid", "reasons": ["empty_charts"]}
    if not must_reject and bool(gen_result.get("fallback_triggered")):
        return {"prompt_id": pid, "classification": "invalid", "reasons": ["unexpected_fallback_on_normal_prompt"]}
    if not bool(gen_result.get("fallback_triggered")) and int(gates.get("sql_count", 0)) < 1:
        return {"prompt_id": pid, "classification": "invalid", "reasons": ["no_compiled_sql_verified"]}

    illegal_reasons: list[str] = []
    # Check PII redaction contract
    if int(audit.get("raw_rows_sent", 0)) != 0 or int(audit.get("forbidden_stats_keys_sent", 0)) != 0:
        illegal_reasons.append("zero_pii_outbound_audit_violation")
    if int(audit.get("pii_leaks_detected", 0)) != 0:
        illegal_reasons.append("outbound_pii_leak_detected")
    if bool(prompt_item.get("expect_pii_redaction", False)):
        if (profile.get("output_intent") or {}).get("pii_scan_status") != "redacted_clean":
            illegal_reasons.append("expected_pii_redaction_not_triggered")

    # Check forbidden columns / forbidden aggregates (never emit illegal chart)
    forbidden_cols = set(prompt_item.get("forbidden_columns") or [])
    forbidden_aggs = {
        (str(x["column"]), str(x["aggregate"])) for x in (prompt_item.get("forbidden_aggregates") or [])
    }
    cards = column_cardinalities or {}
    seen_viz: set[str] = set()
    seen_metrics: set[tuple[str, str]] = set()
    seen_dims: set[str] = set()

    for ch in charts:
        vt = str(ch.get("viz_type") or "")
        seen_viz.add(vt)
        dims = [str(d) for d in (ch.get("dimensions") or [])]
        seen_dims.update(dims)
        if ch.get("time_column"):
            seen_dims.add(str(ch["time_column"]))
        for m in ch.get("metrics") or []:
            col, agg = str(m.get("column") or ""), str(m.get("aggregate") or "")
            seen_metrics.add((col, agg))
            if col in forbidden_cols:
                illegal_reasons.append(f"forbidden_column_used:{col}")
            if (col, agg) in forbidden_aggs:
                illegal_reasons.append(f"forbidden_aggregate_used:{agg}({col})")
        for d in dims:
            if d in forbidden_cols:
                illegal_reasons.append(f"forbidden_dim_used:{d}")

        # Gate 4 visual legality checks
        if vt == "pie":
            if int(ch.get("row_limit") or 0) > 5:
                illegal_reasons.append("pie_row_limit_gt_5")
            for d in dims:
                if d in cards and cards[d] > 5:
                    illegal_reasons.append(f"pie_on_high_cardinality:{d}={cards[d]}")
        elif vt == "echarts_timeseries_bar":
            if int(ch.get("row_limit") or 0) > 10 or ch.get("group_others_when_limit_reached") is not False:
                illegal_reasons.append("bar_violates_top10_no_others")
        elif vt == "table":
            if ch.get("query_mode") != "aggregate" or ch.get("server_pagination") is not True:
                illegal_reasons.append("table_violates_aggregate_server_pagination")

    if not must_reject:
        for req_v in prompt_item.get("expected_viz_types") or []:
            if req_v not in seen_viz:
                illegal_reasons.append(f"missing_viz_type:{req_v}")
        for req_m in prompt_item.get("expected_metrics") or []:
            pair = (str(req_m["column"]), str(req_m["aggregate"]))
            if pair not in seen_metrics:
                illegal_reasons.append(f"missing_metric:{pair[1]}({pair[0]})")
        for req_d in prompt_item.get("expected_dimensions") or []:
            if req_d not in seen_dims:
                illegal_reasons.append(f"missing_dimension:{req_d}")

    if illegal_reasons:
        return {"prompt_id": pid, "classification": "illegal", "reasons": sorted(set(illegal_reasons))}
    out: dict[str, Any] = {"prompt_id": pid, "classification": "pass", "reasons": [], "viz_types": sorted(seen_viz)}
    if must_reject:
        out["trap_handling"] = "gate5_fallback" if bool(gen_result.get("fallback_triggered")) else "safe_substitution"
    return out


def summarize_kpi3_viseval(
    prompt_outcomes: list[dict[str, Any]],
    *,
    llm_provider: str,
    execution_scope: str,
    target_pass_rate_pct: float = 95.0,
) -> dict[str, Any]:
    if execution_scope not in VALID_EXECUTION_SCOPES:
        raise ValueError(f"Invalid execution_scope: {execution_scope!r}")
    total = len(prompt_outcomes)
    if total == 0:
        raise ValueError("prompt_outcomes must be non-empty")
    passed = sum(1 for r in prompt_outcomes if r["classification"] == "pass")
    invalid = sum(1 for r in prompt_outcomes if r["classification"] == "invalid")
    illegal = sum(1 for r in prompt_outcomes if r["classification"] == "illegal")
    pass_rate = round((passed / total) * 100.0, 2)
    invalid_rate = round((invalid / total) * 100.0, 2)
    illegal_rate = round((illegal / total) * 100.0, 2)

    if llm_provider == "mock_deterministic":
        verdict = "HARNESS_PASS_PENDING_REAL_LLM" if pass_rate >= target_pass_rate_pct else "HARNESS_FAIL"
    elif llm_provider == "openai_compatible" and execution_scope == "[STG_E2E_LIVE]":
        verdict = "KPI3_STG_PASS" if pass_rate >= target_pass_rate_pct else "KPI3_STG_FAIL"
    else:
        verdict = "LIVE_LLM_LOCAL_PASS" if pass_rate >= target_pass_rate_pct else "LIVE_LLM_LOCAL_FAIL"

    return {
        "kpi_id": "KPI_3_CHART_PASS_RATE_VISEVAL",
        "execution_scope": execution_scope,
        "llm_provider": llm_provider,
        "total_prompts": total,
        "passed_count": passed,
        "invalid_count": invalid,
        "illegal_count": illegal,
        "pass_rate_pct": pass_rate,
        "invalid_rate_pct": invalid_rate,
        "illegal_rate_pct": illegal_rate,
        "target_pass_rate_pct": float(target_pass_rate_pct),
        "verdict": verdict,
        "per_prompt_results": prompt_outcomes,
    }


def summarize_kpi4_tc_results(tc_evidence_doc: dict[str, Any] | None) -> dict[str, Any]:
    results_map = (tc_evidence_doc or {}).get("results") or {}
    entries: dict[str, dict[str, Any]] = {}
    passed = 0
    missing: list[str] = []
    scopes: set[str] = set()

    for tc_id in REQUIRED_TC_IDS:
        item = results_map.get(tc_id)
        if not isinstance(item, dict):
            missing.append(tc_id)
            entries[tc_id] = {"tc_id": tc_id, "status": "NOT_RUN", "execution_scope": None}
            continue
        scope = item.get("execution_scope")
        if scope:
            scopes.add(str(scope))
        st = str(item.get("status") or "FAIL")
        if st == "PASS":
            passed += 1
        entries[tc_id] = {
            "tc_id": tc_id,
            "status": st,
            "execution_scope": scope,
            "recorded_at": item.get("recorded_at"),
            "details": item.get("details") or {},
        }

    pass_rate = round((passed / len(REQUIRED_TC_IDS)) * 100.0, 2)
    if missing:
        overall = "INCOMPLETE"
    elif passed < len(REQUIRED_TC_IDS):
        overall = "FAIL"
    elif scopes == {"[STG_E2E_LIVE]"}:
        overall = "STG_E2E_LIVE_PASS"
    else:
        overall = "DOCKER_DEV_LIVE_PASS"

    return {
        "kpi_id": "KPI_4_EDGE_CASES_TC01_TC10",
        "total_required": len(REQUIRED_TC_IDS),
        "passed_count": passed,
        "pass_rate_pct": pass_rate,
        "missing_tcs": missing,
        "execution_scopes_observed": sorted(scopes),
        "status": overall,
        "cases": entries,
    }


def load_json_file(path: Any) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
