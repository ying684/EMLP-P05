"""Live Superset 6.1.0 Dashboard Publisher emitting validated Contract 3 EmbedPublishSpec."""

from __future__ import annotations

import os
from typing import Any

from backend.superset_adapter.chart_builder import build_chart_superset_payloads, compile_chart_spec
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.position_grid import SAFE_LAYOUT_PRESETS, build_position_json
from backend.superset_adapter.publish_spec import (
    build_embed_publish_spec,
    validate_embed_publish_spec,
)


def _resolve_allowed_domains(allowed_domains: list[str] | None) -> list[str]:
    if allowed_domains is not None:
        return list(allowed_domains)
    raw = os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com")
    return [o.strip() for o in raw.split(",") if o.strip()]


def publish_dashboard_to_superset(
    client: SupersetClient,
    dashboard_spec: dict[str, Any],
    *,
    column_snapshot: list[dict[str, str]],
    allowed_domains: list[str] | None = None,
    rls_tenant_column: str = "tenant_id",
    token_ttl_seconds: int = 300,
    slug_override: str | None = None,
) -> dict[str, Any]:
    """Compile & publish DashboardSpec to Superset 6.1.0 and return validated Contract 3 EmbedPublishSpec."""
    charts_raw = dashboard_spec.get("charts")
    if not isinstance(charts_raw, list) or not charts_raw:
        raise ValueError("DashboardSpec must contain at least one chart")
    layout_preset = str(dashboard_spec.get("layout_preset") or "kpi_top_trend_grid")
    if layout_preset not in SAFE_LAYOUT_PRESETS:
        raise ValueError(f"Unsupported layout_preset: {layout_preset!r}")

    compiled_charts = [compile_chart_spec(c) for c in charts_raw]
    dataset_id = str(dashboard_spec["dataset_id"])
    dataset_pk = int(client.find_dataset(dataset_id)["id"])
    default_tr = str(dashboard_spec.get("time_range") or "No filter")

    created_charts: list[dict[str, Any]] = []
    for entry in compiled_charts:
        params, qctx = build_chart_superset_payloads(entry, dataset_pk, default_time_range=default_tr)
        resp = client.create_chart(
            slice_name=str(entry["title"]),
            viz_type=str(entry["viz_type"]),
            datasource_id=dataset_pk,
            params=params,
            query_context=qctx,
        )
        created_charts.append({**entry, "superset_chart_id": int(resp["id"]), "params": params, "query_context": qctx})

    position_json = build_position_json(created_charts, layout_preset)
    slug = (slug_override or str(dashboard_spec["dashboard_id"])).lower()
    dash_resp = client.create_dashboard(
        dashboard_title=str(dashboard_spec["title"]),
        slug=slug,
        position_json=position_json,
        published=True,
    )
    dashboard_pk = int(dash_resp["id"])

    # Link charts -> dashboard & refresh form_data dashboardId/slice_id (Issues #32966/#27177/#47651)
    for ch in created_charts:
        cid = int(ch["superset_chart_id"])
        params, qctx = build_chart_superset_payloads(
            ch, dataset_pk, default_time_range=default_tr, dashboard_id=dashboard_pk, slice_id=cid
        )
        client.update_chart_dashboards(cid, [dashboard_pk], params=params, query_context=qctx)
        ch["params"] = params
        ch["query_context"] = qctx

    domains = _resolve_allowed_domains(allowed_domains)
    embed_resp = client.enable_embedded_dashboard(dashboard_pk, domains)
    embed_result = embed_resp.get("result") if isinstance(embed_resp.get("result"), dict) else embed_resp
    embedded_uuid = str(embed_result["uuid"])

    publish_spec = build_embed_publish_spec(
        dashboard_id=dashboard_pk,
        dashboard_slug=slug,
        dashboard_layer=str(dashboard_spec["dashboard_layer"]),
        embedded_uuid=embedded_uuid,
        dataset_pk=dataset_pk,
        dataset_id=dataset_id,
        rls_tenant_column=rls_tenant_column,
        allowed_domains=domains,
        approved_spec=dashboard_spec,
        column_snapshot=column_snapshot,
        token_ttl_seconds=token_ttl_seconds,
    )
    validate_embed_publish_spec(publish_spec)
    return {
        "publish_spec": publish_spec,
        "dashboard_pk": dashboard_pk,
        "embedded_uuid": embedded_uuid,
        "dataset_pk": dataset_pk,
        "position_json": position_json,
        "charts": created_charts,
    }
