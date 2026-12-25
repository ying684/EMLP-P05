"""Runtime Outbound PII Scanner & Redactor (regex_fast + optional Presidio adapter)."""

from __future__ import annotations

import copy
from dataclasses import dataclass
import os
import re
from typing import Any

from backend.verifier.vn_pii_patterns import (
    EMAIL_REGEX,
    VN_CCCD_REGEX,
    VN_CMND_CONTEXT_REGEX,
    VN_LANDLINE_REGEX,
    VN_MOBILE_REGEX,
    VN_PROVINCE_CODES_63,
    build_presidio_recognizers,
    has_uniform_separators,
    validate_cccd_match,
    validate_vn_phone_match,
)

_ALLOWED_POLICIES = frozenset({"redact", "block"})
_ALLOWED_ENGINES = frozenset({"regex_fast", "presidio"})

__all__ = [
    "EMAIL_REGEX",
    "PIIPolicyViolationError",
    "PIIScanResult",
    "VN_CCCD_REGEX",
    "VN_CMND_CONTEXT_REGEX",
    "VN_LANDLINE_REGEX",
    "VN_MOBILE_REGEX",
    "VN_PROVINCE_CODES_63",
    "build_presidio_recognizers",
    "scan_and_redact_outbound_payload",
    "scan_outbound_payload",
]


class PIIPolicyViolationError(ValueError):
    """Raised when outbound PII is detected under policy='block'."""

    def __init__(self, detected_types: list[str]) -> None:
        self.detected_types = list(detected_types)
        super().__init__(f"Outbound PII blocked by policy: {self.detected_types}")


@dataclass(frozen=True)
class PIIScanResult:
    cleaned_payload: dict[str, Any]
    detected_types: tuple[str, ...]
    pii_scan_status: str
    engine: str


def _redact_string_regex_fast(text: str, found: list[str]) -> str:
    def _record(label: str) -> None:
        if label not in found:
            found.append(label)

    out = EMAIL_REGEX.sub(lambda _m: (_record("EMAIL") or "[REDACTED_EMAIL]"), text)
    out = VN_CCCD_REGEX.sub(
        lambda m: (_record("VN_CCCD") or "[REDACTED_VN_CCCD]")
        if validate_cccd_match(m.string, m.start(), m.end())
        else m.group(0),
        out,
    )
    out = VN_LANDLINE_REGEX.sub(
        lambda m: (_record("VN_PHONE") or "[REDACTED_VN_PHONE]")
        if validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=True)
        else m.group(0),
        out,
    )
    out = VN_MOBILE_REGEX.sub(
        lambda m: (_record("VN_PHONE") or "[REDACTED_VN_PHONE]")
        if validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=False)
        else m.group(0),
        out,
    )
    out = VN_CMND_CONTEXT_REGEX.sub(
        lambda m: (_record("VN_CMND") or f"{m.group(1)}[REDACTED_VN_CMND]")
        if has_uniform_separators(m.group(2), " -")
        else m.group(0),
        out,
    )
    return out


def _redact_string_presidio(text: str, found: list[str], analyzer: Any | None = None) -> str:
    if analyzer is None:
        try:
            from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        except ImportError as exc:
            raise RuntimeError("PII_ENGINE=presidio requires optional package 'presidio-analyzer'.") from exc
        registry = RecognizerRegistry()
        for rec in build_presidio_recognizers():
            registry.add_recognizer(rec)
        analyzer = AnalyzerEngine(registry=registry)

    results = analyzer.analyze(text=text, entities=["EMAIL", "VN_CCCD", "VN_PHONE", "VN_CMND"], language="en")
    spans: list[tuple[int, int, str]] = []
    for res in results:
        etype, s, e = str(res.entity_type), int(res.start), int(res.end)
        if etype == "VN_CCCD" and not validate_cccd_match(text, s, e):
            continue
        if etype == "VN_PHONE":
            raw = text[s:e]
            is_ll = len(re.sub(r"\D", "", raw)) >= 11 and ("2" in raw[:4])
            if not (validate_vn_phone_match(text, s, e, is_landline=is_ll) or validate_vn_phone_match(text, s, e, is_landline=not is_ll)):
                continue
        spans.append((s, e, etype))

    spans.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    filtered: list[tuple[int, int, str]] = []
    last_end = -1
    for s, e, etype in spans:
        if s >= last_end:
            filtered.append((s, e, etype))
            last_end = e

    out = text
    for s, e, etype in reversed(filtered):
        if etype not in found:
            found.append(etype)
        if etype == "VN_CMND":
            m = VN_CMND_CONTEXT_REGEX.match(out[s:e])
            repl = f"{m.group(1)}[REDACTED_VN_CMND]" if m else "[REDACTED_VN_CMND]"
        else:
            repl = f"[REDACTED_{etype}]"
        out = out[:s] + repl + out[e:]
    return out


def scan_and_redact_outbound_payload(
    payload: dict[str, Any],
    *,
    policy: str | None = None,
    engine: str | None = None,
    presidio_analyzer: Any | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Scan all string values in outbound JSON payload without altering structural keys."""
    active_policy = (policy or os.environ.get("PII_POLICY", "redact")).strip().lower()
    if active_policy not in _ALLOWED_POLICIES:
        raise ValueError(f"Unsupported PII policy: {active_policy!r}")
    active_engine = (engine or os.environ.get("PII_ENGINE", "regex_fast")).strip().lower()
    if active_engine not in _ALLOWED_ENGINES:
        raise ValueError(f"Unsupported PII_ENGINE: {active_engine!r}")

    found: list[str] = []

    def _walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [_walk(item) for item in node]
        if isinstance(node, str):
            return _redact_string_presidio(node, found, analyzer=presidio_analyzer) if active_engine == "presidio" else _redact_string_regex_fast(node, found)
        return node

    cleaned: dict[str, Any] = _walk(copy.deepcopy(payload))
    if found and active_policy == "block":
        raise PIIPolicyViolationError(found)
    if isinstance(cleaned.get("output_intent"), dict):
        cleaned["output_intent"]["pii_scan_status"] = "redacted_clean" if found else "passed_clean"

    residual: list[str] = []

    def _verify(node: Any) -> None:
        if isinstance(node, dict):
            for v in node.values():
                _verify(v)
        elif isinstance(node, list):
            for item in node:
                _verify(item)
        elif isinstance(node, str):
            _redact_string_regex_fast(node, residual)

    _verify(cleaned)
    if residual:
        raise RuntimeError(f"Residual PII detected after redaction: {residual}")
    return cleaned, found


def scan_outbound_payload(
    payload: dict[str, Any],
    *,
    policy: str | None = None,
    engine: str | None = None,
    presidio_analyzer: Any | None = None,
) -> PIIScanResult:
    """Structured wrapper returning PIIScanResult metadata."""
    active_engine = (engine or os.environ.get("PII_ENGINE", "regex_fast")).strip().lower()
    cleaned, detected = scan_and_redact_outbound_payload(
        payload, policy=policy, engine=active_engine, presidio_analyzer=presidio_analyzer
    )
    return PIIScanResult(
        cleaned_payload=cleaned,
        detected_types=tuple(detected),
        pii_scan_status="redacted_clean" if detected else "passed_clean",
        engine=active_engine,
    )
