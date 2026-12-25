-- =============================================================================
-- EMLP-P05 | Migration 001: Drift PSI/KS Contract DDL, Curated No-PII Views & Seed
-- Target DBMS: PostgreSQL 15+
-- Purpose: Freeze early DDL contract across Nhan (Drift Batch Job + Verifier)
--          and Chau (Curated Views + Superset 6.1.0 Compiler/RLS) to eliminate
--          Week 3 integration dependency conflicts.
-- Security: Pattern A (security_barrier = true Curated Views, zero PII columns
--           exposed to emlp_ro_bi, zero security_invoker permission conflict).
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. Layer 2 (Model Prod): Drift PSI/KS Summary Table (Mandatory Contract DDL)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_drift_metrics (
    tenant_id     VARCHAR(64)      NOT NULL,
    model_id      VARCHAR(128)     NOT NULL,
    feature_name  VARCHAR(128)     NOT NULL,
    window_date   DATE             NOT NULL,
    psi_value     DOUBLE PRECISION NOT NULL CHECK (psi_value >= 0.0),
    ks_stat       DOUBLE PRECISION NOT NULL CHECK (ks_stat >= 0.0 AND ks_stat <= 1.0),
    ks_p_value    DOUBLE PRECISION NOT NULL CHECK (ks_p_value >= 0.0 AND ks_p_value <= 1.0),
    drift_status  VARCHAR(16)      NOT NULL CHECK (drift_status IN ('stable', 'warning', 'critical')),
    computed_at   TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, model_id, feature_name, window_date)
);

CREATE INDEX IF NOT EXISTS idx_model_drift_tenant_window
    ON model_drift_metrics (tenant_id, window_date DESC, drift_status);

-- -----------------------------------------------------------------------------
-- 2. Layer 1 (Feature Store): Feature Store Freshness & Null Health Table
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS feature_store_health (
    tenant_id            VARCHAR(64)      NOT NULL,
    feature_group        VARCHAR(128)     NOT NULL,
    feature_name         VARCHAR(128)     NOT NULL,
    snapshot_date        DATE             NOT NULL,
    row_count            BIGINT           NOT NULL CHECK (row_count >= 0),
    null_pct             DOUBLE PRECISION NOT NULL CHECK (null_pct >= 0.0 AND null_pct <= 100.0),
    distinct_count       BIGINT           NOT NULL CHECK (distinct_count >= 0),
    freshness_lag_hours  DOUBLE PRECISION NOT NULL CHECK (freshness_lag_hours >= 0.0),
    sla_hours            DOUBLE PRECISION NOT NULL CHECK (sla_hours > 0.0),
    is_stale             BOOLEAN          NOT NULL,
    computed_at          TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, feature_group, feature_name, snapshot_date)
);

CREATE INDEX IF NOT EXISTS idx_feature_store_tenant_date
    ON feature_store_health (tenant_id, snapshot_date DESC, is_stale);

-- -----------------------------------------------------------------------------
-- 3. Layer 2 (Model Prod): Model Inference Telemetry Logs
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_inference_logs (
    log_id            BIGSERIAL        PRIMARY KEY,
    tenant_id         VARCHAR(64)      NOT NULL,
    model_id          VARCHAR(128)     NOT NULL,
    model_version     VARCHAR(32)      NOT NULL,
    event_time        TIMESTAMPTZ      NOT NULL,
    event_date        DATE             NOT NULL,
    model_segment     VARCHAR(64)      NOT NULL,
    latency_ms        DOUBLE PRECISION NOT NULL CHECK (latency_ms >= 0.0),
    prediction_score  DOUBLE PRECISION NOT NULL CHECK (prediction_score >= 0.0 AND prediction_score <= 1.0),
    prediction_label  VARCHAR(32)      NOT NULL,
    is_error          BOOLEAN          NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_model_inference_tenant_date
    ON model_inference_logs (tenant_id, event_date DESC, model_id);

-- -----------------------------------------------------------------------------
-- 4. Layer 3 (Business KPIs): Raw Orders Table WITH Synthetic PII Columns
--    (RESTRICTED_PII: NEVER grant direct SELECT to emlp_ro_bi; read ONLY via
--     Curated View v_biz_orders_daily_no_pii below.)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS biz_orders_raw (
    order_id            VARCHAR(64)    PRIMARY KEY,
    tenant_id           VARCHAR(64)    NOT NULL,
    order_date          DATE           NOT NULL,
    order_timestamp     TIMESTAMPTZ    NOT NULL,
    region_code         VARCHAR(16)    NOT NULL CHECK (region_code IN ('HN', 'HCM', 'DN', 'CT', 'HP')),
    product_sku         VARCHAR(32)    NOT NULL,
    order_status        VARCHAR(32)    NOT NULL CHECK (order_status IN ('completed', 'cancelled', 'refunded')),
    net_revenue_vnd     NUMERIC(18, 2) NOT NULL CHECK (net_revenue_vnd >= 0.0),
    -- Synthetic PII columns strictly excluded by Curated View (TC07a test fixture)
    customer_full_name  VARCHAR(128),
    customer_email      VARCHAR(255),
    customer_phone_vn   VARCHAR(20),
    customer_cccd       VARCHAR(20)
);

CREATE INDEX IF NOT EXISTS idx_biz_orders_raw_tenant_date
    ON biz_orders_raw (tenant_id, order_date DESC, region_code);

CREATE INDEX IF NOT EXISTS idx_biz_orders_raw_sku
    ON biz_orders_raw (tenant_id, product_sku);

-- -----------------------------------------------------------------------------
-- 5. Curated No-PII Views (PostgreSQL 15+ Pattern A: security_barrier = true)
--    Drops ALL PII columns at DB layer while keeping tenant_id for server-side
--    Superset Row-Level Security (RLS).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_biz_orders_daily_no_pii
WITH (security_barrier = true) AS
SELECT
    tenant_id,
    order_date,
    order_id,
    net_revenue_vnd::DOUBLE PRECISION AS net_revenue_vnd,
    region_code,
    product_sku
FROM biz_orders_raw
WHERE order_status = 'completed';

CREATE OR REPLACE VIEW v_ml_prod_drift_no_pii
WITH (security_barrier = true) AS
SELECT
    tenant_id,
    model_id,
    feature_name,
    window_date,
    psi_value,
    ks_stat,
    ks_p_value,
    drift_status,
    computed_at
FROM model_drift_metrics;

CREATE OR REPLACE VIEW v_ml_prod_predictions_daily_no_pii
WITH (security_barrier = true) AS
SELECT
    tenant_id,
    event_date,
    model_id,
    model_version,
    model_segment,
    latency_ms,
    prediction_score,
    is_error
FROM model_inference_logs;

CREATE OR REPLACE VIEW v_feature_store_health_no_pii
WITH (security_barrier = true) AS
SELECT
    tenant_id,
    feature_group,
    feature_name,
    snapshot_date,
    row_count,
    null_pct,
    distinct_count,
    freshness_lag_hours,
    sla_hours,
    is_stale,
    computed_at
FROM feature_store_health;

-- -----------------------------------------------------------------------------
-- 6. Read-Only BI Role Hardening Blueprint (execute with DB owner privileges)
--    NOTE: Do NOT grant pg_read_all_data or SELECT on biz_orders_raw.
-- -----------------------------------------------------------------------------
-- DO $$
-- BEGIN
--   IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'emlp_ro_bi') THEN
--     CREATE ROLE emlp_ro_bi LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE CONNECTION LIMIT 20;
--   END IF;
-- END $$;
-- ALTER ROLE emlp_ro_bi SET statement_timeout = '15s';
-- ALTER ROLE emlp_ro_bi SET lock_timeout = '2s';
-- REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
-- REVOKE ALL ON TABLE biz_orders_raw, model_drift_metrics, feature_store_health, model_inference_logs FROM emlp_ro_bi;
-- GRANT SELECT ON v_biz_orders_daily_no_pii, v_ml_prod_drift_no_pii, v_ml_prod_predictions_daily_no_pii, v_feature_store_health_no_pii TO emlp_ro_bi;

-- =============================================================================
-- 7. Deterministic Mock Seed Data (2 Tenants, 5 Regions, >10,000 SKUs,
--    Synthetic Vietnamese PII Canaries for TC07a, 3 Drift Scenarios)
-- =============================================================================

-- 7.1 Seed model_drift_metrics: 2 tenants (tenant_a, tenant_b) x 3 drift statuses (stable, warning, critical)
INSERT INTO model_drift_metrics (
    tenant_id, model_id, feature_name, window_date,
    psi_value, ks_stat, ks_p_value, drift_status, computed_at
)
VALUES
    -- tenant_a: stable, warning, critical
    ('tenant_a', 'churn_xgb_v2', 'order_freq_30d',     DATE '2026-12-24', 0.042, 0.048, 0.7420, 'stable',   TIMESTAMPTZ '2026-12-25T01:00:00Z'),
    ('tenant_a', 'churn_xgb_v2', 'avg_basket_vnd',     DATE '2026-12-24', 0.165, 0.145, 0.0380, 'warning',  TIMESTAMPTZ '2026-12-25T01:00:00Z'),
    ('tenant_a', 'churn_xgb_v2', 'days_since_last_tx', DATE '2026-12-24', 0.348, 0.294, 0.0006, 'critical', TIMESTAMPTZ '2026-12-25T01:00:00Z'),
    -- tenant_b: stable, warning, critical
    ('tenant_b', 'churn_xgb_v2', 'order_freq_30d',     DATE '2026-12-24', 0.035, 0.041, 0.8150, 'stable',   TIMESTAMPTZ '2026-12-25T01:00:00Z'),
    ('tenant_b', 'churn_xgb_v2', 'avg_basket_vnd',     DATE '2026-12-24', 0.182, 0.158, 0.0290, 'warning',  TIMESTAMPTZ '2026-12-25T01:00:00Z'),
    ('tenant_b', 'churn_xgb_v2', 'days_since_last_tx', DATE '2026-12-24', 0.312, 0.268, 0.0012, 'critical', TIMESTAMPTZ '2026-12-25T01:00:00Z')
ON CONFLICT (tenant_id, model_id, feature_name, window_date) DO UPDATE SET
    psi_value    = EXCLUDED.psi_value,
    ks_stat      = EXCLUDED.ks_stat,
    ks_p_value   = EXCLUDED.ks_p_value,
    drift_status = EXCLUDED.drift_status,
    computed_at  = EXCLUDED.computed_at;

-- 7.2 Seed feature_store_health: fresh (is_stale=false) and stale (is_stale=true for TC03)
INSERT INTO feature_store_health (
    tenant_id, feature_group, feature_name, snapshot_date,
    row_count, null_pct, distinct_count, freshness_lag_hours, sla_hours, is_stale, computed_at
)
VALUES
    ('tenant_a', 'customer_rfm_daily', 'order_freq_30d',     DATE '2026-12-24', 24125, 0.1,  320,  0.5, 24.0, FALSE, TIMESTAMPTZ '2026-12-25T01:30:00Z'),
    ('tenant_a', 'customer_rfm_daily', 'avg_basket_vnd',     DATE '2026-12-24', 24125, 0.4, 8910,  0.5, 24.0, FALSE, TIMESTAMPTZ '2026-12-25T01:30:00Z'),
    ('tenant_a', 'session_clickstream','last_click_gap_min', DATE '2026-12-23', 24125, 1.8, 1440, 31.5, 24.0, TRUE,  TIMESTAMPTZ '2026-12-25T01:30:00Z'),
    ('tenant_b', 'customer_rfm_daily', 'order_freq_30d',     DATE '2026-12-24', 24125, 0.0,  295,  0.8, 24.0, FALSE, TIMESTAMPTZ '2026-12-25T01:30:00Z'),
    ('tenant_b', 'customer_rfm_daily', 'avg_basket_vnd',     DATE '2026-12-24', 24125, 0.3, 8420,  0.8, 24.0, FALSE, TIMESTAMPTZ '2026-12-25T01:30:00Z'),
    ('tenant_b', 'session_clickstream','last_click_gap_min', DATE '2026-12-23', 24125, 2.1, 1390, 29.0, 24.0, TRUE,  TIMESTAMPTZ '2026-12-25T01:30:00Z')
ON CONFLICT (tenant_id, feature_group, feature_name, snapshot_date) DO UPDATE SET
    row_count           = EXCLUDED.row_count,
    null_pct            = EXCLUDED.null_pct,
    distinct_count      = EXCLUDED.distinct_count,
    freshness_lag_hours = EXCLUDED.freshness_lag_hours,
    sla_hours           = EXCLUDED.sla_hours,
    is_stale            = EXCLUDED.is_stale,
    computed_at         = EXCLUDED.computed_at;

-- 7.3 Seed model_inference_logs: idempotent 200 synthetic inference rows across tenant_a & tenant_b
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM model_inference_logs WHERE model_id = 'churn_xgb_v2' LIMIT 1
    ) THEN
        INSERT INTO model_inference_logs (
            tenant_id, model_id, model_version, event_time, event_date,
            model_segment, latency_ms, prediction_score, prediction_label, is_error
        )
        SELECT
            CASE WHEN g % 2 = 0 THEN 'tenant_a' ELSE 'tenant_b' END AS tenant_id,
            'churn_xgb_v2' AS model_id,
            '2.1.0' AS model_version,
            TIMESTAMPTZ '2026-12-25T01:00:00Z' - ((g % 30) * INTERVAL '1 day') - ((g % 24) * INTERVAL '1 hour') AS event_time,
            (DATE '2026-12-25' - (g % 30)) AS event_date,
            (ARRAY['HN', 'HCM', 'DN', 'CT', 'HP'])[(g % 5) + 1] AS model_segment,
            18.5 + ((g * 17) % 140) * 1.15 AS latency_ms,
            ROUND((((g * 37) % 100)::NUMERIC / 100.0), 4)::DOUBLE PRECISION AS prediction_score,
            CASE WHEN (g % 5) = 0 THEN 'churn_risk' ELSE 'retained' END AS prediction_label,
            (g % 40 = 0) AS is_error
        FROM generate_series(1, 200) AS g;
    END IF;
END $$;

-- 7.4 Seed biz_orders_raw:
--     - 2 tenants: tenant_a, tenant_b
--     - 5 region_code: HN, HCM, DN, CT, HP (matches pie <= 5 contract)
--     - 10,720 raw orders (~2% cancelled where g % 50 = 0 => 214 cancelled, 10,506 completed SKUs
--       visible in v_biz_orders_daily_no_pii: >= 10,500 and > 10,000 for TC04 table fallback)
--     - Synthetic Vietnamese PII canaries (for TC07a Curated View exclusion verification)
INSERT INTO biz_orders_raw (
    order_id, tenant_id, order_date, order_timestamp,
    region_code, product_sku, order_status, net_revenue_vnd,
    customer_full_name, customer_email, customer_phone_vn, customer_cccd
)
SELECT
    'ORD-' || LPAD(g::TEXT, 6, '0') AS order_id,
    CASE WHEN g % 2 = 1 THEN 'tenant_a' ELSE 'tenant_b' END AS tenant_id,
    (DATE '2026-12-25' - (g % 30)) AS order_date,
    TIMESTAMPTZ '2026-12-25T01:30:00Z' - ((g % 30) * INTERVAL '1 day') AS order_timestamp,
    (ARRAY['HN', 'HCM', 'DN', 'CT', 'HP'])[(g % 5) + 1] AS region_code,
    'SKU-' || LPAD(g::TEXT, 5, '0') AS product_sku,
    CASE WHEN g % 50 = 0 THEN 'cancelled' ELSE 'completed' END AS order_status,
    (120000 + ((g * 7919) % 4500000))::NUMERIC(18, 2) AS net_revenue_vnd,
    CASE
        WHEN g = 1 THEN 'Nguyen Van Canary A'
        WHEN g = 2 THEN 'Tran Thi Canary B'
        ELSE 'Khach Hang Gia Lap ' || g::TEXT
    END AS customer_full_name,
    CASE
        WHEN g = 1 THEN 'canary.tenant_a@example.com'
        WHEN g = 2 THEN 'canary.tenant_b@example.com'
        ELSE 'synthetic.user.' || g::TEXT || '@example.com'
    END AS customer_email,
    CASE
        WHEN g = 1 THEN '0912345678'
        WHEN g = 2 THEN '0987654321'
        ELSE '09' || LPAD(((10000000 + g) % 99999999)::TEXT, 8, '0')
    END AS customer_phone_vn,
    CASE
        WHEN g = 1 THEN '079099001234'
        WHEN g = 2 THEN '001098004321'
        ELSE '079' || LPAD((100000000 + g)::TEXT, 9, '0')
    END AS customer_cccd
FROM generate_series(1, 10720) AS g
ON CONFLICT (order_id) DO NOTHING;

COMMIT;
