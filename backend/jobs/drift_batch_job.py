"""Batch Drift PSI/KS Job writing idempotently to PostgreSQL model_drift_metrics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import math
from typing import Any, Callable, Sequence
from urllib.parse import urlparse

import numpy as np
import psycopg
from scipy.stats import ks_2samp

DEFAULT_NUM_BINS = 10
DEFAULT_EPS = 1e-6
PSI_WARNING_THRESHOLD = 0.10
PSI_CRITICAL_THRESHOLD = 0.25
READONLY_ROLE_PREFIXES = ("emlp_ro_", "ro_", "readonly_")

UPSERT_DRIFT_SQL = """
INSERT INTO model_drift_metrics (
    tenant_id, model_id, feature_name, window_date,
    psi_value, ks_stat, ks_p_value, drift_status, computed_at
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (tenant_id, model_id, feature_name, window_date) DO UPDATE SET
    psi_value    = EXCLUDED.psi_value,
    ks_stat      = EXCLUDED.ks_stat,
    ks_p_value   = EXCLUDED.ks_p_value,
    drift_status = EXCLUDED.drift_status,
    computed_at  = EXCLUDED.computed_at
"""


@dataclass(frozen=True)
class DriftMetricRecord:
    tenant_id: str
    model_id: str
    feature_name: str
    window_date: date
    psi_value: float
    ks_stat: float
    ks_p_value: float
    drift_status: str
    computed_at: datetime

    def as_db_tuple(self) -> tuple[Any, ...]:
        return (
            self.tenant_id,
            self.model_id,
            self.feature_name,
            self.window_date,
            self.psi_value,
            self.ks_stat,
            self.ks_p_value,
            self.drift_status,
            self.computed_at,
        )


def assert_batch_writer_role(role_name: str) -> None:
    """Enforce dedicated batch writer account strictly separated from read-only emlp_ro_bi."""
    norm = role_name.strip().lower()
    if not norm or norm.startswith(READONLY_ROLE_PREFIXES):
        raise PermissionError(
            f"Drift batch writer MUST NOT use read-only BI role {role_name!r}; use a dedicated writer account."
        )


def _extract_dsn_username(dsn: str) -> str | None:
    parsed = urlparse(dsn)
    if parsed.username:
        return parsed.username
    try:
        info = psycopg.conninfo.conninfo_to_dict(dsn)
    except psycopg.ProgrammingError:
        return None
    user = info.get("user")
    return str(user) if user else None


def classify_psi(psi_value: float) -> str:
    """Classify PSI into stable (<0.10), warning (0.10..0.25), or critical (>=0.25)."""
    if not math.isfinite(psi_value) or psi_value < 0.0:
        raise ValueError(f"psi_value must be finite and >= 0.0, got {psi_value!r}")
    if psi_value < PSI_WARNING_THRESHOLD:
        return "stable"
    if psi_value < PSI_CRITICAL_THRESHOLD:
        return "warning"
    return "critical"


def compute_psi(
    baseline: Sequence[float],
    production: Sequence[float],
    *,
    num_bins: int = DEFAULT_NUM_BINS,
    eps: float = DEFAULT_EPS,
) -> float:
    """Compute Population Stability Index using baseline quantile bins and eps=1e-6 floor."""
    if num_bins < 2:
        raise ValueError("num_bins must be >= 2")
    if eps <= 0.0:
        raise ValueError("eps must be > 0")

    base_arr = np.asarray(baseline, dtype=np.float64)
    prod_arr = np.asarray(production, dtype=np.float64)
    base_arr = base_arr[np.isfinite(base_arr)]
    prod_arr = prod_arr[np.isfinite(prod_arr)]
    if base_arr.size < 2 or prod_arr.size < 2:
        raise ValueError("baseline and production must each contain at least 2 finite numeric samples")

    quantiles = np.linspace(0.0, 1.0, num_bins + 1)
    raw_edges = np.quantile(base_arr, quantiles)
    inner_edges = np.unique(raw_edges[1:-1])
    edges = np.concatenate(([-np.inf], inner_edges, [np.inf]))

    base_counts, _ = np.histogram(base_arr, bins=edges)
    prod_counts, _ = np.histogram(prod_arr, bins=edges)

    expected_pct = np.maximum(base_counts.astype(np.float64) / float(base_arr.size), eps)
    actual_pct = np.maximum(prod_counts.astype(np.float64) / float(prod_arr.size), eps)

    psi = float(np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct)))
    return round(max(0.0, psi), 6)


def compute_feature_drift(
    *,
    tenant_id: str,
    model_id: str,
    feature_name: str,
    window_date: date,
    baseline: Sequence[float],
    production: Sequence[float],
    num_bins: int = DEFAULT_NUM_BINS,
    eps: float = DEFAULT_EPS,
    computed_at: datetime | None = None,
) -> DriftMetricRecord:
    """Compute PSI (10 quantile bins) and 2-sample KS test on finite numeric samples."""
    base_arr = np.asarray(baseline, dtype=np.float64)
    prod_arr = np.asarray(production, dtype=np.float64)
    base_clean = base_arr[np.isfinite(base_arr)]
    prod_clean = prod_arr[np.isfinite(prod_arr)]
    if base_clean.size < 2 or prod_clean.size < 2:
        raise ValueError("baseline and production must each contain at least 2 finite numeric samples")

    psi_val = compute_psi(base_clean, prod_clean, num_bins=num_bins, eps=eps)
    ks_res = ks_2samp(base_clean, prod_clean)
    ks_stat = round(min(1.0, max(0.0, float(ks_res.statistic))), 6)
    ks_p = round(min(1.0, max(0.0, float(ks_res.pvalue))), 6)
    ts = computed_at or datetime.now(timezone.utc)
    return DriftMetricRecord(
        tenant_id=tenant_id.strip(),
        model_id=model_id.strip(),
        feature_name=feature_name.strip(),
        window_date=window_date,
        psi_value=psi_val,
        ks_stat=ks_stat,
        ks_p_value=ks_p,
        drift_status=classify_psi(psi_val),
        computed_at=ts,
    )


def upsert_drift_metrics(
    records: Sequence[DriftMetricRecord],
    *,
    writer_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
) -> int:
    """Idempotently upsert DriftMetricRecord items into model_drift_metrics via dedicated writer DB role."""
    if not records:
        return 0
    if connection_factory is None:
        if not writer_dsn:
            raise ValueError("writer_dsn or connection_factory is required")
        dsn_user = _extract_dsn_username(writer_dsn)
        if dsn_user:
            assert_batch_writer_role(dsn_user)

        def _connect() -> Any:
            return psycopg.connect(writer_dsn, connect_timeout=10, autocommit=False)

        connection_factory = _connect

    conn = connection_factory()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_user")
            db_user = str(cur.fetchone()[0])
            assert_batch_writer_role(db_user)
            for rec in records:
                cur.execute(UPSERT_DRIFT_SQL, rec.as_db_tuple())
        conn.commit()
    except Exception:
        if hasattr(conn, "rollback"):
            conn.rollback()
        raise
    finally:
        conn.close()
    return len(records)


def run_drift_batch_job(
    tenant_feature_samples: Sequence[dict[str, Any]],
    *,
    window_date: date,
    writer_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    computed_at: datetime | None = None,
) -> list[DriftMetricRecord]:
    """Compute PSI/KS per tenant/feature and idempotently persist into model_drift_metrics."""
    ts = computed_at or datetime.now(timezone.utc)
    records = [
        compute_feature_drift(
            tenant_id=str(item["tenant_id"]),
            model_id=str(item["model_id"]),
            feature_name=str(item["feature_name"]),
            window_date=window_date,
            baseline=item["baseline"],
            production=item["production"],
            computed_at=ts,
        )
        for item in tenant_feature_samples
    ]
    upsert_drift_metrics(records, writer_dsn=writer_dsn, connection_factory=connection_factory)
    return records
