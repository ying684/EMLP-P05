"""FastAPI Schema Drift Webhook Route (/api/v1/webhooks/schema-drift) protected by HMAC-SHA256."""

from __future__ import annotations

import json
import os
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.api.drift_workflow import run_schema_drift_workflow
from backend.api.state_store import WizardStateStore
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS
from backend.superset_adapter.client import SupersetAPIError, SupersetClient
from backend.superset_adapter.drift_columns import (
    WEBHOOK_SIGNATURE_HEADER,
    verify_webhook_hmac_signature,
)

__all__ = ["create_webhook_app", "create_webhook_router", "run_schema_drift_workflow"]


class SchemaDriftWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str | None = Field(default=None, min_length=1, max_length=64)
    dataset_pk: int | None = Field(default=None, ge=1)
    embedded_uuid: str | None = Field(default=None, min_length=36, max_length=36)
    trigger_source: str = Field(default="webhook", min_length=1, max_length=64)


def create_webhook_router(
    *,
    state_store: WizardStateStore,
    superset_client: SupersetClient | None = None,
    hmac_secret: str | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    allowed_domains: list[str] | None = None,
    publish_fn: Callable[..., dict[str, Any]] | None = None,
) -> APIRouter:
    """Create FastAPI router exposing POST /api/v1/webhooks/schema-drift protected by HMAC-SHA256."""
    router = APIRouter(prefix="/api/v1/webhooks", tags=["webhooks"])

    @router.post("/schema-drift")
    async def handle_schema_drift_webhook(request: Request) -> JSONResponse:
        raw_body = await request.body()
        secret = hmac_secret if hmac_secret is not None else os.environ.get("EMLP_WEBHOOK_HMAC_SECRET", "")
        if not verify_webhook_hmac_signature(raw_body, request.headers.get(WEBHOOK_SIGNATURE_HEADER), secret):
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error_code": "INVALID_WEBHOOK_SIGNATURE", "message": "Missing or invalid X-EMLP-Signature HMAC-SHA256 digest."},
            )
        try:
            payload = SchemaDriftWebhookPayload.model_validate(json.loads(raw_body.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse(status_code=422, content={"status": "error", "error_code": "INVALID_WEBHOOK_PAYLOAD", "message": str(exc)})

        if not any((payload.dataset_id, payload.dataset_pk, payload.embedded_uuid)):
            return JSONResponse(status_code=422, content={"status": "error", "error_code": "MISSING_DATASET_IDENTIFIER", "message": "Provide dataset_id, dataset_pk, or embedded_uuid."})
        if superset_client is None:
            return JSONResponse(status_code=503, content={"status": "error", "error_code": "SUPERSET_CLIENT_UNAVAILABLE", "message": "SupersetClient not configured."})

        try:
            result = run_schema_drift_workflow(
                state_store=state_store,
                superset_client=superset_client,
                dataset_id=payload.dataset_id,
                dataset_pk=payload.dataset_pk,
                embedded_uuid=payload.embedded_uuid,
                allowed_views=allowed_views,
                allowed_domains=allowed_domains,
                publish_fn=publish_fn,
            )
        except LookupError as exc:
            return JSONResponse(status_code=404, content={"status": "error", "error_code": "DASHBOARD_RECORD_NOT_FOUND", "message": str(exc)})
        except SupersetAPIError as exc:
            return JSONResponse(status_code=502, content={"status": "error", "error_code": "SUPERSET_REFRESH_ERROR", "message": str(exc)})
        except ValueError as exc:
            return JSONResponse(status_code=422, content={"status": "error", "error_code": "DRIFT_SYNC_ERROR", "message": str(exc)})
        return JSONResponse(status_code=409 if result.get("rls_blocked") else 200, content=result)

    return router


def create_webhook_app(
    *,
    state_store: WizardStateStore,
    superset_client: SupersetClient | None = None,
    hmac_secret: str | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    allowed_domains: list[str] | None = None,
    publish_fn: Callable[..., dict[str, Any]] | None = None,
) -> FastAPI:
    app = FastAPI(title="EMLP-P05 Schema Drift Webhook API", version="1.1.0")
    app.include_router(
        create_webhook_router(
            state_store=state_store,
            superset_client=superset_client,
            hmac_secret=hmac_secret,
            allowed_views=allowed_views,
            allowed_domains=allowed_domains,
            publish_fn=publish_fn,
        )
    )
    return app
