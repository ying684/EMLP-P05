"""Phase 0 stub: Column metadata constraint checks (Pandera integration in Phase 1)."""

from __future__ import annotations

ALLOWED_DTYPES = frozenset(
    {"integer", "float", "boolean", "string", "date", "timestamp", "categorical"}
)


def check_column_metadata(columns: list[dict[str, object]]) -> list[str]:
    """Validate structural column metadata ranges without inspecting raw row values."""
    errors: list[str] = []
    for idx, col in enumerate(columns):
        name = col.get("name")
        dtype = col.get("dtype")
        null_pct = col.get("null_pct")
        distinct = col.get("distinct_count")
        if not isinstance(name, str) or not name:
            errors.append(f"columns[{idx}]: missing column name")
        if dtype not in ALLOWED_DTYPES:
            errors.append(f"columns[{idx}]: unsupported dtype {dtype!r}")
        if not isinstance(null_pct, (int, float)) or not (0.0 <= float(null_pct) <= 100.0):
            errors.append(f"columns[{idx}]: null_pct must be between 0 and 100")
        if not isinstance(distinct, int) or isinstance(distinct, bool) or distinct < 0:
            errors.append(f"columns[{idx}]: distinct_count must be a non-negative integer")
        if "sample_values" in col:
            errors.append(f"columns[{idx}]: sample_values is strictly forbidden")
    return errors
