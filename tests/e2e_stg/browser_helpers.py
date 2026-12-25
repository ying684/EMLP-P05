"""Playwright browser session & HTTPS environment helpers for TC09-TC10."""

from __future__ import annotations

import base64
import json
import secrets
import time
from typing import Any
from urllib.parse import urlparse

from backend.api.state_store import WizardStateStore
from backend.api.wizard_draft_routes import create_e2e_app
from tests.e2e_stg.local_https_proxy import (
    BackgroundHttpsServer,
    attach_test_session_and_frontend,
    build_superset_reverse_proxy_app,
    cleanup_tls_dir,
    find_free_loopback_port,
    generate_ephemeral_localhost_tls,
    make_cookie_session_resolver,
)
from tests.e2e_stg.stg_harness import FRONTEND_DIST_DIR, ro_dsn


def decode_jwt_exp(token: str) -> float:
    parts = token.split(".")
    pad = "=" * (-len(parts[1]) % 4)
    payload = json.loads(base64.urlsafe_b64decode(parts[1] + pad).decode("utf-8"))
    return float(payload["exp"])


def start_browser_env(
    cfg: Any, client: Any, store: WizardStateStore, sessions: dict[str, tuple[str, str]]
) -> dict[str, Any]:
    if cfg.is_stg_mode and cfg.api_base_url and cfg.superset_browser_url:
        return {
            "tmp_dir": None, "cert_path": True, "app_srv": None, "bi_srv": None,
            "app_origin": cfg.api_base_url, "bi_origin": cfg.superset_browser_url,
        }
    parsed = urlparse(cfg.app_origin)
    host_label = parsed.hostname or "127.0.0.1"
    app_port = parsed.port or 18443
    bi_port = find_free_loopback_port()
    tmp_dir, cert_path, key_path = generate_ephemeral_localhost_tls()
    app_origin = f"https://{host_label}:{app_port}"
    bi_origin = f"https://{host_label}:{bi_port}"

    e2e_app = create_e2e_app(
        state_store=store, superset_client=client, db_dsn=ro_dsn(),
        session_resolver=make_cookie_session_resolver(sessions),
        hmac_secret=secrets.token_hex(16), allowed_domains=[app_origin],
    )
    attach_test_session_and_frontend(e2e_app, sessions=sessions, frontend_dist_dir=FRONTEND_DIST_DIR)
    app_srv = BackgroundHttpsServer(e2e_app, port=app_port, cert_path=cert_path, key_path=key_path)
    bi_srv = BackgroundHttpsServer(
        build_superset_reverse_proxy_app(cfg.superset_admin_url, f"{host_label}:{bi_port}"),
        port=bi_port, cert_path=cert_path, key_path=key_path,
    )
    app_srv.start()
    bi_srv.start()
    return {
        "tmp_dir": tmp_dir, "cert_path": str(cert_path), "app_srv": app_srv, "bi_srv": bi_srv,
        "app_origin": app_origin, "bi_origin": bi_origin,
    }


def stop_browser_env(env: dict[str, Any]) -> None:
    if env.get("app_srv") is not None:
        env["app_srv"].stop()
    if env.get("bi_srv") is not None:
        env["bi_srv"].stop()
    cleanup_tls_dir(env.get("tmp_dir"))


def open_embedded_page(
    browser: Any,
    *,
    app_origin: str,
    bi_origin: str,
    embedded_uuid: str,
    dataset_pk: int,
    tenant_id: str,
    user_id: str,
    ignore_https: bool,
) -> dict[str, Any]:
    ctx = browser.new_context(ignore_https_errors=ignore_https, viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    state: dict[str, Any] = {
        "ctx": ctx, "page": page, "tokens": [], "chart_data": [], "false_403": [],
        "http_401": [], "token_events": [], "failed_token_fetches": 0,
    }

    def _on_req_failed(req: Any) -> None:
        if "/api/v1/embed/guest-token" in req.url:
            state["failed_token_fetches"] += 1

    def _on_response(resp: Any) -> None:
        url, st = resp.url, resp.status
        if "/api/v1/embed/guest-token" in url:
            state["token_events"].append({"t": round(time.monotonic(), 2), "status": st})
            if st == 200:
                try:
                    tok = resp.json().get("token")
                    if tok:
                        state["tokens"].append(str(tok))
                except Exception:
                    pass
        if st == 401:
            state["http_401"].append({"url": url, "status": st})
        if st == 403 and any(p in url for p in ("/superset/log", "/api/v1/me/roles", "/api/v1/chart/data")):
            state["false_403"].append({"url": url, "status": st})
        if "/api/v1/chart/data" in url and st == 200:
            try:
                state["chart_data"].append(resp.json())
            except Exception:
                pass

    page.on("requestfailed", _on_req_failed)
    page.on("response", _on_response)
    page.goto(f"{app_origin}/", wait_until="domcontentloaded", timeout=30_000)
    ok = page.evaluate(
        "async ([tid, uid]) => (await fetch('/api/v1/test-auth/login', {method:'POST', credentials:'include', "
        "headers:{'Content-Type':'application/json'}, body: JSON.stringify({tenant_id: tid, user_id: uid})})).ok",
        [tenant_id, user_id],
    )
    assert ok is True
    embed_url = f"{app_origin}/?embed_uuid={embedded_uuid}&dataset_pk={dataset_pk}&superset_domain={bi_origin}"
    page.goto(embed_url, wait_until="domcontentloaded", timeout=30_000)
    page.wait_for_selector("iframe", timeout=30_000)
    deadline = time.monotonic() + 90.0
    while len(state["chart_data"]) < 2 and time.monotonic() < deadline:
        page.wait_for_timeout(500)
    assert len(state["tokens"]) >= 1, f"{tenant_id}: guest token never fetched"
    assert len(state["chart_data"]) >= 2, f"{tenant_id}: iframe chart data missing ({len(state['chart_data'])})"
    return state
