"""Server-side E2E Wiring Helpers (Superset SQL resolver, Contract 3 persistence & router composition)."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request

from backend.api.embed_routes import create_embed_router
from backend.api.state_store import WizardStateStore
from backend.api.webhook_routes import create_webhook_router
from backend.api.wizard_routes import create_wizard_router
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
from backend.superset_adapter.chart_builder import build_chart_superset_payloads
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.publisher import publish_dashboard_to_superset
from backend.verifier.verify_input import verify_and_profile_curated_view


def make_superset_sql_resolver(superset_client: SupersetClient) -> Callable[[dict[str, Any]], list[str]]:
    """Build sql_resolver compiling real Superset 6.1.0 SQL via POST /api/v1/chart/data (result_type='query')."""
    pk_cache: dict[str, int] = {}

    def _resolve(dashboard_spec: dict[str, Any]) -> list[str]:
        dataset_id = str(dashboard_spec["dataset_id"])
        if dataset_id not in pk_cache:
            pk_cache[dataset_id] = int(superset_client.find_dataset(dataset_id)["id"])
        ds_pk = pk_cache[dataset_id]
        default_tr = str(dashboard_spec.get("time_range") or "No filter")
        sqls: list[str] = []
        for chart in dashboard_spec.get("charts") or []:
            _, qctx = build_chart_superset_payloads(chart, ds_pk, default_time_range=default_tr)
            sqls.extend(superset_client.query_chart_sql(qctx))
        return sqls

    return _resolve


def compose_e2e_app(
    *,
    draft_router: APIRouter,
    state_store: WizardStateStore,
    superset_client: SupersetClient | None = None,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    session_resolver: Callable[[Request], tuple[str, str]] | None = None,
    hmac_secret: str | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    allowed_domains: list[str] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
    query_sql_fn: Callable[[dict[str, Any]], list[str]] | None = None,
    publish_fn: Callable[..., dict[str, Any]] | None = None,
    issue_token_fn: Callable[..., dict[str, Any]] | None = None,
    slug_override_fn: Callable[[dict[str, Any]], str] | None = None,
) -> FastAPI:
    """Wire wizard_routes, wizard_draft_routes, embed_routes & webhook_routes backed by state_store."""
    base_profiler = profile_fn or verify_and_profile_curated_view

    def _persisting_profile(**kwargs: Any) -> dict[str, Any]:
        if allowed_views != ALLOWED_CURATED_VIEWS and "allowed_views" not in kwargs:
            kwargs["allowed_views"] = allowed_views
        prof = base_profiler(**kwargs)
        state_store.save_data_profile(prof)
        return prof

    def _compile_and_persist(dashboard_spec: dict[str, Any], validated_profile: dict[str, Any]) -> dict[str, Any]:
        col_snapshot = [{"name": str(c["name"]), "dtype": str(c["dtype"])} for c in validated_profile.get("columns", [])]
        rls_col = str(validated_profile.get("rls_tenant_column") or "tenant_id")
        slug_override = slug_override_fn(dashboard_spec) if slug_override_fn is not None else None
        if publish_fn is not None:
            published = publish_fn(
                dashboard_spec, column_snapshot=col_snapshot, allowed_domains=allowed_domains,
                rls_tenant_column=rls_col, slug_override=slug_override,
            )
        else:
            if superset_client is None:
                raise RuntimeError("superset_client or publish_fn is required to publish approved dashboards")
            published = publish_dashboard_to_superset(
                superset_client, dashboard_spec, column_snapshot=col_snapshot, allowed_domains=allowed_domains,
                rls_tenant_column=rls_col, slug_override=slug_override,
            )
        rec = state_store.save_approved_record(
            approved_spec=dashboard_spec, publish_spec=published["publish_spec"], status="active",
            freshness_warning=bool(dashboard_spec.get("freshness_warning", False)),
        )
        state_store.mark_pending_drafts_approved(rec.dataset_id, rec.dashboard_layer)
        return {
            "publish_spec": published["publish_spec"], "dashboard_pk": int(published["dashboard_pk"]),
            "embedded_uuid": str(published["embedded_uuid"]), "dataset_pk": int(published["dataset_pk"]),
            "record_id": rec.record_id, "charts": published.get("charts", []),
        }

    app = FastAPI(title="EMLP-P05 Embedded Auto Dashboard E2E API", version="1.1.0")
    app.state.wizard_state_store = state_store
    app.include_router(
        create_wizard_router(
            db_dsn=db_dsn, connection_factory=connection_factory, profile_fn=_persisting_profile,
            profile_resolver=state_store.get_data_profile_required, query_sql_fn=query_sql_fn, compile_fn=_compile_and_persist,
        )
    )
    app.include_router(draft_router)
    app.include_router(
        create_embed_router(
            superset_client=superset_client, session_resolver=session_resolver,
            publish_resolver=state_store.resolve_publish_binding, issue_token_fn=issue_token_fn,
        )
    )
    app.include_router(
        create_webhook_router(
            state_store=state_store, superset_client=superset_client, hmac_secret=hmac_secret,
            allowed_views=allowed_views, allowed_domains=allowed_domains,
        )
    )
    return app
