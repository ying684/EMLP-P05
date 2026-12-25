"""Apache Superset 6.1.0 HTTP Session, JWT Login, CSRF Token & Referer Transport Base."""

from __future__ import annotations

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


class SupersetSessionBase:
    """Manage a single requests.Session with Bearer JWT, X-CSRFToken, and Referer headers."""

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
            json={"username": username, "password": password, "provider": provider, "refresh": True},
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=self.timeout,
        )
        data = self._parse_response(resp)
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise SupersetAPIError(resp.status_code, "Login response missing access_token", payload=data)
        self._access_token = token
        return {"access_token": token, "csrf_token": self.fetch_csrf_token()}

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
