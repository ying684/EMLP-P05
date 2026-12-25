"""Phase 2 Unit Suite: SupersetClient CSRF, W2 Baseline Harness, Compose/SQL002 & Superset Config."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import types
from typing import Any

import pytest
import requests
import yaml

from backend.superset_adapter.client import (
    SupersetAPIError,
    SupersetClient,
    build_paginated_table_payloads,
)
from scripts import measure_manual_baseline_w2

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_superset_client_enforces_single_session_csrf_and_referer() -> None:
    calls: list[tuple[str, str, dict[str, str]]] = []

    class FakeResp:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload
            self.ok = 200 <= status_code < 300
            self.reason = "OK" if self.ok else "ERR"
            self.text = json.dumps(payload)

        def json(self) -> dict[str, Any]:
            return self._payload

    class FakeSession(requests.Session):
        def post(self, url: Any, **kwargs: Any) -> Any:
            calls.append(("POST", str(url), dict(kwargs.get("headers") or {})))
            return FakeResp(200, {"access_token": "jwt-demo-token"})

        def get(self, url: Any, **kwargs: Any) -> Any:
            calls.append(("GET", str(url), dict(kwargs.get("headers") or {})))
            return FakeResp(200, {"result": "csrf-demo-token"})

        def request(self, method: Any, url: Any, **kwargs: Any) -> Any:
            calls.append((str(method), str(url), dict(kwargs.get("headers") or {})))
            return FakeResp(200, {"id": 99, "result": [{"data": []}]})

    client = SupersetClient("http://127.0.0.1:8088", session=FakeSession())
    tokens = client.login("admin", "not-a-real-pwd")
    assert tokens == {"access_token": "jwt-demo-token", "csrf_token": "csrf-demo-token"}

    params, qctx = build_paginated_table_payloads(
        42, groupby_column="product_sku", metric_column="net_revenue_vnd", row_offset=50
    )
    assert params["viz_type"] == "table"
    assert params["query_mode"] == "aggregate"
    assert params["server_pagination"] is True
    assert params["server_page_length"] == 50
    assert params["row_limit"] == 10000
    assert qctx["queries"][0]["row_offset"] == 50

    client.create_chart(
        slice_name="SKU Paginated Table",
        viz_type="table",
        datasource_id=42,
        params=params,
        query_context=qctx,
    )
    post_headers = calls[-1][2]
    assert post_headers["Authorization"] == "Bearer jwt-demo-token"
    assert post_headers["X-CSRFToken"] == "csrf-demo-token"
    assert post_headers["Referer"] == "http://127.0.0.1:8088/"

    with pytest.raises(SupersetAPIError):
        client._parse_response(FakeResp(403, {"message": "Forbidden"}))


def test_manual_baseline_w2_json_and_stopwatch_harness(tmp_path: Path) -> None:
    src = REPO_ROOT / "docs" / "benchmarks" / "manual_baseline_w2.json"
    baseline = json.loads(src.read_text(encoding="utf-8"))
    assert baseline["dataset_view"] == "v_biz_orders_daily_no_pii"
    assert baseline["target_superset_version"] == "6.1.0"
    assert len(baseline["standardized_steps"]) == 7

    dst = tmp_path / "manual_baseline_w2.json"
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    step_map = {s["step_id"]: 120.0 for s in baseline["standardized_steps"]}
    entry = measure_manual_baseline_w2.record_run(dst, operator="chau", step_durations=step_map)
    assert entry["total_seconds"] == 840.0

    updated = json.loads(dst.read_text(encoding="utf-8"))
    assert updated["summary"]["median_seconds"] == 840.0
    assert updated["summary"]["target_auto_max_seconds_for_50pct_reduction"] == 420.0
    verdict = measure_manual_baseline_w2.evaluate_kpi_reduction(840.0, 210.0)
    assert verdict["reduction_pct"] == 75.0
    assert verdict["kpi_passed"] is True


def test_infra_compose_and_sql_002_static_invariants() -> None:
    compose = yaml.safe_load((REPO_ROOT / "infra/docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert services["superset"]["image"] == "apache/superset:6.1.0"
    assert services["postgres"]["image"] == "postgres:15-alpine"
    assert services["redis"]["image"] == "redis:7-alpine"
    for svc_name in ("postgres", "redis", "superset"):
        assert "healthcheck" in services[svc_name], f"Missing healthcheck on {svc_name}"

    sql_002 = (REPO_ROOT / "db/migrations/002_hardened_ro_role_and_grants.sql").read_text(encoding="utf-8")
    for token in (
        "emlp_ro_bi",
        "CONNECTION LIMIT 20",
        "statement_timeout = '15s'",
        "lock_timeout = '2s'",
        "pg_read_all_data",
        "prosecdef = true",
        "ALTER DEFAULT PRIVILEGES",
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    ):
        assert token in sql_002, f"Missing required clause {token!r} in 002 migration"


def test_superset_config_https_default_vs_local_http_and_samesite(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_engine = types.ModuleType("sqlalchemy.engine")

    class _FakeURL:
        @staticmethod
        def create(**kwargs: Any) -> str:
            return f"{kwargs['drivername']}://{kwargs['username']}@{kwargs['host']}:{kwargs['port']}/{kwargs['database']}"

    fake_engine.URL = _FakeURL  # type: ignore[attr-defined]
    fake_sa = types.ModuleType("sqlalchemy")
    fake_sa.engine = fake_engine  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sqlalchemy", fake_sa)
    monkeypatch.setitem(sys.modules, "sqlalchemy.engine", fake_engine)

    def _load_cfg(env_overrides: dict[str, str | None]) -> Any:
        base_env = {
            "SUPERSET_SECRET_KEY": "unit_test_dummy_key_val",
            "GUEST_TOKEN_JWT_SECRET": "unit_test_dummy_jwt_val",
            "SUPERSET_META_DB_PASSWORD": "unit_test_dummy_db_val",
            "EMLP_APP_ORIGIN": "https://app.emlp.example.com",
            "SUPERSET_FORCE_HTTPS": None,
            "SUPERSET_SESSION_COOKIE_SAMESITE": None,
        }
        base_env.update(env_overrides)
        for k, v in base_env.items():
            if v is None:
                monkeypatch.delenv(k, raising=False)
            else:
                monkeypatch.setenv(k, v)
        spec = importlib.util.spec_from_file_location(
            "emlp_superset_cfg_test", REPO_ROOT / "infra/superset/superset_config.py"
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    cfg_prod = _load_cfg({})
    assert cfg_prod.DEBUG is False
    assert cfg_prod.PUBLIC_ROLE_LIKE is None
    assert cfg_prod.WTF_CSRF_ENABLED is True
    assert cfg_prod.TALISMAN_ENABLED is True
    assert cfg_prod.SESSION_COOKIE_SECURE is True
    assert cfg_prod.SESSION_COOKIE_SAMESITE == "Lax"
    assert cfg_prod.TALISMAN_CONFIG["force_https"] is True
    assert cfg_prod.TALISMAN_CONFIG["session_cookie_secure"] is True
    assert "https://app.emlp.example.com" in cfg_prod.TALISMAN_CONFIG["content_security_policy"]["frame-ancestors"]
    assert "script-src" in cfg_prod.TALISMAN_CONFIG["content_security_policy"]

    cfg_local = _load_cfg({"SUPERSET_FORCE_HTTPS": "false"})
    assert cfg_local.SESSION_COOKIE_SECURE is False
    assert cfg_local.TALISMAN_CONFIG["force_https"] is False
    assert cfg_local.TALISMAN_CONFIG["session_cookie_secure"] is False
    assert cfg_local.WTF_CSRF_ENABLED is True
    assert cfg_local.TALISMAN_ENABLED is True

    cfg_sso = _load_cfg({"SUPERSET_FORCE_HTTPS": "false", "SUPERSET_SESSION_COOKIE_SAMESITE": "None"})
    assert cfg_sso.SESSION_COOKIE_SAMESITE == "None"
    assert cfg_sso.SESSION_COOKIE_SECURE is True
    assert cfg_sso.TALISMAN_CONFIG["session_cookie_secure"] is True
