"""Apache Superset 6.1.0 REST API client using a single requests.Session with CSRF & Referer."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

import requests

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_TIMEOUT_SECONDS = 20.0


class SupersetAPIError(RuntimeError):
    """Raised when Apache Superset 6.1.0 REST API returns an unexpected error."""

    def __init__(self, status_code: int, message: str, payload: Any = None) -> None:
        super().__init__(f"Superset API HTTP {status_code}: {message}")
        self.status_code = status_code
        self.payload = payload


class SupersetClient:
    """Manage a single requests.Session for JWT login, CSRF token, and write API calls."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        session: requests.Session | None = None,
    ) -> None:
        parsed = urlparse(base_url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"Invalid Superset base_url: {base_url!r}")
        self.base_url = base_url.strip().rstrip("/")
        self.timeout = float(timeout)
        self.session = session or requests.Session()
        self._access_token: str | None = None
        self._csrf_token: str | None = None

    @property
    def access_token(self) -> str | None:
        return self._access_token

    @property
    def csrf_token(self) -> str | None:
        return self._csrf_token

    def close(self) -> None:
        self.session.close()

    def _url(self, path: str) -> str:
        clean = path if path.startswith("/") else f"/{path}"
        return f"{self.base_url}{clean}"

    def _build_headers(self, method: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        if method.upper() in WRITE_METHODS:
            if not self._csrf_token:
                raise RuntimeError("CSRF token missing; call login() or fetch_csrf_token() first")
            headers["X-CSRFToken"] = self._csrf_token
            headers["Referer"] = f"{self.base_url}/"
            headers["Content-Type"] = "application/json"
        if extra:
            headers.update(extra)
        return headers

    def _parse_response(self, resp: requests.Response) -> dict[str, Any]:
        try:
            data = resp.json()
        except ValueError:
            data = {"text": resp.text}
        if not resp.ok:
            msg = data.get("message") if isinstance(data, dict) else str(data)
            raise SupersetAPIError(resp.status_code, str(msg or resp.reason), payload=data)
        return data if isinstance(data, dict) else {"result": data}

    def login(self, username: str, password: str, *, provider: str = "db") -> dict[str, str]:
        """Authenticate via POST /api/v1/security/login then fetch session CSRF token."""
        if not username.strip() or not password:
            raise ValueError("Superset username and password are required")
        resp = self.session.post(
            self._url("/api/v1/security/login"),
            json={
                "username": username,
                "password": password,
                "provider": provider,
                "refresh": True,
            },
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=self.timeout,
        )
        data = self._parse_response(resp)
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise SupersetAPIError(resp.status_code, "Login response missing access_token", payload=data)
        self._access_token = token
        csrf = self.fetch_csrf_token()
        return {"access_token": token, "csrf_token": csrf}

    def fetch_csrf_token(self) -> str:
        """Fetch CSRF token using the authenticated session so session cookie is bound."""
        resp = self.session.get(
            self._url("/api/v1/security/csrf_token/"),
            headers=self._build_headers("GET"),
            timeout=self.timeout,
        )
        data = self._parse_response(resp)
        token = data.get("result")
        if not isinstance(token, str) or not token:
            raise SupersetAPIError(resp.status_code, "CSRF endpoint returned empty result", payload=data)
        self._csrf_token = token
        return token

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Execute an authenticated Superset REST API call on the shared Session."""
        verb = method.upper()
        resp = self.session.request(
            verb,
            self._url(path),
            json=json_body,
            params=params,
            headers=self._build_headers(verb, extra=extra_headers),
            timeout=self.timeout,
        )
        return self._parse_response(resp)

    def find_dataset(self, table_name: str) -> dict[str, Any]:
        """Look up a registered Superset dataset by exact table/view name."""
        query_filter = json.dumps(
            {"filters": [{"col": "table_name", "opr": "eq", "value": table_name}]}
        )
        data = self.request("GET", "/api/v1/dataset/", params={"q": query_filter})
        items = data.get("result") or []
        for item in items:
            if item.get("table_name") == table_name:
                return dict(item)
        raise LookupError(f"Superset dataset not found: {table_name!r}")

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

    def query_chart_data(self, query_context: dict[str, Any]) -> dict[str, Any]:
        """Execute POST /api/v1/chart/data using the active session and CSRF headers."""
        return self.request("POST", "/api/v1/chart/data", json_body=query_context)

    def delete_chart(self, chart_id: int) -> dict[str, Any]:
        """Delete a chart by ID via DELETE /api/v1/chart/{id}."""
        return self.request("DELETE", f"/api/v1/chart/{int(chart_id)}")


def build_paginated_table_payloads(
    datasource_id: int,
    *,
    groupby_column: str,
    metric_column: str,
    aggregate: str = "SUM",
    metric_label: str = "total_net_revenue_vnd",
    page_length: int = 50,
    row_limit: int = 10000,
    row_offset: int = 0,
    order_desc: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build Superset 6.1.0 params + query_context for aggregate server-paginated table."""
    if not (10 <= page_length <= 200):
        raise ValueError("page_length must be within 10..200")
    if not (1 <= row_limit <= 10000):
        raise ValueError("row_limit must be within 1..10000")
    if row_offset < 0:
        raise ValueError("row_offset must be non-negative")

    simple_metric = {
        "expressionType": "SIMPLE",
        "column": {"column_name": metric_column},
        "aggregate": aggregate,
        "label": metric_label,
    }
    params: dict[str, Any] = {
        "datasource": f"{int(datasource_id)}__table",
        "viz_type": "table",
        "query_mode": "aggregate",
        "groupby": [groupby_column],
        "metrics": [simple_metric],
        "order_desc": order_desc,
        "server_pagination": True,
        "server_page_length": int(page_length),
        "row_limit": int(row_limit),
        "adhoc_filters": [],
    }
    query_context: dict[str, Any] = {
        "datasource": {"id": int(datasource_id), "type": "table"},
        "force": False,
        "form_data": params,
        "result_format": "json",
        "result_type": "full",
        "queries": [
            {
                "columns": [groupby_column],
                "metrics": [simple_metric],
                "orderby": [[simple_metric, not order_desc]],
                "row_limit": int(page_length),
                "row_offset": int(row_offset),
                "extras": {"having": "", "where": ""},
                "filters": [],
                "is_rowcount": False,
            }
        ],
    }
    return params, query_context
