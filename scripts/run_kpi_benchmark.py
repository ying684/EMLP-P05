#!/usr/bin/env python3
"""EMLP-P05 Phase 5 Live 4-KPI Benchmark Runner -> docs/benchmarks/stg_kpi_report.json."""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

import psycopg

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.api.e2e_wiring import make_superset_sql_resolver
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
from backend.decision_engine.spec_generator import generate_guarded_dashboard_spec
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import publish_dashboard_to_superset
from backend.superset_adapter.templates.feature_store import build_and_publish_feature_store_dashboard
from backend.superset_adapter.templates.model_prod import build_and_publish_model_prod_dashboards
from backend.superset_adapter.webhook_sync import normalize_superset_columns
from backend.verifier.verify_input import verify_and_profile_curated_view
from scripts.kpi_evaluator import (
    evaluate_kpi1_tech_dashboards,
    evaluate_kpi2_business_reduction,
    evaluate_viseval_single_prompt,
    summarize_kpi3_viseval,
    summarize_kpi4_tc_results,
)

DEFAULT_PROMPTS_PATH = REPO_ROOT / "docs" / "benchmarks" / "prompts_25_vi.json"
DEFAULT_BASELINE_PATH = REPO_ROOT / "docs" / "benchmarks" / "manual_baseline_w2.json"
DEFAULT_EVIDENCE_PATH = REPO_ROOT / ".agent" / "e2e_artifacts" / "tc_evidence.json"
DEFAULT_REPORT_PATH = REPO_ROOT / "docs" / "benchmarks" / "stg_kpi_report.json"


def _cleanup_pub(client: SupersetClient, pub: dict[str, Any] | None) -> None:
    if not pub:
        return
    try:
        if pub.get("dashboard_pk"):
            client.delete_dashboard(int(pub["dashboard_pk"]))
    except Exception:
        pass
    for ch in pub.get("charts") or []:
        try:
            if ch.get("superset_chart_id"):
                client.delete_chart(int(ch["superset_chart_id"]))
        except Exception:
            pass


def _ro_dsn() -> str:
    direct = os.environ.get("EMLP_RO_BI_DSN", "").strip()
    if direct:
        return direct
    pw = os.environ.get("EMLP_RO_BI_PASSWORD", "").strip()
    if not pw:
        raise RuntimeError("Set EMLP_RO_BI_DSN or EMLP_RO_BI_PASSWORD")
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PG_HOST", "127.0.0.1"),
        port=int(os.environ.get("PG_HOST_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "emlp_analytics"),
        user="emlp_ro_bi",
        password=pw,
    )


def _superset_client() -> tuple[SupersetClient, str, str]:
    stg_url = os.environ.get("EMLP_STG_SUPERSET_URL", "").strip().rstrip("/")
    if stg_url:
        base_url = stg_url
        scope = "[STG_E2E_LIVE]"
        app_origin = os.environ.get("EMLP_STG_BASE_URL", "https://app.emlp.example.com").strip().rstrip("/")
    else:
        base_url = os.environ.get("SUPERSET_BASE_URL", "http://127.0.0.1:8088").strip().rstrip("/")
        scope = "[DOCKER_DEV_LIVE]"
        app_origin = os.environ.get("EMLP_APP_ORIGIN", "https://127.0.0.1:18443").split(",")[0].strip().rstrip("/")
    pw = os.environ.get("SUPERSET_ADMIN_PASSWORD", "").strip()
    if not pw:
        raise RuntimeError("Set SUPERSET_ADMIN_PASSWORD")
    client = SupersetClient(base_url, timeout=30.0)
    client.login(os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"), pw)
    return client, scope, app_origin


def run_benchmark(
    *,
    prompts_path: Path = DEFAULT_PROMPTS_PATH,
    baseline_path: Path = DEFAULT_BASELINE_PATH,
    evidence_path: Path = DEFAULT_EVIDENCE_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, Any]:
    dsn = _ro_dsn()
    client, scope, app_origin = _superset_client()
    llm_provider = os.environ.get("LLM_PROVIDER", "mock_deterministic").strip() or "mock_deterministic"
    llm_client = DashboardLLMClient(provider=llm_provider)
    sql_resolver = make_superset_sql_resolver(client)
    ts_tag = int(time.time())

    fs_pub: dict[str, Any] | None = None
    mp_pub: dict[str, Any] | None = None
    biz_pub: dict[str, Any] | None = None
    try:
        # KPI 1: Auto-build both Tech Dashboards (Feature Store + Model Prod Predictions & Drift)
        t1 = time.monotonic()
        fs_pub = build_and_publish_feature_store_dashboard(
            client, allowed_domains=[app_origin], slug_override=f"kpi1-fs-{ts_tag}"
        )
        mp_pub = build_and_publish_model_prod_dashboards(
            client, allowed_domains=[app_origin], slug_prefix=f"kpi1-mp-{ts_tag}"
        )
        kpi1 = evaluate_kpi1_tech_dashboards(time.monotonic() - t1, execution_scope=scope)

        # KPI 2: Measure E2E Business KPIs creation time vs honest manual_baseline_w2.json
        t2 = time.monotonic()
        base_profile = verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            dsn=dsn,
            output_intent={
                "dashboard_layer": "business_kpis",
                "business_goal": "Theo dõi doanh thu ròng theo ngày và tỷ trọng 5 khu vực kèm product_sku",
                "target_kpis": ["net_revenue_vnd"],
                "time_column": "order_date",
            },
        )
        gen2 = generate_guarded_dashboard_spec(base_profile, llm_client=llm_client, sql_resolver=sql_resolver, dsn=dsn)
        cards = {str(c["name"]): int(c["distinct_count"]) for c in base_profile["columns"]}
        revalidate_approved_spec_gates_1_to_4(
            dashboard_spec=gen2["dashboard_spec"],
            column_cardinalities=cards,
            compiled_sqls=None,
            allowed_tables=ALLOWED_CURATED_VIEWS,
            data_profile=gen2["data_profile"],
            sql_resolver=sql_resolver,
            dsn=dsn,
        )
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        col_snap, _ = normalize_superset_columns(client.get_dataset(ds_pk))
        biz_pub = publish_dashboard_to_superset(
            client,
            gen2["dashboard_spec"],
            column_snapshot=col_snap,
            allowed_domains=[app_origin],
            slug_override=f"kpi2-biz-{ts_tag}",
        )
        baseline_doc = json.loads(baseline_path.read_text(encoding="utf-8"))
        kpi2 = evaluate_kpi2_business_reduction(time.monotonic() - t2, baseline_doc, execution_scope=scope)

        # KPI 3: Run all 25 prompts through spec_generator + Superset result_type='query' + Gate 2 + Gate 3
        prompts_doc = json.loads(prompts_path.read_text(encoding="utf-8"))
        outcomes: list[dict[str, Any]] = []
        for item in prompts_doc["prompts"]:
            p_profile = copy.deepcopy(base_profile)
            p_profile["output_intent"] = {
                "dashboard_layer": "business_kpis",
                "business_goal": str(item["business_goal"]),
                "target_kpis": list(item["target_kpis"]),
                "time_column": item.get("time_column"),
                "pii_scan_status": "passed_clean",
            }
            try:
                res = generate_guarded_dashboard_spec(
                    p_profile,
                    llm_client=DashboardLLMClient(provider=llm_provider),
                    sql_resolver=sql_resolver,
                    dsn=dsn,
                    pii_policy="redact",
                )
                outcomes.append(
                    evaluate_viseval_single_prompt(item, gen_result=res, column_cardinalities=cards)
                )
            except Exception as exc:
                outcomes.append(
                    evaluate_viseval_single_prompt(
                        item, gen_result=None, generation_error=f"{type(exc).__name__}: {exc}", column_cardinalities=cards
                    )
                )
        kpi3 = summarize_kpi3_viseval(
            outcomes,
            llm_provider=llm_provider,
            execution_scope=scope,
            target_pass_rate_pct=float(prompts_doc.get("kpi_target_pass_rate_pct", 95.0)),
        )

        # KPI 4: Aggregate TC01-TC10 real execution evidence
        ev_doc = json.loads(evidence_path.read_text(encoding="utf-8")) if evidence_path.is_file() else None
        kpi4 = summarize_kpi4_tc_results(ev_doc)

        report = {
            "schema_version": "1.0.0",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "execution_scope": scope,
            "llm_provider": llm_provider,
            "prompts_source": "docs/benchmarks/prompts_25_vi.json",
            "manual_baseline_source": "docs/benchmarks/manual_baseline_w2.json",
            "kpi1_tech_dashboards_auto_build": kpi1,
            "kpi2_business_kpis_time_reduction": kpi2,
            "kpi3_chart_pass_rate_viseval": kpi3,
            "kpi4_edge_cases_tc01_tc10": kpi4,
        }
        report_path.parent.mkdir(parents=True, exist_ok=True)
        # Keep readable structured JSON with compact single-line per-prompt entries (<3500 slice tokens)
        report_text = json.dumps(report, indent=2, ensure_ascii=False)
        compact_prompts = ",\n      ".join(
            json.dumps(item, ensure_ascii=False, separators=(",", ":"))
            for item in report["kpi3_chart_pass_rate_viseval"]["per_prompt_results"]
        )
        old_block = json.dumps(report["kpi3_chart_pass_rate_viseval"]["per_prompt_results"], indent=2, ensure_ascii=False)
        indented_old = "\n".join(("    " + ln if idx > 0 else ln) for idx, ln in enumerate(old_block.splitlines()))
        report_text = report_text.replace(indented_old, f"[\n      {compact_prompts}\n    ]", 1)
        report_path.write_text(report_text + "\n", encoding="utf-8", newline="\n")
        return report
    finally:
        _cleanup_pub(client, biz_pub)
        _cleanup_pub(client, fs_pub)
        if mp_pub is not None:
            _cleanup_pub(client, mp_pub.get("predictions"))
            _cleanup_pub(client, mp_pub.get("drift"))
        client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run EMLP-P05 4-KPI benchmark and export stg_kpi_report.json.")
    parser.add_argument("--prompts", type=Path, default=DEFAULT_PROMPTS_PATH)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE_PATH)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_PATH)
    args = parser.parse_args(argv)
    report = run_benchmark(
        prompts_path=args.prompts,
        baseline_path=args.baseline,
        evidence_path=args.evidence,
        report_path=args.output,
    )
    print(json.dumps({
        "execution_scope": report["execution_scope"],
        "llm_provider": report["llm_provider"],
        "kpi1_status": report["kpi1_tech_dashboards_auto_build"]["status"],
        "kpi1_elapsed_seconds": report["kpi1_tech_dashboards_auto_build"]["elapsed_seconds"],
        "kpi2_status": report["kpi2_business_kpis_time_reduction"]["status"],
        "kpi3_verdict": report["kpi3_chart_pass_rate_viseval"]["verdict"],
        "kpi3_pass_rate_pct": report["kpi3_chart_pass_rate_viseval"]["pass_rate_pct"],
        "kpi4_status": report["kpi4_edge_cases_tc01_tc10"]["status"],
        "kpi4_passed_count": report["kpi4_edge_cases_tc01_tc10"]["passed_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
