"""FastAPI Embedded Guest Token route (/api/v1/embed/guest-token) with server-side tenant & RLS column."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.superset_adapter.client import SupersetAPIError, SupersetClient
from backend.superset_adapter.guest_token import (
    IDENT_PATTERN,
    MAX_GUEST_TOKEN_TTL_SECONDS,
    REQUIRED_GUEST_ROLE,
    request_superset_guest_token,
    validate_tenant_id,
    validate_user_id,
)

FORBIDDEN_CLIENT_QUERY_PARAMS = frozenset({"tenant_id", "user_id", "rls_tenant_column"})


class GuestTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    embedded_uuid: str = Field(..., min_length=36, max_length=36)
    dataset_pk: int | None = Field(default=None, ge=1)


def _default_session_resolver(request: Request) -> tuple[str, str]:
    tenant_id = getattr(request.state, "session_tenant_id", None)
    user_id = getattr(request.state, "session_user_id", None)
    if not tenant_id or not user_id:
        raise PermissionError("Authenticated server-side session is required")
    return str(tenant_id), str(user_id)


def _resolve_publish_binding(
    embedded_uuid: str,
    client_dataset_pk: int | None,
    publish_resolver: Callable[[str], tuple[int, str] | dict[str, Any]] | None,
    default_rls_tenant_column: str,
) -> tuple[int, str]:
    """Resolve (dataset_pk, rls_tenant_column) strictly on the server (never from client)."""
    if publish_resolver is not None:
        binding = publish_resolver(embedded_uuid)
        if isinstance(binding, dict):
            resolved_pk = int(binding["dataset_pk"])
            resolved_col = str(binding.get("rls_tenant_column") or default_rls_tenant_column)
        else:
            resolved_pk, resolved_col = int(binding[0]), str(binding[1])
        if client_dataset_pk is not None and int(client_dataset_pk) != resolved_pk:
            raise ValueError(
                f"Client dataset_pk {client_dataset_pk} does not match server publish spec {resolved_pk}"
            )
    else:
        if client_dataset_pk is None:
            raise ValueError("dataset_pk is required when publish_resolver is not configured")
        resolved_pk = int(client_dataset_pk)
        resolved_col = default_rls_tenant_column

    if not IDENT_PATTERN.match(resolved_col):
        raise ValueError(f"Invalid server rls_tenant_column: {resolved_col!r}")
    return resolved_pk, resolved_col


def create_embed_router(
    *,
    superset_client: SupersetClient | None = None,
    session_resolver: Callable[[Request], tuple[str, str]] | None = None,
    publish_resolver: Callable[[str], tuple[int, str] | dict[str, Any]] | None = None,
    default_rls_tenant_column: str = "tenant_id",
    issue_token_fn: Callable[..., dict[str, Any]] | None = None,
) -> APIRouter:
    """Create FastAPI router for Wizard Step 4 Guest Token minting (never trusts client tenant or RLS column)."""
    if not IDENT_PATTERN.match(default_rls_tenant_column):
        raise ValueError(f"Invalid default_rls_tenant_column: {default_rls_tenant_column!r}")

    router = APIRouter(prefix="/api/v1/embed", tags=["embed"])
    resolve_session = session_resolver or _default_session_resolver

    @router.post("/guest-token")
    def mint_embedded_guest_token(body: GuestTokenRequest, request: Request) -> JSONResponse:
        forbidden_qp = FORBIDDEN_CLIENT_QUERY_PARAMS.intersection(request.query_params.keys())
        if forbidden_qp:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "CLIENT_RLS_PARAM_FORBIDDEN",
                    "message": f"Client-supplied {sorted(forbidden_qp)} is strictly forbidden.",
                },
            )
        try:
            raw_tenant, raw_user = resolve_session(request)
            safe_tenant = validate_tenant_id(raw_tenant)
            safe_user = validate_user_id(raw_user)
        except PermissionError as err:
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error_code": "UNAUTHENTICATED", "message": str(err)},
            )
        except ValueError as err:
            return JSONResponse(
                status_code=422,
                content={"status": "error", "error_code": "INVALID_SESSION_IDENTITY", "message": str(err)},
            )

        try:
            dataset_pk, rls_col = _resolve_publish_binding(
                body.embedded_uuid,
                body.dataset_pk,
                publish_resolver,
                default_rls_tenant_column,
            )
            if issue_token_fn is not None:
                issued = issue_token_fn(
                    tenant_id=safe_tenant,
                    user_id=safe_user,
                    embedded_uuid=body.embedded_uuid,
                    dataset_pk=dataset_pk,
                    rls_tenant_column=rls_col,
                )
            else:
                if superset_client is None:
                    raise RuntimeError("SupersetClient is not configured for guest token service")
                issued = request_superset_guest_token(
                    superset_client,
                    tenant_id=safe_tenant,
                    user_id=safe_user,
                    embedded_uuid=body.embedded_uuid,
                    dataset_pk=dataset_pk,
                    rls_tenant_column=rls_col,
                )
        except (ValueError, LookupError) as err:
            return JSONResponse(
                status_code=422,
                content={"status": "error", "error_code": "INVALID_EMBED_REQUEST", "message": str(err)},
            )
        except SupersetAPIError as err:
            return JSONResponse(
                status_code=502,
                content={"status": "error", "error_code": "SUPERSET_UPSTREAM_ERROR", "message": str(err)},
            )

        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "token": str(issued["token"]),
                "embedded_uuid": body.embedded_uuid,
                "guest_role": REQUIRED_GUEST_ROLE,
                "ttl_seconds": MAX_GUEST_TOKEN_TTL_SECONDS,
                "rls_enforced": True,
            },
        )

    return router


def create_embed_app(
    *,
    superset_client: SupersetClient | None = None,
    session_resolver: Callable[[Request], tuple[str, str]] | None = None,
    publish_resolver: Callable[[str], tuple[int, str] | dict[str, Any]] | None = None,
    default_rls_tenant_column: str = "tenant_id",
    issue_token_fn: Callable[..., dict[str, Any]] | None = None,
) -> FastAPI:
    """Create standalone FastAPI app exposing /api/v1/embed/guest-token."""
    app = FastAPI(title="EMLP-P05 Embedded Guest Token API", version="1.1.0")
    app.include_router(
        create_embed_router(
            superset_client=superset_client,
            session_resolver=session_resolver,
            publish_resolver=publish_resolver,
            default_rls_tenant_column=default_rls_tenant_column,
            issue_token_fn=issue_token_fn,
        )
    )
    return app
