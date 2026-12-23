"""TC08-TC10 Verification Suite: Superset Compiler, Guest Token RLS/CSP, and Drift Sync."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
from jsonschema import Draft202012Validator
import pytest

from backend.superset_adapter.compiler import compile_dashboard_spec, compute_spec_digest
from backend.superset_adapter.guest_token import (
    build_embed_csp_headers,
    mint_superset_guest_token,
)
from backend.superset_adapter.webhook_sync import detect_dashboard_drift

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_json(rel_path: str) -> dict:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def test_tc08_superset_compiler_deterministic_and_safe() -> None:
    """TC08: Compiler emits deterministic digest and rejects unsafe viz_type / sqlExpression."""
    sample = _load_json("contracts/examples/dashboard_spec_sample.json")
    compiled_a = compile_dashboard_spec(sample)
    compiled_b = compile_dashboard_spec(sample)

    assert compiled_a == compiled_b
    assert compiled_a["spec_digest"] == compute_spec_digest(sample)
    assert len(compiled_a["charts"]) == 2

    bad_spec = copy.deepcopy(sample)
    bad_spec["charts"][0]["viz_type"] = "custom_xss_viz"
    with pytest.raises(ValueError, match="Unsafe viz_type"):
        compile_dashboard_spec(bad_spec)


def test_tc09_embedded_response_rls_nonempty_username_ttl_and_csp() -> None:
    """TC09: Enforce non-empty guest_username, TTL <= 300, rls_enforced=True, EMLP_EMBEDDED_GUEST, narrow CSP."""
    schema = _load_json("contracts/embedded_response.schema.json")
    sample = _load_json("contracts/examples/embedded_response_sample.json")
    validator = Draft202012Validator(schema)
    validator.validate(sample)

    minted = mint_superset_guest_token(
        embedded_uuid="3fa85f64-5717-4562-b3fc-2c963f66afa6",
        superset_domain="https://bi.emlp.example.com",
        guest_username="emlp_guest_tenant_01",
        rls_clauses=[{"clause": "tenant_key = 't_01'"}],
        ttl_seconds=300,
    )
    validator.validate(minted)

    # Empty username MUST be rejected (Superset 5.0 RLS bypass mitigation)
    empty_user = copy.deepcopy(sample)
    empty_user["guest_username"] = "   "
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(empty_user)
    with pytest.raises(ValueError, match="guest_username"):
        mint_superset_guest_token(
            embedded_uuid=sample["embedded_uuid"],
            superset_domain=sample["superset_domain"],
            guest_username="   ",
            rls_clauses=[{"clause": "tenant_key = 't_01'"}],
        )

    # TTL > 300 MUST be rejected
    bad_ttl = copy.deepcopy(sample)
    bad_ttl["guest_token_ttl_seconds"] = 301
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_ttl)
    with pytest.raises(ValueError, match="ttl"):
        mint_superset_guest_token(
            embedded_uuid=sample["embedded_uuid"],
            superset_domain=sample["superset_domain"],
            guest_username="guest_01",
            rls_clauses=[{"clause": "tenant_key = 't_01'"}],
            ttl_seconds=301,
        )

    # Gamma role MUST be rejected
    with pytest.raises(PermissionError, match="EMLP_EMBEDDED_GUEST"):
        mint_superset_guest_token(
            embedded_uuid=sample["embedded_uuid"],
            superset_domain=sample["superset_domain"],
            guest_username="guest_01",
            rls_clauses=[{"clause": "tenant_key = 't_01'"}],
            guest_role="Gamma",
        )

    # rls_enforced=False MUST be rejected
    no_rls = copy.deepcopy(sample)
    no_rls["rls_enforced"] = False
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(no_rls)

    # CSP frame-ancestors enforcement
    headers = build_embed_csp_headers(("https://app.emlp.example.com",))
    assert headers["Content-Security-Policy"] == "frame-ancestors https://app.emlp.example.com;"
    with pytest.raises(ValueError, match="Unsafe frame-ancestors"):
        build_embed_csp_headers(("https://*",))


def test_tc10_webhook_drift_detection() -> None:
    """TC10: Detect digest match (SYNCED) vs mismatch (DRIFT_DETECTED)."""
    sample = _load_json("contracts/examples/dashboard_spec_sample.json")
    digest = compute_spec_digest(sample)

    synced = detect_dashboard_drift(sample, digest)
    assert synced["drift_detected"] is False
    assert synced["status"] == "SYNCED"

    drifted = detect_dashboard_drift(sample, "0" * 64)
    assert drifted["drift_detected"] is True
    assert drifted["status"] == "DRIFT_DETECTED"
