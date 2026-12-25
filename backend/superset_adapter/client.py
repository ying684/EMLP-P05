"""Apache Superset 6.1.0 REST API Domain Client built on SupersetSessionBase."""

from __future__ import annotations

import copy
import json
from typing import Any

from backend.superset_adapter.chart_builder import build_paginated_table_payloads
from backend.superset_adapter.http_session import (
    DEFAULT_TIMEOUT_SECONDS,
    WRITE_METHODS,
    SupersetAPIError,
    SupersetSessionBase,
)

__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "SupersetAPIError",
    "SupersetClient",
    "WRITE_METHODS",
    "build_paginated_table_payloads",
]


class SupersetClient(SupersetSessionBase):
    """Domain REST operations on Apache Superset 6.1.0 (datasets, charts, dashboards, embed, guest tokens)."""

    def find_dataset(self, table_name: str) -> dict[str, Any]:
        """Look up a registered Superset dataset by exact table/view name."""
        q = json.dumps({"filters": [{"col": "table_name", "opr": "eq", "value": table_name}]})
        items = self.request("GET", "/api/v1/dataset/", params={"q": q}).get("result") or []
        for item in items:
            if item.get("table_name") == table_name:
                return dict(item)
        raise LookupError(f"Superset dataset not found: {table_name!r}")

    def get_dataset(self, dataset_pk: int) -> dict[str, Any]:
        """Fetch full Superset dataset metadata (incl. column filterable/groupby flags) via GET /api/v1/dataset/{pk}."""
        resp = self.request("GET", f"/api/v1/dataset/{int(dataset_pk)}")
        result = resp.get("result")
        return dict(result) if isinstance(result, dict) else dict(resp)

    def refresh_dataset(self, dataset_pk: int) -> dict[str, Any]:
        """Refresh Superset dataset columns from PostgreSQL via PUT /api/v1/dataset/{pk}/refresh."""
        return self.request("PUT", f"/api/v1/dataset/{int(dataset_pk)}/refresh")

    def update_dataset_columns(
        self,
        dataset_pk: int,
        columns: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Update dataset columns via PUT /api/v1/dataset/{pk} (restores filterable/groupby for Issue #24136)."""
        if not columns:
            raise ValueError("columns must be a non-empty list")
        return self.request(
            "PUT",
            f"/api/v1/dataset/{int(dataset_pk)}",
            json_body={"columns": list(columns)},
        )

    def create_chart(
        self,
        *,
        slice_name: str,
        viz_type: str,
        datasource_id: int,
        params: dict[str, Any],
        query_context: dict[str, Any],
        datasource_type: str = "table",
        dashboards: list[int] | None = None,
    ) -> dict[str, Any]:
        """Create a Superset 6.1.0 chart with both params and query_context populated."""
        if not params or not query_context:
            raise ValueError("Both params and query_context are required (Superset Issues #27177/#47651)")
        payload: dict[str, Any] = {
            "slice_name": slice_name,
            "viz_type": viz_type,
            "datasource_id": int(datasource_id),
            "datasource_type": datasource_type,
            "params": json.dumps(params, sort_keys=True),
            "query_context": json.dumps(query_context, sort_keys=True),
        }
        if dashboards is not None:
            payload["dashboards"] = [int(d) for d in dashboards]
        return self.request("POST", "/api/v1/chart/", json_body=payload)

    def update_chart_dashboards(
        self,
        chart_id: int,
        dashboard_ids: list[int],
        *,
        params: dict[str, Any] | None = None,
        query_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update chart dashboard links via PUT /api/v1/chart/{id} (avoids Issue #32966 chart drop)."""
        payload: dict[str, Any] = {"dashboards": [int(d) for d in dashboard_ids]}
        if params is not None:
            payload["params"] = json.dumps(params, sort_keys=True)
        if query_context is not None:
            payload["query_context"] = json.dumps(query_context, sort_keys=True)
        return self.request("PUT", f"/api/v1/chart/{int(chart_id)}", json_body=payload)

    def create_dashboard(
        self,
        *,
        dashboard_title: str,
        slug: str,
        position_json: dict[str, Any],
        published: bool = True,
        json_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a Superset 6.1.0 dashboard via POST /api/v1/dashboard/."""
        payload: dict[str, Any] = {
            "dashboard_title": dashboard_title,
            "slug": slug,
            "position_json": json.dumps(position_json, sort_keys=True),
            "published": bool(published),
        }
        if json_metadata is not None:
            payload["json_metadata"] = json.dumps(json_metadata, sort_keys=True)
        return self.request("POST", "/api/v1/dashboard/", json_body=payload)

    def enable_embedded_dashboard(self, dashboard_id: int, allowed_domains: list[str]) -> dict[str, Any]:
        """Enable embedded mode on dashboard via POST /api/v1/dashboard/{id}/embedded."""
        if not allowed_domains:
            raise ValueError("allowed_domains must be non-empty")
        return self.request("POST", f"/api/v1/dashboard/{int(dashboard_id)}/embedded", json_body={"allowed_domains": list(allowed_domains)})

    def query_chart_sql(self, query_context: dict[str, Any]) -> list[str]:
        """Compile real SQL via POST /api/v1/chart/data with result_type='query' (no DB execution)."""
        payload = copy.deepcopy(query_context)
        payload["result_type"] = "query"
        data = self.request("POST", "/api/v1/chart/data", json_body=payload)
        sqls = [str(item["query"]).strip() for item in (data.get("result") or []) if item.get("query")]
        if not sqls:
            raise SupersetAPIError(500, "Superset result_type='query' returned no SQL statements", payload=data)
        return sqls

    def query_chart_data(self, query_context: dict[str, Any]) -> dict[str, Any]:
        """Execute POST /api/v1/chart/data using the active session and CSRF headers."""
        return self.request("POST", "/api/v1/chart/data", json_body=query_context)

    def issue_guest_token(
        self,
        *,
        user: dict[str, str],
        resources: list[dict[str, str]],
        rls: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Mint a Superset 6.1.0 Guest Token via POST /api/v1/security/guest_token/."""
        return self.request("POST", "/api/v1/security/guest_token/", json_body={"user": user, "resources": resources, "rls": rls})

    def delete_chart(self, chart_id: int) -> dict[str, Any]:
        return self.request("DELETE", f"/api/v1/chart/{int(chart_id)}")

    def delete_dashboard(self, dashboard_id: int) -> dict[str, Any]:
        return self.request("DELETE", f"/api/v1/dashboard/{int(dashboard_id)}")
