"""EMLP-P05 Apache Superset 6.1.0 Hardened Configuration (v3)."""

from __future__ import annotations

import copy
import os
from typing import Any


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    norm = raw.strip().lower()
    if norm in {"1", "true", "yes", "on"}:
        return True
    if norm in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Environment variable {name} must be a boolean, got {raw!r}")


def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        raise RuntimeError(f"Required environment variable {name!r} is missing or empty.")
    return val


def _build_metadata_db_uri() -> str:
    from sqlalchemy.engine import URL

    return str(
        URL.create(
            drivername="postgresql+psycopg2",
            username=os.environ.get("SUPERSET_META_DB_USER", "postgres"),
            password=_require_env("SUPERSET_META_DB_PASSWORD"),
            host=os.environ.get("SUPERSET_META_DB_HOST", "postgres"),
            port=int(os.environ.get("SUPERSET_META_DB_PORT", "5432")),
            database=os.environ.get("SUPERSET_META_DB_NAME", "superset_meta"),
        )
    )


# ---------------------------------------------------------------------------
# Core Security & Metadata Database
# ---------------------------------------------------------------------------
DEBUG = False
SECRET_KEY = _require_env("SUPERSET_SECRET_KEY")
SQLALCHEMY_DATABASE_URI = _build_metadata_db_uri()
SQLALCHEMY_TRACK_MODIFICATIONS = False

# NEVER set PUBLIC_ROLE_LIKE = "Public" (Apache Superset Issue #41153 breaks Bearer JWT on 6.1.0).
PUBLIC_ROLE_LIKE = None

# ---------------------------------------------------------------------------
# Mandatory v3 Feature Flags (Apache Superset 6.1.0)
# ---------------------------------------------------------------------------
FEATURE_FLAGS: dict[str, bool] = {
    "EMBEDDED_SUPERSET": True,
    "AG_GRID_TABLE_ENABLED": False,
    "GRANULAR_EXPORT_CONTROLS": False,
    "GLOBAL_ASYNC_QUERIES": False,
    "ENABLE_TEMPLATE_PROCESSING": False,
    "ENABLE_JAVASCRIPT_CONTROLS": False,
    "TAGGING_SYSTEM": False,
    "ALLOW_FULL_CSV_EXPORT": False,
    "CACHE_QUERY_BY_USER": True,
}

# ---------------------------------------------------------------------------
# Guest Token & Embedded RBAC
# ---------------------------------------------------------------------------
GUEST_ROLE_NAME = "EMLP_EMBEDDED_GUEST"
GUEST_TOKEN_JWT_EXP_SECONDS = 300
GUEST_TOKEN_JWT_SECRET = _require_env("GUEST_TOKEN_JWT_SECRET")
GUEST_TOKEN_JWT_AUDIENCE = (
    os.environ.get("GUEST_TOKEN_JWT_AUDIENCE", "emlp-p05-superset").strip() or "emlp-p05-superset"
)

# ---------------------------------------------------------------------------
# Proxy, Session Cookie, CSRF & Safe Local HTTP vs Production HTTPS Switch
# ---------------------------------------------------------------------------
ENABLE_PROXY_FIX = True
WTF_CSRF_ENABLED = True

SESSION_COOKIE_NAME = "superset_session"
SESSION_COOKIE_HTTPONLY = True

_RAW_SAMESITE = os.environ.get("SUPERSET_SESSION_COOKIE_SAMESITE", "Lax").strip()
if _RAW_SAMESITE not in {"Lax", "Strict", "None"}:
    raise ValueError(f"Unsupported SUPERSET_SESSION_COOKIE_SAMESITE: {_RAW_SAMESITE!r}")
SESSION_COOKIE_SAMESITE = _RAW_SAMESITE

# Default to HTTPS-hardened mode (SUPERSET_FORCE_HTTPS=true).
# Local Docker HTTP (localhost:8088) may explicitly set SUPERSET_FORCE_HTTPS=false
# so requests.Session() sends session cookies WITHOUT disabling CSRF or Talisman.
_FORCE_HTTPS = _env_bool("SUPERSET_FORCE_HTTPS", default=True)
if SESSION_COOKIE_SAMESITE == "None":
    SESSION_COOKIE_SECURE = True
else:
    SESSION_COOKIE_SECURE = _FORCE_HTTPS

# ---------------------------------------------------------------------------
# Talisman CSP: Preserve ALL Superset 6.1.0 default directives + frame-ancestors
# ---------------------------------------------------------------------------
TALISMAN_ENABLED = True

_FALLBACK_SUPERSET_610_TALISMAN: dict[str, Any] = {
    "content_security_policy": {
        "base-uri": ["'self'"],
        "default-src": ["'self'"],
        "img-src": [
            "'self'",
            "blob:",
            "data:",
            "https://apachesuperset.gateway.scarf.sh",
            "https://static.scarf.sh/",
            "ows.terrestris.de",
            "https://cdn.document360.io",
        ],
        "worker-src": ["'self'", "blob:"],
        "connect-src": [
            "'self'",
            "https://api.mapbox.com",
            "https://events.mapbox.com",
            "https://tile.openstreetmap.org",
            "https://tile.osm.ch",
            "https://a.basemaps.cartocdn.com",
        ],
        "object-src": "'none'",
        "style-src": [
            "'self'",
            "'unsafe-inline'",
            "https://fonts.googleapis.com",
            "https://fonts.gstatic.com",
            "https://use.typekit.net",
            "https://use.typekit.com",
        ],
        "font-src": [
            "'self'",
            "https://fonts.googleapis.com",
            "https://fonts.gstatic.com",
            "https://use.typekit.net",
            "https://use.typekit.com",
        ],
        "script-src": ["'self'", "'strict-dynamic'"],
    },
    "content_security_policy_nonce_in": ["script-src"],
    "force_https": False,
    "session_cookie_secure": False,
}

try:
    from superset.config import TALISMAN_CONFIG as _UPSTREAM_TALISMAN_CONFIG
except ImportError:
    _UPSTREAM_TALISMAN_CONFIG = _FALLBACK_SUPERSET_610_TALISMAN

_RAW_ORIGINS = os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com")
_APP_ORIGINS = [orig.strip() for orig in _RAW_ORIGINS.split(",") if orig.strip()]
if not _APP_ORIGINS or any("*" in orig for orig in _APP_ORIGINS):
    raise ValueError(f"EMLP_APP_ORIGIN must be non-empty without wildcards: {_RAW_ORIGINS!r}")

TALISMAN_CONFIG: dict[str, Any] = copy.deepcopy(_UPSTREAM_TALISMAN_CONFIG)
TALISMAN_CONFIG["force_https"] = _FORCE_HTTPS
TALISMAN_CONFIG["session_cookie_secure"] = SESSION_COOKIE_SECURE
_CSP = dict(TALISMAN_CONFIG.get("content_security_policy") or {})
_CSP["frame-ancestors"] = ["'self'", *_APP_ORIGINS]
TALISMAN_CONFIG["content_security_policy"] = _CSP

# ---------------------------------------------------------------------------
# Redis Cache Backend (pinned redis:7-alpine)
# ---------------------------------------------------------------------------
_REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
_REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))


def _redis_cache(prefix: str, db_idx: int, timeout: int = 300) -> dict[str, Any]:
    return {
        "CACHE_TYPE": "RedisCache",
        "CACHE_DEFAULT_TIMEOUT": timeout,
        "CACHE_KEY_PREFIX": prefix,
        "CACHE_REDIS_HOST": _REDIS_HOST,
        "CACHE_REDIS_PORT": _REDIS_PORT,
        "CACHE_REDIS_DB": db_idx,
    }


CACHE_CONFIG = _redis_cache("emlp_superset_meta_", 0, timeout=300)
DATA_CACHE_CONFIG = _redis_cache("emlp_superset_data_", 1, timeout=300)
FILTER_STATE_CACHE_CONFIG = _redis_cache("emlp_superset_filter_", 2, timeout=300)
EXPLORE_FORM_DATA_CACHE_CONFIG = _redis_cache("emlp_superset_explore_", 3, timeout=300)
RATELIMIT_STORAGE_URI = f"redis://{_REDIS_HOST}:{_REDIS_PORT}/4"
