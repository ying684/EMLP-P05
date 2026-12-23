"""Phase 0 stub: Superset embedded guest token minting & CSP header builder."""

from __future__ import annotations

from backend.superset_adapter.compiler import SAFE_VIZ_TYPES

REQUIRED_GUEST_ROLE = "EMLP_EMBEDDED_GUEST"
MAX_GUEST_TOKEN_TTL_SECONDS = 300
SUPPORTED_EMBED_VIZ_COUNT = len(SAFE_VIZ_TYPES)


def mint_superset_guest_token(
    embedded_uuid: str,
    superset_domain: str,
    guest_username: str,
    rls_clauses: list[dict[str, str]],
    ttl_seconds: int = 300,
    guest_role: str = REQUIRED_GUEST_ROLE,
) -> dict[str, object]:
    """Validate embedded guest token contract constraints for Superset >= 5.0/6.0."""
    if not guest_username or not guest_username.strip():
        raise ValueError(
            "guest_username must be non-empty to prevent Superset 5.0 RLS bypass"
        )
    if not superset_domain.startswith("https://"):
        raise ValueError("superset_domain must use HTTPS (same-root for Safari ITP)")
    if guest_role != REQUIRED_GUEST_ROLE:
        raise PermissionError(
            f"Guest role must be '{REQUIRED_GUEST_ROLE}', got {guest_role!r}"
        )
    if not (1 <= ttl_seconds <= MAX_GUEST_TOKEN_TTL_SECONDS):
        raise ValueError(
            f"guest_token_ttl_seconds must be within 1..{MAX_GUEST_TOKEN_TTL_SECONDS}"
        )
    if not rls_clauses:
        raise ValueError("At least one server-side RLS clause is required")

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
