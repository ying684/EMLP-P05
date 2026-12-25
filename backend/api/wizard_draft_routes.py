"""Wizard Draft API (/api/v1/wizard/draft) and create_e2e_app() entry point."""

from __future__ import annotations

import os
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.api.e2e_wiring import compose_e2e_app, make_superset_sql_resolver
from backend.api.state_store import WizardStateStore
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, GuardrailError
from backend.decision_engine.llm_client import DashboardLLMClient
from backend.decision_engine.spec_generator import generate_guarded_dashboard_spec
from backend.superset_adapter.client import SupersetClient
from backend.verifier.pii_redactor import PIIPolicyViolationError

__all__ = ["WizardDraftRequest", "create_e2e_app", "create_wizard_draft_router", "make_superset_sql_resolver"]


class WizardDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str | None = Field(default=None, min_length=1, max_length=64)
    data_profile: dict[str, Any] | None = None
    max_total_cost: float = Field(default=100_000.0, gt=0.0)
    app_timeout_seconds: float = Field(default=10.0, gt=0.0, le=30.0)
    pii_policy: str | None = Field(default=None)
    pii_engine: str | None = Field(default=None)


def _err_422(code: str, message: str, *, gate: int | None = None, details: dict[str, Any] | None = None) -> JSONResponse:
    body: dict[str, Any] = {"status": "error", "error_code": code, "message": message}
    if gate is not None:
        body["gate"] = gate
    if details:
        body["details"] = details
    return JSONResponse(status_code=422, content=body)


def create_wizard_draft_router(
    *,
    state_store: WizardStateStore,
    llm_client: DashboardLLMClient | None = None,
    sql_resolver: Callable[[dict[str, Any]], list[str]] | None = None,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    require_server_profile: bool = False,
) -> APIRouter:
    """Create FastAPI router for POST /api/v1/wizard/draft and GET /api/v1/wizard/drafts/{draft_id}."""
    router = APIRouter(prefix="/api/v1/wizard", tags=["wizard-draft"])

    @router.post("/draft")
    def wizard_generate_draft(body: WizardDraftRequest, request: Request) -> JSONResponse:
        if "tenant_id" in request.query_params:
            return _err_422("CLIENT_TENANT_FORBIDDEN", "Client-supplied tenant_id is forbidden.")
        if require_server_profile and body.data_profile is not None:
            return _err_422("CLIENT_PROFILE_FORBIDDEN", "Client-supplied data_profile is forbidden; use server-side profiled dataset_id.")
        profile = None if require_server_profile else body.data_profile
        if profile is None:
            if not body.dataset_id:
                return _err_422("MISSING_DATA_PROFILE", "Provide data_profile or a profiled dataset_id.")
            profile = state_store.get_data_profile(body.dataset_id)
            if profile is None:
                return _err_422("PROFILE_NOT_FOUND", f"No verified DataProfile stored for {body.dataset_id!r}.")

        try:
            generated = generate_guarded_dashboard_spec(
                profile,
                llm_client=llm_client,
                sql_resolver=sql_resolver,
                dsn=db_dsn or os.environ.get("EMLP_RO_BI_DSN"),
                connection_factory=connection_factory,
                allowed_views=allowed_views,
                max_total_cost=body.max_total_cost,
                app_timeout_seconds=body.app_timeout_seconds,
                pii_policy=body.pii_policy,
                pii_engine=body.pii_engine,
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "Outbound PII blocked by policy.", details={"detected_types": err.detected_types})
        except GuardrailError as err:
            return _err_422(err.code, err.message, gate=err.gate, details=err.details)
        except (ValueError, PermissionError) as err:
            return _err_422("DRAFT_GENERATION_FAILED", str(err))

        draft_rec = state_store.save_draft(
            dataset_id=str(generated["data_profile"]["dataset_id"]),
            dashboard_layer=str(generated["dashboard_spec"]["dashboard_layer"]),
            dashboard_spec=generated["dashboard_spec"],
            data_profile=generated["data_profile"],
            gates_report=generated["gates_report"],
            freshness_warning=bool(generated["freshness_warning"]),
            source_reason="wizard_draft",
            status="pending_approval",
        )
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "draft_id": draft_rec["draft_id"],
                "draft_status": draft_rec["status"],
                "dashboard_spec": generated["dashboard_spec"],
                "grid_layout": generated["grid_layout"],
                "freshness_warning": bool(generated["freshness_warning"]),
                "gates_report": generated["gates_report"],
                "outbound_audit": generated["outbound_audit"],
                "data_profile": generated["data_profile"],
            },
        )

    @router.get("/drafts/{draft_id}")
    def wizard_get_draft(draft_id: str) -> JSONResponse:
        draft = state_store.get_draft(draft_id)
        if draft is None:
            return JSONResponse(status_code=404, content={"status": "error", "error_code": "DRAFT_NOT_FOUND", "message": f"Unknown draft_id: {draft_id!r}"})
        return JSONResponse(status_code=200, content={"status": "ok", "draft": draft})

    return router


def create_e2e_app(
    *,
    state_store: WizardStateStore | None = None,
    superset_client: SupersetClient | None = None,
    llm_client: DashboardLLMClient | None = None,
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
    """Create full E2E FastAPI app wiring wizard, draft, embed & webhook routes via state_store."""
    store = state_store or WizardStateStore()
    active_sql = query_sql_fn or (make_superset_sql_resolver(superset_client) if superset_client is not None else None)
    draft_router = create_wizard_draft_router(
        state_store=store, llm_client=llm_client or DashboardLLMClient(), sql_resolver=active_sql,
        db_dsn=db_dsn, connection_factory=connection_factory, allowed_views=allowed_views,
        require_server_profile=True,
    )
    return compose_e2e_app(
        draft_router=draft_router, state_store=store, superset_client=superset_client, db_dsn=db_dsn,
        connection_factory=connection_factory, session_resolver=session_resolver, hmac_secret=hmac_secret,
        allowed_views=allowed_views, allowed_domains=allowed_domains, profile_fn=profile_fn,
        query_sql_fn=active_sql, publish_fn=publish_fn, issue_token_fn=issue_token_fn, slug_override_fn=slug_override_fn,
    )
