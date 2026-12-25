"""FastAPI Wizard Steps 1-3 API routes (/profile, /intent, /approve with anti-TOCTOU gate)."""

from __future__ import annotations

import os
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from backend.api.wizard_schemas import (
    OutputIntentPayload,
    WizardApproveRequest,
    WizardIntentRequest,
    WizardProfileRequest,
    _err_422,
    resolve_approve_profile,
)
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

__all__ = [
    "OutputIntentPayload",
    "WizardApproveRequest",
    "WizardIntentRequest",
    "WizardProfileRequest",
    "_err_422",
    "create_wizard_app",
    "create_wizard_router",
]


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
        try:
            profile = active_profiler(
                dataset_id=body.dataset_id, output_intent=body.output_intent.model_dump(),
                dsn=db_dsn or os.environ.get("EMLP_RO_BI_DSN"), connection_factory=connection_factory,
                min_row_count=body.min_row_count, sla_hours=body.sla_hours,
                app_timeout_seconds=body.app_timeout_seconds,
                expected_numeric_columns=tuple(body.expected_numeric_columns),
                pii_policy=body.pii_policy, pii_engine=body.pii_engine,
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
        return JSONResponse(status_code=200, content={
            "status": "ok", "data_profile": profile,
            "freshness_warning": bool(profile["freshness"]["is_stale"]),
            "pii_scan_status": profile["output_intent"]["pii_scan_status"],
        })

    @router.post("/intent")
    def wizard_step2_intent(body: WizardIntentRequest) -> JSONResponse:
        try:
            cleaned, detected = scan_and_redact_outbound_payload(
                {"output_intent": body.output_intent.model_dump()}, policy=body.pii_policy, engine=body.pii_engine,
            )
            intent_dict = cleaned["output_intent"]
            validated = validate_output_intent(intent_dict)
            validated_profile, profile_pii_types = None, []
            if body.data_profile is not None:
                cleaned_profile, profile_pii_types = scan_and_redact_outbound_payload(
                    body.data_profile, policy=body.pii_policy, engine=body.pii_engine,
                )
                validated_profile = validate_data_profile_v110(cleaned_profile)
            plan = map_intent_to_layout(
                validated, data_profile=validated_profile,
                prefer_executive_2x2=body.prefer_executive_2x2, force_table_focus=body.force_table_focus,
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "Outbound PII detected and blocked by policy.", details={"detected_types": err.detected_types})
        except GuardrailError as err:
            return _err_422(err.code, err.message, gate=err.gate, details=err.details)
        except ValueError as err:
            return _err_422("INVALID_OUTPUT_INTENT", str(err))
        return JSONResponse(status_code=200, content={
            "status": "ok", "output_intent": intent_dict,
            "redacted_pii_types": sorted(set(detected) | set(profile_pii_types)), "layout_plan": plan.to_dict(),
        })

    @router.post("/approve")
    def wizard_step3_approve(body: WizardApproveRequest, request: Request) -> JSONResponse:
        if "tenant_id" in request.query_params:
            return _err_422("CLIENT_TENANT_FORBIDDEN", "Client-supplied tenant_id is forbidden.")
        if query_sql_fn is not None and body.compiled_sqls is not None:
            return _err_422("CLIENT_SQL_FORBIDDEN", "Client compiled_sqls forbidden when server query_sql_fn is set.")
        try:
            authoritative_profile, err_resp = resolve_approve_profile(body, profile_resolver)
            if err_resp is not None or authoritative_profile is None:
                return err_resp or _err_422("MISSING_DATA_PROFILE", "data_profile is required.")
            cleaned_profile, _ = scan_and_redact_outbound_payload(authoritative_profile, policy=body.pii_policy or "block")
            validated_profile = validate_data_profile_v110(cleaned_profile)
            cardinalities = {str(c["name"]): int(c["distinct_count"]) for c in validated_profile.get("columns", [])}
            reval = revalidate_approved_spec_gates_1_to_4(
                dashboard_spec=body.dashboard_spec, column_cardinalities=cardinalities,
                compiled_sqls=None if query_sql_fn is not None else body.compiled_sqls,
                allowed_tables=ALLOWED_CURATED_VIEWS, connection_role="emlp_ro_bi",
                data_profile=validated_profile, sql_resolver=query_sql_fn,
                dsn=db_dsn or os.environ.get("EMLP_RO_BI_DSN"), connection_factory=connection_factory,
                max_total_cost=body.max_total_cost, app_timeout_seconds=body.app_timeout_seconds,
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


def create_wizard_app(**kwargs: Any) -> FastAPI:
    """Create standalone FastAPI application exposing Wizard Steps 1-3 endpoints."""
    app = FastAPI(title="EMLP-P05 Wizard Steps 1-3 API", version="1.1.0")
    app.include_router(create_wizard_router(**kwargs))
    return app
