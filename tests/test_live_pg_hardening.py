"""Live [DOCKER_DEV_LIVE] PostgreSQL 15+ Migration 001/002 Idempotency & emlp_ro_bi Hardening."""

from __future__ import annotations

import os

import psycopg
import pytest

from tests.live_test_utils import admin_dsn, compose_cmd, require_env, ro_dsn

pytestmark = pytest.mark.docker_dev_live


def test_live_pg_migrations_idempotent_and_ro_bi_hardening() -> None:
    """Run 001 + 002 twice on live PG 15+, verify emlp_ro_bi reads 4 views and is denied biz_orders_raw."""
    pg_user = os.environ.get("POSTGRES_USER", "postgres")
    pg_db = os.environ.get("POSTGRES_DB", "emlp_analytics")
    ro_pwd = require_env("EMLP_RO_BI_PASSWORD")

    with psycopg.connect(admin_dsn(), autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                CREATE OR REPLACE FUNCTION public.fn_tc_audit_secdef_probe()
                RETURNS INTEGER LANGUAGE sql SECURITY DEFINER AS $$ SELECT 1; $$;
                GRANT EXECUTE ON FUNCTION public.fn_tc_audit_secdef_probe() TO PUBLIC;
                """
            )
            cur.execute(
                "SELECT has_function_privilege('public', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE')"
            )
            assert cur.fetchone()[0] is True

    try:
        for run_idx in (1, 2):
            r1 = compose_cmd(
                "exec", "-T", "postgres",
                "psql", "-v", "ON_ERROR_STOP=1", "-U", pg_user, "-d", pg_db,
                "-f", "/migrations/001_drift_and_seed_contract.sql",
            )
            assert r1.returncode == 0, f"001 run #{run_idx} failed: {r1.stderr}"

            r2 = compose_cmd(
                "exec", "-T", "postgres",
                "psql", "-v", "ON_ERROR_STOP=1",
                "-v", f"emlp_ro_bi_password={ro_pwd}",
                "-U", pg_user, "-d", pg_db,
                "-f", "/migrations/002_hardened_ro_role_and_grants.sql",
            )
            assert r2.returncode == 0, f"002 run #{run_idx} failed: {r2.stderr}"
            assert "ro_bi_password_loaded" in r2.stdout
            assert "ro_bi_password_cleared" in r2.stdout
            assert ro_pwd not in r2.stdout
            assert ro_pwd not in r2.stderr

        with psycopg.connect(admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT rolcanlogin, rolinherit, rolsuper, rolcreatedb, rolcreaterole,
                           rolconnlimit, pg_has_role('emlp_ro_bi', 'pg_read_all_data', 'MEMBER')
                    FROM pg_roles WHERE rolname = 'emlp_ro_bi'
                    """
                )
                assert cur.fetchone() == (True, False, False, False, False, 20, False)

                cur.execute(
                    """
                    SELECT has_function_privilege('public', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE'),
                           has_function_privilege('emlp_ro_bi', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE')
                    """
                )
                assert cur.fetchone() == (False, False)

                cur.execute(
                    "CREATE OR REPLACE FUNCTION public.fn_tc_default_priv_probe() RETURNS INTEGER LANGUAGE sql AS $$ SELECT 2; $$;"
                )
                cur.execute(
                    "SELECT has_function_privilege('public', 'public.fn_tc_default_priv_probe()', 'EXECUTE')"
                )
                assert cur.fetchone()[0] is False

                cur.execute(
                    """
                    SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE p.prosecdef = true AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                      AND (has_function_privilege('public', p.oid, 'EXECUTE') OR has_function_privilege('emlp_ro_bi', p.oid, 'EXECUTE'))
                    """
                )
                assert cur.fetchone()[0] == 0
    finally:
        with psycopg.connect(admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute("DROP FUNCTION IF EXISTS public.fn_tc_audit_secdef_probe(), public.fn_tc_default_priv_probe();")

    with psycopg.connect(ro_dsn(), autocommit=True) as ro_conn:
        with ro_conn.cursor() as cur:
            cur.execute("SHOW statement_timeout")
            assert cur.fetchone()[0] == "15s"
            cur.execute("SHOW lock_timeout")
            assert cur.fetchone()[0] == "2s"

            counts: dict[str, int] = {}
            for view_name in (
                "v_feature_store_health_no_pii",
                "v_ml_prod_predictions_daily_no_pii",
                "v_ml_prod_drift_no_pii",
                "v_biz_orders_daily_no_pii",
            ):
                cur.execute(f"SELECT COUNT(*) FROM public.{view_name}")
                counts[view_name] = int(cur.fetchone()[0])
                assert counts[view_name] > 0
            assert counts["v_biz_orders_daily_no_pii"] >= 10500

            for raw_table in ("biz_orders_raw", "model_drift_metrics", "feature_store_health", "model_inference_logs"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(f"SELECT COUNT(*) FROM public.{raw_table}")
