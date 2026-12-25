"""Deterministic Superset v2 12-column position_json grid builder & canonical SHA-256 digests."""

from __future__ import annotations

import hashlib
import json
from typing import Any

SAFE_LAYOUT_PRESETS: frozenset[str] = frozenset(
    {"kpi_top_trend_grid", "executive_2x2", "feature_drift_split", "table_detail_focus"}
)


def compute_spec_digest(dashboard_spec: dict[str, Any]) -> str:
    """Return deterministic SHA-256 hex digest of a DashboardSpec payload."""
    canonical = json.dumps(dashboard_spec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_schema_snapshot_hash(column_snapshot: list[dict[str, str]]) -> str:
    """Return deterministic SHA-256 hex digest of a dataset column_snapshot list."""
    canonical = json.dumps(column_snapshot, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_position_json(
    compiled_charts: list[dict[str, Any]],
    layout_preset: str,
) -> dict[str, Any]:
    """Build deterministic Superset v2 position_json: ROOT_ID -> GRID_ID -> ROW-n -> COLUMN-n-m -> CHART-<id>."""
    if layout_preset not in SAFE_LAYOUT_PRESETS:
        raise ValueError(f"Unsupported layout_preset: {layout_preset!r}")

    position: dict[str, Any] = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
        "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": []},
    }

    rows: list[list[tuple[int | str, str, int]]] = []
    current_row: list[tuple[int | str, str, int]] = []
    current_width = 0

    for chart in compiled_charts:
        default_width = (
            12
            if layout_preset == "table_detail_focus"
            else (4 if chart.get("viz_type") == "big_number_total" else 6)
        )
        width = int(chart.get("grid_width") or default_width)
        if not (2 <= width <= 12):
            raise ValueError(f"Chart grid_width must be in 2..12, got {width}")
        if current_width + width > 12 and current_row:
            rows.append(current_row)
            current_row = []
            current_width = 0
        raw_id = chart.get("superset_chart_id")
        chart_ref: int | str = int(raw_id) if isinstance(raw_id, int) and not isinstance(raw_id, bool) else str(chart["chart_id"])
        slice_name = str(chart.get("title") or chart.get("slice_name") or chart["chart_id"])
        current_row.append((chart_ref, slice_name, width))
        current_width += width

    if current_row:
        rows.append(current_row)

    for row_idx, row_items in enumerate(rows, start=1):
        row_total = sum(w for _, _, w in row_items)
        if row_total < 12:
            last_ref, last_title, last_w = row_items[-1]
            row_items[-1] = (last_ref, last_title, last_w + (12 - row_total))

        row_id = f"ROW-{row_idx}"
        position["GRID_ID"]["children"].append(row_id)
        col_node_ids: list[str] = []

        for col_idx, (chart_ref, slice_name, width) in enumerate(row_items, start=1):
            col_id = f"COLUMN-{row_idx}-{col_idx}"
            chart_node_id = f"CHART-{chart_ref}"
            col_node_ids.append(col_id)

            position[col_id] = {
                "type": "COLUMN",
                "id": col_id,
                "children": [chart_node_id],
                "meta": {"background": "BACKGROUND_TRANSPARENT", "width": width},
            }
            position[chart_node_id] = {
                "type": "CHART",
                "id": chart_node_id,
                "children": [],
                "meta": {
                    "chartId": chart_ref,
                    "width": width,
                    "height": 50,
                    "sliceName": slice_name,
                },
            }

        position[row_id] = {
            "type": "ROW",
            "id": row_id,
            "children": col_node_ids,
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }

    return position
