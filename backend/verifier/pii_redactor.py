"""Runtime Outbound PII Scanner & Redactor (regex_fast + optional Presidio PatternRecognizer)."""

from __future__ import annotations

import copy
from dataclasses import dataclass
import os
import re
from typing import Any

# Official 63 Vietnam province/municipality codes (001..096) for 12-digit CCCD validation.
VN_PROVINCE_CODES_63: frozenset[str] = frozenset(
    (
        "001 002 004 006 008 010 011 012 014 015 017 019 020 022 024 025 026 027 "
        "030 031 033 034 035 036 037 038 040 042 044 045 046 048 049 051 052 054 "
        "056 058 060 062 064 066 067 068 070 072 074 075 077 079 080 082 083 084 "
        "086 087 089 091 092 093 094 095 096"
    ).split()
)

_PROV_ALT = "|".join(sorted(VN_PROVINCE_CODES_63))
EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
VN_CCCD_REGEX = re.compile(rf"(?<!\d)(?:{_PROV_ALT})(?:[ -]?\d){{9}}(?!\d)")
VN_MOBILE_REGEX = re.compile(r"(?<!\d)(?:\+84|84|0)[ .-]?[35789](?:[ .-]?\d){8}(?!\d)")
VN_LANDLINE_REGEX = re.compile(r"(?<!\d)(?:\+84|84|0)[ .-]?2(?:[ .-]?\d){9}(?!\d)")
VN_CMND_CONTEXT_REGEX = re.compile(
    r"(?i)(\b(?:cmnd|cmtnd|cmt|chứng\s+minh(?:\s+nhân\s+dân)?|chung\s+minh(?:\s+nhan\s+dan)?|"
    r"căn\s+cước|can\s+cuoc|national\s+id|id\s+card)\b\s*(?:số|so|no\.?|number|#)?\s*[:=\-]?\s*)"
    r"(\d{9}|\d{3}[ -]\d{3}[ -]\d{3})(?!\d)"
)
_ID_PREFIX_BEFORE = re.compile(r"(?i)(?:ORD|SKU|INV|TXN|PO|BATCH|LOG|JOB|MODEL)[-_]$")
_CURRENCY_AFTER = re.compile(r"(?i)^\s*(?:vnd|vnđ|đồng|dong|usd|triệu|trieu|tỷ|ty|nghìn|nghin|đ\b)")
_ALLOWED_POLICIES = frozenset({"redact", "block"})
_ALLOWED_ENGINES = frozenset({"regex_fast", "presidio"})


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


def _has_uniform_separators(raw: str, allowed_seps: str) -> bool:
    seps = {ch for ch in raw if ch in allowed_seps}
    return len(seps) <= 1


def _is_excluded_number_context(text: str, start: int, end: int) -> bool:
    prefix = text[max(0, start - 12) : start]
    if _ID_PREFIX_BEFORE.search(prefix):
        return True
    if start > 0 and text[start - 1].isalpha():
        return True
    if end < len(text) and text[end].isalpha():
        return True
    if _CURRENCY_AFTER.search(text[end : end + 16]):
        return True
    return False


def _validate_cccd_match(text: str, start: int, end: int) -> bool:
    raw = text[start:end]
    if _is_excluded_number_context(text, start, end):
        return False
    if not _has_uniform_separators(raw, " -"):
        return False
    digits = re.sub(r"\D", "", raw)
    return len(digits) == 12 and digits[:3] in VN_PROVINCE_CODES_63


def _validate_vn_phone_match(text: str, start: int, end: int, *, is_landline: bool) -> bool:
    raw = text[start:end]
    if _is_excluded_number_context(text, start, end):
        return False
    subscriber_part = re.sub(r"^(?:\+84|84)[ .-]?", "", raw)
    if not _has_uniform_separators(subscriber_part, " .-"):
        return False
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("84"):
        local = "0" + digits[2:]
    else:
        local = digits
    if is_landline:
        return len(local) == 11 and local.startswith("02")
    return len(local) == 10 and local[0] == "0" and local[1] in {"3", "5", "7", "8", "9"}


def _redact_string_regex_fast(text: str, found: list[str]) -> str:
    def _record(label: str) -> None:
        if label not in found:
            found.append(label)

    # 1. Email
    def _sub_email(m: re.Match[str]) -> str:
        _record("EMAIL")
        return "[REDACTED_EMAIL]"

    out = EMAIL_REGEX.sub(_sub_email, text)

    # 2. 12-digit VN CCCD (63 province codes) BEFORE phone so 12 digits are not clipped
    def _sub_cccd(m: re.Match[str]) -> str:
        if _validate_cccd_match(m.string, m.start(), m.end()):
            _record("VN_CCCD")
            return "[REDACTED_VN_CCCD]"
        return m.group(0)

    out = VN_CCCD_REGEX.sub(_sub_cccd, out)

    # 3. VN Landline (11 digits: 02x / +84 2x / 84 2x)
    def _sub_landline(m: re.Match[str]) -> str:
        if _validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=True):
            _record("VN_PHONE")
            return "[REDACTED_VN_PHONE]"
        return m.group(0)

    out = VN_LANDLINE_REGEX.sub(_sub_landline, out)

    # 4. VN Mobile (10 digits: 03/05/07/08/09 / +84 / 84)
    def _sub_mobile(m: re.Match[str]) -> str:
        if _validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=False):
            _record("VN_PHONE")
            return "[REDACTED_VN_PHONE]"
        return m.group(0)

    out = VN_MOBILE_REGEX.sub(_sub_mobile, out)

    # 5. Contextual 9-digit CMND
    def _sub_cmnd(m: re.Match[str]) -> str:
        if _has_uniform_separators(m.group(2), " -"):
            _record("VN_CMND")
            return f"{m.group(1)}[REDACTED_VN_CMND]"
        return m.group(0)

    out = VN_CMND_CONTEXT_REGEX.sub(_sub_cmnd, out)
    return out


def build_presidio_recognizers() -> list[Any]:
    """Build optional Microsoft Presidio PatternRecognizer instances for VN PII entities."""
    try:
        from presidio_analyzer import Pattern, PatternRecognizer
    except ImportError as exc:
        raise RuntimeError(
            "PII_ENGINE=presidio requires optional package 'presidio-analyzer' to be installed."
        ) from exc

    return [
        PatternRecognizer(
            supported_entity="EMAIL",
            patterns=[Pattern(name="email", regex=EMAIL_REGEX.pattern, score=0.95)],
        ),
        PatternRecognizer(
            supported_entity="VN_CCCD",
            patterns=[Pattern(name="vn_cccd_63", regex=VN_CCCD_REGEX.pattern, score=0.95)],
        ),
        PatternRecognizer(
            supported_entity="VN_PHONE",
            patterns=[
                Pattern(name="vn_landline", regex=VN_LANDLINE_REGEX.pattern, score=0.9),
                Pattern(name="vn_mobile", regex=VN_MOBILE_REGEX.pattern, score=0.9),
            ],
        ),
        PatternRecognizer(
            supported_entity="VN_CMND",
            patterns=[Pattern(name="vn_cmnd_ctx", regex=VN_CMND_CONTEXT_REGEX.pattern, score=0.85)],
        ),
    ]


def _redact_string_presidio(text: str, found: list[str], analyzer: Any | None = None) -> str:
    if analyzer is None:
        try:
            from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        except ImportError as exc:
            raise RuntimeError(
                "PII_ENGINE=presidio requires optional package 'presidio-analyzer' to be installed."
            ) from exc
        registry = RecognizerRegistry()
        for rec in build_presidio_recognizers():
            registry.add_recognizer(rec)
        analyzer = AnalyzerEngine(registry=registry)

    entities = ["EMAIL", "VN_CCCD", "VN_PHONE", "VN_CMND"]
    results = analyzer.analyze(text=text, entities=entities, language="en")
    spans: list[tuple[int, int, str]] = []
    for res in results:
        etype = str(res.entity_type)
        s, e = int(res.start), int(res.end)
        if etype == "VN_CCCD" and not _validate_cccd_match(text, s, e):
            continue
        if etype == "VN_PHONE":
            raw = text[s:e]
            is_ll = len(re.sub(r"\D", "", raw)) >= 11 and ("2" in raw[:4])
            if not (
                _validate_vn_phone_match(text, s, e, is_landline=is_ll)
                or _validate_vn_phone_match(text, s, e, is_landline=not is_ll)
            ):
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
            if active_engine == "presidio":
                return _redact_string_presidio(node, found, analyzer=presidio_analyzer)
            return _redact_string_regex_fast(node, found)
        return node

    cleaned: dict[str, Any] = _walk(copy.deepcopy(payload))
    if found and active_policy == "block":
        raise PIIPolicyViolationError(found)

    if isinstance(cleaned.get("output_intent"), dict):
        cleaned["output_intent"]["pii_scan_status"] = "redacted_clean" if found else "passed_clean"

    # Re-scan check to ensure zero residual PII leaks in cleaned payload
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
    status = "redacted_clean" if detected else "passed_clean"
    return PIIScanResult(
        cleaned_payload=cleaned,
        detected_types=tuple(detected),
        pii_scan_status=status,
        engine=active_engine,
    )
