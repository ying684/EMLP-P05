"""Webhook HMAC-SHA256 verification, Superset column normalization, Issue #24136 restore & active drift diff."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from backend.superset_adapter.position_grid import compute_schema_snapshot_hash

WEBHOOK_SIGNATURE_HEADER = "X-EMLP-Signature"
_NUMERIC_DTYPES = frozenset({"integer", "float"})
_TEMPORAL_DTYPES = frozenset({"date", "timestamp"})
_PII_COL_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password"}
)
_DATASET_COL_PUT_KEYS = (
    "id",
    "column_name",
    "description",
    "expression",
    "extra",
    "filterable",
    "groupby",
    "is_active",
    "is_dttm",
    "python_date_format",
    "type",
    "verbose_name",
)


def compute_webhook_hmac_signature(raw_body: bytes, secret: str) -> str:
    """Compute hex HMAC-SHA256 signature for webhook payload verification."""
    if not secret:
        raise ValueError("Webhook HMAC secret must be non-empty")
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_webhook_hmac_signature(raw_body: bytes, signature_header: str | None, secret: str) -> bool:
    """Constant-time HMAC-SHA256 verification using hmac.compare_digest."""
    if not secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:].strip()
    if not provided:
        return False
    return hmac.compare_digest(compute_webhook_hmac_signature(raw_body, secret).lower(), provided.lower())


def map_sql_type_to_contract_dtype(sql_type: str | None) -> str:
    raw = (sql_type or "").strip().lower()
    if any(t in raw for t in ("bigint", "smallint", "int")):
        return "integer"
    if any(t in raw for t in ("numeric", "decimal", "double", "float", "real", "money")):
        return "float"
    if "bool" in raw:
        return "boolean"
    if "timestamp" in raw or "datetime" in raw:
        return "timestamp"
    if raw == "date" or raw.startswith("date"):
        return "date"
    return "string"


def normalize_superset_columns(dataset_payload: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, dict[str, bool]]]:
    """Extract normalized non-PII Contract 3 column_snapshot and filterable/groupby flags."""
    snapshot: list[dict[str, str]] = []
    flags: dict[str, dict[str, bool]] = {}
    for col in dataset_payload.get("columns") or []:
        name = str(col.get("column_name") or "").strip()
        if not name or any(tok in name.lower() for tok in _PII_COL_TOKENS):
            continue
        snapshot.append({"name": name, "dtype": map_sql_type_to_contract_dtype(col.get("type"))})
        flags[name] = {"filterable": bool(col.get("filterable", True)), "groupby": bool(col.get("groupby", True))}
    return snapshot, flags


def detect_filterable_groupby_resets(
    pre_flags: dict[str, dict[str, bool]],
    post_dataset: dict[str, Any],
) -> tuple[list[str], list[dict[str, Any]]]:
    """Detect Superset Issue #24136 filterable/groupby resets and return safe PUT columns payload."""
    restored_names: list[str] = []
    sanitized_cols: list[dict[str, Any]] = []
    for col in post_dataset.get("columns") or []:
        name = str(col.get("column_name") or "").strip()
        clean_col = {k: col[k] for k in _DATASET_COL_PUT_KEYS if k in col and col[k] is not None}
        if not clean_col.get("column_name"):
            continue
        prev = pre_flags.get(name)
        if prev is not None and (
            prev["filterable"] != bool(col.get("filterable", False))
            or prev["groupby"] != bool(col.get("groupby", False))
        ):
            clean_col["filterable"] = prev["filterable"]
            clean_col["groupby"] = prev["groupby"]
            restored_names.append(name)
        sanitized_cols.append(clean_col)
    return sorted(restored_names), sanitized_cols


def extract_spec_used_columns(
    approved_spec: dict[str, Any],
    *,
    rls_tenant_column: str | None = None,
) -> dict[str, set[str]]:
    all_cols: set[str] = {rls_tenant_column} if rls_tenant_column else set()
    numeric_agg: set[str] = set()
    temporal: set[str] = set()
    for ch in approved_spec.get("charts") or []:
        for m in ch.get("metrics") or []:
            col = str(m.get("column") or "").strip()
            if col:
                all_cols.add(col)
                if str(m.get("aggregate") or "") in {"SUM", "AVG"}:
                    numeric_agg.add(col)
        for dim in ch.get("dimensions") or []:
            if dim:
                all_cols.add(str(dim))
        if ch.get("time_column"):
            tcol = str(ch["time_column"])
            all_cols.add(tcol)
            temporal.add(tcol)
        for flt in ch.get("filters") or []:
            if flt.get("column"):
                all_cols.add(str(flt["column"]))
    return {"all": all_cols, "numeric_agg": numeric_agg, "temporal": temporal}


def diff_active_schema_drift(
    approved_spec: dict[str, Any],
    prior_snapshot: list[dict[str, str]],
    current_snapshot: list[dict[str, str]],
    *,
    rls_tenant_column: str = "tenant_id",
) -> dict[str, Any]:
    prior_map = {str(c["name"]): str(c["dtype"]) for c in prior_snapshot}
    current_map = {str(c["name"]): str(c["dtype"]) for c in current_snapshot}
    used = extract_spec_used_columns(approved_spec, rls_tenant_column=rls_tenant_column)

    broken: set[str] = set()
    for col in used["all"]:
        if col not in current_map:
            broken.add(col)
        elif col in used["numeric_agg"] and current_map[col] not in _NUMERIC_DTYPES:
            broken.add(col)
        elif col in used["temporal"] and current_map[col] not in _TEMPORAL_DTYPES:
            broken.add(col)
        elif col in prior_map and prior_map[col] != current_map[col]:
            broken.add(col)

    return {
        "breaking": bool(broken),
        "broken_columns": sorted(broken),
        "removed_unused_columns": sorted(c for c in prior_map if c not in current_map and c not in used["all"]),
        "added_columns": sorted(c for c in current_map if c not in prior_map),
        "schema_snapshot_hash": compute_schema_snapshot_hash(current_snapshot),
    }
