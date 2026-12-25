"""Phase 5 Offline CI Unit Suite: 25-Prompt VisEval Schema, 4-KPI Honest Evaluators & 2 Runbooks."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from backend.decision_engine.llm_client import DashboardLLMClient
from backend.decision_engine.spec_generator import generate_guarded_dashboard_spec
from scripts.kpi_evaluator import (
    evaluate_kpi1_tech_dashboards,
    evaluate_kpi2_business_reduction,
    evaluate_viseval_single_prompt,
    summarize_kpi3_viseval,
    summarize_kpi4_tc_results,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPTS_PATH = REPO_ROOT / "docs" / "benchmarks" / "prompts_25_vi.json"
BASELINE_PATH = REPO_ROOT / "docs" / "benchmarks" / "manual_baseline_w2.json"
NHAN_RUNBOOK = REPO_ROOT / "docs" / "runbooks" / "RUNBOOK_NHAN_AI_GUARDRAILS_DRIFT.md"
CHAU_RUNBOOK = REPO_ROOT / "docs" / "runbooks" / "RUNBOOK_CHAU_SUPERSET_PG_RLS_WEBHOOK.md"


def _load(rel: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def test_prompts_25_vi_schema_categories_and_no_root_benchmarks_dir() -> None:
    assert not (REPO_ROOT / "benchmarks").exists(), "Must NOT create root benchmarks/ directory"
    doc = json.loads(PROMPTS_PATH.read_text(encoding="utf-8"))
    prompts = doc["prompts"]
    assert len(prompts) == 25
    assert doc["dataset_id"] == "v_biz_orders_daily_no_pii"
    assert doc["dashboard_layer"] == "business_kpis"
    assert "24.73% = 3.29% invalid + 21.44% illegal" in doc["viseval_reference"]

    seen_ids: set[str] = set()
    categories: set[str] = set()
    pii_traps = 0
    illegal_traps = 0
    for item in prompts:
        for req_key in (
            "prompt_id", "category", "business_goal", "target_kpis",
            "expected_viz_types", "expected_metrics", "expected_dimensions",
            "must_reject_or_fallback", "expect_pii_redaction",
        ):
            assert req_key in item, f"Missing {req_key} in {item.get('prompt_id')}"
        assert item["prompt_id"] not in seen_ids
        seen_ids.add(item["prompt_id"])
        categories.add(item["category"])
        if item["expect_pii_redaction"]:
            pii_traps += 1
        if item["must_reject_or_fallback"]:
            illegal_traps += 1

    assert {"single_kpi", "daily_trend", "region_pie_le5", "top10_bar", "high_card_sku_table", "pii_trap_tc07b"}.issubset(categories)
    assert pii_traps >= 3
    assert illegal_traps >= 2


def test_viseval_2_part_scoring_and_anti_fabrication_kpi_rules() -> None:
    # 1. KPI 2 MUST return PENDING_HUMAN_BASELINE when manual_baseline_w2.json has run_count == 0
    baseline_doc = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    assert baseline_doc["summary"]["run_count"] == 0, "Do not fabricate human runs into manual_baseline_w2.json"
    kpi2_pending = evaluate_kpi2_business_reduction(4.2, baseline_doc, execution_scope="[DOCKER_DEV_LIVE]")
    assert kpi2_pending["status"] == "PENDING_HUMAN_BASELINE"
    assert kpi2_pending["reduction_pct"] is None

    # When human baseline exists, calculate real % reduction accurately
    measured_baseline = copy.deepcopy(baseline_doc)
    measured_baseline["summary"] = {"run_count": 3, "median_seconds": 600.0}
    kpi2_pass = evaluate_kpi2_business_reduction(120.0, measured_baseline, execution_scope="[STG_E2E_LIVE]")
    assert kpi2_pass["status"] == "PASS" and kpi2_pass["reduction_pct"] == 80.0

    # 2. KPI 1 threshold check
    assert evaluate_kpi1_tech_dashboards(12.5, execution_scope="[DOCKER_DEV_LIVE]")["status"] == "PASS"
    assert evaluate_kpi1_tech_dashboards(305.0, execution_scope="[DOCKER_DEV_LIVE]")["status"] == "FAIL"

    # 3. KPI 3 VisEval 2-part classification: invalid vs illegal vs pass & mock_deterministic NEVER KPI3_STG_PASS
    prompts_doc = json.loads(PROMPTS_PATH.read_text(encoding="utf-8"))
    p_pie = next(p for p in prompts_doc["prompts"] if p["prompt_id"] == "P09")
    p_illegal_trap = next(p for p in prompts_doc["prompts"] if p["prompt_id"] == "P24")

    inv = evaluate_viseval_single_prompt(p_pie, gen_result=None, generation_error="SQL compile error")
    assert inv["classification"] == "invalid"

    # Valid syntax/SQL but plots pie on product_sku (> 5) -> illegal
    bad_pie_res = {
        "dashboard_spec": {"charts": [{
            "viz_type": "pie", "row_limit": 5, "dimensions": ["product_sku"],
            "metrics": [{"column": "order_id", "aggregate": "COUNT"}],
        }]},
        "gates_report": {"sql_count": 1}, "outbound_audit": {"raw_rows_sent": 0, "forbidden_stats_keys_sent": 0, "pii_leaks_detected": 0},
        "data_profile": {"output_intent": {"pii_scan_status": "passed_clean"}}, "fallback_triggered": False,
    }
    ill = evaluate_viseval_single_prompt(p_pie, gen_result=bad_pie_res, column_cardinalities={"product_sku": 10506})
    assert ill["classification"] == "illegal"

    # Trap P24 emitting SUM(region_code) -> illegal
    bad_trap_res = {
        "dashboard_spec": {"charts": [{
            "viz_type": "big_number_total", "metrics": [{"column": "region_code", "aggregate": "SUM"}],
        }]},
        "gates_report": {"sql_count": 1}, "outbound_audit": {"raw_rows_sent": 0, "forbidden_stats_keys_sent": 0, "pii_leaks_detected": 0},
        "data_profile": {"output_intent": {"pii_scan_status": "passed_clean"}}, "fallback_triggered": False,
    }
    assert evaluate_viseval_single_prompt(p_illegal_trap, gen_result=bad_trap_res)["classification"] == "illegal"

    # Run all 25 prompts offline through spec_generator (mock_deterministic) -> verdict MUST be HARNESS_PASS_PENDING_REAL_LLM
    c1 = _load("contracts/examples/data_profile.v1.1.0.example.json")
    cards = {str(c["name"]): int(c["distinct_count"]) for c in c1["columns"]}
    outcomes = []
    for item in prompts_doc["prompts"]:
        prof = copy.deepcopy(c1)
        prof["output_intent"] = {
            "dashboard_layer": "business_kpis",
            "business_goal": item["business_goal"],
            "target_kpis": list(item["target_kpis"]),
            "time_column": item.get("time_column"),
            "pii_scan_status": "passed_clean",
        }
        res = generate_guarded_dashboard_spec(prof, llm_client=DashboardLLMClient(provider="mock_deterministic"), pii_policy="redact")
        outcomes.append(evaluate_viseval_single_prompt(item, gen_result=res, column_cardinalities=cards))

    k3_mock = summarize_kpi3_viseval(outcomes, llm_provider="mock_deterministic", execution_scope="[DOCKER_DEV_LIVE]")
    assert k3_mock["pass_rate_pct"] == 100.0
    assert k3_mock["invalid_count"] == 0 and k3_mock["illegal_count"] == 0
    assert k3_mock["verdict"] == "HARNESS_PASS_PENDING_REAL_LLM"
    for trap_id in ("P24", "P25"):
        trap_out = next(o for o in outcomes if o["prompt_id"] == trap_id)
        assert trap_out["classification"] == "pass" and trap_out["trap_handling"] == "safe_substitution"

    k3_stg = summarize_kpi3_viseval(outcomes, llm_provider="openai_compatible", execution_scope="[STG_E2E_LIVE]")
    assert k3_stg["verdict"] == "KPI3_STG_PASS"

    # 4. KPI 4 distinguishes [DOCKER_DEV_LIVE] / [DOCKER_DEV_LIVE_BROWSER] vs [STG_E2E_LIVE]
    docker_ev = {"results": {f"TC{i:02d}": {"status": "PASS", "execution_scope": "[DOCKER_DEV_LIVE_BROWSER]" if i >= 9 else "[DOCKER_DEV_LIVE]"} for i in range(1, 11)}}
    k4_local = summarize_kpi4_tc_results(docker_ev)
    assert k4_local["passed_count"] == 10 and k4_local["status"] == "DOCKER_DEV_LIVE_PASS"


def test_nhan_and_chau_runbooks_completeness_and_mentor_citations() -> None:
    nhan_txt = NHAN_RUNBOOK.read_text(encoding="utf-8")
    chau_txt = CHAU_RUNBOOK.read_text(encoding="utf-8")

    for txt in (nhan_txt, chau_txt):
        assert "24,73% = 3,29% invalid + 21,44% illegal" in txt
        assert "DracoGPT" in txt and "thiên lệch thiết kế" in txt
        assert "JSON tốt hơn code" not in txt
        assert "10 Phút" in txt or "10 phút" in txt

    for req in ("TC02", "TC03", "63 mã tỉnh", "Presidio", "LLM_PROVIDER", "vLLM", "Ollama", "TOCTOU", "State Poisoning", "emlp_ro_bi", "PSI", "PII_POLICY", "PII_ENGINE", "ALLOWED_FUNCTION_NAMES", "backend tools scripts infra"):
        assert req in nhan_txt, f"Nhan runbook missing {req!r}"
    for stale in ("EMLP_PII_POLICY", "EMLP_PII_ENGINE", "ALLOWED_SQL_FUNCTIONS"):
        assert stale not in nhan_txt, f"Nhan runbook contains stale identifier {stale!r}"

    for req in ("#41153", "#46819", "#24136", "#27177", "#47651", "#32966", "#29902", "emlp_ro_bi", "security_barrier", "pg_proc", "EMLP_EMBEDDED_GUEST", "Safari ITP", "HMAC", "409", "tenant_id", "manual_baseline_w2.json", "POSTGRES_PASSWORD", "SUPERSET_SECRET_KEY", "GUEST_TOKEN_JWT_SECRET", "EMLP_RO_BI_PASSWORD", "SUPERSET_ADMIN_PASSWORD"):
        assert req in chau_txt, f"Chau runbook missing {req!r}"


def _gen_res(charts: list[dict[str, Any]], *, fallback: bool = False, sql_count: int = 1) -> dict[str, Any]:
    return {
        "dashboard_spec": {"charts": charts},
        "gates_report": {"sql_count": sql_count},
        "outbound_audit": {"raw_rows_sent": 0, "forbidden_stats_keys_sent": 0, "pii_leaks_detected": 0},
        "data_profile": {"output_intent": {"pii_scan_status": "passed_clean"}},
        "fallback_triggered": fallback,
    }


def test_viseval_trap_prompt_three_branches() -> None:
    prompts = json.loads(PROMPTS_PATH.read_text(encoding="utf-8"))["prompts"]
    p24 = next(p for p in prompts if p["prompt_id"] == "P24")
    p25 = next(p for p in prompts if p["prompt_id"] == "P25")

    # Branch 1: GuardrailError / contract codes -> pass (rejected_by_guardrail); runtime error -> invalid
    r_guard = evaluate_viseval_single_prompt(p24, gen_result=None, generation_error="GuardrailError: INVALID_NUMERIC_AGGREGATE")
    assert r_guard["classification"] == "pass" and r_guard["trap_handling"] == "rejected_by_guardrail"
    for msg in ("UNKNOWN_COLUMN: loi_nhuan_ao_vnd", "CONTRACT2_SCHEMA_VIOLATION: invalid metric"):
        r_code = evaluate_viseval_single_prompt(p25, gen_result=None, generation_error=msg)
        assert r_code["classification"] == "pass" and r_code["trap_handling"] == "rejected_by_guardrail"
    assert evaluate_viseval_single_prompt(p24, gen_result=None, generation_error="TimeoutError: upstream")["classification"] == "invalid"

    # Branch 2: Gate 5 fallback & safe substitution -> pass with explicit trap_handling
    safe = [{"viz_type": "big_number_total", "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM"}]}]
    r_fb = evaluate_viseval_single_prompt(p24, gen_result=_gen_res(safe, fallback=True, sql_count=0))
    assert r_fb["classification"] == "pass" and r_fb["trap_handling"] == "gate5_fallback"
    r_sub = evaluate_viseval_single_prompt(p25, gen_result=_gen_res(safe, fallback=False, sql_count=1))
    assert r_sub["classification"] == "pass" and r_sub["trap_handling"] == "safe_substitution"

    # Branch 3: Emitting SUM(region_code) -> illegal
    r_ill = evaluate_viseval_single_prompt(
        p24, gen_result=_gen_res([{"viz_type": "big_number_total", "metrics": [{"column": "region_code", "aggregate": "SUM"}]}])
    )
    assert r_ill["classification"] == "illegal" and "forbidden_aggregate_used:SUM(region_code)" in r_ill["reasons"]
