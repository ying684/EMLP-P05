"""Phase 2 Unit Suite: Curated View Verify Input (TC02, TC03, TC07, Non-Blocking Timeout)."""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
import logging
from pathlib import Path
import threading
import time
from typing import Any

from jsonschema import Draft202012Validator
import pytest

from backend.verifier.verify_input import (
    ALLOWED_CURATED_VIEWS,
    InputVerificationError,
    compute_freshness_block,
    verify_and_profile_curated_view,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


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

    with pytest.raises(InputVerificationError) as err_raw:
        verify_and_profile_curated_view(
            dataset_id="biz_orders_raw",
            output_intent=intent,
            connection_factory=lambda: empty_conn,
        )
    assert err_raw.value.code == "VIEW_NOT_ALLOWED"

    admin_conn = _FakeConn([("postgres",)])
    with pytest.raises(PermissionError):
        verify_and_profile_curated_view(
            dataset_id="v_biz_orders_daily_no_pii",
            output_intent=intent,
            connection_factory=lambda: admin_conn,
        )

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
    intent = {
        "dashboard_layer": "business_kpis",
        "business_goal": "Theo doi doanh thu",
        "target_kpis": ["net_revenue_vnd"],
        "time_column": "order_date",
    }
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
