"""STG & Local Docker Live E2E Harness + Evidence Recorder for TC01-TC10."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

import psycopg
import pytest

from backend.superset_adapter.client import SupersetClient

REPO_ROOT = Path(__file__).resolve().parents[2]
E2E_ARTIFACTS_DIR = REPO_ROOT / ".agent" / "e2e_artifacts"
TC_EVIDENCE_PATH = E2E_ARTIFACTS_DIR / "tc_evidence.json"
FRONTEND_DIST_DIR = REPO_ROOT / ".agent" / "frontend-dist"

SCOPE_DOCKER_LIVE = "[DOCKER_DEV_LIVE]"
SCOPE_DOCKER_BROWSER = "[DOCKER_DEV_LIVE_BROWSER]"
SCOPE_STG_LIVE = "[STG_E2E_LIVE]"


@dataclass(frozen=True)
class StgRuntimeConfig:
    is_stg_mode: bool
    is_local_tls: bool
    api_base_url: str | None
    superset_admin_url: str
    superset_browser_url: str | None
    app_origin: str
    llm_provider: str
    tc10_duration_seconds: int

    def scope_tag(self, *, browser: bool = False) -> str:
        if self.is_stg_mode:
            return SCOPE_STG_LIVE
        return SCOPE_DOCKER_BROWSER if browser else SCOPE_DOCKER_LIVE


def require_env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None or not str(val).strip():
        pytest.fail(f"Missing required live E2E env var: {name}")
    return str(val).strip()


def load_stg_config() -> StgRuntimeConfig:
    stg_superset = os.environ.get("EMLP_STG_SUPERSET_URL", "").strip().rstrip("/")
    stg_base = os.environ.get("EMLP_STG_BASE_URL", "").strip().rstrip("/")
    is_stg = bool(stg_superset)
    llm_provider = os.environ.get("LLM_PROVIDER", "mock_deterministic").strip() or "mock_deterministic"
    tc10_dur = int(os.environ.get("TC10_DURATION_SECONDS", "370"))

    if is_stg:
        app_origin = stg_base or os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com").strip().rstrip("/")
        return StgRuntimeConfig(
            is_stg_mode=True,
            is_local_tls=False,
            api_base_url=stg_base or None,
            superset_admin_url=stg_superset,
            superset_browser_url=stg_superset,
            app_origin=app_origin,
            llm_provider=llm_provider,
            tc10_duration_seconds=tc10_dur,
        )

    local_superset = os.environ.get("SUPERSET_BASE_URL", "http://127.0.0.1:8088").strip().rstrip("/")
    app_origin = os.environ.get("EMLP_APP_ORIGIN", "https://127.0.0.1:18443").split(",")[0].strip().rstrip("/")
    return StgRuntimeConfig(
        is_stg_mode=False,
        is_local_tls=True,
        api_base_url=None,
        superset_admin_url=local_superset,
        superset_browser_url=None,
        app_origin=app_origin,
        llm_provider=llm_provider,
        tc10_duration_seconds=tc10_dur,
    )


def pg_dsn(user: str, password: str) -> str:
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PG_HOST", "127.0.0.1"),
        port=int(os.environ.get("PG_HOST_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "emlp_analytics"),
        user=user,
        password=password,
    )


def ro_dsn() -> str:
    direct = os.environ.get("EMLP_RO_BI_DSN", "").strip()
    return direct if direct else pg_dsn("emlp_ro_bi", require_env("EMLP_RO_BI_PASSWORD"))


def admin_dsn() -> str:
    direct = os.environ.get("EMLP_ADMIN_PG_DSN", "").strip()
    return direct if direct else pg_dsn(os.environ.get("POSTGRES_USER", "postgres"), require_env("POSTGRES_PASSWORD"))


def admin_superset_client(cfg: StgRuntimeConfig) -> SupersetClient:
    client = SupersetClient(cfg.superset_admin_url, timeout=30.0)
    client.login(
        os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"),
        require_env("SUPERSET_ADMIN_PASSWORD"),
    )
    return client


def cleanup_published(client: SupersetClient, pub: dict[str, Any] | None) -> None:
    if not pub:
        return
    try:
        if pub.get("dashboard_pk"):
            client.delete_dashboard(int(pub["dashboard_pk"]))
    except Exception:
        pass
    for ch in pub.get("charts") or []:
        try:
            if ch.get("superset_chart_id"):
                client.delete_chart(int(ch["superset_chart_id"]))
        except Exception:
            pass


def cleanup_state_tables() -> None:
    with psycopg.connect(admin_dsn(), autocommit=True) as conn:
        with conn.cursor() as cur:
            for tbl in (
                "emlp_drift_events",
                "emlp_approved_dashboards",
                "emlp_wizard_drafts",
                "emlp_data_profiles",
            ):
                cur.execute(f"DROP TABLE IF EXISTS public.{tbl}")


def find_analytics_db_id(client: SupersetClient) -> int:
    resp = client.request("GET", "/api/v1/database/")
    for db in resp.get("result") or []:
        if db.get("database_name") == "emlp_analytics_ro":
            return int(db["id"])
    raise LookupError("Superset database 'emlp_analytics_ro' not found; run bootstrap_rbac.py first")


def record_tc_evidence(
    tc_id: str,
    *,
    passed: bool,
    execution_scope: str,
    details: dict[str, Any],
    evidence_path: Path = TC_EVIDENCE_PATH,
) -> dict[str, Any]:
    """Persist structured per-TC verification evidence into .agent/e2e_artifacts/tc_evidence.json."""
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    if evidence_path.is_file():
        doc = json.loads(evidence_path.read_text(encoding="utf-8"))
    else:
        doc = {"schema_version": "1.0.0", "updated_at": "", "results": {}}
    entry = {
        "tc_id": tc_id,
        "status": "PASS" if passed else "FAIL",
        "execution_scope": execution_scope,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "details": details,
    }
    doc["results"][tc_id] = entry
    doc["updated_at"] = entry["recorded_at"]
    evidence_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return entry
