-- =============================================================================
-- EMLP-P05 | Migration 002: Hardened Read-Only Role (emlp_ro_bi), Grants & pg_proc Audit
-- Target DBMS: PostgreSQL 15+
-- Prerequisite: Run db/migrations/001_drift_and_seed_contract.sql first.
-- Usage:
--   psql -v ON_ERROR_STOP=1 -v emlp_ro_bi_password="$EMLP_RO_BI_PASSWORD" \
--        -f db/migrations/002_hardened_ro_role_and_grants.sql
-- Idempotency: Safe to execute repeatedly without error or privilege widening.
-- =============================================================================

\if :{?emlp_ro_bi_password}
\else
  \echo 'ERROR: Missing required psql variable emlp_ro_bi_password (-v emlp_ro_bi_password=...)'
  \quit 1
\endif

BEGIN;

-- Store password only inside this transaction scope (auto-cleared on COMMIT/ROLLBACK).
-- Return boolean only so psql NEVER prints the plaintext password to stdout.
SELECT (set_config('emlp.ro_bi_password', :'emlp_ro_bi_password', true) IS NOT NULL) AS ro_bi_password_loaded;

-- -----------------------------------------------------------------------------
-- 1. Verify the 4 Curated Views from Migration 001 exist (do NOT create duplicate views)
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    v_missing TEXT[];
BEGIN
    SELECT array_agg(req.view_name ORDER BY req.view_name)
    INTO v_missing
    FROM (
        VALUES
            ('v_feature_store_health_no_pii'),
            ('v_ml_prod_predictions_daily_no_pii'),
            ('v_ml_prod_drift_no_pii'),
            ('v_biz_orders_daily_no_pii')
    ) AS req(view_name)
    WHERE NOT EXISTS (
        SELECT 1
        FROM pg_views pv
        WHERE pv.schemaname = 'public'
          AND pv.viewname = req.view_name
    );

    IF v_missing IS NOT NULL THEN
        RAISE EXCEPTION 'Migration 001 must be applied before 002; missing Curated Views: %', v_missing;
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 2. Create/Update Hardened Role emlp_ro_bi (NO pg_read_all_data, bounded limits)
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    v_pwd TEXT := current_setting('emlp.ro_bi_password', true);
    v_db  TEXT := current_database();
BEGIN
    IF v_pwd IS NULL OR length(trim(v_pwd)) < 12 THEN
        RAISE EXCEPTION 'emlp_ro_bi_password must be non-empty and at least 12 characters';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'emlp_ro_bi') THEN
        EXECUTE format(
            'CREATE ROLE emlp_ro_bi LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE CONNECTION LIMIT 20 PASSWORD %L',
            v_pwd
        );
    ELSE
        EXECUTE format(
            'ALTER ROLE emlp_ro_bi WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE CONNECTION LIMIT 20 PASSWORD %L',
            v_pwd
        );
    END IF;

    -- Explicitly ensure pg_read_all_data is NEVER granted to emlp_ro_bi
    IF pg_has_role('emlp_ro_bi', 'pg_read_all_data', 'MEMBER') THEN
        EXECUTE 'REVOKE pg_read_all_data FROM emlp_ro_bi';
    END IF;

    -- Allow connection only to the active analytics database
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO emlp_ro_bi', v_db);
END $$;

ALTER ROLE emlp_ro_bi SET statement_timeout = '15s';
ALTER ROLE emlp_ro_bi SET lock_timeout = '2s';
ALTER ROLE emlp_ro_bi SET default_transaction_read_only = on;

-- -----------------------------------------------------------------------------
-- 3. Least-Privilege Schema, Base Table Revocations & Curated View Grants
-- -----------------------------------------------------------------------------
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM emlp_ro_bi;
GRANT USAGE ON SCHEMA public TO emlp_ro_bi;

-- Revoke ALL privileges on all 4 raw base tables from PUBLIC and emlp_ro_bi
REVOKE ALL PRIVILEGES ON TABLE
    biz_orders_raw,
    model_drift_metrics,
    feature_store_health,
    model_inference_logs
FROM PUBLIC, emlp_ro_bi;

-- Revoke ALL privileges on sequences in public schema from PUBLIC and emlp_ro_bi
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, emlp_ro_bi;

-- Reset Curated Views grants and grant SELECT strictly on the 4 views to emlp_ro_bi
REVOKE ALL PRIVILEGES ON TABLE
    v_feature_store_health_no_pii,
    v_ml_prod_predictions_daily_no_pii,
    v_ml_prod_drift_no_pii,
    v_biz_orders_daily_no_pii
FROM PUBLIC, emlp_ro_bi;

GRANT SELECT ON TABLE
    v_feature_store_health_no_pii,
    v_ml_prod_predictions_daily_no_pii,
    v_ml_prod_drift_no_pii,
    v_biz_orders_daily_no_pii
TO emlp_ro_bi;

-- -----------------------------------------------------------------------------
-- 4. Audit pg_proc (prosecdef = true), Revoke PUBLIC Execute & Harden Defaults
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    rec RECORD;
    v_revoked_count INTEGER := 0;
BEGIN
    FOR rec IN
        SELECT
            n.nspname AS schema_name,
            p.proname AS func_name,
            pg_get_function_identity_arguments(p.oid) AS identity_args,
            p.prokind AS func_kind
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE p.prosecdef = true
          AND n.nspname NOT IN ('pg_catalog', 'information_schema')
        ORDER BY n.nspname, p.proname
    LOOP
        IF rec.func_kind = 'p' THEN
            EXECUTE format(
                'REVOKE EXECUTE ON PROCEDURE %I.%I(%s) FROM PUBLIC, emlp_ro_bi',
                rec.schema_name, rec.func_name, rec.identity_args
            );
        ELSE
            EXECUTE format(
                'REVOKE EXECUTE ON FUNCTION %I.%I(%s) FROM PUBLIC, emlp_ro_bi',
                rec.schema_name, rec.func_name, rec.identity_args
            );
        END IF;
        v_revoked_count := v_revoked_count + 1;
    END LOOP;

    RAISE NOTICE 'pg_proc SECURITY DEFINER audit complete: revoked PUBLIC/emlp_ro_bi EXECUTE on % user-schema routine(s).', v_revoked_count;
END $$;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC, emlp_ro_bi;
REVOKE EXECUTE ON ALL PROCEDURES IN SCHEMA public FROM PUBLIC, emlp_ro_bi;

ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, emlp_ro_bi;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, emlp_ro_bi;

-- Clear transaction-scoped secret variable before commit
SELECT (set_config('emlp.ro_bi_password', '', true) IS NOT NULL) AS ro_bi_password_cleared;

COMMIT;

-- Read-only audit snapshot of SECURITY DEFINER functions (non-system schemas)
SELECT
    n.nspname AS schema_name,
    p.proname AS function_name,
    p.prosecdef AS is_security_definer,
    has_function_privilege('public', p.oid, 'EXECUTE') AS public_can_execute,
    has_function_privilege('emlp_ro_bi', p.oid, 'EXECUTE') AS ro_bi_can_execute
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE p.prosecdef = true
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
ORDER BY n.nspname, p.proname;
