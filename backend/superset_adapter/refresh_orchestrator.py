"""Dual-Mode Lifecycle Orchestrator: onboarding vs incremental_auto_refresh (0 LLM calls on refresh)."""

from __future__ import annotations

from typing import Any, Callable

from backend.api.drift_workflow import run_schema_drift_workflow
from backend.api.state_store import WizardStateStore
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.decision_engine.spec_generator import generate_guarded_dashboard_spec
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.position_grid import compute_spec_digest
from backend.superset_adapter.templates.feature_store import FEATURE_STORE_VIEW, build_and_publish_feature_store_dashboard
from backend.superset_adapter.templates.model_prod import MODEL_DRIFT_VIEW, MODEL_PREDICTIONS_VIEW, build_and_publish_model_prod_dashboards
from backend.verifier.verify_input import verify_and_profile_curated_view

TECH_CURATED_VIEWS: tuple[str, ...] = (FEATURE_STORE_VIEW, MODEL_PREDICTIONS_VIEW, MODEL_DRIFT_VIEW)
BUSINESS_DEFAULT_VIEW = "v_biz_orders_daily_no_pii"


def run_onboarding(
    *,
    superset_client: SupersetClient,
    state_store: WizardStateStore,
    business_profile: dict[str, Any] | None = None,
    business_intent: dict[str, Any] | None = None,
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    llm_client: DashboardLLMClient | None = None,
    sql_resolver: Callable[[dict[str, Any]], list[str]] | None = None,
    allowed_domains: list[str] | None = None,
    slug_prefix: str | None = None,
) -> dict[str, Any]:
    """Mode 1: auto-build 2 Tech Dashboards + generate pending_approval Business KPIs draft."""
    fs_pub = build_and_publish_feature_store_dashboard(superset_client, allowed_domains=allowed_domains, slug_override=f"{slug_prefix}_fs" if slug_prefix else None)
    mp_pub = build_and_publish_model_prod_dashboards(superset_client, allowed_domains=allowed_domains, slug_prefix=f"{slug_prefix}_mp" if slug_prefix else None)
    for pub in (fs_pub, mp_pub["predictions"], mp_pub["drift"]):
        state_store.save_approved_record(approved_spec=pub["dashboard_spec"], publish_spec=pub["publish_spec"])

    profile = dict(business_profile) if business_profile is not None else verify_and_profile_curated_view(
        dataset_id=BUSINESS_DEFAULT_VIEW,
        output_intent=business_intent or {"dashboard_layer": "business_kpis", "business_goal": "Monitor net revenue and order share by region", "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"},
        dsn=dsn, connection_factory=connection_factory,
    )
    active_llm = llm_client or DashboardLLMClient()
    calls_before = active_llm.call_count
    generated = generate_guarded_dashboard_spec(profile, llm_client=active_llm, sql_resolver=sql_resolver, dsn=dsn, connection_factory=connection_factory)
    draft = state_store.save_draft(
        dataset_id=str(generated["data_profile"]["dataset_id"]), dashboard_layer=str(generated["dashboard_spec"]["dashboard_layer"]),
        dashboard_spec=generated["dashboard_spec"], data_profile=generated["data_profile"], gates_report=generated["gates_report"],
        freshness_warning=bool(generated["freshness_warning"]), source_reason="onboarding", status="pending_approval",
    )
    state_store.record_drift_event(
        dataset_id=str(generated["data_profile"]["dataset_id"]), event_type="onboarding",
        details={"tech_dashboards_built": 3, "business_draft_id": draft["draft_id"], "business_draft_status": draft["status"]},
    )
    return {
        "mode": "onboarding", "tech_layers_action": "AUTO_BUILD_TECH_LAYERS", "business_kpis_action": "PROPOSE_DRAFT_FOR_STEP3_APPROVAL",
        "tech_dashboards": {"feature_store": fs_pub, "model_prod": mp_pub}, "business_draft": draft, "llm_call_count": int(active_llm.call_count - calls_before),
    }


def run_incremental_auto_refresh(
    *,
    superset_client: SupersetClient,
    state_store: WizardStateStore,
    business_dataset_id: str = BUSINESS_DEFAULT_VIEW,
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
    llm_client: DashboardLLMClient | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    allowed_domains: list[str] | None = None,
    sla_hours: float = 24.0,
) -> dict[str, Any]:
    """Mode 2: refresh 2 Tech Dashboards; NEVER call LLM (llm_call_count==0) or overwrite Business KPIs."""
    llm_before = llm_client.call_count if llm_client is not None else 0
    tech_refreshed: list[dict[str, Any]] = []
    for tech_view in TECH_CURATED_VIEWS:
        rec = state_store.get_approved_by_dataset(tech_view)
        ds_pk = rec.dataset_pk if rec is not None else int(superset_client.find_dataset(tech_view)["id"])
        superset_client.refresh_dataset(ds_pk)
        tech_refreshed.append({"dataset_id": tech_view, "dataset_pk": ds_pk, "refreshed": True})

    biz_rec = state_store.get_approved_by_dataset(business_dataset_id, dashboard_layer="business_kpis") or state_store.get_approved_by_dataset(business_dataset_id)
    if biz_rec is None:
        raise LookupError(f"No ApprovedDashboardRecord found for Business KPIs dataset {business_dataset_id!r}")
    stored_hash = biz_rec.approved_spec_hash
    if stored_hash != compute_spec_digest(biz_rec.approved_spec):
        raise ValueError(f"approved_spec_hash mismatch for {business_dataset_id!r}")

    stored_prof = state_store.get_data_profile(business_dataset_id)
    st_intent = (stored_prof or {}).get("output_intent") or {
        "dashboard_layer": "business_kpis", "business_goal": f"Freshness check for {business_dataset_id}",
        "target_kpis": [biz_rec.approved_spec["charts"][0]["metrics"][0]["column"]], "time_column": biz_rec.approved_spec["charts"][0].get("time_column"),
    }
    fresh_prof = (profile_fn or verify_and_profile_curated_view)(
        dataset_id=business_dataset_id,
        output_intent={"dashboard_layer": str(st_intent["dashboard_layer"]), "business_goal": str(st_intent["business_goal"]), "target_kpis": list(st_intent["target_kpis"]), "time_column": st_intent.get("time_column")},
        dsn=dsn, connection_factory=connection_factory, sla_hours=sla_hours, allowed_views=allowed_views,
    )
    freshness_warning = bool(fresh_prof["freshness"]["is_stale"])
    state_store.save_data_profile(fresh_prof)
    state_store.update_approved_freshness(biz_rec.embedded_uuid, freshness_warning=freshness_warning)

    drift_res = run_schema_drift_workflow(
        state_store=state_store, superset_client=superset_client, embedded_uuid=biz_rec.embedded_uuid,
        allowed_views=allowed_views, allowed_domains=allowed_domains,
    )
    if llm_client is not None and (llm_client.call_count - llm_before) != 0:
        raise RuntimeError("incremental_auto_refresh violated 0-LLM invariant")

    reloaded = state_store.get_approved_by_uuid(biz_rec.embedded_uuid)
    final_hash = reloaded.approved_spec_hash if reloaded is not None else stored_hash
    breaking = bool(drift_res.get("fallback_triggered", False))
    action = "TRIGGER_FALLBACK_AND_PROPOSE_NEW_DRAFT" if breaking else "REUSE_APPROVED_SPEC"
    state_store.record_drift_event(
        dataset_id=business_dataset_id, dataset_pk=biz_rec.dataset_pk, embedded_uuid=biz_rec.embedded_uuid,
        event_type="incremental_refresh", broken_columns=list(drift_res.get("broken_columns") or []),
        details={"llm_call_count": 0, "approved_spec_hash": final_hash, "freshness_warning": freshness_warning, "business_kpis_action": action},
    )
    return {
        "mode": "incremental_auto_refresh", "tech_layers_action": "AUTO_REFRESH_TECH_LAYERS", "business_kpis_action": action,
        "tech_refreshed": tech_refreshed, "llm_call_count": 0, "approved_spec_hash": final_hash,
        "spec_hash_preserved": final_hash == stored_hash, "dashboard_overwritten": breaking,
        "freshness_warning": freshness_warning, "freshness": fresh_prof["freshness"], "drift_result": drift_res,
    }
