"""Live Browser E2E Suite TC09-TC10 via Playwright Chromium & WebKit over HTTPS."""

from __future__ import annotations

import time
from typing import Any

import pytest
import requests

from backend.api.state_store import WizardStateStore
from tests.e2e_stg.browser_helpers import (
    decode_jwt_exp,
    open_embedded_page,
    start_browser_env,
    stop_browser_env,
)
from tests.e2e_stg.stg_harness import (
    E2E_ARTIFACTS_DIR,
    admin_dsn,
    admin_superset_client,
    cleanup_published,
    cleanup_state_tables,
    load_stg_config,
    record_tc_evidence,
    ro_dsn,
)
from tests.e2e_stg.tc_specs import publish_rls_browser_dashboard, query_tenant_truth

pytestmark = pytest.mark.stg_live


def test_stg_tc09_browser_dual_tenant_rls_isolation_403_guards_and_zero_false_403() -> None:
    """TC09 Browser: tenant_a vs tenant_b isolated contexts render same embedded_uuid (0 leak, 403 deny, 0 false 403)."""
    from playwright.sync_api import sync_playwright

    cfg = load_stg_config()
    client = admin_superset_client(cfg)
    cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    sessions: dict[str, tuple[str, str]] = {}
    env = start_browser_env(cfg, client, store, sessions)
    pub: dict[str, Any] | None = None
    try:
        pub = publish_rls_browser_dashboard(client, store, env["app_origin"], "stg-tc09-br")
        pg_truth = query_tenant_truth(ro_dsn())
        assert pg_truth["tenant_a"] != pg_truth["tenant_b"]

        E2E_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        rendered: dict[str, dict[str, Any]] = {}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                st_a = open_embedded_page(browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_a", user_id="br_ua", ignore_https=cfg.is_local_tls)
                st_b = open_embedded_page(browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_b", user_id="br_ub", ignore_https=cfg.is_local_tls)
                for tid, st in (("tenant_a", st_a), ("tenant_b", st_b)):
                    assert st["false_403"] == [] and st["http_401"] == []
                    st["page"].screenshot(path=str(E2E_ARTIFACTS_DIR / f"tc09_{tid}.png"))
                    rev_vals, ord_sum = [], 0
                    for payload in st["chart_data"]:
                        rows = (payload.get("result") or [{}])[0].get("data") or []
                        if not rows:
                            continue
                        if "region_code" in rows[0]:
                            mkey = next(k for k in rows[0] if k != "region_code")
                            ord_sum = sum(int(x[mkey]) for x in rows)
                        elif len(rows) == 1:
                            mkey = next(iter(rows[0].keys()))
                            rev_vals.append(float(rows[0][mkey]))
                    assert rev_vals and rev_vals[0] == pytest.approx(pg_truth[tid][0], rel=1e-6), f"{tid}: {rev_vals} vs {pg_truth[tid][0]}"
                    assert ord_sum == pg_truth[tid][1], f"{tid}: {ord_sum} vs {pg_truth[tid][1]}"
                    rendered[tid] = {"revenue": rev_vals[0], "order_count": ord_sum, "token": st["tokens"][0]}
                st_a["ctx"].close()
                st_b["ctx"].close()
            finally:
                browser.close()

        gtok = rendered["tenant_a"]["token"]
        hdrs = {"X-GuestToken": gtok, "Accept": "application/json", "Content-Type": "application/json"}
        bi_https, verify_ca = env["bi_origin"], env["cert_path"]
        pie_qctx = pub["charts"][1]["query_context"]
        assert requests.get(f"{bi_https}/api/v1/sqllab/", headers={"X-GuestToken": gtok}, verify=verify_ca, timeout=15).status_code == 403
        assert requests.post(f"{bi_https}/datasource/samples?datasource_type=table&datasource_id={int(pub['dataset_pk'])}", json={"filters": []}, headers=hdrs, verify=verify_ca, timeout=15).status_code == 403
        assert requests.post(f"{bi_https}/api/v1/chart/data", json={**pie_qctx, "result_format": "csv"}, headers=hdrs, verify=verify_ca, timeout=15).status_code == 403

        record_tc_evidence("TC09", passed=True, execution_scope=cfg.scope_tag(browser=True), details={
            "tenant_a_revenue": rendered["tenant_a"]["revenue"], "tenant_b_revenue": rendered["tenant_b"]["revenue"],
            "tenant_a_orders": rendered["tenant_a"]["order_count"], "tenant_b_orders": rendered["tenant_b"]["order_count"],
            "cross_tenant_leaks": 0, "sqllab_403": True, "samples_403": True, "csv_export_403": True, "false_403_count": 0,
        })
    finally:
        cleanup_published(client, pub)
        stop_browser_env(env)
        client.close()
        store.close()
        cleanup_state_tables()


def test_stg_tc10_chromium_and_webkit_token_refresh_and_5s_offline_retry() -> None:
    """TC10 Browser: Chromium & WebKit HTTPS >6m (default 370s), auto fetchGuestToken refresh (0x 401) & 5s offline retry."""
    from playwright.sync_api import sync_playwright

    cfg = load_stg_config()
    duration_s = max(20, int(cfg.tc10_duration_seconds))
    client = admin_superset_client(cfg)
    cleanup_state_tables()
    store = WizardStateStore(pg_dsn=admin_dsn())
    sessions: dict[str, tuple[str, str]] = {}
    env = start_browser_env(cfg, client, store, sessions)
    pub: dict[str, Any] | None = None
    try:
        pub = publish_rls_browser_dashboard(client, store, env["app_origin"], "stg-tc10-br")
        E2E_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as pw:
            ch_browser = pw.chromium.launch(headless=True)
            wk_browser = pw.webkit.launch(headless=True)
            try:
                t_start = time.monotonic()
                st_ch_steady = open_embedded_page(ch_browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_a", user_id="tc10_ch_steady", ignore_https=cfg.is_local_tls)
                st_ch_offline = open_embedded_page(ch_browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_a", user_id="tc10_ch_off", ignore_https=cfg.is_local_tls)
                st_wk = open_embedded_page(wk_browser, app_origin=env["app_origin"], bi_origin=env["bi_origin"], embedded_uuid=pub["embedded_uuid"], dataset_pk=int(pub["dataset_pk"]), tenant_id="tenant_b", user_id="tc10_wk", ignore_https=cfg.is_local_tls)

                exp_steady_rem = max(10.0, decode_jwt_exp(st_ch_steady["tokens"][0]) - time.time())
                exp_off_rem = max(10.0, decode_jwt_exp(st_ch_offline["tokens"][0]) - time.time())
                offline_done = {"ch_window": False, "wk_blip": False}
                # Schedule 5s offline window directly across st_ch_offline's refresh firing (exp - 5s)
                offline_trigger_epoch = decode_jwt_exp(st_ch_offline["tokens"][0]) - 7.5 if duration_s >= int(exp_off_rem) else (time.time() + max(5.0, duration_s * 0.4))

                while (time.monotonic() - t_start) < duration_s:
                    elapsed = time.monotonic() - t_start
                    if not offline_done["wk_blip"] and elapsed >= min(15.0, duration_s * 0.25):
                        st_wk["ctx"].set_offline(True)
                        st_wk["page"].wait_for_timeout(5000)
                        st_wk["ctx"].set_offline(False)
                        offline_done["wk_blip"] = True
                    if not offline_done["ch_window"] and time.time() >= offline_trigger_epoch:
                        st_ch_offline["ctx"].set_offline(True)
                        st_ch_offline["page"].wait_for_timeout(5000)
                        st_ch_offline["ctx"].set_offline(False)
                        offline_done["ch_window"] = True
                    st_ch_steady["page"].wait_for_timeout(1000)
                    st_wk["page"].wait_for_timeout(200)

                measured_s = round(time.monotonic() - t_start, 2)
                st_ch_steady["page"].screenshot(path=str(E2E_ARTIFACTS_DIR / "tc10_chromium_final.png"))
                st_wk["page"].screenshot(path=str(E2E_ARTIFACTS_DIR / "tc10_webkit_final.png"))

                assert st_ch_steady["http_401"] == [] and st_ch_offline["http_401"] == [] and st_wk["http_401"] == []
                assert st_ch_steady["false_403"] == [] and st_wk["false_403"] == []
                if duration_s >= int(exp_off_rem):
                    assert len(st_ch_steady["tokens"]) >= 2 and len(st_ch_offline["tokens"]) >= 2 and len(st_wk["tokens"]) >= 2
                    assert st_ch_offline["failed_token_fetches"] >= 1
                    kpi_qctx = pub["charts"][0]["query_context"]
                    for label, st_ref in (("ch_steady", st_ch_steady), ("ch_offline", st_ch_offline), ("webkit", st_wk)):
                        assert decode_jwt_exp(st_ref["tokens"][-1]) > decode_jwt_exp(st_ref["tokens"][0])
                        r_live = requests.post(
                            f"{env['bi_origin']}/api/v1/chart/data", json=kpi_qctx,
                            headers={"X-GuestToken": st_ref["tokens"][-1], "Accept": "application/json", "Content-Type": "application/json"},
                            verify=env["cert_path"], timeout=15,
                        )
                        assert r_live.status_code == 200, f"{label} refreshed token failed: {r_live.status_code}"

                record_tc_evidence("TC10", passed=True, execution_scope=cfg.scope_tag(browser=True), details={
                    "measured_duration_seconds": measured_s, "configured_duration_seconds": duration_s,
                    "jwt_ttl_seconds_approx": round(exp_steady_rem, 1),
                    "chromium_steady_token_fetches": len(st_ch_steady["tokens"]),
                    "chromium_offline_retry_token_fetches": len(st_ch_offline["tokens"]),
                    "chromium_offline_failed_fetches_captured": st_ch_offline["failed_token_fetches"],
                    "webkit_token_fetches": len(st_wk["tokens"]), "offline_outage_seconds": 5, "http_401_count": 0,
                    "webkit_limitation_note": "Playwright WebKit on Windows/Linux is [DOCKER_DEV_LIVE_BROWSER]; native macOS/iOS Safari ITP remains [STG_E2E_LIVE].",
                })
                st_ch_steady["ctx"].close()
                st_ch_offline["ctx"].close()
                st_wk["ctx"].close()
            finally:
                ch_browser.close()
                wk_browser.close()
    finally:
        cleanup_published(client, pub)
        stop_browser_env(env)
        client.close()
        store.close()
        cleanup_state_tables()
