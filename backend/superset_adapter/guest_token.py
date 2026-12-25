"""Superset 6.1.0 Guest Token RLS Service & Runtime Validation (non-empty username, tenant allowlist)."""

from __future__ import annotations

import re
from typing import Any

from backend.superset_adapter.chart_builder import SAFE_VIZ_TYPES
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.publish_spec import (
    MAX_GUEST_TOKEN_TTL_SECONDS,
    MIN_GUEST_TOKEN_TTL_SECONDS,
    REQUIRED_GUEST_ROLE,
    UUID_PATTERN,
    build_embed_csp_headers,
    build_embed_publish_spec,
    validate_embed_publish_spec,
)

SUPPORTED_EMBED_VIZ_COUNT = len(SAFE_VIZ_TYPES)
JINJA_TOKEN_PATTERN = re.compile(r"\{\{|\}\}|\{%|%\}|\{#|#\}")
TENANT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
USER_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")
IDENT_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")

__all__ = [
    "MAX_GUEST_TOKEN_TTL_SECONDS",
    "MIN_GUEST_TOKEN_TTL_SECONDS",
    "REQUIRED_GUEST_ROLE",
    "SUPPORTED_EMBED_VIZ_COUNT",
    "build_embed_csp_headers",
    "build_embed_publish_spec",
    "build_guest_token_request_payload",
    "mint_superset_guest_token",
    "request_superset_guest_token",
    "validate_embed_publish_spec",
    "validate_tenant_id",
    "validate_user_id",
]


def validate_tenant_id(tenant_id: str) -> str:
    """Validate server-derived tenant_id strictly against ^[a-zA-Z0-9_-]{1,64}$."""
    clean = tenant_id.strip() if isinstance(tenant_id, str) else ""
    if not TENANT_ID_PATTERN.match(clean):
        raise ValueError(f"Invalid tenant_id format: {tenant_id!r}")
    return clean


def validate_user_id(user_id: str) -> str:
    """Validate server-derived user_id against ^[a-zA-Z0-9_.-]{1,64}$."""
    clean = user_id.strip() if isinstance(user_id, str) else ""
    if not USER_ID_PATTERN.match(clean):
        raise ValueError(f"Invalid user_id format: {user_id!r}")
    return clean


def build_guest_token_request_payload(
    *,
    tenant_id: str,
    user_id: str,
    embedded_uuid: str,
    dataset_pk: int,
    rls_tenant_column: str = "tenant_id",
) -> dict[str, Any]:
    """Build hardened Superset 6.1.0 POST /api/v1/security/guest_token/ payload from server session."""
    safe_tenant = validate_tenant_id(tenant_id)
    safe_user = validate_user_id(user_id)
    if not UUID_PATTERN.match(embedded_uuid):
        raise ValueError(f"embedded_uuid must be a valid UUID: {embedded_uuid!r}")
    if not isinstance(dataset_pk, int) or isinstance(dataset_pk, bool) or dataset_pk < 1:
        raise ValueError("dataset_pk must be a positive integer")
    if not IDENT_PATTERN.match(rls_tenant_column):
        raise ValueError(f"Invalid rls_tenant_column: {rls_tenant_column!r}")
    return {
        "user": {"username": f"emlp_t{safe_tenant}_u{safe_user}", "first_name": "EMLP", "last_name": "EmbeddedGuest"},
        "resources": [{"type": "dashboard", "id": embedded_uuid}],
        "rls": [{"dataset": int(dataset_pk), "clause": f"{rls_tenant_column} = '{safe_tenant}'"}],
    }


def request_superset_guest_token(
    client: SupersetClient,
    *,
    tenant_id: str,
    user_id: str,
    embedded_uuid: str,
    dataset_pk: int,
    rls_tenant_column: str = "tenant_id",
) -> dict[str, Any]:
    """Mint a real tenant-scoped Superset 6.1.0 Guest Token with mandatory non-empty username and RLS."""
    payload = build_guest_token_request_payload(
        tenant_id=tenant_id, user_id=user_id, embedded_uuid=embedded_uuid,
        dataset_pk=dataset_pk, rls_tenant_column=rls_tenant_column,
    )
    resp = client.issue_guest_token(user=payload["user"], resources=payload["resources"], rls=payload["rls"])
    token = resp.get("token")
    if not isinstance(token, str) or not token.strip():
        raise RuntimeError("Superset guest_token response missing non-empty 'token'")
    return {
        "token": token,
        "guest_username": payload["user"]["username"],
        "embedded_uuid": embedded_uuid,
        "dataset_pk": int(dataset_pk),
        "guest_role": REQUIRED_GUEST_ROLE,
        "rls_enforced": True,
    }


def mint_superset_guest_token(
    embedded_uuid: str,
    superset_domain: str,
    guest_username: str,
    rls_clauses: list[dict[str, object]],
    ttl_seconds: int = 300,
    guest_role: str = REQUIRED_GUEST_ROLE,
) -> dict[str, object]:
    """Validate embedded guest token contract constraints for Superset >= 6.0.0 (6.1.0)."""
    if not guest_username or not guest_username.strip():
        raise ValueError("guest_username must be non-empty to prevent Superset 5.0/6.x RLS bypass")
    if not superset_domain.startswith("https://"):
        raise ValueError("superset_domain must use HTTPS (same-root for Safari ITP)")
    if guest_role != REQUIRED_GUEST_ROLE:
        raise PermissionError(f"Guest role must be '{REQUIRED_GUEST_ROLE}', got {guest_role!r}")
    if not (MIN_GUEST_TOKEN_TTL_SECONDS <= ttl_seconds <= MAX_GUEST_TOKEN_TTL_SECONDS):
        raise ValueError(
            f"guest_token_ttl_seconds must be within {MIN_GUEST_TOKEN_TTL_SECONDS}..{MAX_GUEST_TOKEN_TTL_SECONDS}"
        )
    if not rls_clauses:
        raise ValueError("At least one server-side RLS clause is required")

    for idx, rule in enumerate(rls_clauses):
        clause = rule.get("clause")
        if not isinstance(clause, str) or not clause.strip():
            raise ValueError(f"rls_clauses[{idx}] must contain a non-empty 'clause'")
        if ";" in clause or JINJA_TOKEN_PATTERN.search(clause):
            raise ValueError(f"rls_clauses[{idx}] contains forbidden SQL/Jinja tokens")
        if "dataset" in rule and (not isinstance(rule["dataset"], int) or isinstance(rule["dataset"], bool)):
            raise ValueError(f"rls_clauses[{idx}]['dataset'] must be an integer dataset ID")

    return {
        "embedded_uuid": embedded_uuid,
        "superset_domain": superset_domain.rstrip("/"),
        "guest_token_ttl_seconds": ttl_seconds,
        "rls_enforced": True,
        "guest_username": guest_username.strip(),
        "guest_role": REQUIRED_GUEST_ROLE,
        "rls_clause_count": len(rls_clauses),
    }
