"""Phase 4 Unit Suite: Frontend Package Pinning, Gitignore & Wizard Steps 1-4 TSX Contracts (No Docker)."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_frontend_package_exact_pins_and_no_src_directory() -> None:
    pkg = json.loads((REPO_ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    deps = pkg.get("dependencies", {})
    dev_deps = pkg.get("devDependencies", {})

    assert deps.get("@superset-ui/embedded-sdk") == "0.4.0"
    for group_name, group in (("dependencies", deps), ("devDependencies", dev_deps)):
        assert group, f"{group_name} must not be empty"
        for name, ver in group.items():
            assert not str(ver).startswith(("^", "~", ">", "<", "*")), f"Unpinned version for {name}: {ver}"

    assert not (REPO_ROOT / "src").exists(), "Repository root src/ is forbidden"
    assert not (REPO_ROOT / "frontend" / "src").exists(), "frontend/src/ is forbidden"
    assert (REPO_ROOT / "frontend" / "tsconfig.json").is_file()
    assert (REPO_ROOT / "frontend" / "vite.config.ts").is_file()

    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "frontend/node_modules/" in gitignore
    assert "frontend/dist/" in gitignore


def test_wizard_steps_1_to_4_tsx_security_and_ux_contracts() -> None:
    types_src = (REPO_ROOT / "frontend" / "wizard" / "wizardTypes.ts").read_text(encoding="utf-8")
    for view in (
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    ):
        assert view in types_src

    step1 = (REPO_ROOT / "frontend" / "wizard" / "Step1Input.tsx").read_text(encoding="utf-8")
    assert "/api/v1/wizard/profile" in step1
    assert "ALLOWED_CURATED_VIEWS" in step1
    assert "tenant_id:" not in step1

    step2 = (REPO_ROOT / "frontend" / "wizard" / "Step2OutputIntent.tsx").read_text(encoding="utf-8")
    assert "/api/v1/wizard/intent" in step2
    assert "/api/v1/wizard/draft" in step2
    for layer in ("feature_store", "model_prod", "business_kpis"):
        assert layer in step2

    step3 = (REPO_ROOT / "frontend" / "wizard" / "Step3DraftReview.tsx").read_text(encoding="utf-8")
    editor = (REPO_ROOT / "frontend" / "wizard" / "Step3ChartEditor.tsx").read_text(encoding="utf-8")
    assert "Step3DraftReviewView" in step3
    assert "postWizardApprove" in types_src and "postWizardApprove" in editor
    assert "/api/v1/wizard/approve" in types_src
    assert "freshness-warning-banner" in editor
    assert "five-gates-summary" in editor
    assert "grid-12col-preview" in editor
    assert "approve-422-error" in editor
    assert "PIE_UX_MAX_DISTINCT = 5" in types_src
    assert "Xuất bản" in editor

    step4 = (REPO_ROOT / "frontend" / "wizard" / "Step4EmbeddedView.tsx").read_text(encoding="utf-8")
    for required in ("@superset-ui/embedded-sdk", "hideTitle: false", "hideChartControls: true", "AbortController", "payload.token"):
        assert required in step4


def test_wizard_app_superset_domain_strict_allowlist_and_no_loose_prefix() -> None:
    wizard_app = (REPO_ROOT / "frontend" / "wizard" / "WizardApp.tsx").read_text(encoding="utf-8")
    assert "new URL(" in wizard_app
    assert "import.meta.env.VITE_SUPERSET_ORIGIN" in wizard_app
    assert "VITE_ALLOWED_SUPERSET_ORIGINS" in wizard_app
    assert 'protocol === "https:"' in wizard_app
    assert '"127.0.0.1"' in wizard_app and '"localhost"' in wizard_app
    assert 'rawDomain.startsWith("https://")' not in wizard_app
    assert '.startsWith("https://")' not in wizard_app
