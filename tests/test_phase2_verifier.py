"""Phase 2 Unit Verification Suite: PII Redactor, Verify Input (TC02/TC03/TC07), Layout Mapper, Wizard API, Superset Client & W2 Baseline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
from pathlib import Path
import time
from typing import Any

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
import pytest
import requests

from backend.api.wizard_routes import create_wizard_app
from backend.decision_engine.layout_mapper import (
    detect_high_cardinality_dimensions,
    map_intent_to_layout,
)
from backend.superset_adapter.client import (
    SupersetAPIError,
    SupersetClient,
    build_paginated_table_payloads,
)
from backend.verifier.pii_redactor import (
    PIIPolicyViolationError,
    VN_PROVINCE_CODES_63,
    scan_and_redact_outbound_payload,
    scan_outbound_payload,
)
from backend.verifier.verify_input import (
    ALLOWED_CURATED_VIEWS,
    InputVerificationError,
    compute_freshness_block,
    verify_and_profile_curated_view,
)
from scripts import measure_manual_baseline_w2

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. Runtime Outbound PII Scanner & Redactor (TC07a / TC07b + 0 False Positives)
# ---------------------------------------------------------------------------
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
    # Structural keys must never be altered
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
    # Ensure raw PII never leaks into exception string
    assert "canary.tenant_a@example.com" not in str(exc_info.value)
    assert "079099001234" not in str(exc_info.value)

    # Verify optional Presidio adapter path using a deterministic PatternRecognizer-compatible stub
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


# ---------------------------------------------------------------------------
# 2. Verify Input (Fake PG Connection Unit Tests: TC02, TC03, TC07, Timeout)
# ---------------------------------------------------------------------------
class _FakeCursor:
    def __init__(self, responses: list[Any], delay_s: float = 0.0) -> None:
        self._responses = list(responses)
        self._delay_s = delay_s
        self._current: Any = None

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def execute(self, query: Any, params: Any = None) -> None:
        _ = (query, params)
        if self._delay_s > 0:
            time.sleep(self._delay_s)
        self._current = self._responses.pop(0)

    def fetchone(self) -> Any:
        return self._current

    def fetchall(self) -> list[Any]:
        return list(self._current)


class _FakeConn:
    def __init__(self, responses: list[Any], delay_s: float = 0.0) -> None:
        self._responses = responses
        self._delay_s = delay_s
        self.cancelled = False
        self.closed = False

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self._responses, delay_s=self._delay_s)

    def cancel(self) -> None:
        self.cancelled = True

    def close(self) -> None:
        self.closed = True


def test_verify_input_tc02_empty_min_rows_all_null_bad_dtype_and_timeout() -> None:
    assert ALLOWED_CURATED_VIEWS == frozenset(
        {
            "v_feature_store_health_no_pii",
            "v_ml_prod_predictions_daily_no_pii",
            "v_ml_prod_drift_no_pii",
            "v_biz_orders_daily_no_pii",
        }
    )
    intent = {
        "dashboard_layer": "business_kpis",
        "business_goal": "Theo doi doanh thu",
        "target_kpis": ["net_revenue_vnd"],
        "time_column": "order_date",
    }

    # TC02a: Empty view (row_count == 0)
    empty_conn = _FakeConn(
        [
            ("emlp_ro_bi",),
            [("tenant_id", "character varying"), ("order_date", "date"), ("net_revenue_vnd", "double precision")],
            (0,),
        ]
    )
    with pytest.raises(InputVerificationError) as err_empty:
        verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            output_intent=intent,
            connection_factory=lambda: empty_conn,
        )
    assert err_empty.value.code == "EMPTY_DATASET"
    assert err_empty.value.http_status == 422

    # TC02b: Below min_row_count (row_count=5 < min_row_count=100; NOT inferred from distinct_count)
    low_conn = _FakeConn(
        [
            ("emlp_ro_bi",),
            [("tenant_id", "character varying"), ("order_date", "date"), ("net_revenue_vnd", "double precision")],
            (5,),
            (5, 2, 5, 5, 5, 5),
            (date(2026, 12, 25),),
        ]
    )
    with pytest.raises(InputVerificationError) as err_low:
        verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            output_intent=intent,
            min_row_count=100,
            connection_factory=lambda: low_conn,
        )
    assert err_low.value.code == "INSUFFICIENT_ROWS"

    # TC02c: Metric column 100% NULL
    null_conn = _FakeConn(
        [
            ("emlp_ro_bi",),
            [("tenant_id", "character varying"), ("order_date", "date"), ("net_revenue_vnd", "double precision")],
            (100,),
            (100, 2, 100, 10, 0, 0),
            (date(2026, 12, 25),),
        ]
    )
    with pytest.raises(InputVerificationError) as err_null:
        verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            output_intent=intent,
            connection_factory=lambda: null_conn,
        )
    assert err_null.value.code == "ALL_NULL_METRIC_COLUMN"

    # TC02d: Metric column wrong dtype (string instead of float/integer)
    bad_dtype_conn = _FakeConn(
        [
            ("emlp_ro_bi",),
            [("tenant_id", "character varying"), ("order_date", "date"), ("net_revenue_vnd", "character varying")],
            (100,),
            (100, 2, 100, 10, 100, 50),
            (date(2026, 12, 25),),
        ]
    )
    with pytest.raises(InputVerificationError) as err_dtype:
        verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            output_intent=intent,
            connection_factory=lambda: bad_dtype_conn,
        )
    assert err_dtype.value.code == "INVALID_COLUMN_DTYPE"

    # Non-allowlisted raw table rejected before query
    with pytest.raises(InputVerificationError) as err_raw:
        verify_and_profile_curated_view(
            dataset_id="biz_orders_raw",
            output_intent=intent,
            connection_factory=lambda: empty_conn,
        )
    assert err_raw.value.code == "VIEW_NOT_ALLOWED"

    # Non-readonly DB role rejected
    admin_conn = _FakeConn([("postgres",)])
    with pytest.raises(PermissionError):
        verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            output_intent=intent,
            connection_factory=lambda: admin_conn,
        )

    # Independent application-layer timeout triggers cancel() and raises QUERY_TIMEOUT
    slow_conn = _FakeConn([("emlp_ro_bi",)], delay_s=0.4)
    with pytest.raises(InputVerificationError) as err_to:
        verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            output_intent=intent,
            app_timeout_seconds=0.05,
            connection_factory=lambda: slow_conn,
        )
    assert err_to.value.code == "QUERY_TIMEOUT"
    assert slow_conn.cancelled is True


def test_verify_input_non_blocking_timeout_on_hung_connect_and_cancel_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Prove hung 5s connection_factory returns QUERY_TIMEOUT in <1.0s and logs cancel() errors."""
    import logging
    import threading

    intent = {
        "dashboard_layer": "business_kpis",
        "business_goal": "Theo doi doanh thu",
        "target_kpis": ["net_revenue_vnd"],
        "time_column": "order_date",
    }

    # 1. Hung connection_factory sleeping 5s MUST fail in < 1.0s with app_timeout_seconds=0.2
    release = threading.Event()

    def _hung_connect() -> Any:
        release.wait(timeout=5.0)
        return _FakeConn([("emlp_ro_bi",)])

    t0 = time.monotonic()
    try:
        with pytest.raises(InputVerificationError) as err_hung:
            verify_and_profile_curated_view(
                dataset_id="v_biz_orders_daily_no_pii",
                output_intent=intent,
                app_timeout_seconds=0.2,
                connection_factory=_hung_connect,
            )
        elapsed = time.monotonic() - t0
    finally:
        release.set()

    assert err_hung.value.code == "QUERY_TIMEOUT"
    assert elapsed < 1.0, f"Expected non-blocking timeout < 1.0s, blocked for {elapsed:.2f}s"

    # 2. Failed active.cancel() MUST log a warning (never silently swallowed)
    class _BrokenCancelConn(_FakeConn):
        def cancel(self) -> None:
            raise RuntimeError("simulated cancel transport error")

    broken_conn = _BrokenCancelConn([("emlp_ro_bi",)], delay_s=0.4)
    with caplog.at_level(logging.WARNING, logger="backend.verifier.pg_metadata"):
        with pytest.raises(InputVerificationError) as err_cancel:
            verify_and_profile_curated_view(
                dataset_id="v_biz_orders_daily_no_pii",
                output_intent=intent,
                app_timeout_seconds=0.05,
                connection_factory=lambda: broken_conn,
            )
    assert err_cancel.value.code == "QUERY_TIMEOUT"
    assert any("Failed to cancel timed-out DB connection" in rec.message for rec in caplog.records)


def test_profiler_delegates_to_unified_pii_redactor_63_province_and_landline() -> None:
    """Confirm profiler.py delegates canary detection & redaction to pii_redactor without naive 0\\d{11} FP."""
    from backend.verifier.profiler import detect_pii_canary_in_payload, strip_pii_and_profile

    # Non-province 12-digit number 000099001234 / 099099001234 must NOT trigger false positive
    benign = {
        "output_intent": {
            "dashboard_layer": "business_kpis",
            "business_goal": "Ma gia lap 000099001234 va 099099001234 doanh thu 850000000 VND",
            "target_kpis": ["net_revenue_vnd"],
        }
    }
    assert detect_pii_canary_in_payload(benign) == []

    # Landline + separated CCCD + contextual CMND MUST be redacted via unified pii_redactor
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


def test_verify_input_tc03_freshness_and_contract_v110_output() -> None:
    schema = json.loads((REPO_ROOT / "contracts/data_profile.v1.1.0.schema.json").read_text(encoding="utf-8"))
    fresh_block = compute_freshness_block(
        datetime(2026, 12, 23, 18, 0, 0, tzinfo=timezone.utc),
        profiled_at=datetime(2026, 12, 25, 1, 30, 0, tzinfo=timezone.utc),
        sla_hours=24.0,
    )
    assert fresh_block["lag_hours"] == 31.5
    assert fresh_block["is_stale"] is True

    ok_conn = _FakeConn(
        [
            ("emlp_ro_bi",),
            [
                ("tenant_id", "character varying"),
                ("order_date", "date"),
                ("net_revenue_vnd", "double precision"),
                ("product_sku", "character varying"),
            ],
            (10506,),
            (10506, 2, 10506, 30, 10506, 4000, 10506, 10506),
            (date(2026, 12, 23),),
        ]
    )
    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii",
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "Doanh thu va contact canary.tenant_a@example.com 0912345678",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        connection_factory=lambda: ok_conn,
        profiled_at=datetime(2026, 12, 25, 0, 0, 0, tzinfo=timezone.utc),
        sla_hours=24.0,
    )
    Draft202012Validator(schema).validate(profile)
    assert profile["row_count"] == 10506
    assert profile["freshness"]["lag_hours"] == 48.0
    assert profile["freshness"]["is_stale"] is True
    assert profile["output_intent"]["pii_scan_status"] == "redacted_clean"
    for col in profile["columns"]:
        assert set(col.keys()) == {"name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"}


# ---------------------------------------------------------------------------
# 3. Deterministic Layout Mapper & Wizard Steps 1-2 FastAPI Routes
# ---------------------------------------------------------------------------
def test_layout_mapper_covers_all_four_presets_deterministically() -> None:
    c1_example = json.loads(
        (REPO_ROOT / "contracts/examples/data_profile.v1.1.0.example.json").read_text(encoding="utf-8")
    )
    assert detect_high_cardinality_dimensions(c1_example) == ["product_sku"]

    # 1. table_detail_focus for high-cardinality business_kpis
    p_table = map_intent_to_layout(
        {
            "dashboard_layer": "business_kpis",
            "business_goal": "Chi tiet theo SKU",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        data_profile=c1_example,
    )
    assert p_table.layout_preset == "table_detail_focus"
    assert all(sum(r) == 12 for r in p_table.grid_rows)

    # 2. kpi_top_trend_grid for standard business_kpis without >10k dim
    p_kpi = map_intent_to_layout(
        {
            "dashboard_layer": "business_kpis",
            "business_goal": "Doanh thu 30 ngay",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        data_profile=None,
    )
    assert p_kpi.layout_preset == "kpi_top_trend_grid"

    # 3. feature_drift_split for feature_store / drift model_prod
    p_drift = map_intent_to_layout(
        {
            "dashboard_layer": "feature_store",
            "business_goal": "Theo doi null_pct va freshness",
            "target_kpis": ["null_pct"],
            "time_column": "snapshot_date",
        }
    )
    assert p_drift.layout_preset == "feature_drift_split"

    # 4. executive_2x2
    p_exec = map_intent_to_layout(
        {
            "dashboard_layer": "business_kpis",
            "business_goal": "Tong hop 4 chi so",
            "target_kpis": ["rev", "orders", "aov", "margin"],
            "time_column": None,
        }
    )
    assert p_exec.layout_preset == "executive_2x2"


def test_wizard_routes_step1_and_step2_api() -> None:
    def _fake_profiler(**kwargs: Any) -> dict[str, Any]:
        if kwargs["dataset_id"] == "v_feature_store_health_no_pii":
            raise InputVerificationError("EMPTY_DATASET", "Dataset rong (0 dong).", {"row_count": 0})
        return {
            "schema_version": "1.1.0",
            "dataset_id": kwargs["dataset_id"],
            "rls_tenant_column": "tenant_id",
            "source_view_mode": "curated_no_pii_view",
            "row_count": 10506,
            "freshness": {
                "max_event_time": "2026-12-23T00:00:00Z",
                "profiled_at": "2026-12-25T00:00:00Z",
                "lag_hours": 48.0,
                "sla_hours": 24.0,
                "is_stale": True,
            },
            "output_intent": {
                **kwargs["output_intent"],
                "pii_scan_status": "passed_clean",
            },
            "columns": [
                {"name": "tenant_id", "dtype": "string", "null_pct": 0.0, "distinct_count": 2, "is_pii_dropped": False},
                {"name": "net_revenue_vnd", "dtype": "float", "null_pct": 0.0, "distinct_count": 9000, "is_pii_dropped": False},
            ],
        }

    app = create_wizard_app(profile_fn=_fake_profiler)
    client = TestClient(app)

    # Step 1: TC02 friendly 422 error (not 500)
    resp_empty = client.post(
        "/api/v1/wizard/profile",
        json={
            "dataset_id": "v_feature_store_health_no_pii",
            "output_intent": {
                "dashboard_layer": "feature_store",
                "business_goal": "Check health",
                "target_kpis": ["null_pct"],
            },
        },
    )
    assert resp_empty.status_code == 422
    assert resp_empty.json()["error_code"] == "EMPTY_DATASET"

    # Step 1: Reject client-supplied tenant_id (extra="forbid")
    resp_tenant = client.post(
        "/api/v1/wizard/profile",
        json={
            "dataset_id": "v_biz_orders_daily_no_pii",
            "tenant_id": "tenant_b",
            "output_intent": {
                "dashboard_layer": "business_kpis",
                "business_goal": "Revenue",
                "target_kpis": ["net_revenue_vnd"],
            },
        },
    )
    assert resp_tenant.status_code == 422

    # Step 1: Success + freshness_warning propagation
    resp_ok = client.post(
        "/api/v1/wizard/profile",
        json={
            "dataset_id": "v_biz_orders_daily_no_pii",
            "output_intent": {
                "dashboard_layer": "business_kpis",
                "business_goal": "Theo doi doanh thu",
                "target_kpis": ["net_revenue_vnd"],
                "time_column": "order_date",
            },
        },
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["freshness_warning"] is True

    # Step 2: Outbound PII redaction + deterministic layout mapping
    resp_intent = client.post(
        "/api/v1/wizard/intent",
        json={
            "output_intent": {
                "dashboard_layer": "business_kpis",
                "business_goal": "Gui bao cao cho canary.tenant_a@example.com sdt 0912-345-678 cccd 079 099 001 234",
                "target_kpis": ["net_revenue_vnd"],
                "time_column": "order_date",
            }
        },
    )
    assert resp_intent.status_code == 200
    body = resp_intent.json()
    assert body["output_intent"]["pii_scan_status"] == "redacted_clean"
    assert set(body["redacted_pii_types"]) == {"EMAIL", "VN_PHONE", "VN_CCCD"}
    assert body["layout_plan"]["layout_preset"] == "kpi_top_trend_grid"


# ---------------------------------------------------------------------------
# 4. SupersetClient Unit Session/CSRF/Referer Contract & W2 Manual Baseline
# ---------------------------------------------------------------------------
def test_superset_client_enforces_single_session_csrf_and_referer() -> None:
    calls: list[tuple[str, str, dict[str, str]]] = []

    class FakeResp:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload
            self.ok = 200 <= status_code < 300
            self.reason = "OK" if self.ok else "ERR"
            self.text = json.dumps(payload)

        def json(self) -> dict[str, Any]:
            return self._payload

    class FakeSession(requests.Session):
        def post(self, url: Any, **kwargs: Any) -> Any:
            calls.append(("POST", str(url), dict(kwargs.get("headers") or {})))
            return FakeResp(200, {"access_token": "jwt-demo-token"})

        def get(self, url: Any, **kwargs: Any) -> Any:
            calls.append(("GET", str(url), dict(kwargs.get("headers") or {})))
            return FakeResp(200, {"result": "csrf-demo-token"})

        def request(self, method: Any, url: Any, **kwargs: Any) -> Any:
            calls.append((str(method), str(url), dict(kwargs.get("headers") or {})))
            return FakeResp(200, {"id": 99, "result": [{"data": []}]})

    client = SupersetClient("http://127.0.0.1:8088", session=FakeSession())
    tokens = client.login("admin", "not-a-real-pwd")
    assert tokens == {"access_token": "jwt-demo-token", "csrf_token": "csrf-demo-token"}

    params, qctx = build_paginated_table_payloads(
        42, groupby_column="product_sku", metric_column="net_revenue_vnd", row_offset=50
    )
    assert params["viz_type"] == "table"
    assert params["query_mode"] == "aggregate"
    assert params["server_pagination"] is True
    assert params["server_page_length"] == 50
    assert params["row_limit"] == 10000
    assert qctx["queries"][0]["row_offset"] == 50

    client.create_chart(
        slice_name="SKU Paginated Table",
        viz_type="table",
        datasource_id=42,
        params=params,
        query_context=qctx,
    )
    post_headers = calls[-1][2]
    assert post_headers["Authorization"] == "Bearer jwt-demo-token"
    assert post_headers["X-CSRFToken"] == "csrf-demo-token"
    assert post_headers["Referer"] == "http://127.0.0.1:8088/"

    with pytest.raises(SupersetAPIError):
        client._parse_response(FakeResp(403, {"message": "Forbidden"}))


def test_manual_baseline_w2_json_and_stopwatch_harness(tmp_path: Path) -> None:
    src = REPO_ROOT / "docs" / "benchmarks" / "manual_baseline_w2.json"
    baseline = json.loads(src.read_text(encoding="utf-8"))
    assert baseline["dataset_view"] == "v_biz_orders_daily_no_pii"
    assert baseline["target_superset_version"] == "6.1.0"
    assert len(baseline["standardized_steps"]) == 7

    dst = tmp_path / "manual_baseline_w2.json"
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    step_map = {s["step_id"]: 120.0 for s in baseline["standardized_steps"]}
    entry = measure_manual_baseline_w2.record_run(dst, operator="chau", step_durations=step_map)
    assert entry["total_seconds"] == 840.0

    updated = json.loads(dst.read_text(encoding="utf-8"))
    assert updated["summary"]["median_seconds"] == 840.0
    assert updated["summary"]["target_auto_max_seconds_for_50pct_reduction"] == 420.0
    verdict = measure_manual_baseline_w2.evaluate_kpi_reduction(840.0, 210.0)
    assert verdict["reduction_pct"] == 75.0
    assert verdict["kpi_passed"] is True


# ---------------------------------------------------------------------------
# 5. Offline Static Verification of Docker Compose, Superset v3 Config & SQL 002
# ---------------------------------------------------------------------------
def test_infra_compose_and_sql_002_static_invariants() -> None:
    import yaml

    compose = yaml.safe_load((REPO_ROOT / "infra/docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert services["superset"]["image"] == "apache/superset:6.1.0"
    assert services["postgres"]["image"] == "postgres:15-alpine"
    assert services["redis"]["image"] == "redis:7-alpine"
    for svc_name in ("postgres", "redis", "superset"):
        assert "healthcheck" in services[svc_name], f"Missing healthcheck on {svc_name}"

    sql_002 = (REPO_ROOT / "db/migrations/002_hardened_ro_role_and_grants.sql").read_text(encoding="utf-8")
    for token in (
        "emlp_ro_bi",
        "CONNECTION LIMIT 20",
        "statement_timeout = '15s'",
        "lock_timeout = '2s'",
        "pg_read_all_data",
        "prosecdef = true",
        "ALTER DEFAULT PRIVILEGES",
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    ):
        assert token in sql_002, f"Missing required clause {token!r} in 002 migration"


def test_superset_config_https_default_vs_local_http_and_samesite(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib.util
    import sys
    import types

    # Provide lightweight sqlalchemy.engine.URL shim so superset_config loads offline without sqlalchemy
    fake_engine = types.ModuleType("sqlalchemy.engine")

    class _FakeURL:
        @staticmethod
        def create(**kwargs: Any) -> str:
            return f"{kwargs['drivername']}://{kwargs['username']}@{kwargs['host']}:{kwargs['port']}/{kwargs['database']}"

    fake_engine.URL = _FakeURL  # type: ignore[attr-defined]
    fake_sa = types.ModuleType("sqlalchemy")
    fake_sa.engine = fake_engine  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sqlalchemy", fake_sa)
    monkeypatch.setitem(sys.modules, "sqlalchemy.engine", fake_engine)

    def _load_cfg(env_overrides: dict[str, str | None]) -> Any:
        base_env = {
            "SUPERSET_SECRET_KEY": "unit_test_dummy_key_val",
            "GUEST_TOKEN_JWT_SECRET": "unit_test_dummy_jwt_val",
            "SUPERSET_META_DB_PASSWORD": "unit_test_dummy_db_val",
            "EMLP_APP_ORIGIN": "https://app.emlp.example.com",
            "SUPERSET_FORCE_HTTPS": None,
            "SUPERSET_SESSION_COOKIE_SAMESITE": None,
        }
        base_env.update(env_overrides)
        for k, v in base_env.items():
            if v is None:
                monkeypatch.delenv(k, raising=False)
            else:
                monkeypatch.setenv(k, v)
        spec = importlib.util.spec_from_file_location(
            "emlp_superset_cfg_test", REPO_ROOT / "infra/superset/superset_config.py"
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    # 1. Default (HTTPS hardened: SUPERSET_FORCE_HTTPS unset => True)
    cfg_prod = _load_cfg({})
    assert cfg_prod.DEBUG is False
    assert cfg_prod.PUBLIC_ROLE_LIKE is None
    assert cfg_prod.WTF_CSRF_ENABLED is True
    assert cfg_prod.TALISMAN_ENABLED is True
    assert cfg_prod.SESSION_COOKIE_SECURE is True
    assert cfg_prod.SESSION_COOKIE_SAMESITE == "Lax"
    assert cfg_prod.TALISMAN_CONFIG["force_https"] is True
    assert cfg_prod.TALISMAN_CONFIG["session_cookie_secure"] is True
    assert "https://app.emlp.example.com" in cfg_prod.TALISMAN_CONFIG["content_security_policy"]["frame-ancestors"]
    assert "script-src" in cfg_prod.TALISMAN_CONFIG["content_security_policy"]

    # 2. Local Docker HTTP mode (SUPERSET_FORCE_HTTPS=false keeps CSRF & Talisman ON)
    cfg_local = _load_cfg({"SUPERSET_FORCE_HTTPS": "false"})
    assert cfg_local.SESSION_COOKIE_SECURE is False
    assert cfg_local.TALISMAN_CONFIG["force_https"] is False
    assert cfg_local.TALISMAN_CONFIG["session_cookie_secure"] is False
    assert cfg_local.WTF_CSRF_ENABLED is True
    assert cfg_local.TALISMAN_ENABLED is True

    # 3. Cross-site SSO override SameSite=None enforces Secure=True
    cfg_sso = _load_cfg({"SUPERSET_FORCE_HTTPS": "false", "SUPERSET_SESSION_COOKIE_SAMESITE": "None"})
    assert cfg_sso.SESSION_COOKIE_SAMESITE == "None"
    assert cfg_sso.SESSION_COOKIE_SECURE is True
    assert cfg_sso.TALISMAN_CONFIG["session_cookie_secure"] is True
