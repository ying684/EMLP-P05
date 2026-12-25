"""Zero-PII profiler & Runtime Outbound PII Scanner/Redactor (v1.1.0)."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import re
from typing import Any

from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pandera_checks import ALLOWED_COL_KEYS, FORBIDDEN_COL_KEYS

FORBIDDEN_TOP = frozenset({"sample_values", "raw_rows", "pii_samples"})
SCAN_STATUSES = frozenset({"passed_clean", "redacted_clean"})
PII_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password", "dia_chi"}
)
PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("VN_PHONE", re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{8}(?!\d)")),
    ("VN_CCCD", re.compile(r"(?<!\d)0\d{11}(?!\d)")),
)


def detect_pii_canary_in_payload(payload: dict[str, object]) -> list[str]:
    blob = json.dumps(payload, ensure_ascii=False)
    return [label for label, rx in PII_PATTERNS if rx.search(blob)]


def scan_and_redact_outbound_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Runtime Outbound PII Scanner & Redactor across entire LLM payload."""
    redacted: list[str] = []

    def _walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [_walk(v) for v in node]
        if isinstance(node, str):
            for label, rx in PII_PATTERNS:
                if rx.search(node):
                    if label not in redacted:
                        redacted.append(label)
                    node = rx.sub(f"[REDACTED_{label}]", node)
        return node

    cleaned: dict[str, Any] = _walk(copy.deepcopy(payload))
    if isinstance(cleaned.get("output_intent"), dict):
        cleaned["output_intent"]["pii_scan_status"] = "redacted_clean" if redacted else "passed_clean"
    if detect_pii_canary_in_payload(cleaned):
        raise ValueError("Outbound PII redactor failed to clear canaries")
    return cleaned, redacted


def assert_zero_pii_payload(profile_payload: dict[str, object]) -> None:
    if FORBIDDEN_TOP.intersection(profile_payload):
        raise ValueError("Zero-PII gate violation: forbidden top keys")
    intent = profile_payload.get("output_intent")
    if not isinstance(intent, dict) or intent.get("pii_scan_status") not in SCAN_STATUSES:
        raise ValueError("Zero-PII gate violation: invalid pii_scan_status")
    cols = profile_payload.get("columns")
    if not isinstance(cols, list) or not cols:
        raise ValueError("DataProfile requires non-empty columns")
    for col in cols:
        if not isinstance(col, dict):
            raise ValueError("Column must be a mapping")
        if FORBIDDEN_COL_KEYS.intersection(col) or set(col) - ALLOWED_COL_KEYS:
            raise ValueError(f"Zero-PII gate violation: disallowed keys on {col.get('name')!r}")
        if col.get("is_pii_dropped") is not False:
            raise ValueError(f"Zero-PII gate violation: is_pii_dropped must be false")
    hits = detect_pii_canary_in_payload(profile_payload)
    if hits:
        raise ValueError(f"Zero-PII gate violation: canary patterns {hits}")


def strip_pii_and_profile(
    dataset_id: str,
    raw_columns: list[dict[str, object]],
    output_intent: dict[str, object],
    row_count: int | None = None,
    rls_tenant_column: str = "tenant_id",
    freshness: dict[str, object] | None = None,
    redact_outbound_pii: bool = True,
) -> dict[str, object]:
    intent = validate_output_intent(output_intent)
    cols = [
        {"name": str(r["name"]), "dtype": str(r["dtype"]), "null_pct": float(r["null_pct"]),
         "distinct_count": int(r["distinct_count"]), "is_pii_dropped": False}
        for r in raw_columns if not any(t in str(r["name"]).lower() for t in PII_TOKENS)
    ]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh = dict(freshness) if freshness else {
        "max_event_time": now, "profiled_at": now, "lag_hours": 0.0, "sla_hours": 24.0, "is_stale": False,
    }
    rows = row_count if row_count is not None else max((int(c["distinct_count"]) for c in cols), default=0)
    payload: dict[str, Any] = {
        "schema_version": "1.1.0", "dataset_id": dataset_id, "rls_tenant_column": rls_tenant_column,
        "source_view_mode": "curated_no_pii_view", "row_count": int(rows), "freshness": fresh,
        "output_intent": {
            "dashboard_layer": intent.dashboard_layer, "business_goal": intent.business_goal,
            "target_kpis": list(intent.target_kpis), "time_column": intent.time_column,
            "pii_scan_status": intent.pii_scan_status,
        },
        "columns": cols,
    }
    if redact_outbound_pii:
        payload, _ = scan_and_redact_outbound_payload(payload)
    assert_zero_pii_payload(payload)
    return payload
