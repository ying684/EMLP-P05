"""Zero-PII profiler delegating outbound PII scanning to pii_redactor."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone

from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pandera_checks import check_column_metadata
from backend.verifier.pii_redactor import scan_and_redact_outbound_payload

FORBIDDEN_TOP = frozenset(("sample_values", "raw_rows", "pii_samples"))
SCAN_STATUSES = frozenset(("passed_clean", "redacted_clean"))
PII_TOKENS = frozenset("email phone so_dien_thoai sdt full_name ho_ten cccd cmnd ssn password dia_chi".split())


def detect_pii_canary_in_payload(payload: dict[str, object]) -> list[str]:
    return scan_and_redact_outbound_payload(dict(payload), policy="redact")[1]


def assert_zero_pii_payload(payload: dict[str, object]) -> None:
    intent, cols = payload.get("output_intent"), payload.get("columns")
    if FORBIDDEN_TOP.intersection(payload):
        raise ValueError("Zero-PII: forbidden top keys")
    if not isinstance(intent, dict) or intent.get("pii_scan_status") not in SCAN_STATUSES:
        raise ValueError("Zero-PII: bad pii_scan_status")
    if not isinstance(cols, list) or not cols or not all(isinstance(c, dict) for c in cols):
        raise ValueError("Zero-PII: invalid columns")
    errs = check_column_metadata(cols)
    if errs:
        raise ValueError(f"Zero-PII: {errs[0]}")
    hits = detect_pii_canary_in_payload(payload)
    if hits:
        raise ValueError(f"Zero-PII: canary {hits}")


def strip_pii_and_profile(
    dataset_id: str, raw_columns: list[dict[str, object]], output_intent: dict[str, object],
    row_count: int | None = None, rls_tenant_column: str = "tenant_id",
    freshness: dict[str, object] | None = None, redact_outbound_pii: bool = True,
) -> dict[str, object]:
    intent = validate_output_intent(output_intent)
    cols = [
        {"name": str(r["name"]), "dtype": str(r["dtype"]), "null_pct": float(r["null_pct"]),
         "distinct_count": int(r["distinct_count"]), "is_pii_dropped": False}
        for r in raw_columns if not any(t in str(r["name"]).lower() for t in PII_TOKENS)
    ]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh = dict(freshness) if freshness else {"max_event_time": now, "profiled_at": now, "lag_hours": 0.0, "sla_hours": 24.0, "is_stale": False}
    rows = row_count if row_count is not None else max((int(c["distinct_count"]) for c in cols), default=0)
    payload: dict[str, object] = {
        "schema_version": "1.1.0", "dataset_id": dataset_id, "rls_tenant_column": rls_tenant_column,
        "source_view_mode": "curated_no_pii_view", "row_count": int(rows), "freshness": fresh,
        "output_intent": {**asdict(intent), "target_kpis": list(intent.target_kpis)}, "columns": cols,
    }
    if redact_outbound_pii:
        payload, _ = scan_and_redact_outbound_payload(payload)
    assert_zero_pii_payload(payload)
    return payload
