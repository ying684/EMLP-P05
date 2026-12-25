"""Vietnamese 63-Province CCCD, Phone, CMND & Email PII Regex Patterns and Validators."""

from __future__ import annotations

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


def has_uniform_separators(raw: str, allowed_seps: str) -> bool:
    seps = {ch for ch in raw if ch in allowed_seps}
    return len(seps) <= 1


def is_excluded_number_context(text: str, start: int, end: int) -> bool:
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


def validate_cccd_match(text: str, start: int, end: int) -> bool:
    raw = text[start:end]
    if is_excluded_number_context(text, start, end):
        return False
    if not has_uniform_separators(raw, " -"):
        return False
    digits = re.sub(r"\D", "", raw)
    return len(digits) == 12 and digits[:3] in VN_PROVINCE_CODES_63


def validate_vn_phone_match(text: str, start: int, end: int, *, is_landline: bool) -> bool:
    raw = text[start:end]
    if is_excluded_number_context(text, start, end):
        return False
    subscriber_part = re.sub(r"^(?:\+84|84)[ .-]?", "", raw)
    if not has_uniform_separators(subscriber_part, " .-"):
        return False
    digits = re.sub(r"\D", "", raw)
    local = ("0" + digits[2:]) if digits.startswith("84") else digits
    if is_landline:
        return len(local) == 11 and local.startswith("02")
    return len(local) == 10 and local[0] == "0" and local[1] in {"3", "5", "7", "8", "9"}


def build_presidio_recognizers() -> list[Any]:
    """Build optional Microsoft Presidio PatternRecognizer instances for VN PII entities."""
    try:
        from presidio_analyzer import Pattern, PatternRecognizer
    except ImportError as exc:
        raise RuntimeError(
            "PII_ENGINE=presidio requires optional package 'presidio-analyzer' to be installed."
        ) from exc

    return [
        PatternRecognizer(supported_entity="EMAIL", patterns=[Pattern(name="email", regex=EMAIL_REGEX.pattern, score=0.95)]),
        PatternRecognizer(supported_entity="VN_CCCD", patterns=[Pattern(name="vn_cccd_63", regex=VN_CCCD_REGEX.pattern, score=0.95)]),
        PatternRecognizer(
            supported_entity="VN_PHONE",
            patterns=[
                Pattern(name="vn_landline", regex=VN_LANDLINE_REGEX.pattern, score=0.9),
                Pattern(name="vn_mobile", regex=VN_MOBILE_REGEX.pattern, score=0.9),
            ],
        ),
        PatternRecognizer(supported_entity="VN_CMND", patterns=[Pattern(name="vn_cmnd_ctx", regex=VN_CMND_CONTEXT_REGEX.pattern, score=0.85)]),
    ]
