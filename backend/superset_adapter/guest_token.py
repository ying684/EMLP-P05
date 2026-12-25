"""Superset 6.1.0 Embed Publish Spec (Contract 3), Guest Token RLS & CSP builder."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

from backend.superset_adapter.compiler import (
    SAFE_VIZ_TYPES,
    compute_schema_snapshot_hash,
    compute_spec_digest,
)

REQUIRED_GUEST_ROLE = "EMLP_EMBEDDED_GUEST"
MIN_GUEST_TOKEN_TTL_SECONDS = 60
MAX_GUEST_TOKEN_TTL_SECONDS = 300
SUPPORTED_EMBED_VIZ_COUNT = len(SAFE_VIZ_TYPES)
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
HTTPS_DOMAIN_PATTERN = re.compile(r"^https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?$")
JINJA_TOKEN_PATTERN = re.compile(r"\{\{|\}\}|\{%|%\}|\{#|#\}")


def build_embed_publish_spec(
    *,
    dashboard_id: int,
    dashboard_slug: str,
    dashboard_layer: str,
    embedded_uuid: str,
    dataset_pk: int,
    dataset_id: str,
    rls_tenant_column: str,
    allowed_domains: list[str],
    approved_spec: dict[str, Any],
    column_snapshot: list[dict[str, str]],
    token_ttl_seconds: int = 300,
    guest_role_name: str = REQUIRED_GUEST_ROLE,
    published_at: str | None = None,
) -> dict[str, object]:
    """Build strict Contract 3 (embed_publish_spec.v1.1.0) payload with real SHA-256 hashes."""
    if not isinstance(dashboard_id, int) or isinstance(dashboard_id, bool) or dashboard_id < 1:
        raise ValueError("dashboard_id must be a positive integer")
    if not isinstance(dataset_pk, int) or isinstance(dataset_pk, bool) or dataset_pk < 1:
        raise ValueError("dataset_pk must be a positive integer")
    if not UUID_PATTERN.match(embedded_uuid):
        raise ValueError(f"embedded_uuid must be a valid UUID: {embedded_uuid!r}")
    if guest_role_name != REQUIRED_GUEST_ROLE:
        raise PermissionError(
            f"guest_role_name must be '{REQUIRED_GUEST_ROLE}', got {guest_role_name!r}"
        )
    if not (MIN_GUEST_TOKEN_TTL_SECONDS <= token_ttl_seconds <= MAX_GUEST_TOKEN_TTL_SECONDS):
        raise ValueError(
            f"token_ttl_seconds must be within {MIN_GUEST_TOKEN_TTL_SECONDS}..{MAX_GUEST_TOKEN_TTL_SECONDS}"
        )
    if not allowed_domains:
        raise ValueError("allowed_domains must be a non-empty list of HTTPS origins")
    for domain in allowed_domains:
        if not HTTPS_DOMAIN_PATTERN.match(domain) or "*" in domain:
            raise ValueError(f"Unsafe allowed_domains entry: {domain!r}")
    if not column_snapshot:
        raise ValueError("column_snapshot must be non-empty")

    ts = published_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema_version": "1.1.0",
        "dashboard_id": dashboard_id,
        "dashboard_slug": dashboard_slug,
        "dashboard_layer": dashboard_layer,
        "embedded_uuid": embedded_uuid,
        "dataset_pk": dataset_pk,
        "dataset_id": dataset_id,
        "rls_tenant_column": rls_tenant_column,
        "allowed_domains": list(allowed_domains),
        "guest_role_name": REQUIRED_GUEST_ROLE,
        "token_ttl_seconds": token_ttl_seconds,
        "approved_spec_hash": compute_spec_digest(approved_spec),
        "schema_snapshot_hash": compute_schema_snapshot_hash(column_snapshot),
        "column_snapshot": list(column_snapshot),
        "published_at": ts,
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
        raise ValueError(
            "guest_username must be non-empty to prevent Superset 5.0/6.x RLS bypass"
        )
    if not superset_domain.startswith("https://"):
        raise ValueError("superset_domain must use HTTPS (same-root for Safari ITP)")
    if guest_role != REQUIRED_GUEST_ROLE:
        raise PermissionError(
            f"Guest role must be '{REQUIRED_GUEST_ROLE}', got {guest_role!r}"
        )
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
        if "dataset" in rule and (
            not isinstance(rule["dataset"], int) or isinstance(rule["dataset"], bool)
        ):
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


def build_embed_csp_headers(allowed_frame_ancestors: tuple[str, ...]) -> dict[str, str]:
    """Build narrow Talisman CSP frame-ancestors header for HTTPS host origins."""
    if not allowed_frame_ancestors:
        raise ValueError("At least one HTTPS frame-ancestors origin is required")
    for origin in allowed_frame_ancestors:
        if not origin.startswith("https://") or "*" in origin:
            raise ValueError(f"Unsafe frame-ancestors origin: {origin!r}")
    ancestors = " ".join(allowed_frame_ancestors)
    return {
        "Content-Security-Policy": f"frame-ancestors {ancestors};",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    }
