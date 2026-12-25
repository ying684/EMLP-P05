"""Pydantic request schemas, HTTP 422 helper, and profile resolution for Wizard Steps 1-3."""

from __future__ import annotations

from typing import Any, Callable

from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field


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


def _err_422(
    code: str,
    message: str,
    *,
    gate: int | None = None,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    content: dict[str, Any] = {"status": "error", "error_code": code, "message": message}
    if gate is not None:
        content["gate"] = gate
    if details:
        content["details"] = details
    return JSONResponse(status_code=422, content=content)


def resolve_approve_profile(
    body: WizardApproveRequest,
    profile_resolver: Callable[[str], dict[str, Any]] | None,
) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    """Resolve authoritative DataProfile from server-side resolver or request payload."""
    if profile_resolver is not None:
        spec_ds = str(body.dashboard_spec.get("dataset_id") or "").strip()
        if not spec_ds:
            return None, _err_422("INVALID_DASHBOARD_SPEC", "dashboard_spec.dataset_id is required.")
        return profile_resolver(spec_ds), None
    if body.data_profile is None:
        return None, _err_422("MISSING_DATA_PROFILE", "data_profile is required.")
    return body.data_profile, None


__all__ = [
    "OutputIntentPayload",
    "WizardApproveRequest",
    "WizardIntentRequest",
    "WizardProfileRequest",
    "_err_422",
    "resolve_approve_profile",
]
