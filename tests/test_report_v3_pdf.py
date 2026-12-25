"""Report v3 PDF Round-Trip JSON Gate & Drift DDL Contract Verification Suite."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any

from jsonschema import Draft202012Validator
from pdfminer.high_level import extract_text

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_V3_PDF = (
    REPO_ROOT / "docs" / "EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf"
)
DRIFT_SQL_PATH = (
    REPO_ROOT / "db" / "migrations" / "001_drift_and_seed_contract.sql"
)


def _load_json(rel_path: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def _canonical_sha256(obj: Any) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _extract_top_level_json_objects(text: str) -> list[dict[str, Any]]:
    """Extract every valid top-level JSON object embedded in extracted PDF text via json.loads()."""
    objects: list[dict[str, Any]] = []
    idx = 0
    length = len(text)

    while idx < length:
        start = text.find('{\n  "schema_version": "1.1.0"', idx)
        if start == -1:
            start = text.find('{"schema_version": "1.1.0"', idx)
        if start == -1:
            break

        depth = 0
        in_str = False
        escaped = False
        end = -1
        for pos in range(start, length):
            ch = text[pos]
            if escaped:
                escaped = False
                continue
            if ch == "\\" and in_str:
                escaped = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        end = pos + 1
                        break

        assert end != -1, f"Unclosed JSON object starting at offset {start} in PDF text"
        raw_block = text[start:end]
        parsed = json.loads(raw_block)
        assert isinstance(parsed, dict)
        objects.append(parsed)
        idx = end

    return objects


def test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts() -> None:
    """(a) Extract PDF text via pdfminer and verify 100% json.loads() equality on all 3 v1.1.0 contracts."""
    assert REPORT_V3_PDF.is_file(), f"Missing generated PDF: {REPORT_V3_PDF}"
    extracted = extract_text(str(REPORT_V3_PDF))
    assert len(extracted) > 2000, "Extracted PDF text unexpectedly short"

    expected_c1 = _load_json("contracts/examples/data_profile.v1.1.0.example.json")
    expected_c2 = _load_json("contracts/examples/dashboard_spec.v1.1.0.example.json")
    expected_c3 = _load_json("contracts/examples/embed_publish_spec.v1.1.0.example.json")

    parsed_blocks = _extract_top_level_json_objects(extracted)
    assert len(parsed_blocks) == 3, f"Expected 3 JSON contracts in PDF, found {len(parsed_blocks)}"

    pdf_c1, pdf_c2, pdf_c3 = parsed_blocks
    assert pdf_c1 == expected_c1
    assert pdf_c2 == expected_c2
    assert pdf_c3 == expected_c3

    # Re-validate all 3 PDF-extracted JSON payloads against Draft 2020-12 v1.1.0 schemas
    Draft202012Validator(_load_json("contracts/data_profile.v1.1.0.schema.json")).validate(pdf_c1)
    Draft202012Validator(_load_json("contracts/dashboard_spec.v1.1.0.schema.json")).validate(pdf_c2)
    Draft202012Validator(_load_json("contracts/embed_publish_spec.v1.1.0.schema.json")).validate(pdf_c3)

    # Verify cryptographic SHA-256 links & Contract 2 layout_preset inside PDF-extracted JSON
    assert pdf_c3["approved_spec_hash"] == _canonical_sha256(pdf_c2)
    assert pdf_c3["schema_snapshot_hash"] == _canonical_sha256(pdf_c3["column_snapshot"])
    assert pdf_c2["layout_preset"] == "kpi_top_trend_grid"
    assert "executive_2x2" not in json.dumps(pdf_c2)


def test_report_v3_pdf_has_zero_banned_v2_strings_and_required_v3_hardening() -> None:
    """(b) Ensure 0 occurrences of banned strings and verify all mandatory VAR v3 security/citation terms."""
    assert REPORT_V3_PDF.is_file()
    extracted = extract_text(str(REPORT_V3_PDF))
    lowered = extracted.lower()

    banned_case_insensitive = (
        "ag-grid-table",
        "k-anonymity",
        "stephen few",
        "tamara munzner",
        '"executive_2x2"',
        '"max": 85000000',
        "group_others_when_limit_reached: true",
        '"group_others_when_limit_reached": true',
        "pie <= 6",
        "pie ≤ 6",
    )
    for forbidden in banned_case_insensitive:
        assert forbidden not in lowered, f"Forbidden string found in Report v3 PDF: {forbidden!r}"

    # Verify Vietnamese Unicode text, citations, & VAR-audit mandatory security terms survive PDF extraction
    required_phrases = (
        "Báo Cáo Thống Nhất",
        "Nguyễn Tuấn Kiệt",
        "Apache Superset 6.1.0",
        "Backend Re-Validation Gate",
        "TOCTOU",
        "onboarding",
        "incremental_auto_refresh",
        "Runtime Outbound PII Scanner",
        "Function Allowlist",
        "EXPLAIN ANALYZE",
        "75,27%",
        "24,73%",
        "3,29%",
        "21,44%",
        "DracoGPT",
        "arXiv:2408.06845",
        "data.europa.eu",
        "lock_timeout",
        "CONNECTION LIMIT 20",
        "pg_proc",
        "EMBEDDED_SUPERSET",
        "CACHE_QUERY_BY_USER",
        "PUBLIC_ROLE_LIKE",
        "can_csv",
        "CurrentUserRestApi",
        "X-CSRFToken",
        "query_context",
        "model_drift_metrics",
        "001_drift_and_seed_contract.sql",
        "Unit / Contract / Mock",
    )
    for phrase in required_phrases:
        assert phrase in extracted, f"Missing expected v3 phrase in PDF text: {phrase!r}"


def test_drift_ddl_and_seed_contract_sql_invariants() -> None:
    """Verify db/migrations/001_drift_and_seed_contract.sql DDL, 4 Curated Views, idempotency, and seed specs."""
    assert DRIFT_SQL_PATH.is_file()
    sql_text = DRIFT_SQL_PATH.read_text(encoding="utf-8")

    # 4 required tables
    for table_name in (
        "model_drift_metrics",
        "feature_store_health",
        "model_inference_logs",
        "biz_orders_raw",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table_name}" in sql_text

    # Mandatory columns of model_drift_metrics
    for col in (
        "tenant_id",
        "model_id",
        "feature_name",
        "window_date",
        "psi_value",
        "ks_stat",
        "ks_p_value",
        "drift_status",
        "computed_at",
    ):
        assert col in sql_text, f"Missing column {col!r} in model_drift_metrics DDL"

    # 3 drift scenarios + 2 tenants + 5 regions
    for status in ("'stable'", "'warning'", "'critical'"):
        assert status in sql_text
    for tenant in ("'tenant_a'", "'tenant_b'"):
        assert tenant in sql_text
    for region in ("'HN'", "'HCM'", "'DN'", "'CT'", "'HP'"):
        assert region in sql_text

    # Idempotent seed guard on model_inference_logs
    assert re.search(
        r"DO\s+\$\$.*IF\s+NOT\s+EXISTS\s*\(\s*SELECT\s+1\s+FROM\s+model_inference_logs.*INSERT\s+INTO\s+model_inference_logs.*END\s+IF;\s*END\s+\$\$;",
        sql_text,
        flags=re.DOTALL | re.IGNORECASE,
    ), "model_inference_logs seed must be wrapped in an idempotent DO $$ IF NOT EXISTS block"

    # biz_orders_raw seed yields >= 10,500 completed SKUs in v_biz_orders_daily_no_pii (accounting for g % 50 cancelled)
    series_match = re.search(
        r"generate_series\s*\(\s*1\s*,\s*(\d+)\s*\)",
        sql_text.split("INSERT INTO biz_orders_raw")[-1],
    )
    assert series_match is not None
    total_seeded = int(series_match.group(1))
    completed_skus = total_seeded - (total_seeded // 50)
    assert completed_skus >= 10500, (
        f"Completed SKUs in v_biz_orders_daily_no_pii ({completed_skus}) must be >= 10500"
    )

    # Synthetic Vietnamese PII canaries in biz_orders_raw (TC07a)
    assert "canary.tenant_a@example.com" in sql_text
    assert "0912345678" in sql_text
    assert "079099001234" in sql_text

    # All 4 Curated Views exist with security_barrier = true and required projections
    expected_views = {
        "v_biz_orders_daily_no_pii": (
            "FROM biz_orders_raw",
            ("tenant_id", "order_date", "order_id", "net_revenue_vnd", "region_code", "product_sku"),
        ),
        "v_ml_prod_drift_no_pii": (
            "FROM model_drift_metrics",
            ("tenant_id", "model_id", "feature_name", "window_date", "psi_value", "ks_stat", "ks_p_value", "drift_status"),
        ),
        "v_ml_prod_predictions_daily_no_pii": (
            "FROM model_inference_logs",
            ("tenant_id", "event_date", "model_id", "model_segment", "latency_ms", "prediction_score", "is_error"),
        ),
        "v_feature_store_health_no_pii": (
            "FROM feature_store_health",
            ("tenant_id", "feature_group", "feature_name", "snapshot_date", "freshness_lag_hours", "sla_hours", "is_stale"),
        ),
    }
    for view_name, (source_clause, req_cols) in expected_views.items():
        view_match = re.search(
            rf"CREATE OR REPLACE VIEW {view_name}(.*?);",
            sql_text,
            flags=re.DOTALL,
        )
        assert view_match is not None, f"Missing Curated View {view_name!r}"
        view_sql = view_match.group(1)
        assert "security_barrier = true" in view_sql, f"View {view_name!r} missing security_barrier = true"
        assert source_clause in view_sql, f"View {view_name!r} missing {source_clause!r}"
        for col in req_cols:
            assert col in view_sql, f"View {view_name!r} missing column {col!r}"
        if view_name == "v_biz_orders_daily_no_pii":
            assert "order_status = 'completed'" in view_sql
            for pii_col in ("customer_full_name", "customer_email", "customer_phone_vn", "customer_cccd"):
                assert pii_col not in view_sql, f"Curated view leaks PII column {pii_col!r}"
