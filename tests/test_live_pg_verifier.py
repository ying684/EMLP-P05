"""Live [DOCKER_DEV_LIVE] PostgreSQL 15+ TC02, TC03, TC07a & TC07b End-to-End Verification."""

from __future__ import annotations

from datetime import datetime, timezone
import json

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
import psycopg
import pytest

from backend.api.wizard_routes import create_wizard_app
from backend.verifier.verify_input import InputVerificationError, verify_and_profile_curated_view
from tests.live_test_utils import REPO_ROOT, admin_dsn, ro_dsn

pytestmark = pytest.mark.docker_dev_live


def test_live_pg_tc02_tc03_tc07a_tc07b_end_to_end() -> None:
    """Verify TC02, TC03, TC07a, and TC07b against real PostgreSQL 15+ via emlp_ro_bi."""
    schema = json.loads((REPO_ROOT / "contracts/data_profile.v1.1.0.schema.json").read_text(encoding="utf-8"))
    dsn = ro_dsn()

    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii",
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": (
                "Bao cao doanh thu cho canary.tenant_a@example.com, "
                "SDT 0912-345-678, co dinh +84 28 3822 1234, "
                "CCCD 079 099 001 234, CMND 123456789"
            ),
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        dsn=dsn,
        sla_hours=24.0,
        profiled_at=datetime(2026, 12, 27, 1, 30, 0, tzinfo=timezone.utc),
    )
    Draft202012Validator(schema).validate(profile)

    assert profile["row_count"] == 10506
    assert {c["name"] for c in profile["columns"]} == {
        "tenant_id", "order_date", "order_id", "net_revenue_vnd", "region_code", "product_sku",
    }
    for col in profile["columns"]:
        assert set(col.keys()) == {"name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"}

    goal = profile["output_intent"]["business_goal"]
    assert profile["output_intent"]["pii_scan_status"] == "redacted_clean"
    for canary in ("canary.tenant_a@example.com", "0912-345-678", "3822 1234", "079 099 001 234", "123456789"):
        assert canary not in goal
    for marker in ("[REDACTED_EMAIL]", "[REDACTED_VN_PHONE]", "[REDACTED_VN_CCCD]", "[REDACTED_VN_CMND]"):
        assert marker in goal

    assert profile["freshness"]["lag_hours"] > 24.0
    assert profile["freshness"]["is_stale"] is True

    with psycopg.connect(admin_dsn(), autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                CREATE OR REPLACE VIEW public.v_tc02_empty_test_no_pii WITH (security_barrier = true) AS
                SELECT tenant_id, order_date, net_revenue_vnd FROM public.biz_orders_raw WHERE 1 = 0;
                CREATE OR REPLACE VIEW public.v_tc02_all_null_test_no_pii WITH (security_barrier = true) AS
                SELECT tenant_id, order_date, NULL::DOUBLE PRECISION AS net_revenue_vnd FROM public.biz_orders_raw LIMIT 10;
                GRANT SELECT ON public.v_tc02_empty_test_no_pii, public.v_tc02_all_null_test_no_pii TO emlp_ro_bi;
                """
            )
    try:
        test_views = frozenset({"v_tc02_empty_test_no_pii", "v_tc02_all_null_test_no_pii"})
        with pytest.raises(InputVerificationError) as err_empty:
            verify_and_profile_curated_view(
                dataset_id="v_tc02_empty_test_no_pii",
                output_intent={"dashboard_layer": "business_kpis", "business_goal": "Test empty", "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"},
                dsn=dsn, allowed_views=test_views,
            )
        assert err_empty.value.code == "EMPTY_DATASET"

        with pytest.raises(InputVerificationError) as err_null:
            verify_and_profile_curated_view(
                dataset_id="v_tc02_all_null_test_no_pii",
                output_intent={"dashboard_layer": "business_kpis", "business_goal": "Test all null", "target_kpis": ["net_revenue_vnd"], "time_column": "order_date"},
                dsn=dsn, allowed_views=test_views,
            )
        assert err_null.value.code == "ALL_NULL_METRIC_COLUMN"

        api_client = TestClient(create_wizard_app(db_dsn=dsn))
        resp_low = api_client.post(
            "/api/v1/wizard/profile",
            json={
                "dataset_id": "v_biz_orders_daily_no_pii",
                "output_intent": {
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Doanh thu 30 ngay (contact canary.tenant_a@example.com)",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                "min_row_count": 20000,
            },
        )
        assert resp_low.status_code == 422
        assert resp_low.json()["error_code"] == "INSUFFICIENT_ROWS"

        resp_ok = api_client.post(
            "/api/v1/wizard/profile",
            json={
                "dataset_id": "v_biz_orders_daily_no_pii",
                "output_intent": {
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Doanh thu 30 ngay (contact canary.tenant_a@example.com)",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                "min_row_count": 1000,
            },
        )
        assert resp_ok.status_code == 200
        assert resp_ok.json()["pii_scan_status"] == "redacted_clean"
        assert resp_ok.json()["data_profile"]["row_count"] == 10506
    finally:
        with psycopg.connect(admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute("DROP VIEW IF EXISTS public.v_tc02_empty_test_no_pii, public.v_tc02_all_null_test_no_pii;")
