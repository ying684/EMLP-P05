"""Phase 2 Unit Suite: Runtime Outbound PII Scanner & Redactor (TC07a / TC07b + 0 False Positives)."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from backend.verifier.pii_redactor import (
    PIIPolicyViolationError,
    VN_PROVINCE_CODES_63,
    scan_and_redact_outbound_payload,
    scan_outbound_payload,
)
from backend.verifier.profiler import detect_pii_canary_in_payload, strip_pii_and_profile


def test_pii_redactor_has_exact_63_vn_province_codes() -> None:
    assert len(VN_PROVINCE_CODES_63) == 63
    assert "001" in VN_PROVINCE_CODES_63  # Ha Noi
    assert "048" in VN_PROVINCE_CODES_63  # Da Nang
    assert "079" in VN_PROVINCE_CODES_63  # Ho Chi Minh
    assert "096" in VN_PROVINCE_CODES_63  # Ca Mau
    for invalid_code in ("000", "003", "005", "050", "097", "098", "099"):
        assert invalid_code not in VN_PROVINCE_CODES_63


@pytest.mark.parametrize(
    ("raw_text", "expected_token", "expected_type"),
    [
        ("Contact canary.tenant_a@example.com for report", "[REDACTED_EMAIL]", "EMAIL"),
        ("Mobile 0912345678 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Mobile 0912 345 678 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Mobile 0912.345.678 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Mobile 0912-345-678 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Intl +84 912 345 678 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Intl +84-912-345-678 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Intl +84 912-345-678 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Intl 84 987 654 321 revenue", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Landline 024 3825 1234 HN", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Landline 028-3822-1234 HCM", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Landline +84 28 3822 1234 HCM", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("Landline 84.24.3825.1234 HN", "[REDACTED_VN_PHONE]", "VN_PHONE"),
        ("CCCD 079099001234 HCM", "[REDACTED_VN_CCCD]", "VN_CCCD"),
        ("CCCD 001 098 004 321 HN", "[REDACTED_VN_CCCD]", "VN_CCCD"),
        ("CCCD 048-095-123-456 DN", "[REDACTED_VN_CCCD]", "VN_CCCD"),
        ("CCCD 096 090 112 233 CM", "[REDACTED_VN_CCCD]", "VN_CCCD"),
        ("So CMND: 123456789 khach hang", "[REDACTED_VN_CMND]", "VN_CMND"),
        ("Chung minh nhan dan 123-456-789", "[REDACTED_VN_CMND]", "VN_CMND"),
    ],
)
def test_pii_redactor_positive_detection_tc07a_tc07b(
    raw_text: str, expected_token: str, expected_type: str
) -> None:
    payload = {
        "dataset_id": "v_biz_orders_daily_no_pii",
        "output_intent": {
            "dashboard_layer": "business_kpis",
            "business_goal": raw_text,
            "target_kpis": ["net_revenue_vnd"],
            "pii_scan_status": "passed_clean",
        },
    }
    cleaned, detected = scan_and_redact_outbound_payload(payload, engine="regex_fast")
    assert expected_type in detected
    assert expected_token in cleaned["output_intent"]["business_goal"]
    assert cleaned["output_intent"]["pii_scan_status"] == "redacted_clean"
    assert set(cleaned.keys()) == set(payload.keys())
    assert set(cleaned["output_intent"].keys()) == set(payload["output_intent"].keys())


@pytest.mark.parametrize(
    "benign_text",
    [
        "Doanh thu thang 12 dat 850000000 VND va 84.900.000.000 VND",
        "Muc tieu 450000000 dong cho 5 khu vuc HN HCM DN CT HP",
        "Ma gia lap khong phai CCCD: 000099001234 va 099099001234 va 003123456789",
        "Don hang ORD-000001 ORD-079099001234 va SKU-10506",
        "Timestamp 2026-12-25T01:30:00Z va window 2026-12-24",
        "Model drift PSI=0.348 KS=0.294 p_value=0.0006 lag_hours=31.5",
    ],
)
def test_pii_redactor_zero_false_positives(benign_text: str) -> None:
    payload = {
        "output_intent": {
            "dashboard_layer": "business_kpis",
            "business_goal": benign_text,
            "target_kpis": ["net_revenue_vnd"],
            "pii_scan_status": "passed_clean",
        }
    }
    res = scan_outbound_payload(payload, engine="regex_fast")
    assert res.detected_types == ()
    assert res.pii_scan_status == "passed_clean"
    assert res.cleaned_payload["output_intent"]["business_goal"] == benign_text


def test_pii_redactor_block_policy_and_presidio_adapter() -> None:
    payload = {
        "output_intent": {
            "dashboard_layer": "business_kpis",
            "business_goal": "Email canary.tenant_a@example.com va CCCD 079099001234",
            "target_kpis": ["net_revenue_vnd"],
        }
    }
    with pytest.raises(PIIPolicyViolationError) as exc_info:
        scan_and_redact_outbound_payload(payload, policy="block")
    assert set(exc_info.value.detected_types) == {"EMAIL", "VN_CCCD"}
    assert "canary.tenant_a@example.com" not in str(exc_info.value)
    assert "079099001234" not in str(exc_info.value)

    @dataclass
    class FakeResult:
        entity_type: str
        start: int
        end: int

    class FakePresidioAnalyzer:
        def analyze(self, *, text: str, entities: list[str], language: str) -> list[FakeResult]:
            _ = (entities, language)
            out: list[FakeResult] = []
            idx_e = text.find("canary.tenant_a@example.com")
            if idx_e != -1:
                out.append(FakeResult("EMAIL", idx_e, idx_e + len("canary.tenant_a@example.com")))
            idx_c = text.find("079099001234")
            if idx_c != -1:
                out.append(FakeResult("VN_CCCD", idx_c, idx_c + 12))
            return out

    cleaned, detected = scan_and_redact_outbound_payload(
        payload, engine="presidio", presidio_analyzer=FakePresidioAnalyzer()
    )
    assert set(detected) == {"EMAIL", "VN_CCCD"}
    assert "[REDACTED_EMAIL]" in cleaned["output_intent"]["business_goal"]
    assert "[REDACTED_VN_CCCD]" in cleaned["output_intent"]["business_goal"]


def test_profiler_delegates_to_unified_pii_redactor_63_province_and_landline() -> None:
    benign = {
        "output_intent": {
            "dashboard_layer": "business_kpis",
            "business_goal": "Ma gia lap 000099001234 va 099099001234 doanh thu 850000000 VND",
            "target_kpis": ["net_revenue_vnd"],
        }
    }
    assert detect_pii_canary_in_payload(benign) == []

    profile = strip_pii_and_profile(
        dataset_id="v_biz_orders_daily_no_pii",
        raw_columns=[
            {"name": "tenant_id", "dtype": "string", "null_pct": 0.0, "distinct_count": 2},
            {"name": "net_revenue_vnd", "dtype": "float", "null_pct": 0.0, "distinct_count": 100},
        ],
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "Goi +84 28 3822 1234, CCCD 079-099-001-234, CMND 123456789",
            "target_kpis": ["net_revenue_vnd"],
        },
        row_count=100,
    )
    goal = str(profile["output_intent"]["business_goal"])
    assert profile["output_intent"]["pii_scan_status"] == "redacted_clean"
    assert "[REDACTED_VN_PHONE]" in goal
    assert "[REDACTED_VN_CCCD]" in goal
    assert "[REDACTED_VN_CMND]" in goal
