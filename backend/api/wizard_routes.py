"""FastAPI Wizard Steps 1-2 API routes (/api/v1/wizard/profile & /api/v1/wizard/intent)."""

from __future__ import annotations

import os
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine.layout_mapper import map_intent_to_layout
from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pii_redactor import PIIPolicyViolationError, scan_and_redact_outbound_payload
from backend.verifier.verify_input import InputVerificationError, verify_and_profile_curated_view


class OutputIntentPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dashboard_layer: str = Field(..., min_length=1, max_length=32)
    business_goal: str = Field(..., min_length=1, max_length=240)
    target_kpis: list[str] = Field(..., min_length=1, max_length=12)
    time_column: str | None = Field(default=None, max_length=64)


class WizardProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(..., min_length=1, max_length=64)
    output_intent: OutputIntentPayload
    min_row_count: int = Field(default=1, ge=1)
    sla_hours: float = Field(default=24.0, gt=0.0)
    app_timeout_seconds: float = Field(default=10.0, gt=0.0, le=30.0)
    expected_numeric_columns: list[str] = Field(default_factory=list)
    pii_policy: str | None = Field(default=None)
    pii_engine: str | None = Field(default=None)


class WizardIntentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output_intent: OutputIntentPayload
    data_profile: dict[str, Any] | None = None
    prefer_executive_2x2: bool = False
    force_table_focus: bool = False
    pii_policy: str | None = Field(default=None)
    pii_engine: str | None = Field(default=None)


def create_wizard_router(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
) -> APIRouter:
    """Create FastAPI router for Wizard Step 1 (/profile) and Step 2 (/intent)."""
    router = APIRouter(prefix="/api/v1/wizard", tags=["wizard"])
    active_profiler = profile_fn or verify_and_profile_curated_view

    @router.post("/profile")
    def wizard_step1_profile(body: WizardProfileRequest, request: Request) -> JSONResponse:
        _ = request
        effective_dsn = db_dsn or os.environ.get("EMLP_RO_BI_DSN")
        intent_dict = body.output_intent.model_dump()
        try:
            profile = active_profiler(
                dataset_id=body.dataset_id,
                output_intent=intent_dict,
                dsn=effective_dsn,
                connection_factory=connection_factory,
                min_row_count=body.min_row_count,
                sla_hours=body.sla_hours,
                app_timeout_seconds=body.app_timeout_seconds,
                expected_numeric_columns=tuple(body.expected_numeric_columns),
                pii_policy=body.pii_policy,
                pii_engine=body.pii_engine,
            )
        except InputVerificationError as err:
            return JSONResponse(
                status_code=err.http_status,
                content={
                    "status": "error",
                    "error_code": err.code,
                    "message": err.message,
                    "details": err.details,
                },
            )
        except PIIPolicyViolationError as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "PII_BLOCKED",
                    "message": "Outbound PII detected and blocked by policy.",
                    "details": {"detected_types": err.detected_types},
                },
            )
        except (ValueError, PermissionError) as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "VALIDATION_ERROR",
                    "message": str(err),
                },
            )

        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "data_profile": profile,
                "freshness_warning": bool(profile["freshness"]["is_stale"]),
                "pii_scan_status": profile["output_intent"]["pii_scan_status"],
            },
        )

    @router.post("/intent")
    def wizard_step2_intent(body: WizardIntentRequest) -> JSONResponse:
        raw_payload = {"output_intent": body.output_intent.model_dump()}
        try:
            cleaned, detected = scan_and_redact_outbound_payload(
                raw_payload,
                policy=body.pii_policy,
                engine=body.pii_engine,
            )
            intent_dict = cleaned["output_intent"]
            validated = validate_output_intent(intent_dict)
            plan = map_intent_to_layout(
                validated,
                data_profile=body.data_profile,
                prefer_executive_2x2=body.prefer_executive_2x2,
                force_table_focus=body.force_table_focus,
            )
        except PIIPolicyViolationError as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "PII_BLOCKED",
                    "message": "Outbound PII detected in OutputIntent and blocked by policy.",
                    "details": {"detected_types": err.detected_types},
                },
            )
        except ValueError as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "INVALID_OUTPUT_INTENT",
                    "message": str(err),
                },
            )

        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "output_intent": intent_dict,
                "redacted_pii_types": detected,
                "layout_plan": plan.to_dict(),
            },
        )

    return router


def create_wizard_app(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
) -> FastAPI:
    """Create standalone FastAPI application exposing Wizard Steps 1-2 endpoints."""
    app = FastAPI(title="EMLP-P05 Wizard Steps 1-2 API", version="1.1.0")
    app.include_router(
        create_wizard_router(
            db_dsn=db_dsn,
            connection_factory=connection_factory,
            profile_fn=profile_fn,
        )
    )
    return app
