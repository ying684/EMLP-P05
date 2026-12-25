"""Backward-compatible facade re-exporting EMLP-P05 Gates 1-5 & Anti-TOCTOU Re-Validation."""

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    SAFE_AGGREGATES,
    SAFE_VIZ_TYPES,
    reject_jinja_and_raw_sql_expr,
    validate_data_profile_v110,
    validate_gate1_dashboard_spec,
)
from backend.decision_engine.gate2_sqlglot_ast import validate_sql_ast_allowlist
from backend.decision_engine.gate3_explain import assert_readonly_db_session, verify_readonly_explain_plan
from backend.decision_engine.gate4_cardinality import (
    BAR_TOP_N_DEFAULT,
    HIGH_CARDINALITY_TABLE_THRESHOLD,
    PIE_MAX_SLICES,
    TABLE_PAGE_LENGTH_DEFAULT,
    TABLE_PAGE_LENGTH_MAX,
    TABLE_PAGE_LENGTH_MIN,
    apply_gate4_and_remap_layout,
    enforce_viz_cardinality_guardrail,
)
from backend.decision_engine.gate5_fallback import (
    MAX_RETRY_ROUNDS,
    build_safe_fallback_dashboard_spec,
    run_with_retry_and_fallback,
)
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
