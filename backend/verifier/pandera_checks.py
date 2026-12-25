"""Column metadata checks for strict 5-key v1.1.0 DataProfile schema."""

from __future__ import annotations

ALLOWED_DTYPES = frozenset({"integer", "float", "boolean", "string", "date", "timestamp", "categorical"})
ALLOWED_COL_KEYS = frozenset({"name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"})
FORBIDDEN_COL_KEYS = frozenset({"min", "max", "mean", "sample_values"})


def check_column_metadata(columns: list[dict[str, object]]) -> list[str]:
    """Validate structural column metadata without inspecting raw rows."""
    errors: list[str] = []
    for idx, col in enumerate(columns):
        if not isinstance(col.get("name"), str) or not col["name"]:
            errors.append(f"columns[{idx}]: missing name")
        if col.get("dtype") not in ALLOWED_DTYPES:
            errors.append(f"columns[{idx}]: bad dtype")
        null_pct = col.get("null_pct")
        if not isinstance(null_pct, (int, float)) or isinstance(null_pct, bool) or not (0.0 <= float(null_pct) <= 100.0):
            errors.append(f"columns[{idx}]: null_pct out of range")
        distinct = col.get("distinct_count")
        if not isinstance(distinct, int) or isinstance(distinct, bool) or distinct < 0:
            errors.append(f"columns[{idx}]: bad distinct_count")
        if col.get("is_pii_dropped") is not False:
            errors.append(f"columns[{idx}]: is_pii_dropped must be false")
        if FORBIDDEN_COL_KEYS.intersection(col.keys()) or set(col.keys()) - ALLOWED_COL_KEYS:
            errors.append(f"columns[{idx}]: disallowed keys")
    return errors
