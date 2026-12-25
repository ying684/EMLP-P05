"""TC08-TC10 Verification Suite: Superset 6.1.0 Compiler, Contract 3 EmbedPublishSpec, RLS/CSP & 2-Mode Drift."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
from jsonschema import Draft202012Validator
import pytest

from backend.superset_adapter.compiler import (
    compile_dashboard_spec,
    compute_schema_snapshot_hash,
    compute_spec_digest,
)
from backend.superset_adapter.guest_token import (
    build_embed_csp_headers,
    build_embed_publish_spec,
    mint_superset_guest_token,
)
from backend.superset_adapter.webhook_sync import (
    detect_dashboard_drift,
    evaluate_lifecycle_refresh,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_json(rel_path: str) -> dict:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def test_tc08_superset_compiler_simple_metrics_12col_position_and_template() -> None:
    """TC08: Compiler emits Superset 6.1.0 SIMPLE metrics, 12-col position_json (4+8 and 12), and enforces v1.1.0 rules."""
    template = _load_json("backend/superset_adapter/templates/dashboard_template.json")
    assert template["superset_min_version"] == "6.0.0"
    assert template["recommended_version"] == "6.1.0"
    assert template["global_async_queries"] is False
    assert template["enable_template_processing"] is False
    assert template["enable_javascript_controls"] is False
    assert template["allow_export_data"] is False
    assert template["allow_datasource_samples"] is False
    assert template["pie_max_slices"] == 5
    assert template["group_others_when_limit_reached"] is False
    assert template["table_server_pagination"] is True
    assert template["backend_revalidation_gate"] is True

    sample = _load_json("contracts/examples/dashboard_spec.v1.1.0.example.json")
    compiled_a = compile_dashboard_spec(sample)
    compiled_b = compile_dashboard_spec(sample)

    assert compiled_a == compiled_b
    assert compiled_a["spec_digest"] == compute_spec_digest(sample)
    assert compiled_a["layout_preset"] == "kpi_top_trend_grid"
    assert compiled_a["freshness_warning"] is False

    # Every metric uses structured Superset SIMPLE AdhocMetric (not sqlExpression)
    for chart in compiled_a["charts"]:
        for metric in chart["metrics"]:
            assert metric["expressionType"] == "SIMPLE"
            assert "sqlExpression" not in metric
            assert "column_name" in metric["column"]

    # Deterministic 12-column GRID/ROW/CHART position_json: Row 1 = 4+8, Row 2 = 12
    pos = compiled_a["position_json"]
    assert pos["DASHBOARD_VERSION_KEY"] == "v2"
    assert pos["ROOT_ID"]["children"] == ["GRID_ID"]
    assert pos["GRID_ID"]["children"] == ["ROW-1", "ROW-2"]
    row_widths = [
        sum(pos[cid]["meta"]["width"] for cid in pos[row_id]["children"])
        for row_id in pos["GRID_ID"]["children"]
    ]
    assert row_widths == [12, 12]

    for bad_viz in ("ag-grid-table", "dist_bar", "custom_xss_viz"):
        bad_spec = copy.deepcopy(sample)
        bad_spec["charts"][0]["viz_type"] = bad_viz
        with pytest.raises(ValueError, match="Unsafe viz_type"):
            compile_dashboard_spec(bad_spec)


def test_tc09_embed_publish_spec_v110_rls_nonempty_username_ttl_and_csp() -> None:
    """TC09: Validate Contract 3 v1.1.0 real SHA-256 hashes, HTTPS domains, TTL 60..300s, EMLP_EMBEDDED_GUEST, CSP."""
    c1_example = _load_json("contracts/examples/data_profile.v1.1.0.example.json")
    c2_example = _load_json("contracts/examples/dashboard_spec.v1.1.0.example.json")
    c3_schema = _load_json("contracts/embed_publish_spec.v1.1.0.schema.json")
    c3_example = _load_json("contracts/examples/embed_publish_spec.v1.1.0.example.json")

    validator = Draft202012Validator(c3_schema)
    validator.validate(c3_example)

    # Verify real SHA-256 hashes match Contract 2 and column_snapshot
    assert c3_example["approved_spec_hash"] == compute_spec_digest(c2_example)
    assert c3_example["schema_snapshot_hash"] == compute_schema_snapshot_hash(
        c3_example["column_snapshot"]
    )
    assert c3_example["guest_role_name"] == "EMLP_EMBEDDED_GUEST"
    assert 60 <= c3_example["token_ttl_seconds"] <= 300

    # Programmatic builder matches schema and real hashes
    col_snapshot = [{"name": c["name"], "dtype": c["dtype"]} for c in c1_example["columns"]]
    built = build_embed_publish_spec(
        dashboard_id=101,
        dashboard_slug="biz_orders_30d_overview",
        dashboard_layer="business_kpis",
        embedded_uuid="3fa85f64-5717-4562-b3fc-2c963f66afa6",
        dataset_pk=42,
        dataset_id="v_biz_orders_daily_no_pii",
        rls_tenant_column="tenant_id",
        allowed_domains=["https://app.emlp.example.com"],
        approved_spec=c2_example,
        column_snapshot=col_snapshot,
        token_ttl_seconds=300,
        published_at="2026-12-25T02:05:00Z",
    )
    validator.validate(built)
    assert built == c3_example

    # Negative Contract 3 tests: empty/HTTP allowed_domains, Gamma role, TTL < 60 or > 300
    for mut_key, mut_val in (
        ("allowed_domains", []),
        ("allowed_domains", ["http://insecure.example.com"]),
        ("allowed_domains", ["https://*"]),
        ("guest_role_name", "Gamma"),
        ("token_ttl_seconds", 59),
        ("token_ttl_seconds", 301),
    ):
        bad_c3 = copy.deepcopy(c3_example)
        bad_c3[mut_key] = mut_val
        with pytest.raises(jsonschema.ValidationError):
            validator.validate(bad_c3)

    # Runtime guest token checks
    minted = mint_superset_guest_token(
        embedded_uuid="3fa85f64-5717-4562-b3fc-2c963f66afa6",
        superset_domain="https://bi.emlp.example.com",
        guest_username="emlp_guest_tenant_a",
        rls_clauses=[{"dataset": 42, "clause": "tenant_id = 'tenant_a'"}],
        ttl_seconds=300,
    )
    assert minted["rls_enforced"] is True
    assert minted["guest_role"] == "EMLP_EMBEDDED_GUEST"

    with pytest.raises(ValueError, match="guest_username"):
        mint_superset_guest_token(
            embedded_uuid=c3_example["embedded_uuid"],
            superset_domain="https://bi.emlp.example.com",
            guest_username="   ",
            rls_clauses=[{"dataset": 42, "clause": "tenant_id = 'tenant_a'"}],
        )

    for bad_rls in (
        [{"clause": "   "}],
        [{"dataset": "not_an_int", "clause": "tenant_id = 'tenant_a'"}],
        [{"dataset": 42, "clause": "tenant_id = 'tenant_a'; DROP TABLE biz_orders_raw"}],
        [{"dataset": 42, "clause": "tenant_id = '{{ current_username() }}'"}],
        [{"dataset": 42, "clause": "tenant_id = '{% if 1 %}x{% endif %}'"}],
    ):
        with pytest.raises(ValueError):
            mint_superset_guest_token(
                embedded_uuid=c3_example["embedded_uuid"],
                superset_domain="https://bi.emlp.example.com",
                guest_username="guest_01",
                rls_clauses=bad_rls,
            )

    for bad_ttl in (59, 301):
        with pytest.raises(ValueError, match="ttl"):
            mint_superset_guest_token(
                embedded_uuid=c3_example["embedded_uuid"],
                superset_domain="https://bi.emlp.example.com",
                guest_username="guest_01",
                rls_clauses=[{"dataset": 42, "clause": "tenant_id = 'tenant_a'"}],
                ttl_seconds=bad_ttl,
            )

    with pytest.raises(PermissionError, match="EMLP_EMBEDDED_GUEST"):
        mint_superset_guest_token(
            embedded_uuid=c3_example["embedded_uuid"],
            superset_domain="https://bi.emlp.example.com",
            guest_username="guest_01",
            rls_clauses=[{"dataset": 42, "clause": "tenant_id = 'tenant_a'"}],
            guest_role="Gamma",
        )

    # CSP frame-ancestors enforcement
    headers = build_embed_csp_headers(("https://app.emlp.example.com",))
    assert headers["Content-Security-Policy"] == "frame-ancestors https://app.emlp.example.com;"
    with pytest.raises(ValueError, match="Unsafe frame-ancestors"):
        build_embed_csp_headers(("https://*",))


def test_tc10_webhook_drift_and_two_mode_lifecycle_refresh() -> None:
    """TC10: Verify onboarding vs incremental_auto_refresh (reuse approved_spec_hash; fallback only on breaking drift)."""
    c2_example = _load_json("contracts/examples/dashboard_spec.v1.1.0.example.json")
    c3_example = _load_json("contracts/examples/embed_publish_spec.v1.1.0.example.json")
    digest = compute_spec_digest(c2_example)

    synced = detect_dashboard_drift(c2_example, digest)
    assert synced["drift_detected"] is False
    assert synced["status"] == "SYNCED"

    drifted = detect_dashboard_drift(c2_example, "0" * 64)
    assert drifted["drift_detected"] is True
    assert drifted["status"] == "DRIFT_DETECTED"

    # Mode 1: onboarding -> auto-build 2 Tech layers + propose Business KPIs draft for Step 3 approval
    onboard = evaluate_lifecycle_refresh(
        mode="onboarding",
        publish_spec=c3_example,
        current_columns=c3_example["column_snapshot"],
        approved_spec=c2_example,
    )
    assert onboard["tech_layers_action"] == "AUTO_BUILD_TECH_LAYERS"
    assert onboard["business_kpis_action"] == "PROPOSE_DRAFT_FOR_STEP3_APPROVAL"
    assert onboard["fallback_triggered"] is False

    # Mode 2a: incremental_auto_refresh with intact schema (even with extra additive column) -> REUSE_APPROVED_SPEC
    additive_cols = list(c3_example["column_snapshot"]) + [
        {"name": "promo_channel", "dtype": "string"}
    ]
    reuse = evaluate_lifecycle_refresh(
        mode="incremental_auto_refresh",
        publish_spec=c3_example,
        current_columns=additive_cols,
        approved_spec=c2_example,
    )
    assert reuse["tech_layers_action"] == "AUTO_REFRESH_TECH_LAYERS"
    assert reuse["business_kpis_action"] == "REUSE_APPROVED_SPEC"
    assert reuse["fallback_triggered"] is False
    assert reuse["spec_hash_match"] is True

    # Mode 2b: incremental_auto_refresh when Schema Drift drops region_code -> fallback + new draft
    broken_cols = [c for c in c3_example["column_snapshot"] if c["name"] != "region_code"]
    broken = evaluate_lifecycle_refresh(
        mode="incremental_auto_refresh",
        publish_spec=c3_example,
        current_columns=broken_cols,
        approved_spec=c2_example,
    )
    assert broken["tech_layers_action"] == "AUTO_REFRESH_TECH_LAYERS"
    assert broken["business_kpis_action"] == "TRIGGER_FALLBACK_AND_PROPOSE_NEW_DRAFT"
    assert broken["fallback_triggered"] is True
    assert broken["broken_columns"] == ["region_code"]
