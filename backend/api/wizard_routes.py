"""FastAPI Wizard Steps 1-3 API routes (/profile, /intent, /approve with anti-TOCTOU gate)."""

from __future__ import annotations

import os
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    validate_data_profile_v110,
)
from backend.decision_engine.layout_mapper import map_intent_to_layout
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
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


class WizardApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dashboard_spec: dict[str, Any]
    data_profile: dict[str, Any] | None = None
    compiled_sqls: list[str] | None = None
    max_total_cost: float = Field(default=100_000.0, gt=0.0)
    app_timeout_seconds: float = Field(default=10.0, gt=0.0, le=30.0)
    pii_policy: str | None = Field(default=None)


def _err_422(code: str, message: str, *, gate: int | None = None, details: dict[str, Any] | None = None) -> JSONResponse:
    content: dict[str, Any] = {"status": "error", "error_code": code, "message": message}
    if gate is not None:
        content["gate"] = gate
    if details:
        content["details"] = details
    return JSONResponse(status_code=422, content=content)


def create_wizard_router(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
    profile_resolver: Callable[[str], dict[str, Any]] | None = None,
    query_sql_fn: Callable[[dict[str, Any]], list[str]] | None = None,
    compile_fn: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
) -> APIRouter:
    """Create FastAPI router for Wizard Step 1 (/profile), Step 2 (/intent), and Step 3 (/approve)."""
    router = APIRouter(prefix="/api/v1/wizard", tags=["wizard"])
    active_profiler = profile_fn or verify_and_profile_curated_view

    @router.post("/profile")
    def wizard_step1_profile(body: WizardProfileRequest, request: Request) -> JSONResponse:
        _ = request
        effective_dsn = db_dsn or os.environ.get("EMLP_RO_BI_DSN")
        try:
            profile = active_profiler(
                dataset_id=body.dataset_id,
                output_intent=body.output_intent.model_dump(),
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
                content={"status": "error", "error_code": err.code, "message": err.message, "details": err.details},
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "Outbound PII detected and blocked by policy.", details={"detected_types": err.detected_types})
        except (ValueError, PermissionError) as err:
            return _err_422("VALIDATION_ERROR", str(err))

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
        try:
            cleaned, detected = scan_and_redact_outbound_payload(
                {"output_intent": body.output_intent.model_dump()},
                policy=body.pii_policy,
                engine=body.pii_engine,
            )
            intent_dict = cleaned["output_intent"]
            validated = validate_output_intent(intent_dict)

            validated_profile: dict[str, Any] | None = None
            profile_pii_types: list[str] = []
            if body.data_profile is not None:
                cleaned_profile, profile_pii_types = scan_and_redact_outbound_payload(
                    body.data_profile,
                    policy=body.pii_policy,
                    engine=body.pii_engine,
                )
                validated_profile = validate_data_profile_v110(cleaned_profile)

            plan = map_intent_to_layout(
                validated,
                data_profile=validated_profile,
                prefer_executive_2x2=body.prefer_executive_2x2,
                force_table_focus=body.force_table_focus,
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "Outbound PII detected and blocked by policy.", details={"detected_types": err.detected_types})
        except GuardrailError as err:
            return _err_422(err.code, err.message, gate=err.gate, details=err.details)
        except ValueError as err:
            return _err_422("INVALID_OUTPUT_INTENT", str(err))

        all_redacted = sorted(set(detected) | set(profile_pii_types))
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "output_intent": intent_dict,
                "redacted_pii_types": all_redacted,
                "layout_plan": plan.to_dict(),
            },
        )

    @router.post("/approve")
    def wizard_step3_approve(body: WizardApproveRequest, request: Request) -> JSONResponse:
        if "tenant_id" in request.query_params:
            return _err_422("CLIENT_TENANT_FORBIDDEN", "Client-supplied tenant_id is forbidden.")
        if query_sql_fn is not None and body.compiled_sqls is not None:
            return _err_422("CLIENT_SQL_FORBIDDEN", "Client compiled_sqls forbidden when server query_sql_fn is set.")
        effective_dsn = db_dsn or os.environ.get("EMLP_RO_BI_DSN")
        try:
            if profile_resolver is not None:
                spec_ds = str(body.dashboard_spec.get("dataset_id") or "").strip()
                if not spec_ds:
                    return _err_422("INVALID_DASHBOARD_SPEC", "dashboard_spec.dataset_id is required.")
                authoritative_profile = profile_resolver(spec_ds)
            else:
                if body.data_profile is None:
                    return _err_422("MISSING_DATA_PROFILE", "data_profile is required.")
                authoritative_profile = body.data_profile

            cleaned_profile, _ = scan_and_redact_outbound_payload(authoritative_profile, policy=body.pii_policy or "block")
            validated_profile = validate_data_profile_v110(cleaned_profile)
            cardinalities = {str(c["name"]): int(c["distinct_count"]) for c in validated_profile.get("columns", [])}
            reval = revalidate_approved_spec_gates_1_to_4(
                dashboard_spec=body.dashboard_spec,
                column_cardinalities=cardinalities,
                compiled_sqls=None if query_sql_fn is not None else body.compiled_sqls,
                allowed_tables=ALLOWED_CURATED_VIEWS,
                connection_role="emlp_ro_bi",
                data_profile=validated_profile,
                sql_resolver=query_sql_fn,
                dsn=effective_dsn,
                connection_factory=connection_factory,
                max_total_cost=body.max_total_cost,
                app_timeout_seconds=body.app_timeout_seconds,
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "PII detected in data_profile.", details={"detected_types": err.detected_types})
        except GuardrailError as err:
            return _err_422(err.code, err.message, gate=err.gate, details=err.details)
        except (ValueError, PermissionError) as err:
            return _err_422("REVALIDATION_FAILED", str(err))

        compiled = compile_fn(body.dashboard_spec, validated_profile) if compile_fn is not None else None
        return JSONResponse(status_code=200, content={"status": "ok", "revalidation": reval, "compiled": compiled})

    return router


def create_wizard_app(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
    profile_resolver: Callable[[str], dict[str, Any]] | None = None,
    query_sql_fn: Callable[[dict[str, Any]], list[str]] | None = None,
    compile_fn: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
) -> FastAPI:
    """Create standalone FastAPI application exposing Wizard Steps 1-3 endpoints."""
    app = FastAPI(title="EMLP-P05 Wizard Steps 1-3 API", version="1.1.0")
    app.include_router(
        create_wizard_router(
            db_dsn=db_dsn,
            connection_factory=connection_factory,
            profile_fn=profile_fn,
            profile_resolver=profile_resolver,
            query_sql_fn=query_sql_fn,
            compile_fn=compile_fn,
        )
    )
    return app
