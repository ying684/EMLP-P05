"""Zero-PII LLM Client Adapter supporting openai_compatible (requests) and mock_deterministic."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

from backend.decision_engine.deterministic_planner import build_deterministic_dashboard_spec

ALLOWED_LLM_PROVIDERS: frozenset[str] = frozenset({"mock_deterministic", "openai_compatible"})
DEFAULT_LLM_TIMEOUT_SECONDS = 30.0
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

__all__ = [
    "ALLOWED_LLM_PROVIDERS",
    "DEFAULT_LLM_TIMEOUT_SECONDS",
    "DashboardLLMClient",
    "LLMClientError",
    "build_deterministic_dashboard_spec",
]


class LLMClientError(RuntimeError):
    """Structured LLM transport or parsing error (never embeds API keys)."""

    def __init__(self, code: str, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _extract_json_object(content: str) -> dict[str, Any]:
    text = _FENCE_RE.sub("", content.strip()).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise LLMClientError("INVALID_JSON", "LLM output did not contain a JSON object")
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMClientError("INVALID_JSON", f"Failed to parse LLM JSON output: {exc}") from exc
    if not isinstance(parsed, dict):
        raise LLMClientError("INVALID_JSON", "LLM output root must be a JSON object")
    return parsed


class DashboardLLMClient:
    """Switchable LLM adapter driven by LLM_PROVIDER ('mock_deterministic' | 'openai_compatible')."""

    def __init__(
        self,
        *,
        provider: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        session: requests.Session | None = None,
    ) -> None:
        raw_provider = (provider if provider is not None else os.environ.get("LLM_PROVIDER", "mock_deterministic")).strip().lower()
        if raw_provider not in ALLOWED_LLM_PROVIDERS:
            raise ValueError(f"Unsupported LLM_PROVIDER: {raw_provider!r}. Allowed: {sorted(ALLOWED_LLM_PROVIDERS)}")
        self.provider = raw_provider
        self.base_url = (base_url if base_url is not None else os.environ.get("LLM_BASE_URL", "")).strip().rstrip("/")
        self.model = (model if model is not None else os.environ.get("LLM_MODEL", "")).strip()
        self._api_key = (api_key if api_key is not None else os.environ.get("LLM_API_KEY", "")).strip()
        raw_timeout = timeout_seconds if timeout_seconds is not None else float(os.environ.get("LLM_TIMEOUT_SECONDS", str(DEFAULT_LLM_TIMEOUT_SECONDS)))
        if raw_timeout <= 0:
            raise ValueError("timeout_seconds must be > 0")
        self.timeout_seconds = float(raw_timeout)
        self._session = session or requests.Session()
        self.call_count = 0

        if self.provider == "openai_compatible":
            if not self.base_url.startswith(("http://", "https://")):
                raise ValueError("LLM_BASE_URL must start with http:// or https:// for openai_compatible provider")
            if not self.model:
                raise ValueError("LLM_MODEL is required for openai_compatible provider")

    def generate_dashboard_spec_draft(
        self,
        data_profile: dict[str, Any],
        *,
        system_prompt: str = "",
        user_prompt: str = "",
        feedback_error: str | None = None,
        attempt: int = 0,
    ) -> dict[str, Any]:
        """Generate a raw candidate DashboardSpec v1.1.0 dict and increment call_count."""
        _ = (feedback_error, attempt)
        self.call_count += 1
        if self.provider == "mock_deterministic":
            return build_deterministic_dashboard_spec(data_profile)
        return self._call_openai_compatible(system_prompt=system_prompt, user_prompt=user_prompt)

    def _call_openai_compatible(self, *, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = self._session.post(url, json=payload, headers=headers, timeout=self.timeout_seconds)
        except requests.Timeout as exc:
            raise LLMClientError("LLM_TIMEOUT", f"LLM request timed out after {self.timeout_seconds}s") from exc
        except requests.RequestException as exc:
            raise LLMClientError("LLM_TRANSPORT_ERROR", f"LLM transport error: {type(exc).__name__}") from exc

        if not resp.ok:
            raise LLMClientError("LLM_HTTP_ERROR", f"LLM endpoint returned HTTP {resp.status_code}", status_code=resp.status_code)
        try:
            body = resp.json()
            content = str(body["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMClientError("LLM_MALFORMED_RESPONSE", "Malformed OpenAI-compatible chat completion payload") from exc
        return _extract_json_object(content)

    def close(self) -> None:
        self._session.close()
