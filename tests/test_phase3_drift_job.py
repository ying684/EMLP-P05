"""Phase 3 Unit Suite: Drift Batch PSI (10-quantile bins, eps=1e-6) & 2-Sample KS Job."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import numpy as np
import pytest

from backend.jobs.drift_batch_job import (
    UPSERT_DRIFT_SQL,
    assert_batch_writer_role,
    classify_psi,
    compute_feature_drift,
    compute_psi,
    run_drift_batch_job,
    upsert_drift_metrics,
)


def test_psi_10_bins_eps_and_threshold_classification() -> None:
    rng = np.random.default_rng(42)
    baseline = rng.normal(loc=100.0, scale=15.0, size=2000).tolist()
    prod_stable = rng.normal(loc=100.2, scale=15.0, size=2000).tolist()
    prod_warning = rng.normal(loc=106.5, scale=15.0, size=2000).tolist()
    prod_critical = rng.normal(loc=125.0, scale=15.0, size=2000).tolist()

    psi_stable = compute_psi(baseline, prod_stable)
    psi_warning = compute_psi(baseline, prod_warning)
    psi_critical = compute_psi(baseline, prod_critical)

    assert psi_stable < 0.10 and classify_psi(psi_stable) == "stable"
    assert 0.10 <= psi_warning < 0.25 and classify_psi(psi_warning) == "warning"
    assert psi_critical >= 0.25 and classify_psi(psi_critical) == "critical"

    # Empty bins (production completely above baseline range) must NOT raise ZeroDivisionError/NaN
    psi_extreme = compute_psi([1.0, 2.0, 3.0, 4.0, 5.0] * 10, [500.0, 600.0, 700.0] * 10)
    assert psi_extreme >= 0.25 and np.isfinite(psi_extreme)

    # Tied/constant baseline handled cleanly
    psi_tied = compute_psi([5.0] * 20, [5.0] * 20)
    assert psi_tied == 0.0 and classify_psi(psi_tied) == "stable"


def test_compute_feature_drift_ks_and_writer_role_separation() -> None:
    rng = np.random.default_rng(7)
    base = rng.normal(0.0, 1.0, 500).tolist()
    shifted = rng.normal(1.5, 1.0, 500).tolist()

    rec = compute_feature_drift(
        tenant_id="tenant_a",
        model_id="churn_xgb_v2",
        feature_name="avg_basket_vnd",
        window_date=date(2026, 12, 25),
        baseline=base,
        production=shifted,
        computed_at=datetime(2026, 12, 25, 4, 0, 0, tzinfo=timezone.utc),
    )
    assert rec.drift_status == "critical"
    assert 0.0 <= rec.ks_stat <= 1.0 and rec.ks_stat > 0.3
    assert 0.0 <= rec.ks_p_value <= 1.0 and rec.ks_p_value < 0.01

    # Warning #2: NaN/inf values MUST be filtered before ks_2samp so ks_stat does NOT collapse to fake 0.0
    rec_nan = compute_feature_drift(
        tenant_id="tenant_a",
        model_id="churn_xgb_v2",
        feature_name="avg_basket_vnd",
        window_date=date(2026, 12, 25),
        baseline=[float("nan"), *base, float("inf")],
        production=[float("-inf"), *shifted, float("nan")],
    )
    assert rec_nan.drift_status == "critical"
    assert rec_nan.ks_stat == pytest.approx(rec.ks_stat, rel=1e-6)
    assert rec_nan.ks_stat > 0.3
    assert rec_nan.ks_p_value < 0.01

    assert_batch_writer_role("emlp_batch_writer")
    for ro_role in ("emlp_ro_bi", "ro_analytics", "readonly_user"):
        with pytest.raises(PermissionError):
            assert_batch_writer_role(ro_role)


def test_run_drift_batch_job_idempotent_upsert_sql_and_commit() -> None:
    executed: list[tuple[str, Any]] = []
    state = {"committed": False, "closed": False}

    class _FakeCur:
        def __init__(self, role: str) -> None:
            self._role = role
            self._last: Any = None

        def __enter__(self) -> _FakeCur:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def execute(self, sql: str, params: Any = None) -> None:
            executed.append((sql, params))
            if sql == "SELECT current_user":
                self._last = (self._role,)

        def fetchone(self) -> Any:
            return self._last

    class _FakeConn:
        def __init__(self, role: str) -> None:
            self._role = role

        def cursor(self) -> _FakeCur:
            return _FakeCur(self._role)

        def commit(self) -> None:
            state["committed"] = True

        def rollback(self) -> None:
            state["committed"] = False

        def close(self) -> None:
            state["closed"] = True

    samples = [
        {
            "tenant_id": "tenant_a",
            "model_id": "churn_xgb_v2",
            "feature_name": "order_freq_30d",
            "baseline": [1.0, 2.0, 3.0, 4.0, 5.0] * 10,
            "production": [1.0, 2.0, 3.0, 4.0, 5.0] * 10,
        },
        {
            "tenant_id": "tenant_b",
            "model_id": "churn_xgb_v2",
            "feature_name": "days_since_last_tx",
            "baseline": [1.0, 2.0, 3.0, 4.0, 5.0] * 10,
            "production": [15.0, 16.0, 17.0, 18.0, 19.0] * 10,
        },
    ]
    records = run_drift_batch_job(
        samples,
        window_date=date(2026, 12, 25),
        connection_factory=lambda: _FakeConn("emlp_batch_writer"),
    )
    assert len(records) == 2
    assert records[0].drift_status == "stable"
    assert records[1].drift_status == "critical"
    assert state["committed"] is True and state["closed"] is True
    upsert_calls = [q for q, _ in executed if "ON CONFLICT" in q]
    assert len(upsert_calls) == 2
    assert upsert_calls[0] == UPSERT_DRIFT_SQL

    # Reject emlp_ro_bi at runtime DB role check
    with pytest.raises(PermissionError):
        upsert_drift_metrics(records, connection_factory=lambda: _FakeConn("emlp_ro_bi"))
