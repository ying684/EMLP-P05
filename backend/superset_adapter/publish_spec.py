"""Contract 3 EmbedPublishSpec v1.1.0 Builder, Validator & Narrow CSP Header Helper."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

from jsonschema import Draft202012Validator

from backend.superset_adapter.position_grid import (
    compute_schema_snapshot_hash,
    compute_spec_digest,
)

REQUIRED_GUEST_ROLE = "EMLP_EMBEDDED_GUEST"
MIN_GUEST_TOKEN_TTL_SECONDS = 60
MAX_GUEST_TOKEN_TTL_SECONDS = 300
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
HTTPS_DOMAIN_PATTERN = re.compile(r"^https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?$")

_C3_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "contracts" / "embed_publish_spec.v1.1.0.schema.json"
)
_C3_VALIDATOR = Draft202012Validator(json.loads(_C3_SCHEMA_PATH.read_text(encoding="utf-8")))


def validate_embed_publish_spec(publish_spec: dict[str, Any]) -> dict[str, Any]:
    """Validate Contract 3 EmbedPublishSpec v1.1.0 using Draft202012Validator."""
    _C3_VALIDATOR.validate(publish_spec)
    return publish_spec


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
        raise PermissionError(f"guest_role_name must be '{REQUIRED_GUEST_ROLE}', got {guest_role_name!r}")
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


def build_embed_csp_headers(allowed_frame_ancestors: tuple[str, ...]) -> dict[str, str]:
    """Build narrow Talisman CSP frame-ancestors header for HTTPS host origins."""
    if not allowed_frame_ancestors:
        raise ValueError("At least one HTTPS frame-ancestors origin is required")
    for origin in allowed_frame_ancestors:
        if not origin.startswith("https://") or "*" in origin:
            raise ValueError(f"Unsafe frame-ancestors origin: {origin!r}")
    return {
        "Content-Security-Policy": f"frame-ancestors {' '.join(allowed_frame_ancestors)};",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    }
