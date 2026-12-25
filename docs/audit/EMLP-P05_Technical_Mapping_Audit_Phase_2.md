# EMLP-P05 — Technical Mapping, Traceability & Independent Audit Export (Phase 2: Week 1–2, Post-Blocker-Fix)

- **Audit Export Date:** 2026-12-25 (UTC+7)
- **Repository:** `EMLP-P05` (`d:/Vsf/EMLP-P05`)
- **Base Commit (`HEAD`):** `aee3d043084e0c4d0b62c9994ac9f31d86897f14` (Phase 2 Week 1–2 + 4 Blocker Fixes + Report v3 Section 2 Vector Flowchart)
- **Verification Scope Tag Legend:**
  - `[UNIT/MOCK]`: Executed locally against unit tests, Draft 2020-12 JSON Schemas, mock fixtures, PDF round-trip gate, and static analysis scanners (SAST/SCA/Secret/Arch CLI).
  - `[DOCKER_DEV_LIVE]`: Executed live against local Docker Compose stack (`postgres:15-alpine`, `redis:7-alpine`, `apache/superset:6.1.0`) with fresh ephemeral credentials and clean `down -v` teardown.
  - `[STG_E2E_LIVE]`: Requires staging PostgreSQL 15+, deployed Superset 6.1.0 with same-root HTTPS domain, real LLM endpoint, human baseline stopwatch runs, and Chrome/Safari `> 6 min` browser checks — **NOT YET EXECUTED in Phase 2 Week 1–2**.

> **Zero-Trust Honesty Statement:** This post-fix export reflects the final verified state after resolving all 4 Phase 2 audit blockers (`002` stdout password leak, `pg_metadata` non-blocking timeout & cancel warning, unified `profiler.py -> pii_redactor.py` delegation dropping `mod_profiler_pii` to `2990 < 3000` tokens, and `tc_cluster_phase2_docker_live` `make_conninfo` fix reaching `arch slice exit=0`) plus embedding the ReportLab vector closed-loop flowchart under Section 2 of Report v3 PDF.

---

## 1. Git Snapshot & Diff trên các tệp cũ bị sửa

### 1.1 Fresh Git Snapshot (`[UNIT/MOCK]`)

````text
$ git rev-parse HEAD
aee3d043084e0c4d0b62c9994ac9f31d86897f14
EXIT_CODE=0

$ git log -n 5 --oneline
aee3d04 chore: re-lock control_plane_core as IMMUTABLE_FROZEN after Phase 0.5 sync
9b294b7 feat(phase-0.5): sync SSOT v3, v1.1.0 contracts, Drift DDL, Report v3 PDF and rules/CI
25a549a chore: re-lock control_plane_core as IMMUTABLE_FROZEN
1e369cb ci: pin GitHub Actions to immutable 40-char commit SHAs
aba88f1 feat: implement Phase 0 control plane and Phase 1 hardened 2D Arch Studio
EXIT_CODE=0

$ git status --short
M arch/graph.yaml
 M backend/verifier/profiler.py
 M docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf
 M docs/report_v3/report_v3_content.md
 M pyproject.toml
 M scripts/build_report_v3_pdf.py
 M tach.toml
 M tests/test_arch_studio_api.py
 M tests/test_control_plane_cli.py
?? backend/api/
?? backend/decision_engine/layout_mapper.py
?? backend/superset_adapter/client.py
?? backend/verifier/pg_metadata.py
?? backend/verifier/pii_redactor.py
?? backend/verifier/verify_input.py
?? db/migrations/002_hardened_ro_role_and_grants.sql
?? docs/audit/EMLP-P05_Technical_Mapping_Audit_Phase_2.md
?? docs/benchmarks/
?? infra/
?? scripts/measure_manual_baseline_w2.py
?? tests/test_docker_dev_live.py
?? tests/test_phase2_verifier.py
EXIT_CODE=0
````

### 1.2 Raw Diff trên `tests/test_control_plane_cli.py`, `tests/test_arch_studio_api.py`, `pyproject.toml`, `backend/verifier/profiler.py`

````diff
diff --git a/backend/verifier/profiler.py b/backend/verifier/profiler.py
index 5a03b37..b153e93 100644
--- a/backend/verifier/profiler.py
+++ b/backend/verifier/profiler.py
@@ -1,87 +1,43 @@
-"""Zero-PII profiler & Runtime Outbound PII Scanner/Redactor (v1.1.0)."""
+"""Zero-PII profiler delegating outbound PII scanning to pii_redactor."""
 
 from __future__ import annotations
 
-import copy
+from dataclasses import asdict
 from datetime import datetime, timezone
-import json
-import re
-from typing import Any
 
 from backend.verifier.intent_schema import validate_output_intent
-from backend.verifier.pandera_checks import ALLOWED_COL_KEYS, FORBIDDEN_COL_KEYS
+from backend.verifier.pandera_checks import check_column_metadata
+from backend.verifier.pii_redactor import scan_and_redact_outbound_payload
 
-FORBIDDEN_TOP = frozenset({"sample_values", "raw_rows", "pii_samples"})
-SCAN_STATUSES = frozenset({"passed_clean", "redacted_clean"})
-PII_TOKENS = frozenset(
-    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password", "dia_chi"}
-)
-PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
-    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
-    ("VN_PHONE", re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{8}(?!\d)")),
-    ("VN_CCCD", re.compile(r"(?<!\d)0\d{11}(?!\d)")),
-)
+FORBIDDEN_TOP = frozenset(("sample_values", "raw_rows", "pii_samples"))
+SCAN_STATUSES = frozenset(("passed_clean", "redacted_clean"))
+PII_TOKENS = frozenset("email phone so_dien_thoai sdt full_name ho_ten cccd cmnd ssn password dia_chi".split())
 
 
 def detect_pii_canary_in_payload(payload: dict[str, object]) -> list[str]:
-    blob = json.dumps(payload, ensure_ascii=False)
-    return [label for label, rx in PII_PATTERNS if rx.search(blob)]
+    return scan_and_redact_outbound_payload(dict(payload), policy="redact")[1]
 
 
-def scan_and_redact_outbound_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
-    """Runtime Outbound PII Scanner & Redactor across entire LLM payload."""
-    redacted: list[str] = []
-
-    def _walk(node: Any) -> Any:
-        if isinstance(node, dict):
-            return {k: _walk(v) for k, v in node.items()}
-        if isinstance(node, list):
-            return [_walk(v) for v in node]
-        if isinstance(node, str):
-            for label, rx in PII_PATTERNS:
-                if rx.search(node):
-                    if label not in redacted:
-                        redacted.append(label)
-                    node = rx.sub(f"[REDACTED_{label}]", node)
-        return node
-
-    cleaned: dict[str, Any] = _walk(copy.deepcopy(payload))
-    if isinstance(cleaned.get("output_intent"), dict):
-        cleaned["output_intent"]["pii_scan_status"] = "redacted_clean" if redacted else "passed_clean"
-    if detect_pii_canary_in_payload(cleaned):
-        raise ValueError("Outbound PII redactor failed to clear canaries")
-    return cleaned, redacted
-
-
-def assert_zero_pii_payload(profile_payload: dict[str, object]) -> None:
-    if FORBIDDEN_TOP.intersection(profile_payload):
-        raise ValueError("Zero-PII gate violation: forbidden top keys")
-    intent = profile_payload.get("output_intent")
+def assert_zero_pii_payload(payload: dict[str, object]) -> None:
+    intent, cols = payload.get("output_intent"), payload.get("columns")
+    if FORBIDDEN_TOP.intersection(payload):
+        raise ValueError("Zero-PII: forbidden top keys")
     if not isinstance(intent, dict) or intent.get("pii_scan_status") not in SCAN_STATUSES:
-        raise ValueError("Zero-PII gate violation: invalid pii_scan_status")
-    cols = profile_payload.get("columns")
-    if not isinstance(cols, list) or not cols:
-        raise ValueError("DataProfile requires non-empty columns")
-    for col in cols:
-        if not isinstance(col, dict):
-            raise ValueError("Column must be a mapping")
-        if FORBIDDEN_COL_KEYS.intersection(col) or set(col) - ALLOWED_COL_KEYS:
-            raise ValueError(f"Zero-PII gate violation: disallowed keys on {col.get('name')!r}")
-        if col.get("is_pii_dropped") is not False:
-            raise ValueError(f"Zero-PII gate violation: is_pii_dropped must be false")
-    hits = detect_pii_canary_in_payload(profile_payload)
+        raise ValueError("Zero-PII: bad pii_scan_status")
+    if not isinstance(cols, list) or not cols or not all(isinstance(c, dict) for c in cols):
+        raise ValueError("Zero-PII: invalid columns")
+    errs = check_column_metadata(cols)
+    if errs:
+        raise ValueError(f"Zero-PII: {errs[0]}")
+    hits = detect_pii_canary_in_payload(payload)
     if hits:
-        raise ValueError(f"Zero-PII gate violation: canary patterns {hits}")
+        raise ValueError(f"Zero-PII: canary {hits}")
 
 
 def strip_pii_and_profile(
-    dataset_id: str,
-    raw_columns: list[dict[str, object]],
-    output_intent: dict[str, object],
-    row_count: int | None = None,
-    rls_tenant_column: str = "tenant_id",
-    freshness: dict[str, object] | None = None,
-    redact_outbound_pii: bool = True,
+    dataset_id: str, raw_columns: list[dict[str, object]], output_intent: dict[str, object],
+    row_count: int | None = None, rls_tenant_column: str = "tenant_id",
+    freshness: dict[str, object] | None = None, redact_outbound_pii: bool = True,
 ) -> dict[str, object]:
     intent = validate_output_intent(output_intent)
     cols = [
@@ -90,19 +46,12 @@ def strip_pii_and_profile(
         for r in raw_columns if not any(t in str(r["name"]).lower() for t in PII_TOKENS)
     ]
     now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
-    fresh = dict(freshness) if freshness else {
-        "max_event_time": now, "profiled_at": now, "lag_hours": 0.0, "sla_hours": 24.0, "is_stale": False,
-    }
+    fresh = dict(freshness) if freshness else {"max_event_time": now, "profiled_at": now, "lag_hours": 0.0, "sla_hours": 24.0, "is_stale": False}
     rows = row_count if row_count is not None else max((int(c["distinct_count"]) for c in cols), default=0)
-    payload: dict[str, Any] = {
+    payload: dict[str, object] = {
         "schema_version": "1.1.0", "dataset_id": dataset_id, "rls_tenant_column": rls_tenant_column,
         "source_view_mode": "curated_no_pii_view", "row_count": int(rows), "freshness": fresh,
-        "output_intent": {
-            "dashboard_layer": intent.dashboard_layer, "business_goal": intent.business_goal,
-            "target_kpis": list(intent.target_kpis), "time_column": intent.time_column,
-            "pii_scan_status": intent.pii_scan_status,
-        },
-        "columns": cols,
+        "output_intent": {**asdict(intent), "target_kpis": list(intent.target_kpis)}, "columns": cols,
     }
     if redact_outbound_pii:
         payload, _ = scan_and_redact_outbound_payload(payload)
diff --git a/pyproject.toml b/pyproject.toml
index 2ebcc0d..9e52e18 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -12,6 +12,9 @@ dependencies = [
     "jsonschema==4.26.0",
     "fastapi==0.168.4",
     "uvicorn==0.58.0",
+    "requests==2.34.2",
+    "psycopg==3.3.11",
+    "psycopg-binary==3.3.11",
 ]
 
 [project.optional-dependencies]
@@ -34,7 +37,10 @@ packages = ["tools", "backend"]
 [tool.pytest.ini_options]
 testpaths = ["tests"]
 pythonpath = ["."]
-addopts = "-q"
+addopts = "-q -m 'not docker_dev_live'"
+markers = [
+    "docker_dev_live: Live integration tests requiring Docker PostgreSQL 15+ and Apache Superset 6.1.0 stack",
+]
 
 [tool.bandit]
 exclude_dirs = [".venv", "tests"]
diff --git a/tests/test_arch_studio_api.py b/tests/test_arch_studio_api.py
index 4ff86b8..47557ca 100644
--- a/tests/test_arch_studio_api.py
+++ b/tests/test_arch_studio_api.py
@@ -21,6 +21,8 @@ def _copy_studio_fixture(dst: Path) -> Path:
         "arch",
         "contracts",
         "db",
+        "infra",
+        "scripts",
         "backend",
         "frontend",
         "tests",
diff --git a/tests/test_control_plane_cli.py b/tests/test_control_plane_cli.py
index 5c49331..99eed09 100644
--- a/tests/test_control_plane_cli.py
+++ b/tests/test_control_plane_cli.py
@@ -18,6 +18,8 @@ def _copy_workspace(dst: Path) -> Path:
         "arch",
         "contracts",
         "db",
+        "infra",
+        "scripts",
         "backend",
         "frontend",
         "tests",
````
*(Exit code: `0`)*

**Xác minh không nới lỏng assertion bảo mật/token:**
- `tests/test_control_plane_cli.py:18-24` & `tests/test_arch_studio_api.py:21-27`: Chỉ thêm `"infra"` và `"scripts"` vào danh sách copy fixture cho `tmp_path`; giữ nguyên 100% assertion bảo mật & token `< 3500`.
- `pyproject.toml:15-17,40-43`: Ghim `requests==2.34.2`, `psycopg==3.3.11`, `psycopg-binary==3.3.11` và đăng ký marker `docker_dev_live` + `addopts = "-q -m 'not docker_dev_live'"`.
- `backend/verifier/profiler.py`: Xóa regex trùng lặp cũ (`0\d{11}`), ủy quyền hoàn toàn sang `backend.verifier.pii_redactor.scan_and_redact_outbound_payload` và `backend.verifier.pandera_checks.check_column_metadata`, hạ `mod_profiler_pii` xuống `2990 < 3000` tokens.

### 1.3 Cập nhật Report v3 PDF (`docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf`)
- Đã khôi phục bản PDF gốc commit `9b294b7`, sau đó bổ sung lược đồ vector luồng vòng kín 4 bước (Anti-TOCTOU) & 2 chế độ vòng đời qua placeholder `<!-- FLOWCHART_CLOSED_LOOP_V3 -->` tại `docs/report_v3/report_v3_content.md:20` và hàm `make_closed_loop_flowchart_card` trong `scripts/build_report_v3_pdf.py` (ReportLab native vector `Drawing`, giữ nguyên 9 trang, tái tạo 100% quyết định trên cả Windows & Ubuntu CI, `tests/test_report_v3_pdf.py` PASS `3/3`).

---

## 2. Raw Stdout & Exit Code tươi của toàn bộ cổng kiểm tra (gồm quét `infra/` & Live Docker)

### 2.1 Bảng Tổng hợp Kết quả Các Cổng

| # | Cổng kiểm tra | Scope Tag | Exit Code | Tóm tắt bằng chứng tươi |
| :-: | :--- | :---: | :-: | :--- |
| 1 | `python scripts/build_report_v3_pdf.py` | `[UNIT/MOCK]` | `0` | `[PASS] Built 'docs\EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf' (sans='arial.ttf', mono='consola.ttf', validated_contracts=3)` |
| 2 | `python tools/arch_cli.py validate` | `[UNIT/MOCK]` | `0` | `[PASS] arch validate: 40 nodes, 39 tree_edges, 75 dependency_edges valid.` |
| 3 | `python tools/arch_cli.py guard` | `[UNIT/MOCK]` | `0` | `[PASS] arch guard: no locked paths modified and all frozen contract hashes match.` |
| 4 | `python tools/arch_cli.py verify` | `[UNIT/MOCK]` | `0` | `[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.` |
| 5 | `arch slice <node> --role coder` (40 nodes) | `[UNIT/MOCK]` | `0` (39/39 ACTIVE) | 39/39 ACTIVE node PASS (`control_plane_core` khóa `IMMUTABLE_FROZEN`); `mod_profiler_pii = 2990 < 3000`; `tc_cluster_phase2_docker_live = exit 0`; 11/11 module Phase 2 `< 3500`; 7 nodes `> 3500` (5 module Phase 0.5 + 2 `test_case` nodes) |
| 6 | `pytest -vv -m "not docker_dev_live"` | `[UNIT/MOCK]` | `0` | `60 passed, 5 deselected, 1 warning` |
| 7 | `pytest -vv` (default CI cmd) | `[UNIT/MOCK]` | `0` | `60 passed, 5 deselected, 1 warning` |
| 8 | `bandit -c pyproject.toml -ll -r backend tools scripts infra` | `[UNIT/MOCK]` | `0` | `No issues identified` (`Medium: 0`, `High: 0`, `Low: 4`, `0 #nosec`) |
| 9 | `pip-audit --strict --progress-spinner off .` | `[UNIT/MOCK]` | `0` | `No known vulnerabilities found` |
| 10 | `gitleaks v8.30.1` (`git` + 12 `dir` targets) | `[UNIT/MOCK]` | `0` | `no leaks found` |
| 11 | `semgrep 1.190.0` (tracked + `--no-git-ignore`) | `[UNIT/MOCK]` | `0` | `0 findings` |
| 12 | Docker Compose `up -d --wait` + `ps` | `[DOCKER_DEV_LIVE]` | `0` | 3/3 services healthy (`postgres:15-alpine`, `redis:7-alpine`, `apache/superset:6.1.0`) |
| 13 | `pytest -vv -m docker_dev_live` | `[DOCKER_DEV_LIVE]` | `0` | `5 passed, 60 deselected` |
| 14 | `superset shell` (`TALISMAN_CONFIG` + `FEATURE_FLAGS`) | `[DOCKER_DEV_LIVE]` | `0` | Đủ 10 CSP directives + `nonce_in: ["script-src"]` + 9 v3 feature flags |
| 15 | `bootstrap_rbac.py` | `[DOCKER_DEV_LIVE]` | `0` | `public_role_permission_count: 0`, `EMLP_EMBEDDED_GUEST`: đúng 14 cặp `(permission, view_menu)` |
| 16 | PostgreSQL 15+ `002` + `pg_proc` + `emlp_ro_bi` | `[DOCKER_DEV_LIVE]` | `0` / `1` (deny) | Stdout `002` không in mật khẩu (`ro_bi_password_loaded = t`, `ro_bi_password_cleared = t`), đọc đủ 4 views (`10,506` SKUs), `permission denied for table biz_orders_raw` |
| 17 | Superset REST API `table` Page 2 (`offset=50`) | `[DOCKER_DEV_LIVE]` | `0` | `global_order_monotonic: true`, `page1_page2_skus_disjoint: true`, `exact_revenue_match_vs_pg: true` |
| 18 | Docker Compose `down -v --remove-orphans` + `docker ps -a` | `[DOCKER_DEV_LIVE]` | `0` | Đã dọn sạch toàn bộ stack (`0` container còn lại) |

### 2.2 Raw Stdout: Report PDF Gate & Architecture CLI (`validate`, `guard`, `verify`)

#### 2.2.1 `build_report_v3_pdf.py` `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\python.exe scripts/build_report_v3_pdf.py
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] Built 'docs\EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf' (sans='arial.ttf', mono='consola.ttf', validated_contracts=3)
````

#### 2.2.2 `arch validate` `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\python.exe tools/arch_cli.py validate
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] arch validate: 40 nodes, 39 tree_edges, 75 dependency_edges valid.
````

#### 2.2.3 `arch guard` `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\python.exe tools/arch_cli.py guard
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] arch guard: no locked paths modified and all frozen contract hashes match.
````

#### 2.2.4 `arch verify` `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\python.exe tools/arch_cli.py verify
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.
````

### 2.3 `arch slice <node> --role coder` cho TẤT CẢ 40 node trong `arch/graph.yaml` `[UNIT/MOCK]`

**Kết quả:** 39/39 node `ACTIVE` trả `exit=0` (chỉ `control_plane_core` ở trạng thái `IMMUTABLE_FROZEN` bị từ chối đúng thiết kế). Toàn bộ 11 node module Phase 2 mới và `mod_profiler_pii` (`2990` tokens) đều `< 3500` tokens.

**Các node vượt trần `> 3500` tokens (7 nodes):** `mod_guardrails_5gates` (`7506`), `mod_superset_compiler` (`5210`), `mod_superset_embed_rls` (`3601`), `mod_webhook_drift` (`4935`), `mod_drift_ddl_contract` (`4519`), `tc_cluster_verifier_pii` (`10682`), `tc_cluster_phase2_docker_live` (`6372`)

| Node ID | Type | Owner | State | Exit | Est. Tokens | Trạng thái (`< 3500`) |
| :--- | :--- | :---: | :---: | :-: | :-: | :---: |
| `root_e2e_output` | `output_root` | `shared` | `ACTIVE` | `0` | `535` | **PASS (<3500)** |
| `cluster_nhan_verifier_wizard` | `cluster` | `nhan` | `ACTIVE` | `0` | `376` | **PASS (<3500)** |
| `cluster_chau_superset_embed` | `cluster` | `chau` | `ACTIVE` | `0` | `387` | **PASS (<3500)** |
| `cluster_contracts` | `cluster` | `shared` | `ACTIVE` | `0` | `371` | **PASS (<3500)** |
| `cluster_security_gates` | `cluster` | `shared` | `ACTIVE` | `0` | `368` | **PASS (<3500)** |
| `cluster_verification_tests` | `cluster` | `shared` | `ACTIVE` | `0` | `377` | **PASS (<3500)** |
| `cluster_governance_control` | `cluster` | `shared` | `ACTIVE` | `0` | `371` | **PASS (<3500)** |
| `mod_profiler_pii` | `module` | `nhan` | `ACTIVE` | `0` | `2990` | **PASS (<3500)** |
| `mod_output_intent` | `module` | `nhan` | `ACTIVE` | `0` | `1214` | **PASS (<3500)** |
| `mod_guardrails_5gates` | `module` | `nhan` | `ACTIVE` | `0` | `7506` | **OVER (>3500)** |
| `mod_wizard_draft_review` | `module` | `nhan` | `ACTIVE` | `0` | `3366` | **PASS (<3500)** |
| `mod_superset_compiler` | `module` | `chau` | `ACTIVE` | `0` | `5210` | **OVER (>3500)** |
| `mod_superset_embed_rls` | `module` | `chau` | `ACTIVE` | `0` | `3601` | **OVER (>3500)** |
| `mod_webhook_drift` | `module` | `chau` | `ACTIVE` | `0` | `4935` | **OVER (>3500)** |
| `mod_drift_ddl_contract` | `module` | `shared` | `ACTIVE` | `0` | `4519` | **OVER (>3500)** |
| `mod_pg_hardened_ro_grants` | `module` | `chau` | `ACTIVE` | `0` | `2490` | **PASS (<3500)** |
| `mod_infra_docker_stack` | `module` | `chau` | `ACTIVE` | `0` | `2101` | **PASS (<3500)** |
| `mod_superset_hardened_config` | `module` | `chau` | `ACTIVE` | `0` | `2585` | **PASS (<3500)** |
| `mod_superset_rbac_bootstrap` | `module` | `chau` | `ACTIVE` | `0` | `2914` | **PASS (<3500)** |
| `mod_superset_api_client` | `module` | `chau` | `ACTIVE` | `0` | `3095` | **PASS (<3500)** |
| `mod_pii_redactor` | `module` | `nhan` | `ACTIVE` | `0` | `3453` | **PASS (<3500)** |
| `mod_pg_metadata_reader` | `module` | `nhan` | `ACTIVE` | `0` | `2752` | **PASS (<3500)** |
| `mod_verify_input` | `module` | `nhan` | `ACTIVE` | `0` | `3376` | **PASS (<3500)** |
| `mod_layout_mapper` | `module` | `nhan` | `ACTIVE` | `0` | `1608` | **PASS (<3500)** |
| `mod_wizard_api` | `module` | `nhan` | `ACTIVE` | `0` | `2322` | **PASS (<3500)** |
| `mod_manual_baseline_w2` | `module` | `shared` | `ACTIVE` | `0` | `2377` | **PASS (<3500)** |
| `contract_data_profile` | `contract` | `nhan` | `ACTIVE` | `0` | `1832` | **PASS (<3500)** |
| `contract_dashboard_spec` | `contract` | `nhan` | `ACTIVE` | `0` | `3116` | **PASS (<3500)** |
| `contract_embedded_token` | `contract` | `chau` | `ACTIVE` | `0` | `1950` | **PASS (<3500)** |
| `gate_zero_pii` | `security_gate` | `nhan` | `ACTIVE` | `0` | `477` | **PASS (<3500)** |
| `gate_sqlglot_ast` | `security_gate` | `nhan` | `ACTIVE` | `0` | `487` | **PASS (<3500)** |
| `gate_readonly_db` | `security_gate` | `shared` | `ACTIVE` | `0` | `512` | **PASS (<3500)** |
| `gate_rls_csp_embed` | `security_gate` | `chau` | `ACTIVE` | `0` | `467` | **PASS (<3500)** |
| `tc_cluster_verifier_pii` | `test_case` | `nhan` | `ACTIVE` | `0` | `10682` | **OVER (>3500)** |
| `tc_cluster_guardrails_ast` | `test_case` | `nhan` | `ACTIVE` | `0` | `3184` | **PASS (<3500)** |
| `tc_cluster_superset_embed_drift` | `test_case` | `chau` | `ACTIVE` | `0` | `3147` | **PASS (<3500)** |
| `tc_cluster_report_v3_and_ddl` | `test_case` | `shared` | `ACTIVE` | `0` | `3020` | **PASS (<3500)** |
| `tc_cluster_phase2_docker_live` | `test_case` | `shared` | `ACTIVE` | `0` | `6372` | **OVER (>3500)** |
| `fb_mentor_w1` | `feedback_item` | `shared` | `ACTIVE` | `0` | `384` | **PASS (<3500)** |
| `control_plane_core` | `module` | `shared` | `IMMUTABLE_FROZEN` | `1` | `N/A (exit=1)` | **LOCKED (IMMUTABLE)** |

````text
root_e2e_output (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=root_e2e_output, chars=2140, est_tokens=535)
cluster_nhan_verifier_wizard (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=cluster_nhan_verifier_wizard, chars=1501, est_tokens=376)
cluster_chau_superset_embed (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=cluster_chau_superset_embed, chars=1545, est_tokens=387)
cluster_contracts (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=cluster_contracts, chars=1482, est_tokens=371)
cluster_security_gates (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=cluster_security_gates, chars=1472, est_tokens=368)
cluster_verification_tests (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=cluster_verification_tests, chars=1505, est_tokens=377)
cluster_governance_control (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=cluster_governance_control, chars=1484, est_tokens=371)
mod_profiler_pii (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_profiler_pii, chars=11960, est_tokens=2990)
mod_output_intent (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_output_intent, chars=4854, est_tokens=1214)
mod_guardrails_5gates (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_guardrails_5gates, chars=30021, est_tokens=7506)
mod_wizard_draft_review (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_wizard_draft_review, chars=13461, est_tokens=3366)
mod_superset_compiler (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_superset_compiler, chars=20839, est_tokens=5210)
mod_superset_embed_rls (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_superset_embed_rls, chars=14401, est_tokens=3601)
mod_webhook_drift (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_webhook_drift, chars=19739, est_tokens=4935)
mod_drift_ddl_contract (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_drift_ddl_contract, chars=18073, est_tokens=4519)
mod_pg_hardened_ro_grants (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_pg_hardened_ro_grants, chars=9960, est_tokens=2490)
mod_infra_docker_stack (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_infra_docker_stack, chars=8402, est_tokens=2101)
mod_superset_hardened_config (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_superset_hardened_config, chars=10339, est_tokens=2585)
mod_superset_rbac_bootstrap (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_superset_rbac_bootstrap, chars=11654, est_tokens=2914)
mod_superset_api_client (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_superset_api_client, chars=12378, est_tokens=3095)
mod_pii_redactor (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_pii_redactor, chars=13811, est_tokens=3453)
mod_pg_metadata_reader (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_pg_metadata_reader, chars=11005, est_tokens=2752)
mod_verify_input (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_verify_input, chars=13504, est_tokens=3376)
mod_layout_mapper (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_layout_mapper, chars=6432, est_tokens=1608)
mod_wizard_api (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_wizard_api, chars=9286, est_tokens=2322)
mod_manual_baseline_w2 (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=mod_manual_baseline_w2, chars=9505, est_tokens=2377)
contract_data_profile (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=contract_data_profile, chars=7328, est_tokens=1832)
contract_dashboard_spec (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=contract_dashboard_spec, chars=12463, est_tokens=3116)
contract_embedded_token (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=contract_embedded_token, chars=7797, est_tokens=1950)
gate_zero_pii (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=gate_zero_pii, chars=1908, est_tokens=477)
gate_sqlglot_ast (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=gate_sqlglot_ast, chars=1948, est_tokens=487)
gate_readonly_db (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=gate_readonly_db, chars=2048, est_tokens=512)
gate_rls_csp_embed (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=gate_rls_csp_embed, chars=1865, est_tokens=467)
tc_cluster_verifier_pii (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=tc_cluster_verifier_pii, chars=42725, est_tokens=10682)
tc_cluster_guardrails_ast (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=tc_cluster_guardrails_ast, chars=12736, est_tokens=3184)
tc_cluster_superset_embed_drift (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=tc_cluster_superset_embed_drift, chars=12586, est_tokens=3147)
tc_cluster_report_v3_and_ddl (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=tc_cluster_report_v3_and_ddl, chars=12078, est_tokens=3020)
tc_cluster_phase2_docker_live (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=tc_cluster_phase2_docker_live, chars=25487, est_tokens=6372)
fb_mentor_w1 (exit=0): [PASS] Wrote context pack to '.agent/audit_slice_tmp.md' (role=coder, node=fb_mentor_w1, chars=1533, est_tokens=384)
control_plane_core (exit=1): [FAIL] Role 'coder' requires node state ACTIVE; 'control_plane_core' is 'IMMUTABLE_FROZEN'.
````

### 2.4 Raw Stdout: Offline Pytest, Bandit (gồm `infra/`), pip-audit, Gitleaks & Semgrep

#### 2.4.1 `pytest -vv -m "not docker_dev_live"` `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\pytest.exe -vv -m not docker_dev_live
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Vsf\EMLP-P05
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 65 items / 5 deselected / 60 selected

tests/test_arch_studio_api.py::test_ac04_missing_or_wrong_bearer_token_returns_401 PASSED [  1%]
tests/test_arch_studio_api.py::test_ac04_dns_rebinding_host_and_csrf_origin_return_403 PASSED [  3%]
tests/test_arch_studio_api.py::test_ac04_path_traversal_returns_403 PASSED [  5%]
tests/test_arch_studio_api.py::test_ac04_symlink_escape_returns_403 PASSED [  6%]
tests/test_arch_studio_api.py::test_ac04_refuses_binding_non_loopback_host PASSED [  8%]
tests/test_arch_studio_api.py::test_ac06_put_graph_adds_child_node_and_passes_arch_validate PASSED [ 10%]
tests/test_control_plane_cli.py::test_validate_rejects_tree_cycle_and_multiparent PASSED [ 11%]
tests/test_control_plane_cli.py::test_freeze_unfreeze_and_guard_in_committed_git_repo PASSED [ 13%]
tests/test_control_plane_cli.py::test_verify_detects_undeclared_import_orphan_and_invisible_unicode PASSED [ 15%]
tests/test_control_plane_cli.py::test_slice_coder_reviewer_and_secret_blocking PASSED [ 16%]
tests/test_phase2_verifier.py::test_pii_redactor_has_exact_63_vn_province_codes PASSED [ 18%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Contact canary.tenant_a@example.com for report-[REDACTED_EMAIL]-EMAIL] PASSED [ 20%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912345678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 21%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 23%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912.345.678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 25%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 26%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 28%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84-912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 30%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 31%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl 84 987 654 321 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 33%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 024 3825 1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 35%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 028-3822-1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 36%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline +84 28 3822 1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 38%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 84.24.3825.1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 40%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 079099001234 HCM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 41%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 001 098 004 321 HN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 43%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 048-095-123-456 DN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 45%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 096 090 112 233 CM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 46%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[So CMND: 123456789 khach hang-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 48%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Chung minh nhan dan 123-456-789-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 50%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Doanh thu thang 12 dat 850000000 VND va 84.900.000.000 VND] PASSED [ 51%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Muc tieu 450000000 dong cho 5 khu vuc HN HCM DN CT HP] PASSED [ 53%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Ma gia lap khong phai CCCD: 000099001234 va 099099001234 va 003123456789] PASSED [ 55%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Don hang ORD-000001 ORD-079099001234 va SKU-10506] PASSED [ 56%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Timestamp 2026-12-25T01:30:00Z va window 2026-12-24] PASSED [ 58%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Model drift PSI=0.348 KS=0.294 p_value=0.0006 lag_hours=31.5] PASSED [ 60%]
tests/test_phase2_verifier.py::test_pii_redactor_block_policy_and_presidio_adapter PASSED [ 61%]
tests/test_phase2_verifier.py::test_verify_input_tc02_empty_min_rows_all_null_bad_dtype_and_timeout PASSED [ 63%]
tests/test_phase2_verifier.py::test_verify_input_non_blocking_timeout_on_hung_connect_and_cancel_warning PASSED [ 65%]
tests/test_phase2_verifier.py::test_profiler_delegates_to_unified_pii_redactor_63_province_and_landline PASSED [ 66%]
tests/test_phase2_verifier.py::test_verify_input_tc03_freshness_and_contract_v110_output PASSED [ 68%]
tests/test_phase2_verifier.py::test_layout_mapper_covers_all_four_presets_deterministically PASSED [ 70%]
tests/test_phase2_verifier.py::test_wizard_routes_step1_and_step2_api PASSED [ 71%]
tests/test_phase2_verifier.py::test_superset_client_enforces_single_session_csrf_and_referer PASSED [ 73%]
tests/test_phase2_verifier.py::test_manual_baseline_w2_json_and_stopwatch_harness PASSED [ 75%]
tests/test_phase2_verifier.py::test_infra_compose_and_sql_002_static_invariants PASSED [ 76%]
tests/test_phase2_verifier.py::test_superset_config_https_default_vs_local_http_and_samesite PASSED [ 78%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts PASSED [ 80%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_has_zero_banned_v2_strings_and_required_v3_hardening PASSED [ 81%]
tests/test_report_v3_pdf.py::test_drift_ddl_and_seed_contract_sql_invariants PASSED [ 83%]
tests/test_tc01_tc03_verifier_pii.py::test_tc01_data_profile_v110_schema_and_strict_5_key_columns PASSED [ 85%]
tests/test_tc01_tc03_verifier_pii.py::test_tc02_output_intent_covers_three_layers_and_deterministic_layout PASSED [ 86%]
tests/test_tc01_tc03_verifier_pii.py::test_tc03_and_tc07_strip_pii_outbound_redactor_and_vn_canaries PASSED [ 88%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc04_dashboard_spec_v110_allof_and_cardinality_fallback PASSED [ 90%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc05_reject_sql_expression_jinja_and_toctou_revalidation PASSED [ 91%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc06_sqlglot_ast_select_only_join_and_function_hardening PASSED [ 93%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc07_readonly_db_role_and_explain_limit_timeout_gate PASSED [ 95%]
tests/test_tc08_tc10_superset_embed.py::test_tc08_superset_compiler_simple_metrics_12col_position_and_template PASSED [ 96%]
tests/test_tc08_tc10_superset_embed.py::test_tc09_embed_publish_spec_v110_rls_nonempty_username_ttl_and_csp PASSED [ 98%]
tests/test_tc08_tc10_superset_embed.py::test_tc10_webhook_drift_and_two_mode_lifecycle_refresh PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  D:\Vsf\EMLP-P05\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================= 60 passed, 5 deselected, 1 warning in 8.15s =================
````

#### 2.4.2 `pytest -vv` (default CI command) `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\pytest.exe -vv
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Vsf\EMLP-P05
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 65 items / 5 deselected / 60 selected

tests/test_arch_studio_api.py::test_ac04_missing_or_wrong_bearer_token_returns_401 PASSED [  1%]
tests/test_arch_studio_api.py::test_ac04_dns_rebinding_host_and_csrf_origin_return_403 PASSED [  3%]
tests/test_arch_studio_api.py::test_ac04_path_traversal_returns_403 PASSED [  5%]
tests/test_arch_studio_api.py::test_ac04_symlink_escape_returns_403 PASSED [  6%]
tests/test_arch_studio_api.py::test_ac04_refuses_binding_non_loopback_host PASSED [  8%]
tests/test_arch_studio_api.py::test_ac06_put_graph_adds_child_node_and_passes_arch_validate PASSED [ 10%]
tests/test_control_plane_cli.py::test_validate_rejects_tree_cycle_and_multiparent PASSED [ 11%]
tests/test_control_plane_cli.py::test_freeze_unfreeze_and_guard_in_committed_git_repo PASSED [ 13%]
tests/test_control_plane_cli.py::test_verify_detects_undeclared_import_orphan_and_invisible_unicode PASSED [ 15%]
tests/test_control_plane_cli.py::test_slice_coder_reviewer_and_secret_blocking PASSED [ 16%]
tests/test_phase2_verifier.py::test_pii_redactor_has_exact_63_vn_province_codes PASSED [ 18%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Contact canary.tenant_a@example.com for report-[REDACTED_EMAIL]-EMAIL] PASSED [ 20%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912345678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 21%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 23%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912.345.678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 25%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 26%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 28%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84-912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 30%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 31%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl 84 987 654 321 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 33%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 024 3825 1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 35%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 028-3822-1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 36%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline +84 28 3822 1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 38%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 84.24.3825.1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 40%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 079099001234 HCM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 41%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 001 098 004 321 HN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 43%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 048-095-123-456 DN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 45%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 096 090 112 233 CM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 46%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[So CMND: 123456789 khach hang-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 48%]
tests/test_phase2_verifier.py::test_pii_redactor_positive_detection_tc07a_tc07b[Chung minh nhan dan 123-456-789-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 50%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Doanh thu thang 12 dat 850000000 VND va 84.900.000.000 VND] PASSED [ 51%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Muc tieu 450000000 dong cho 5 khu vuc HN HCM DN CT HP] PASSED [ 53%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Ma gia lap khong phai CCCD: 000099001234 va 099099001234 va 003123456789] PASSED [ 55%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Don hang ORD-000001 ORD-079099001234 va SKU-10506] PASSED [ 56%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Timestamp 2026-12-25T01:30:00Z va window 2026-12-24] PASSED [ 58%]
tests/test_phase2_verifier.py::test_pii_redactor_zero_false_positives[Model drift PSI=0.348 KS=0.294 p_value=0.0006 lag_hours=31.5] PASSED [ 60%]
tests/test_phase2_verifier.py::test_pii_redactor_block_policy_and_presidio_adapter PASSED [ 61%]
tests/test_phase2_verifier.py::test_verify_input_tc02_empty_min_rows_all_null_bad_dtype_and_timeout PASSED [ 63%]
tests/test_phase2_verifier.py::test_verify_input_non_blocking_timeout_on_hung_connect_and_cancel_warning PASSED [ 65%]
tests/test_phase2_verifier.py::test_profiler_delegates_to_unified_pii_redactor_63_province_and_landline PASSED [ 66%]
tests/test_phase2_verifier.py::test_verify_input_tc03_freshness_and_contract_v110_output PASSED [ 68%]
tests/test_phase2_verifier.py::test_layout_mapper_covers_all_four_presets_deterministically PASSED [ 70%]
tests/test_phase2_verifier.py::test_wizard_routes_step1_and_step2_api PASSED [ 71%]
tests/test_phase2_verifier.py::test_superset_client_enforces_single_session_csrf_and_referer PASSED [ 73%]
tests/test_phase2_verifier.py::test_manual_baseline_w2_json_and_stopwatch_harness PASSED [ 75%]
tests/test_phase2_verifier.py::test_infra_compose_and_sql_002_static_invariants PASSED [ 76%]
tests/test_phase2_verifier.py::test_superset_config_https_default_vs_local_http_and_samesite PASSED [ 78%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts PASSED [ 80%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_has_zero_banned_v2_strings_and_required_v3_hardening PASSED [ 81%]
tests/test_report_v3_pdf.py::test_drift_ddl_and_seed_contract_sql_invariants PASSED [ 83%]
tests/test_tc01_tc03_verifier_pii.py::test_tc01_data_profile_v110_schema_and_strict_5_key_columns PASSED [ 85%]
tests/test_tc01_tc03_verifier_pii.py::test_tc02_output_intent_covers_three_layers_and_deterministic_layout PASSED [ 86%]
tests/test_tc01_tc03_verifier_pii.py::test_tc03_and_tc07_strip_pii_outbound_redactor_and_vn_canaries PASSED [ 88%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc04_dashboard_spec_v110_allof_and_cardinality_fallback PASSED [ 90%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc05_reject_sql_expression_jinja_and_toctou_revalidation PASSED [ 91%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc06_sqlglot_ast_select_only_join_and_function_hardening PASSED [ 93%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc07_readonly_db_role_and_explain_limit_timeout_gate PASSED [ 95%]
tests/test_tc08_tc10_superset_embed.py::test_tc08_superset_compiler_simple_metrics_12col_position_and_template PASSED [ 96%]
tests/test_tc08_tc10_superset_embed.py::test_tc09_embed_publish_spec_v110_rls_nonempty_username_ttl_and_csp PASSED [ 98%]
tests/test_tc08_tc10_superset_embed.py::test_tc10_webhook_drift_and_two_mode_lifecycle_refresh PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  D:\Vsf\EMLP-P05\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================= 60 passed, 5 deselected, 1 warning in 8.01s =================
````

#### 2.4.3 `bandit` (bao gồm `infra/`) `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\bandit.exe -c pyproject.toml -ll -r backend tools scripts infra
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
Run started:2026-12-25 05:10:38.568475+00:00

Test results:
	No issues identified.

Code scanned:
	Total lines of code: 4826
	Total lines skipped (#nosec): 0
	Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 0

Run metrics:
	Total issues (by severity):
		Undefined: 0
		Low: 4
		Medium: 0
		High: 0
	Total issues (by confidence):
		Undefined: 0
		Low: 0
		Medium: 0
		High: 4
Files skipped (0):
[main]	INFO	profile include tests: None
[main]	INFO	profile exclude tests: None
[main]	INFO	cli include tests: None
[main]	INFO	cli exclude tests: None
[main]	INFO	using config: pyproject.toml
[main]	INFO	running on Python 3.12.10
````

#### 2.4.4 `pip-audit --strict` `[UNIT/MOCK]`

````text
COMMAND: D:\Vsf\EMLP-P05\.venv\Scripts\pip-audit.exe --strict --progress-spinner off .
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
No known vulnerabilities found
````

#### 2.4.5 `gitleaks v8.30.1` (`git` + 12 `dir` targets via WSL) `[UNIT/MOCK]`

````text
COMMAND: gitleaks git . + dir arch backend contracts db docs frontend infra scripts tests tools pyproject.toml tach.toml
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
$ gitleaks git . --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF 5 commits scanned.
12:10PM INF scanned ~635232 bytes (635.23 KB) in 1.99s
12:10PM INF no leaks found
$ gitleaks dir arch --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~52044 bytes (52.04 KB) in 36.4ms
12:10PM INF no leaks found
$ gitleaks dir backend --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~187442 bytes (187.44 KB) in 61.4ms
12:10PM INF no leaks found
$ gitleaks dir contracts --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~18170 bytes (18.17 KB) in 17ms
12:10PM INF no leaks found
$ gitleaks dir db --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~21771 bytes (21.77 KB) in 16.2ms
12:10PM INF no leaks found
$ gitleaks dir docs --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~312064 bytes (312.06 KB) in 69.8ms
12:10PM INF no leaks found
$ gitleaks dir frontend --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~2867 bytes (2.87 KB) in 16.2ms
12:10PM INF no leaks found
$ gitleaks dir infra --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~28842 bytes (28.84 KB) in 22ms
12:10PM INF no leaks found
$ gitleaks dir scripts --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~54042 bytes (54.04 KB) in 21.5ms
12:10PM INF no leaks found
$ gitleaks dir tests --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~412960 bytes (412.96 KB) in 52.2ms
12:10PM INF no leaks found
$ gitleaks dir tools --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~2231898 bytes (2.23 MB) in 259ms
12:10PM INF no leaks found
$ gitleaks dir pyproject.toml --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~1122 bytes (1.12 KB) in 6.88ms
12:10PM INF no leaks found
$ gitleaks dir tach.toml --ignore-gitleaks-allow --redact --no-banner --no-color
12:10PM INF scanned ~1567 bytes (1.57 KB) in 6.67ms
12:10PM INF no leaks found
````

#### 2.4.6 `semgrep 1.190.0` (tracked + `--no-git-ignore` incl. `infra/` & `scripts/` via WSL) `[UNIT/MOCK]`

````text
COMMAND: semgrep scan --error --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
$ semgrep scan --error --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets
               
               
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 84 files tracked by git with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      50      84          Community     729                                                                
  python          198      25                                                                                           
  ts               84      17                                                                                           
  json              3      13                                                                                           
  yaml             24       4                                                                                           
  html              1       1                                                                                           
                                                                                                                        
                
                
┌──────────────┐
│ Scan Summary │
└──────────────┘
✅ Scan completed successfully.
 • Findings: 0 (0 blocking)
 • Rules run: 360
 • Targets scanned: 84
 • Parsed lines: ~100.0%
 • Scan skipped: 
   ◦ Files matching .semgrepignore patterns: 8
 • Scan was limited to files tracked by git
 • For a detailed list of skipped files and lines, run semgrep with the --verbose flag
Ran 360 rules on 84 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/

$ semgrep scan --error --no-git-ignore (Phase 2 files incl. infra/ & scripts/)
               
               
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 19 files with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      42      19          Community     729                                                                
  python          198      13                                                                                           
  yaml             24       1                                                                                           
  json              3       1                                                                                           
                                                                                                                        
                
                
┌──────────────┐
│ Scan Summary │
└──────────────┘
✅ Scan completed successfully.
 • Findings: 0 (0 blocking)
 • Rules run: 267
 • Targets scanned: 19
 • Parsed lines: ~100.0%
 • No ignore information available
Ran 267 rules on 19 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/
````

### 2.5 Raw Stdout: Live Docker Stack (`[DOCKER_DEV_LIVE]`) — PG 15+ & Superset 6.1.0

#### 2.5.1 `docker compose up -d --wait` & `docker compose ps` `[DOCKER_DEV_LIVE]`

````text
COMMAND: docker compose -f infra/docker-compose.yml ps
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
 Volume emlp-p05-dev_redis_data Creating 
 Volume emlp-p05-dev_pg_data Creating 
 Network emlp-p05-dev_emlp_net Creating 
 Volume emlp-p05-dev_superset_home Creating 
 Volume emlp-p05-dev_redis_data Created 
 Volume emlp-p05-dev_superset_home Created 
 Volume emlp-p05-dev_pg_data Created 
 Network emlp-p05-dev_emlp_net Created 
 Container emlp-p05-dev-redis-1 Creating 
 Container emlp-p05-dev-postgres-1 Creating 
 Container emlp-p05-dev-redis-1 Created 
 Container emlp-p05-dev-postgres-1 Created 
 Container emlp-p05-dev-superset-init-1 Creating 
 Container emlp-p05-dev-superset-init-1 Created 
 Container emlp-p05-dev-superset-1 Creating 
 Container emlp-p05-dev-superset-1 Created 
 Container emlp-p05-dev-postgres-1 Starting 
 Container emlp-p05-dev-redis-1 Starting 
 Container emlp-p05-dev-postgres-1 Started 
 Container emlp-p05-dev-postgres-1 Waiting 
 Container emlp-p05-dev-redis-1 Started 
 Container emlp-p05-dev-redis-1 Waiting 
 Container emlp-p05-dev-redis-1 Healthy 
 Container emlp-p05-dev-postgres-1 Healthy 
 Container emlp-p05-dev-superset-init-1 Starting 
 Container emlp-p05-dev-superset-init-1 Started 
 Container emlp-p05-dev-superset-init-1 Waiting 
 Container emlp-p05-dev-superset-init-1 Exited 
 Container emlp-p05-dev-superset-1 Starting 
 Container emlp-p05-dev-superset-1 Started 
 Container emlp-p05-dev-superset-1 Waiting 
 Container emlp-p05-dev-postgres-1 Waiting 
 Container emlp-p05-dev-redis-1 Waiting 
 Container emlp-p05-dev-superset-init-1 Waiting 
 Container emlp-p05-dev-superset-init-1 Exited 
 Container emlp-p05-dev-postgres-1 Healthy 
 Container emlp-p05-dev-redis-1 Healthy 
 Container emlp-p05-dev-superset-1 Healthy 

--- PS ---
NAME                      IMAGE                   COMMAND                  SERVICE    CREATED          STATUS                    PORTS
emlp-p05-dev-postgres-1   postgres:15-alpine      "docker-entrypoint.s…"   postgres   49 seconds ago   Up 49 seconds (healthy)   127.0.0.1:5432->5432/tcp
emlp-p05-dev-redis-1      redis:7-alpine          "docker-entrypoint.s…"   redis      49 seconds ago   Up 48 seconds (healthy)   127.0.0.1:6379->6379/tcp
emlp-p05-dev-superset-1   apache/superset:6.1.0   "/app/docker/entrypo…"   superset   49 seconds ago   Up 7 seconds (healthy)    127.0.0.1:8088->8088/tcp
````

#### 2.5.2 `pytest -vv -m docker_dev_live` `[DOCKER_DEV_LIVE]`

````text
COMMAND: pytest -vv -m docker_dev_live
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Vsf\EMLP-P05
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 65 items / 60 deselected / 5 selected

tests/test_docker_dev_live.py::test_live_pg_migrations_idempotent_and_ro_bi_hardening PASSED [ 20%]
tests/test_docker_dev_live.py::test_live_superset_talisman_defaults_and_config_via_shell PASSED [ 40%]
tests/test_docker_dev_live.py::test_live_superset_rbac_bootstrap_idempotent PASSED [ 60%]
tests/test_docker_dev_live.py::test_live_superset_client_paginated_table_page2_global_sorting PASSED [ 80%]
tests/test_docker_dev_live.py::test_live_pg_tc02_tc03_tc07a_tc07b_end_to_end PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  D:\Vsf\EMLP-P05\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================ 5 passed, 60 deselected, 1 warning in 24.64s =================
````

#### 2.5.3 `superset shell` (`TALISMAN_CONFIG`, `FEATURE_FLAGS` & Core Security Keys) `[DOCKER_DEV_LIVE]`

````text
COMMAND: docker compose -f infra/docker-compose.yml exec -T superset superset shell
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
Loaded your LOCAL configuration at [/app/pythonpath/superset_config.py]
>>> >>> >>> === TALISMAN_CONFIG ===
>>> {
  "content_security_policy": {
    "base-uri": [
      "'self'"
    ],
    "default-src": [
      "'self'"
    ],
    "img-src": [
      "'self'",
      "blob:",
      "data:",
      "https://apachesuperset.gateway.scarf.sh",
      "https://static.scarf.sh/",
      "ows.terrestris.de",
      "https://cdn.document360.io"
    ],
    "worker-src": [
      "'self'",
      "blob:"
    ],
    "connect-src": [
      "'self'",
      "https://api.mapbox.com",
      "https://events.mapbox.com",
      "https://tile.openstreetmap.org",
      "https://tile.osm.ch",
      "https://a.basemaps.cartocdn.com"
    ],
    "object-src": "'none'",
    "style-src": [
      "'self'",
      "'unsafe-inline'",
      "https://fonts.googleapis.com",
      "https://fonts.gstatic.com",
      "https://use.typekit.net",
      "https://use.typekit.com"
    ],
    "font-src": [
      "'self'",
      "https://fonts.googleapis.com",
      "https://fonts.gstatic.com",
      "https://use.typekit.net",
      "https://use.typekit.com"
    ],
    "script-src": [
      "'self'",
      "'strict-dynamic'"
    ],
    "frame-ancestors": [
      "'self'",
      "https://app.emlp.example.com"
    ]
  },
  "content_security_policy_nonce_in": [
    "script-src"
  ],
  "force_https": false,
  "session_cookie_secure": false
}
>>> === FEATURE_FLAGS ===
>>> {
  "AG_GRID_TABLE_ENABLED": false,
  "ALLOW_FULL_CSV_EXPORT": false,
  "CACHE_QUERY_BY_USER": true,
  "EMBEDDED_SUPERSET": true,
  "ENABLE_JAVASCRIPT_CONTROLS": false,
  "ENABLE_TEMPLATE_PROCESSING": false,
  "GLOBAL_ASYNC_QUERIES": false,
  "GRANULAR_EXPORT_CONTROLS": false,
  "TAGGING_SYSTEM": false
}
>>> === CORE_SECURITY_KEYS ===
>>> {
  "DEBUG": false,
  "ENABLE_PROXY_FIX": true,
  "GUEST_ROLE_NAME": "EMLP_EMBEDDED_GUEST",
  "GUEST_TOKEN_JWT_EXP_SECONDS": 300,
  "PUBLIC_ROLE_LIKE": null,
  "SESSION_COOKIE_HTTPONLY": true,
  "SESSION_COOKIE_NAME": "superset_session",
  "SESSION_COOKIE_SAMESITE": "Lax",
  "SESSION_COOKIE_SECURE": false,
  "TALISMAN_ENABLED": true,
  "WTF_CSRF_ENABLED": true
}
>>> 
2026-12-25 05:12:10,434:INFO:alembic.runtime.migration:Context impl PostgresqlImpl.
2026-12-25 05:12:10,435:INFO:alembic.runtime.migration:Will assume transactional DDL.
2026-12-25 05:12:10,686:INFO:superset.app:Syncing configuration to database...
2026-12-25 05:12:10,842:INFO:superset.app:Configuration sync to database completed successfully
2026-12-25 05:12:11,534:INFO:superset.core.mcp.core_mcp_injection:fastmcp is not installed, skipping MCP initialization. Install it with: pip install 'apache-superset[fastmcp]'
Python 3.10.21 (main, Sep  1 2026, 00:15:42) [GCC 12.2.0] on linux
App: superset.app
Instance: /app/instance

now exiting InteractiveConsole...
````

#### 2.5.4 `bootstrap_rbac.py` (`Public` = 0 quyền & `EMLP_EMBEDDED_GUEST` = 14 cặp nguyên văn) `[DOCKER_DEV_LIVE]`

````text
COMMAND: docker compose -f infra/docker-compose.yml exec -T superset python /app/pythonpath/bootstrap_rbac.py
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
Loaded your LOCAL configuration at [/app/pythonpath/superset_config.py]
{
  "database_id": 1,
  "database_name": "emlp_analytics_ro",
  "datasets": {
    "v_biz_orders_daily_no_pii": {
      "id": 4,
      "perm": "[emlp_analytics_ro].[v_biz_orders_daily_no_pii](id:4)"
    },
    "v_feature_store_health_no_pii": {
      "id": 1,
      "perm": "[emlp_analytics_ro].[v_feature_store_health_no_pii](id:1)"
    },
    "v_ml_prod_drift_no_pii": {
      "id": 3,
      "perm": "[emlp_analytics_ro].[v_ml_prod_drift_no_pii](id:3)"
    },
    "v_ml_prod_predictions_daily_no_pii": {
      "id": 2,
      "perm": "[emlp_analytics_ro].[v_ml_prod_predictions_daily_no_pii](id:2)"
    }
  },
  "guest_role_name": "EMLP_EMBEDDED_GUEST",
  "guest_role_permission_count": 14,
  "guest_role_permissions": [
    [
      "can_dashboard",
      "Superset"
    ],
    [
      "can_explore_json",
      "Superset"
    ],
    [
      "can_log",
      "Superset"
    ],
    [
      "can_read",
      "Chart"
    ],
    [
      "can_read",
      "CurrentUserRestApi"
    ],
    [
      "can_read",
      "Dashboard"
    ],
    [
      "can_read",
      "Database"
    ],
    [
      "can_read",
      "Dataset"
    ],
    [
      "can_read",
      "EmbeddedDashboard"
    ],
    [
      "can_time_range",
      "Api"
    ],
    [
      "datasource_access",
      "[emlp_analytics_ro].[v_biz_orders_daily_no_pii](id:4)"
    ],
    [
      "datasource_access",
      "[emlp_analytics_ro].[v_feature_store_health_no_pii](id:1)"
    ],
    [
      "datasource_access",
      "[emlp_analytics_ro].[v_ml_prod_drift_no_pii](id:3)"
    ],
    [
      "datasource_access",
      "[emlp_analytics_ro].[v_ml_prod_predictions_daily_no_pii](id:2)"
    ]
  ],
  "public_role_permission_count": 0,
  "status": "ok"
}
2026-12-25 05:12:17,526:INFO:alembic.runtime.migration:Context impl PostgresqlImpl.
2026-12-25 05:12:17,526:INFO:alembic.runtime.migration:Will assume transactional DDL.
2026-12-25 05:12:17,821:INFO:superset.app:Syncing configuration to database...
2026-12-25 05:12:17,830:INFO:superset.app:Configuration sync to database completed successfully
2026-12-25 05:12:18,580:INFO:superset.core.mcp.core_mcp_injection:fastmcp is not installed, skipping MCP initialization. Install it with: pip install 'apache-superset[fastmcp]'
````

#### 2.5.5 PostgreSQL 15+ Migration `002` & `pg_proc` Audit (Unredacted — 0 Password Leak) `[DOCKER_DEV_LIVE]`

````text
COMMAND: docker compose -f infra/docker-compose.yml exec -T postgres psql -v ON_ERROR_STOP=1 -v emlp_ro_bi_password=<REDACTED_SECRET> -U postgres -d emlp_analytics -f /migrations/002_hardened_ro_role_and_grants.sql
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
BEGIN
 ro_bi_password_loaded 
-----------------------
 t
(1 row)

DO
DO
ALTER ROLE
ALTER ROLE
ALTER ROLE
REVOKE
REVOKE
GRANT
REVOKE
REVOKE
REVOKE
GRANT
DO
REVOKE
REVOKE
ALTER DEFAULT PRIVILEGES
ALTER DEFAULT PRIVILEGES
ALTER DEFAULT PRIVILEGES
ALTER DEFAULT PRIVILEGES
 ro_bi_password_cleared 
------------------------
 t
(1 row)

COMMIT
 schema_name | function_name | is_security_definer | public_can_execute | ro_bi_can_execute 
-------------+---------------+---------------------+--------------------+-------------------
(0 rows)
psql:/migrations/002_hardened_ro_role_and_grants.sql:156: NOTICE:  pg_proc SECURITY DEFINER audit complete: revoked PUBLIC/emlp_ro_bi EXECUTE on 0 user-schema routine(s).
````

#### 2.5.6 PostgreSQL 15+ `emlp_ro_bi` 4 Curated Views SELECT vs. `biz_orders_raw` Permission Denied `[DOCKER_DEV_LIVE]`

````text
COMMAND: psql -U emlp_ro_bi -d emlp_analytics (role check + 4 views COUNT)  &&  psql -U emlp_ro_bi -d emlp_analytics -c 'SELECT COUNT(*) FROM public.biz_orders_raw;'
EXIT_CODE: 1
---RAW_STDOUT_STDERR---
--- 4 CURATED VIEWS & ROLE ATTRIBUTES (EXIT=0) ---
  rolname   | rolcanlogin | rolinherit | rolsuper | rolcreatedb | rolcreaterole | rolconnlimit | has_pg_read_all_data 
------------+-------------+------------+----------+-------------+---------------+--------------+----------------------
 emlp_ro_bi | t           | f          | f        | f           | f             |           20 | f
(1 row)

 statement_timeout 
-------------------
 15s
(1 row)

 lock_timeout 
--------------
 2s
(1 row)

             view_name              | count 
------------------------------------+-------
 v_feature_store_health_no_pii      |     6
 v_ml_prod_predictions_daily_no_pii |   200
 v_ml_prod_drift_no_pii             |     6
 v_biz_orders_daily_no_pii          | 10506
(4 rows)


--- DIRECT SELECT ON biz_orders_raw (EXPECTED DENY, EXIT=1) ---
ERROR:  permission denied for table biz_orders_raw
````

#### 2.5.7 Superset 6.1.0 REST API `table` `server_pagination` Trang 2 (`offset=50`) đối chiếu PostgreSQL `[DOCKER_DEV_LIVE]`

````text
COMMAND: SupersetClient POST /api/v1/chart/ + POST /api/v1/chart/data (offset=0 & offset=50) vs PostgreSQL
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
{
  "dataset_id": 4,
  "created_chart_id": 2,
  "page1_row_count": 50,
  "page2_row_count": 50,
  "page1_first_3": [
    {
      "product_sku": "SKU-02273",
      "total_net_revenue_vnd": 4619887.0
    },
    {
      "product_sku": "SKU-04546",
      "total_net_revenue_vnd": 4619774.0
    },
    {
      "product_sku": "SKU-06819",
      "total_net_revenue_vnd": 4619661.0
    }
  ],
  "page1_last_2": [
    {
      "product_sku": "SKU-10226",
      "total_net_revenue_vnd": 4599694.0
    },
    {
      "product_sku": "SKU-01702",
      "total_net_revenue_vnd": 4598138.0
    }
  ],
  "page2_first_3": [
    {
      "product_sku": "SKU-03975",
      "total_net_revenue_vnd": 4598025.0
    },
    {
      "product_sku": "SKU-06248",
      "total_net_revenue_vnd": 4597912.0
    },
    {
      "product_sku": "SKU-08521",
      "total_net_revenue_vnd": 4597799.0
    }
  ],
  "page2_last_2": [
    {
      "product_sku": "SKU-03404",
      "total_net_revenue_vnd": 4576276.0
    },
    {
      "product_sku": "SKU-05677",
      "total_net_revenue_vnd": 4576163.0
    }
  ],
  "page1_min_revenue": 4598138.0,
  "page2_max_revenue": 4598025.0,
  "global_order_monotonic": true,
  "page1_page2_skus_disjoint": true,
  "pg_ground_truth_page2_first_3": [
    {
      "product_sku": "SKU-03975",
      "rev": 4598025.0
    },
    {
      "product_sku": "SKU-06248",
      "rev": 4597912.0
    },
    {
      "product_sku": "SKU-08521",
      "rev": 4597799.0
    }
  ],
  "exact_revenue_match_vs_pg": true
}
````

#### 2.5.8 Teardown Stack (`docker compose down -v --remove-orphans` & `docker ps -a`) `[DOCKER_DEV_LIVE]`

````text
COMMAND: docker compose -f infra/docker-compose.yml down -v --remove-orphans ; docker ps -a
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
 Container emlp-p05-dev-superset-1 Stopping 
 Container emlp-p05-dev-superset-1 Stopped 
 Container emlp-p05-dev-superset-1 Removing 
 Container emlp-p05-dev-superset-1 Removed 
 Container emlp-p05-dev-superset-init-1 Stopping 
 Container emlp-p05-dev-superset-init-1 Stopped 
 Container emlp-p05-dev-superset-init-1 Removing 
 Container emlp-p05-dev-superset-init-1 Removed 
 Container emlp-p05-dev-redis-1 Stopping 
 Container emlp-p05-dev-postgres-1 Stopping 
 Container emlp-p05-dev-redis-1 Stopped 
 Container emlp-p05-dev-redis-1 Removing 
 Container emlp-p05-dev-redis-1 Removed 
 Container emlp-p05-dev-postgres-1 Stopped 
 Container emlp-p05-dev-postgres-1 Removing 
 Container emlp-p05-dev-postgres-1 Removed 
 Volume emlp-p05-dev_pg_data Removing 
 Network emlp-p05-dev_emlp_net Removing 
 Volume emlp-p05-dev_superset_home Removing 
 Volume emlp-p05-dev_redis_data Removing 
 Volume emlp-p05-dev_superset_home Removed 
 Volume emlp-p05-dev_pg_data Removed 
 Volume emlp-p05-dev_redis_data Removed 
 Network emlp-p05-dev_emlp_net Removed 

--- docker ps -a ---
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
````


---

## 3. Nội dung Nguyên văn (Verbatim) 4 Tệp Hạ tầng & SQL

### `infra/docker-compose.yml` (Verbatim — 180 lines, 6502 chars)

````yaml
name: emlp-p05-dev

services:
  postgres:
    image: postgres:15-alpine
    restart: unless-stopped
    security_opt:
      - no-new-privileges:true
    environment:
      POSTGRES_USER: "${POSTGRES_USER:-postgres}"
      POSTGRES_PASSWORD: "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in environment}"
      POSTGRES_DB: "${POSTGRES_DB:-emlp_analytics}"
    ports:
      - "127.0.0.1:${PG_HOST_PORT:-5432}:5432"
    volumes:
      - pg_data:/var/lib/postgresql/data
      - ../db/migrations:/migrations:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-emlp_analytics}"]
      interval: 5s
      timeout: 3s
      retries: 15
      start_period: 5s
    networks:
      - emlp_net

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    security_opt:
      - no-new-privileges:true
    command: ["redis-server", "--save", "", "--appendonly", "no"]
    ports:
      - "127.0.0.1:${REDIS_HOST_PORT:-6379}:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 15
      start_period: 3s
    networks:
      - emlp_net

  superset-init:
    image: apache/superset:6.1.0
    restart: "no"
    security_opt:
      - no-new-privileges:true
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    environment:
      PYTHONPATH: "/app/pythonpath:/app/superset_home/pydeps"
      SUPERSET_SECRET_KEY: "${SUPERSET_SECRET_KEY:?Set SUPERSET_SECRET_KEY in environment}"
      GUEST_TOKEN_JWT_SECRET: "${GUEST_TOKEN_JWT_SECRET:?Set GUEST_TOKEN_JWT_SECRET in environment}"
      SUPERSET_FORCE_HTTPS: "${SUPERSET_FORCE_HTTPS:-false}"
      EMLP_APP_ORIGIN: "${EMLP_APP_ORIGIN:-https://app.emlp.example.com}"
      SUPERSET_META_DB_HOST: "postgres"
      SUPERSET_META_DB_PORT: "5432"
      SUPERSET_META_DB_NAME: "${SUPERSET_META_DB_NAME:-superset_meta}"
      SUPERSET_META_DB_USER: "${POSTGRES_USER:-postgres}"
      SUPERSET_META_DB_PASSWORD: "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in environment}"
      EMLP_ANALYTICS_DB_HOST: "postgres"
      EMLP_ANALYTICS_DB_PORT: "5432"
      EMLP_ANALYTICS_DB_NAME: "${POSTGRES_DB:-emlp_analytics}"
      EMLP_RO_BI_USER: "emlp_ro_bi"
      EMLP_RO_BI_PASSWORD: "${EMLP_RO_BI_PASSWORD:?Set EMLP_RO_BI_PASSWORD in environment}"
      REDIS_HOST: "redis"
      REDIS_PORT: "6379"
      SUPERSET_ADMIN_USERNAME: "${SUPERSET_ADMIN_USERNAME:-admin}"
      SUPERSET_ADMIN_PASSWORD: "${SUPERSET_ADMIN_PASSWORD:?Set SUPERSET_ADMIN_PASSWORD in environment}"
      SUPERSET_ADMIN_EMAIL: "${SUPERSET_ADMIN_EMAIL:-admin@emlp.example.com}"
    volumes:
      - ./superset/superset_config.py:/app/pythonpath/superset_config.py:ro
      - ./superset/bootstrap_rbac.py:/app/pythonpath/bootstrap_rbac.py:ro
      - superset_home:/app/superset_home
    command:
      - /bin/bash
      - -c
      - |
        set -euo pipefail
        mkdir -p /app/superset_home/pydeps
        export UV_CACHE_DIR=/tmp/uv-cache
        if ! /app/.venv/bin/python -c "import psycopg2" 2>/dev/null; then
          uv pip install --python /app/.venv/bin/python --target /app/superset_home/pydeps psycopg2-binary==2.9.10
        fi
        /app/.venv/bin/python - <<'PY'
        import os, psycopg2
        from psycopg2 import sql
        conn = psycopg2.connect(
            host=os.environ["SUPERSET_META_DB_HOST"],
            port=int(os.environ["SUPERSET_META_DB_PORT"]),
            dbname="postgres",
            user=os.environ["SUPERSET_META_DB_USER"],
            password=os.environ["SUPERSET_META_DB_PASSWORD"],
        )
        conn.autocommit = True
        meta_db = os.environ["SUPERSET_META_DB_NAME"]
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (meta_db,))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(meta_db)))
        conn.close()
        PY
        /app/.venv/bin/superset db upgrade
        /app/.venv/bin/superset fab create-admin \
          --username "$${SUPERSET_ADMIN_USERNAME}" \
          --firstname "EMLP" \
          --lastname "Admin" \
          --email "$${SUPERSET_ADMIN_EMAIL}" \
          --password "$${SUPERSET_ADMIN_PASSWORD}" || true
        /app/.venv/bin/superset init
    networks:
      - emlp_net

  superset:
    image: apache/superset:6.1.0
    restart: unless-stopped
    security_opt:
      - no-new-privileges:true
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      superset-init:
        condition: service_completed_successfully
    environment:
      PYTHONPATH: "/app/pythonpath:/app/superset_home/pydeps"
      SUPERSET_SECRET_KEY: "${SUPERSET_SECRET_KEY:?Set SUPERSET_SECRET_KEY in environment}"
      GUEST_TOKEN_JWT_SECRET: "${GUEST_TOKEN_JWT_SECRET:?Set GUEST_TOKEN_JWT_SECRET in environment}"
      SUPERSET_FORCE_HTTPS: "${SUPERSET_FORCE_HTTPS:-false}"
      EMLP_APP_ORIGIN: "${EMLP_APP_ORIGIN:-https://app.emlp.example.com}"
      SUPERSET_META_DB_HOST: "postgres"
      SUPERSET_META_DB_PORT: "5432"
      SUPERSET_META_DB_NAME: "${SUPERSET_META_DB_NAME:-superset_meta}"
      SUPERSET_META_DB_USER: "${POSTGRES_USER:-postgres}"
      SUPERSET_META_DB_PASSWORD: "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in environment}"
      EMLP_ANALYTICS_DB_HOST: "postgres"
      EMLP_ANALYTICS_DB_PORT: "5432"
      EMLP_ANALYTICS_DB_NAME: "${POSTGRES_DB:-emlp_analytics}"
      EMLP_RO_BI_USER: "emlp_ro_bi"
      EMLP_RO_BI_PASSWORD: "${EMLP_RO_BI_PASSWORD:?Set EMLP_RO_BI_PASSWORD in environment}"
      REDIS_HOST: "redis"
      REDIS_PORT: "6379"
      SERVER_WORKER_AMOUNT: "1"
      SERVER_THREADS_AMOUNT: "8"
    ports:
      - "127.0.0.1:${SUPERSET_HOST_PORT:-8088}:8088"
    volumes:
      - ./superset/superset_config.py:/app/pythonpath/superset_config.py:ro
      - ./superset/bootstrap_rbac.py:/app/pythonpath/bootstrap_rbac.py:ro
      - superset_home:/app/superset_home
    healthcheck:
      test:
        [
          "CMD",
          "/app/.venv/bin/python",
          "-c",
          "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8088/health', timeout=3)",
        ]
      interval: 10s
      timeout: 5s
      retries: 20
      start_period: 25s
    networks:
      - emlp_net

volumes:
  pg_data:
  redis_data:
  superset_home:

networks:
  emlp_net:
    driver: bridge
````

### `infra/superset/superset_config.py` (Verbatim — 189 lines, 7179 chars)

````python
"""EMLP-P05 Apache Superset 6.1.0 Hardened Configuration (v3)."""

from __future__ import annotations

import copy
import os
from typing import Any


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    norm = raw.strip().lower()
    if norm in {"1", "true", "yes", "on"}:
        return True
    if norm in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Environment variable {name} must be a boolean, got {raw!r}")


def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        raise RuntimeError(f"Required environment variable {name!r} is missing or empty.")
    return val


def _build_metadata_db_uri() -> str:
    from sqlalchemy.engine import URL

    return str(
        URL.create(
            drivername="postgresql+psycopg2",
            username=os.environ.get("SUPERSET_META_DB_USER", "postgres"),
            password=_require_env("SUPERSET_META_DB_PASSWORD"),
            host=os.environ.get("SUPERSET_META_DB_HOST", "postgres"),
            port=int(os.environ.get("SUPERSET_META_DB_PORT", "5432")),
            database=os.environ.get("SUPERSET_META_DB_NAME", "superset_meta"),
        )
    )


# ---------------------------------------------------------------------------
# Core Security & Metadata Database
# ---------------------------------------------------------------------------
DEBUG = False
SECRET_KEY = _require_env("SUPERSET_SECRET_KEY")
SQLALCHEMY_DATABASE_URI = _build_metadata_db_uri()
SQLALCHEMY_TRACK_MODIFICATIONS = False

# NEVER set PUBLIC_ROLE_LIKE = "Public" (Apache Superset Issue #41153 breaks Bearer JWT on 6.1.0).
PUBLIC_ROLE_LIKE = None

# ---------------------------------------------------------------------------
# Mandatory v3 Feature Flags (Apache Superset 6.1.0)
# ---------------------------------------------------------------------------
FEATURE_FLAGS: dict[str, bool] = {
    "EMBEDDED_SUPERSET": True,
    "AG_GRID_TABLE_ENABLED": False,
    "GRANULAR_EXPORT_CONTROLS": False,
    "GLOBAL_ASYNC_QUERIES": False,
    "ENABLE_TEMPLATE_PROCESSING": False,
    "ENABLE_JAVASCRIPT_CONTROLS": False,
    "TAGGING_SYSTEM": False,
    "ALLOW_FULL_CSV_EXPORT": False,
    "CACHE_QUERY_BY_USER": True,
}

# ---------------------------------------------------------------------------
# Guest Token & Embedded RBAC
# ---------------------------------------------------------------------------
GUEST_ROLE_NAME = "EMLP_EMBEDDED_GUEST"
GUEST_TOKEN_JWT_EXP_SECONDS = 300
GUEST_TOKEN_JWT_SECRET = _require_env("GUEST_TOKEN_JWT_SECRET")

# ---------------------------------------------------------------------------
# Proxy, Session Cookie, CSRF & Safe Local HTTP vs Production HTTPS Switch
# ---------------------------------------------------------------------------
ENABLE_PROXY_FIX = True
WTF_CSRF_ENABLED = True

SESSION_COOKIE_NAME = "superset_session"
SESSION_COOKIE_HTTPONLY = True

_RAW_SAMESITE = os.environ.get("SUPERSET_SESSION_COOKIE_SAMESITE", "Lax").strip()
if _RAW_SAMESITE not in {"Lax", "Strict", "None"}:
    raise ValueError(f"Unsupported SUPERSET_SESSION_COOKIE_SAMESITE: {_RAW_SAMESITE!r}")
SESSION_COOKIE_SAMESITE = _RAW_SAMESITE

# Default to HTTPS-hardened mode (SUPERSET_FORCE_HTTPS=true).
# Local Docker HTTP (localhost:8088) may explicitly set SUPERSET_FORCE_HTTPS=false
# so requests.Session() sends session cookies WITHOUT disabling CSRF or Talisman.
_FORCE_HTTPS = _env_bool("SUPERSET_FORCE_HTTPS", default=True)
if SESSION_COOKIE_SAMESITE == "None":
    SESSION_COOKIE_SECURE = True
else:
    SESSION_COOKIE_SECURE = _FORCE_HTTPS

# ---------------------------------------------------------------------------
# Talisman CSP: Preserve ALL Superset 6.1.0 default directives + frame-ancestors
# ---------------------------------------------------------------------------
TALISMAN_ENABLED = True

_FALLBACK_SUPERSET_610_TALISMAN: dict[str, Any] = {
    "content_security_policy": {
        "base-uri": ["'self'"],
        "default-src": ["'self'"],
        "img-src": [
            "'self'",
            "blob:",
            "data:",
            "https://apachesuperset.gateway.scarf.sh",
            "https://static.scarf.sh/",
            "ows.terrestris.de",
            "https://cdn.document360.io",
        ],
        "worker-src": ["'self'", "blob:"],
        "connect-src": [
            "'self'",
            "https://api.mapbox.com",
            "https://events.mapbox.com",
            "https://tile.openstreetmap.org",
            "https://tile.osm.ch",
            "https://a.basemaps.cartocdn.com",
        ],
        "object-src": "'none'",
        "style-src": [
            "'self'",
            "'unsafe-inline'",
            "https://fonts.googleapis.com",
            "https://fonts.gstatic.com",
            "https://use.typekit.net",
            "https://use.typekit.com",
        ],
        "font-src": [
            "'self'",
            "https://fonts.googleapis.com",
            "https://fonts.gstatic.com",
            "https://use.typekit.net",
            "https://use.typekit.com",
        ],
        "script-src": ["'self'", "'strict-dynamic'"],
    },
    "content_security_policy_nonce_in": ["script-src"],
    "force_https": False,
    "session_cookie_secure": False,
}

try:
    from superset.config import TALISMAN_CONFIG as _UPSTREAM_TALISMAN_CONFIG
except ImportError:
    _UPSTREAM_TALISMAN_CONFIG = _FALLBACK_SUPERSET_610_TALISMAN

_RAW_ORIGINS = os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com")
_APP_ORIGINS = [orig.strip() for orig in _RAW_ORIGINS.split(",") if orig.strip()]
if not _APP_ORIGINS or any("*" in orig for orig in _APP_ORIGINS):
    raise ValueError(f"EMLP_APP_ORIGIN must be non-empty without wildcards: {_RAW_ORIGINS!r}")

TALISMAN_CONFIG: dict[str, Any] = copy.deepcopy(_UPSTREAM_TALISMAN_CONFIG)
TALISMAN_CONFIG["force_https"] = _FORCE_HTTPS
TALISMAN_CONFIG["session_cookie_secure"] = SESSION_COOKIE_SECURE
_CSP = dict(TALISMAN_CONFIG.get("content_security_policy") or {})
_CSP["frame-ancestors"] = ["'self'", *_APP_ORIGINS]
TALISMAN_CONFIG["content_security_policy"] = _CSP

# ---------------------------------------------------------------------------
# Redis Cache Backend (pinned redis:7-alpine)
# ---------------------------------------------------------------------------
_REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
_REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))


def _redis_cache(prefix: str, db_idx: int, timeout: int = 300) -> dict[str, Any]:
    return {
        "CACHE_TYPE": "RedisCache",
        "CACHE_DEFAULT_TIMEOUT": timeout,
        "CACHE_KEY_PREFIX": prefix,
        "CACHE_REDIS_HOST": _REDIS_HOST,
        "CACHE_REDIS_PORT": _REDIS_PORT,
        "CACHE_REDIS_DB": db_idx,
    }


CACHE_CONFIG = _redis_cache("emlp_superset_meta_", 0, timeout=300)
DATA_CACHE_CONFIG = _redis_cache("emlp_superset_data_", 1, timeout=300)
FILTER_STATE_CACHE_CONFIG = _redis_cache("emlp_superset_filter_", 2, timeout=300)
EXPLORE_FORM_DATA_CACHE_CONFIG = _redis_cache("emlp_superset_explore_", 3, timeout=300)
RATELIMIT_STORAGE_URI = f"redis://{_REDIS_HOST}:{_REDIS_PORT}/4"
````

### `infra/superset/bootstrap_rbac.py` (Verbatim — 220 lines, 8458 chars)

````python
#!/usr/bin/env python3
"""Ordered, idempotent Superset 6.1.0 bootstrap: emlp_ro_bi DB -> 4 Curated Views -> Empty Public -> EMLP_EMBEDDED_GUEST."""

from __future__ import annotations

import json
import os
import sys
from typing import Any

CURATED_VIEW_NAMES: tuple[str, ...] = (
    "v_feature_store_health_no_pii",
    "v_ml_prod_predictions_daily_no_pii",
    "v_ml_prod_drift_no_pii",
    "v_biz_orders_daily_no_pii",
)
GUEST_ROLE_NAME = "EMLP_EMBEDDED_GUEST"
ANALYTICS_DB_NAME = "emlp_analytics_ro"

ALLOWED_GUEST_BASE_PERMS: tuple[tuple[str, str], ...] = (
    ("can_read", "Dashboard"),
    ("can_read", "Chart"),
    ("can_read", "Dataset"),
    ("can_read", "Database"),
    ("can_read", "EmbeddedDashboard"),
    ("can_read", "CurrentUserRestApi"),
    ("can_dashboard", "Superset"),
    ("can_explore_json", "Superset"),
    ("can_log", "Superset"),
    ("can_time_range", "Api"),
)

FORBIDDEN_GUEST_PERM_NAMES: frozenset[str] = frozenset(
    {
        "can_csv",
        "can_export_data",
        "can_export_image",
        "can_copy_clipboard",
        "can_samples",
        "can_explore",
        "can_export",
    }
)


def _build_ro_analytics_uri() -> str:
    from sqlalchemy.engine import URL

    ro_user = os.environ.get("EMLP_RO_BI_USER", "emlp_ro_bi").strip()
    if ro_user != "emlp_ro_bi":
        raise PermissionError(f"Bootstrap requires read-only role 'emlp_ro_bi', got {ro_user!r}")
    ro_pwd = os.environ.get("EMLP_RO_BI_PASSWORD", "").strip()
    if not ro_pwd:
        raise RuntimeError("EMLP_RO_BI_PASSWORD environment variable is required.")
    return str(
        URL.create(
            drivername="postgresql+psycopg2",
            username=ro_user,
            password=ro_pwd,
            host=os.environ.get("EMLP_ANALYTICS_DB_HOST", "postgres"),
            port=int(os.environ.get("EMLP_ANALYTICS_DB_PORT", "5432")),
            database=os.environ.get("EMLP_ANALYTICS_DB_NAME", "emlp_analytics"),
        )
    )


def run_bootstrap() -> dict[str, Any]:
    """Execute ordered Steps A -> B -> C -> D inside Superset 6.1.0 app context."""
    from superset.app import create_app

    app = create_app()
    with app.app_context():
        from superset.connectors.sqla.models import SqlaTable
        from superset.extensions import db, security_manager
        from superset.models.core import Database

        # ------------------------------------------------------------------
        # Step A: Register read-only PostgreSQL DB (emlp_ro_bi) & 4 Views
        # ------------------------------------------------------------------
        ro_uri = _build_ro_analytics_uri()
        database = db.session.query(Database).filter_by(database_name=ANALYTICS_DB_NAME).one_or_none()
        if database is None:
            database = Database(database_name=ANALYTICS_DB_NAME)
            db.session.add(database)

        database.set_sqlalchemy_uri(ro_uri)
        database.expose_in_sqllab = False
        database.allow_ctas = False
        database.allow_cvas = False
        database.allow_dml = False
        database.allow_run_async = False
        database.allow_file_upload = False
        db.session.commit()

        datasets_info: dict[str, dict[str, Any]] = {}
        datasource_perms: list[str] = []
        for view_name in CURATED_VIEW_NAMES:
            table = (
                db.session.query(SqlaTable)
                .filter_by(database_id=database.id, schema="public", table_name=view_name)
                .one_or_none()
            )
            if table is None:
                table = SqlaTable(
                    database_id=database.id,
                    schema="public",
                    table_name=view_name,
                )
                db.session.add(table)
                db.session.flush()
            table.fetch_metadata()
            db.session.commit()
            perm_str = table.get_perm()
            security_manager.add_permission_view_menu("datasource_access", perm_str)
            db.session.commit()
            datasource_perms.append(perm_str)
            datasets_info[view_name] = {"id": int(table.id), "perm": perm_str}

        # ------------------------------------------------------------------
        # Step B: Empty ALL permissions from the Public role
        # ------------------------------------------------------------------
        public_role = security_manager.find_role("Public")
        if public_role is None:
            raise RuntimeError("Superset role 'Public' not found; run 'superset init' first.")
        public_role.permissions = []
        db.session.commit()

        # ------------------------------------------------------------------
        # Step C: Create blank role EMLP_EMBEDDED_GUEST (NEVER clone Gamma)
        # ------------------------------------------------------------------
        guest_role = security_manager.find_role(GUEST_ROLE_NAME)
        if guest_role is None:
            guest_role = security_manager.add_role(GUEST_ROLE_NAME)
        guest_role.permissions = []
        db.session.commit()

        granted_pvms = []
        missing_pvms: list[tuple[str, str]] = []
        for perm_name, view_menu_name in ALLOWED_GUEST_BASE_PERMS:
            pvm = security_manager.find_permission_view_menu(perm_name, view_menu_name)
            if pvm is None:
                missing_pvms.append((perm_name, view_menu_name))
            else:
                granted_pvms.append(pvm)

        if missing_pvms:
            raise RuntimeError(f"Missing expected Superset 6.1.0 permissions: {missing_pvms}")

        for ds_perm in datasource_perms:
            pvm = security_manager.find_permission_view_menu("datasource_access", ds_perm)
            if pvm is None:
                raise RuntimeError(f"Missing datasource_access permission for {ds_perm!r}")
            granted_pvms.append(pvm)

        guest_role.permissions = granted_pvms
        db.session.commit()

        # ------------------------------------------------------------------
        # Step D: Automated RBAC Verification Assertions
        # ------------------------------------------------------------------
        db.session.refresh(public_role)
        db.session.refresh(guest_role)

        if len(public_role.permissions) != 0:
            raise RuntimeError(
                f"Role 'Public' MUST have 0 permissions, found {len(public_role.permissions)}"
            )

        guest_pairs = sorted(
            (pvm.permission.name, pvm.view_menu.name) for pvm in guest_role.permissions
        )
        guest_perm_names = {p for p, _vm in guest_pairs}
        forbidden_hits = sorted(FORBIDDEN_GUEST_PERM_NAMES.intersection(guest_perm_names))
        if forbidden_hits:
            raise RuntimeError(
                f"Role '{GUEST_ROLE_NAME}' holds forbidden permissions: {forbidden_hits}"
            )

        sqllab_hits = [
            (p, vm) for p, vm in guest_pairs if "sqllab" in vm.lower() or "sql_lab" in p.lower()
        ]
        if sqllab_hits:
            raise RuntimeError(f"Role '{GUEST_ROLE_NAME}' holds SQLLab permissions: {sqllab_hits}")

        actual_ds_perms = sorted(vm for p, vm in guest_pairs if p == "datasource_access")
        expected_ds_perms = sorted(datasource_perms)
        if actual_ds_perms != expected_ds_perms:
            raise RuntimeError(
                f"Role '{GUEST_ROLE_NAME}' datasource_access mismatch: "
                f"actual={actual_ds_perms}, expected={expected_ds_perms}"
            )

        expected_base = sorted(ALLOWED_GUEST_BASE_PERMS)
        actual_base = sorted((p, vm) for p, vm in guest_pairs if p != "datasource_access")
        if actual_base != expected_base:
            raise RuntimeError(
                f"Role '{GUEST_ROLE_NAME}' base allowlist mismatch: "
                f"actual={actual_base}, expected={expected_base}"
            )

        return {
            "status": "ok",
            "database_id": int(database.id),
            "database_name": ANALYTICS_DB_NAME,
            "datasets": datasets_info,
            "public_role_permission_count": len(public_role.permissions),
            "guest_role_name": GUEST_ROLE_NAME,
            "guest_role_permission_count": len(guest_pairs),
            "guest_role_permissions": guest_pairs,
        }


def main() -> int:
    result = run_bootstrap()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
````

### `db/migrations/002_hardened_ro_role_and_grants.sql` (Verbatim — 182 lines, 7219 chars)

````sql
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
````


---

## 4. Nội dung Nguyên văn (Verbatim) 6 Tệp Backend Phase 2

### `backend/superset_adapter/client.py` (Verbatim — 244 lines, 9340 chars)

````python
"""Apache Superset 6.1.0 REST API client using a single requests.Session with CSRF & Referer."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

import requests

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_TIMEOUT_SECONDS = 20.0


class SupersetAPIError(RuntimeError):
    """Raised when Apache Superset 6.1.0 REST API returns an unexpected error."""

    def __init__(self, status_code: int, message: str, payload: Any = None) -> None:
        super().__init__(f"Superset API HTTP {status_code}: {message}")
        self.status_code = status_code
        self.payload = payload


class SupersetClient:
    """Manage a single requests.Session for JWT login, CSRF token, and write API calls."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        session: requests.Session | None = None,
    ) -> None:
        parsed = urlparse(base_url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"Invalid Superset base_url: {base_url!r}")
        self.base_url = base_url.strip().rstrip("/")
        self.timeout = float(timeout)
        self.session = session or requests.Session()
        self._access_token: str | None = None
        self._csrf_token: str | None = None

    @property
    def access_token(self) -> str | None:
        return self._access_token

    @property
    def csrf_token(self) -> str | None:
        return self._csrf_token

    def close(self) -> None:
        self.session.close()

    def _url(self, path: str) -> str:
        clean = path if path.startswith("/") else f"/{path}"
        return f"{self.base_url}{clean}"

    def _build_headers(self, method: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        if method.upper() in WRITE_METHODS:
            if not self._csrf_token:
                raise RuntimeError("CSRF token missing; call login() or fetch_csrf_token() first")
            headers["X-CSRFToken"] = self._csrf_token
            headers["Referer"] = f"{self.base_url}/"
            headers["Content-Type"] = "application/json"
        if extra:
            headers.update(extra)
        return headers

    def _parse_response(self, resp: requests.Response) -> dict[str, Any]:
        try:
            data = resp.json()
        except ValueError:
            data = {"text": resp.text}
        if not resp.ok:
            msg = data.get("message") if isinstance(data, dict) else str(data)
            raise SupersetAPIError(resp.status_code, str(msg or resp.reason), payload=data)
        return data if isinstance(data, dict) else {"result": data}

    def login(self, username: str, password: str, *, provider: str = "db") -> dict[str, str]:
        """Authenticate via POST /api/v1/security/login then fetch session CSRF token."""
        if not username.strip() or not password:
            raise ValueError("Superset username and password are required")
        resp = self.session.post(
            self._url("/api/v1/security/login"),
            json={
                "username": username,
                "password": password,
                "provider": provider,
                "refresh": True,
            },
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=self.timeout,
        )
        data = self._parse_response(resp)
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise SupersetAPIError(resp.status_code, "Login response missing access_token", payload=data)
        self._access_token = token
        csrf = self.fetch_csrf_token()
        return {"access_token": token, "csrf_token": csrf}

    def fetch_csrf_token(self) -> str:
        """Fetch CSRF token using the authenticated session so session cookie is bound."""
        resp = self.session.get(
            self._url("/api/v1/security/csrf_token/"),
            headers=self._build_headers("GET"),
            timeout=self.timeout,
        )
        data = self._parse_response(resp)
        token = data.get("result")
        if not isinstance(token, str) or not token:
            raise SupersetAPIError(resp.status_code, "CSRF endpoint returned empty result", payload=data)
        self._csrf_token = token
        return token

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Execute an authenticated Superset REST API call on the shared Session."""
        verb = method.upper()
        resp = self.session.request(
            verb,
            self._url(path),
            json=json_body,
            params=params,
            headers=self._build_headers(verb, extra=extra_headers),
            timeout=self.timeout,
        )
        return self._parse_response(resp)

    def find_dataset(self, table_name: str) -> dict[str, Any]:
        """Look up a registered Superset dataset by exact table/view name."""
        query_filter = json.dumps(
            {"filters": [{"col": "table_name", "opr": "eq", "value": table_name}]}
        )
        data = self.request("GET", "/api/v1/dataset/", params={"q": query_filter})
        items = data.get("result") or []
        for item in items:
            if item.get("table_name") == table_name:
                return dict(item)
        raise LookupError(f"Superset dataset not found: {table_name!r}")

    def create_chart(
        self,
        *,
        slice_name: str,
        viz_type: str,
        datasource_id: int,
        params: dict[str, Any],
        query_context: dict[str, Any],
        datasource_type: str = "table",
        dashboards: list[int] | None = None,
    ) -> dict[str, Any]:
        """Create a Superset 6.1.0 chart with both params and query_context populated."""
        if not params or not query_context:
            raise ValueError("Both params and query_context are required (Superset Issues #27177/#47651)")
        payload: dict[str, Any] = {
            "slice_name": slice_name,
            "viz_type": viz_type,
            "datasource_id": int(datasource_id),
            "datasource_type": datasource_type,
            "params": json.dumps(params, sort_keys=True),
            "query_context": json.dumps(query_context, sort_keys=True),
        }
        if dashboards is not None:
            payload["dashboards"] = [int(d) for d in dashboards]
        return self.request("POST", "/api/v1/chart/", json_body=payload)

    def query_chart_data(self, query_context: dict[str, Any]) -> dict[str, Any]:
        """Execute POST /api/v1/chart/data using the active session and CSRF headers."""
        return self.request("POST", "/api/v1/chart/data", json_body=query_context)

    def delete_chart(self, chart_id: int) -> dict[str, Any]:
        """Delete a chart by ID via DELETE /api/v1/chart/{id}."""
        return self.request("DELETE", f"/api/v1/chart/{int(chart_id)}")


def build_paginated_table_payloads(
    datasource_id: int,
    *,
    groupby_column: str,
    metric_column: str,
    aggregate: str = "SUM",
    metric_label: str = "total_net_revenue_vnd",
    page_length: int = 50,
    row_limit: int = 10000,
    row_offset: int = 0,
    order_desc: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build Superset 6.1.0 params + query_context for aggregate server-paginated table."""
    if not (10 <= page_length <= 200):
        raise ValueError("page_length must be within 10..200")
    if not (1 <= row_limit <= 10000):
        raise ValueError("row_limit must be within 1..10000")
    if row_offset < 0:
        raise ValueError("row_offset must be non-negative")

    simple_metric = {
        "expressionType": "SIMPLE",
        "column": {"column_name": metric_column},
        "aggregate": aggregate,
        "label": metric_label,
    }
    params: dict[str, Any] = {
        "datasource": f"{int(datasource_id)}__table",
        "viz_type": "table",
        "query_mode": "aggregate",
        "groupby": [groupby_column],
        "metrics": [simple_metric],
        "order_desc": order_desc,
        "server_pagination": True,
        "server_page_length": int(page_length),
        "row_limit": int(row_limit),
        "adhoc_filters": [],
    }
    query_context: dict[str, Any] = {
        "datasource": {"id": int(datasource_id), "type": "table"},
        "force": False,
        "form_data": params,
        "result_format": "json",
        "result_type": "full",
        "queries": [
            {
                "columns": [groupby_column],
                "metrics": [simple_metric],
                "orderby": [[simple_metric, not order_desc]],
                "row_limit": int(page_length),
                "row_offset": int(row_offset),
                "extras": {"having": "", "where": ""},
                "filters": [],
                "is_rowcount": False,
            }
        ],
    }
    return params, query_context
````

### `backend/verifier/pg_metadata.py` (Verbatim — 225 lines, 8487 chars)

````python
"""Read-only PostgreSQL 15+ Curated View metadata reader with independent app-layer timeout."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import date, datetime
import logging
import re
from typing import Any, Callable
from urllib.parse import urlparse

import psycopg
from psycopg import sql

logger = logging.getLogger(__name__)

READONLY_ROLE_PREFIXES = ("emlp_ro_", "ro_", "readonly_")
IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
PII_COL_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password"}
)
TEMPORAL_DTYPES = frozenset({"date", "timestamp"})
DEFAULT_TIME_COLS = ("computed_at", "order_date", "event_date", "window_date", "snapshot_date")


class MetadataQueryError(ValueError):
    """Structured error raised during Curated View metadata inspection."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = 422
        self.details = details or {}


def map_pg_type_to_contract_dtype(pg_data_type: str) -> str:
    """Map PostgreSQL information_schema data_type to Contract 1 v1.1.0 dtype enum."""
    norm = pg_data_type.strip().lower()
    if norm in {"smallint", "integer", "bigint", "int2", "int4", "int8"}:
        return "integer"
    if norm in {"real", "double precision", "numeric", "decimal", "float4", "float8"}:
        return "float"
    if norm in {"boolean", "bool"}:
        return "boolean"
    if norm == "date":
        return "date"
    if "timestamp" in norm:
        return "timestamp"
    return "string"


def assert_ro_role(role_name: str) -> None:
    clean = role_name.strip().lower()
    if not clean.startswith(READONLY_ROLE_PREFIXES):
        raise PermissionError(f"Role {role_name!r} is not an approved read-only BI role.")


def validate_ident(name: str, label: str) -> str:
    if not IDENT_RE.match(name):
        raise MetadataQueryError("INVALID_IDENTIFIER", f"Invalid {label}: {name!r}")
    return name


def _query_curated_view(
    conn: Any,
    dataset_id: str,
    schema_name: str,
    requested_time_col: str | None,
) -> tuple[str, int, list[dict[str, Any]], datetime | date | None]:
    with conn.cursor() as cur:
        cur.execute("SELECT current_user")
        db_user = str(cur.fetchone()[0])
        assert_ro_role(db_user)

        cur.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (schema_name, dataset_id),
        )
        col_defs = [(str(r[0]), map_pg_type_to_contract_dtype(str(r[1]))) for r in cur.fetchall()]
        if not col_defs:
            raise MetadataQueryError(
                "VIEW_NOT_FOUND",
                f"Curated View '{dataset_id}' not found or has no readable columns.",
                {"dataset_id": dataset_id},
            )

        view_ref = sql.SQL("{}.{}").format(sql.Identifier(schema_name), sql.Identifier(dataset_id))
        cur.execute(sql.SQL("SELECT COUNT(*)::BIGINT FROM {}").format(view_ref))
        row_count = int(cur.fetchone()[0])

        safe_defs = [
            (cname, dtype)
            for cname, dtype in col_defs
            if not any(tok in cname.lower() for tok in PII_COL_TOKENS)
        ]
        columns: list[dict[str, Any]] = []
        if row_count > 0:
            exprs: list[sql.Composable] = []
            for cname, _dtype in safe_defs:
                ident = sql.Identifier(cname)
                exprs.append(sql.SQL("COUNT({})::BIGINT").format(ident))
                exprs.append(sql.SQL("COUNT(DISTINCT {})::BIGINT").format(ident))
            cur.execute(sql.SQL("SELECT {} FROM {}").format(sql.SQL(", ").join(exprs), view_ref))
            stats_row = cur.fetchone()
            for idx, (cname, dtype) in enumerate(safe_defs):
                non_null = int(stats_row[idx * 2])
                distinct_cnt = int(stats_row[idx * 2 + 1])
                null_pct = round(((row_count - non_null) / row_count) * 100.0, 4)
                columns.append(
                    {
                        "name": cname,
                        "dtype": dtype,
                        "null_pct": null_pct,
                        "distinct_count": distinct_cnt,
                        "is_pii_dropped": False,
                    }
                )
        else:
            for cname, dtype in safe_defs:
                columns.append(
                    {
                        "name": cname,
                        "dtype": dtype,
                        "null_pct": 100.0,
                        "distinct_count": 0,
                        "is_pii_dropped": False,
                    }
                )

        col_types = {c["name"]: c["dtype"] for c in columns}
        time_col = requested_time_col
        if time_col is None:
            time_col = next(
                (c for c in DEFAULT_TIME_COLS if c in col_types and col_types[c] in TEMPORAL_DTYPES),
                next((c["name"] for c in columns if c["dtype"] in TEMPORAL_DTYPES), None),
            )
        elif time_col not in col_types or col_types[time_col] not in TEMPORAL_DTYPES:
            raise MetadataQueryError(
                "INVALID_TIME_COLUMN",
                f"Time column '{time_col}' is missing or not a date/timestamp column.",
                {"time_column": time_col, "dtype": col_types.get(time_col)},
            )

        max_event: datetime | date | None = None
        if row_count > 0 and time_col is not None:
            cur.execute(sql.SQL("SELECT MAX({}) FROM {}").format(sql.Identifier(time_col), view_ref))
            max_event = cur.fetchone()[0]

    return db_user, row_count, columns, max_event


def _extract_dsn_username(dsn: str) -> str | None:
    parsed = urlparse(dsn)
    if parsed.username:
        return parsed.username
    try:
        info = psycopg.conninfo.conninfo_to_dict(dsn)
    except psycopg.ProgrammingError:
        return None
    user = info.get("user")
    return str(user) if user else None


def fetch_curated_view_metadata(
    *,
    dataset_id: str,
    schema_name: str,
    requested_time_col: str | None,
    dsn: str | None,
    connection_factory: Callable[[], Any] | None,
    app_timeout_seconds: float,
) -> tuple[str, int, list[dict[str, Any]], datetime | date | None]:
    """Execute read-only Curated View profiling under an independent Python wall-clock timeout."""
    if connection_factory is None:
        if not dsn:
            raise MetadataQueryError("MISSING_DB_CONFIG", "Database DSN is required.")
        dsn_user = _extract_dsn_username(dsn)
        if dsn_user:
            assert_ro_role(dsn_user)

        def _default_connect() -> Any:
            return psycopg.connect(dsn, connect_timeout=max(1, int(app_timeout_seconds)), autocommit=True)

        connection_factory = _default_connect

    conn_holder: dict[str, Any] = {}

    def _run() -> tuple[str, int, list[dict[str, Any]], datetime | date | None]:
        conn = connection_factory()
        conn_holder["conn"] = conn
        try:
            return _query_curated_view(conn, dataset_id, schema_name, requested_time_col)
        finally:
            conn.close()

    pool = ThreadPoolExecutor(max_workers=1)
    try:
        fut = pool.submit(_run)
        try:
            return fut.result(timeout=app_timeout_seconds)
        except FutureTimeoutError as exc:
            active = conn_holder.get("conn")
            if active is not None and hasattr(active, "cancel"):
                try:
                    active.cancel()
                except Exception as cancel_exc:
                    logger.warning(
                        "Failed to cancel timed-out DB connection for '%s': %s",
                        dataset_id,
                        cancel_exc,
                        exc_info=True,
                    )
            raise MetadataQueryError(
                "QUERY_TIMEOUT",
                f"Profiling '{dataset_id}' exceeded application timeout ({app_timeout_seconds}s).",
                {"dataset_id": dataset_id, "timeout_seconds": app_timeout_seconds},
            ) from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
````

### `backend/verifier/verify_input.py` (Verbatim — 149 lines, 6221 chars)

````python
"""Curated View Verify Input (TC02/TC03/TC07) emitting strict 5-key DataProfile v1.1.0."""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
from pathlib import Path
from typing import Any, Callable

from jsonschema import Draft202012Validator

from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pg_metadata import (
    MetadataQueryError as InputVerificationError,
    fetch_curated_view_metadata,
    map_pg_type_to_contract_dtype,
    validate_ident,
)
from backend.verifier.pii_redactor import scan_and_redact_outbound_payload

ALLOWED_CURATED_VIEWS: frozenset[str] = frozenset(
    {
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    }
)
NUMERIC_DTYPES = frozenset({"integer", "float"})
_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "contracts" / "data_profile.v1.1.0.schema.json"
_VALIDATOR = Draft202012Validator(json.loads(_SCHEMA_PATH.read_text(encoding="utf-8")))

__all__ = [
    "ALLOWED_CURATED_VIEWS",
    "InputVerificationError",
    "compute_freshness_block",
    "map_pg_type_to_contract_dtype",
    "verify_and_profile_curated_view",
]


def _to_utc(val: datetime | date) -> datetime:
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc) if val.tzinfo else val.replace(tzinfo=timezone.utc)
    return datetime(val.year, val.month, val.day, tzinfo=timezone.utc)


def compute_freshness_block(
    max_event_time: datetime | date,
    *,
    profiled_at: datetime | None = None,
    sla_hours: float = 24.0,
) -> dict[str, Any]:
    """Compute exact Contract 1 freshness block for TC03 SLA verification."""
    if sla_hours <= 0:
        raise InputVerificationError("INVALID_SLA", "sla_hours must be > 0.")
    now_utc = _to_utc(profiled_at or datetime.now(timezone.utc))
    max_utc = _to_utc(max_event_time)
    lag = round(max(0.0, (now_utc - max_utc).total_seconds() / 3600.0), 4)
    return {
        "max_event_time": max_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "profiled_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lag_hours": lag,
        "sla_hours": float(sla_hours),
        "is_stale": lag > float(sla_hours),
    }


def verify_and_profile_curated_view(
    *,
    dataset_id: str,
    output_intent: dict[str, Any],
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    schema_name: str = "public",
    rls_tenant_column: str = "tenant_id",
    min_row_count: int = 1,
    sla_hours: float = 24.0,
    app_timeout_seconds: float = 10.0,
    expected_numeric_columns: tuple[str, ...] = (),
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
    profiled_at: datetime | None = None,
    pii_policy: str | None = None,
    pii_engine: str | None = None,
) -> dict[str, Any]:
    """Verify Curated View via emlp_ro_bi and emit Contract 1 v1.1.0 Zero-PII profile."""
    validate_ident(dataset_id, "dataset_id")
    validate_ident(schema_name, "schema_name")
    validate_ident(rls_tenant_column, "rls_tenant_column")
    if dataset_id not in allowed_views:
        raise InputVerificationError("VIEW_NOT_ALLOWED", f"Dataset '{dataset_id}' not allowlisted.", {"dataset_id": dataset_id})
    if min_row_count < 1:
        raise InputVerificationError("INVALID_MIN_ROW_COUNT", "min_row_count must be >= 1.")
    if app_timeout_seconds <= 0:
        raise InputVerificationError("INVALID_TIMEOUT", "app_timeout_seconds must be > 0.")

    intent = validate_output_intent(output_intent)
    _user, row_count, columns, max_event = fetch_curated_view_metadata(
        dataset_id=dataset_id,
        schema_name=schema_name,
        requested_time_col=intent.time_column,
        dsn=dsn,
        connection_factory=connection_factory,
        app_timeout_seconds=app_timeout_seconds,
    )

    if row_count == 0:
        raise InputVerificationError("EMPTY_DATASET", f"Dataset '{dataset_id}' has 0 rows.", {"dataset_id": dataset_id, "row_count": 0})
    if row_count < min_row_count:
        raise InputVerificationError(
            "INSUFFICIENT_ROWS",
            f"Dataset '{dataset_id}' has {row_count} rows (< min {min_row_count}).",
            {"dataset_id": dataset_id, "row_count": row_count, "min_row_count": min_row_count},
        )

    col_map = {c["name"]: c for c in columns}
    if rls_tenant_column not in col_map:
        raise InputVerificationError("MISSING_RLS_COLUMN", f"Missing RLS column '{rls_tenant_column}'.", {"rls_tenant_column": rls_tenant_column})

    for mcol in sorted(set(expected_numeric_columns) | {k for k in intent.target_kpis if k in col_map}):
        if mcol not in col_map:
            raise InputVerificationError("MISSING_METRIC_COLUMN", f"Metric '{mcol}' not found.", {"column": mcol})
        if col_map[mcol]["dtype"] not in NUMERIC_DTYPES:
            raise InputVerificationError("INVALID_COLUMN_DTYPE", f"Metric '{mcol}' non-numeric.", {"column": mcol, "dtype": col_map[mcol]["dtype"]})
        if col_map[mcol]["null_pct"] >= 100.0:
            raise InputVerificationError("ALL_NULL_METRIC_COLUMN", f"Metric '{mcol}' is 100% NULL.", {"column": mcol, "null_pct": 100.0})

    if max_event is None:
        raise InputVerificationError("ALL_NULL_TIME_COLUMN", "No non-NULL event timestamp for freshness SLA.", {"dataset_id": dataset_id})

    payload: dict[str, Any] = {
        "schema_version": "1.1.0",
        "dataset_id": dataset_id,
        "rls_tenant_column": rls_tenant_column,
        "source_view_mode": "curated_no_pii_view",
        "row_count": int(row_count),
        "freshness": compute_freshness_block(max_event, profiled_at=profiled_at, sla_hours=sla_hours),
        "output_intent": {
            "dashboard_layer": intent.dashboard_layer,
            "business_goal": intent.business_goal,
            "target_kpis": list(intent.target_kpis),
            "time_column": intent.time_column,
            "pii_scan_status": "passed_clean",
        },
        "columns": columns,
    }
    cleaned, _redacted = scan_and_redact_outbound_payload(payload, policy=pii_policy, engine=pii_engine)
    _VALIDATOR.validate(cleaned)
    return cleaned
````

### `backend/verifier/pii_redactor.py` (Verbatim — 305 lines, 11344 chars)

````python
"""Runtime Outbound PII Scanner & Redactor (regex_fast + optional Presidio PatternRecognizer)."""

from __future__ import annotations

import copy
from dataclasses import dataclass
import os
import re
from typing import Any

# Official 63 Vietnam province/municipality codes (001..096) for 12-digit CCCD validation.
VN_PROVINCE_CODES_63: frozenset[str] = frozenset(
    (
        "001 002 004 006 008 010 011 012 014 015 017 019 020 022 024 025 026 027 "
        "030 031 033 034 035 036 037 038 040 042 044 045 046 048 049 051 052 054 "
        "056 058 060 062 064 066 067 068 070 072 074 075 077 079 080 082 083 084 "
        "086 087 089 091 092 093 094 095 096"
    ).split()
)

_PROV_ALT = "|".join(sorted(VN_PROVINCE_CODES_63))
EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
VN_CCCD_REGEX = re.compile(rf"(?<!\d)(?:{_PROV_ALT})(?:[ -]?\d){{9}}(?!\d)")
VN_MOBILE_REGEX = re.compile(r"(?<!\d)(?:\+84|84|0)[ .-]?[35789](?:[ .-]?\d){8}(?!\d)")
VN_LANDLINE_REGEX = re.compile(r"(?<!\d)(?:\+84|84|0)[ .-]?2(?:[ .-]?\d){9}(?!\d)")
VN_CMND_CONTEXT_REGEX = re.compile(
    r"(?i)(\b(?:cmnd|cmtnd|cmt|chứng\s+minh(?:\s+nhân\s+dân)?|chung\s+minh(?:\s+nhan\s+dan)?|"
    r"căn\s+cước|can\s+cuoc|national\s+id|id\s+card)\b\s*(?:số|so|no\.?|number|#)?\s*[:=\-]?\s*)"
    r"(\d{9}|\d{3}[ -]\d{3}[ -]\d{3})(?!\d)"
)
_ID_PREFIX_BEFORE = re.compile(r"(?i)(?:ORD|SKU|INV|TXN|PO|BATCH|LOG|JOB|MODEL)[-_]$")
_CURRENCY_AFTER = re.compile(r"(?i)^\s*(?:vnd|vnđ|đồng|dong|usd|triệu|trieu|tỷ|ty|nghìn|nghin|đ\b)")
_ALLOWED_POLICIES = frozenset({"redact", "block"})
_ALLOWED_ENGINES = frozenset({"regex_fast", "presidio"})


class PIIPolicyViolationError(ValueError):
    """Raised when outbound PII is detected under policy='block'."""

    def __init__(self, detected_types: list[str]) -> None:
        self.detected_types = list(detected_types)
        super().__init__(f"Outbound PII blocked by policy: {self.detected_types}")


@dataclass(frozen=True)
class PIIScanResult:
    cleaned_payload: dict[str, Any]
    detected_types: tuple[str, ...]
    pii_scan_status: str
    engine: str


def _has_uniform_separators(raw: str, allowed_seps: str) -> bool:
    seps = {ch for ch in raw if ch in allowed_seps}
    return len(seps) <= 1


def _is_excluded_number_context(text: str, start: int, end: int) -> bool:
    prefix = text[max(0, start - 12) : start]
    if _ID_PREFIX_BEFORE.search(prefix):
        return True
    if start > 0 and text[start - 1].isalpha():
        return True
    if end < len(text) and text[end].isalpha():
        return True
    if _CURRENCY_AFTER.search(text[end : end + 16]):
        return True
    return False


def _validate_cccd_match(text: str, start: int, end: int) -> bool:
    raw = text[start:end]
    if _is_excluded_number_context(text, start, end):
        return False
    if not _has_uniform_separators(raw, " -"):
        return False
    digits = re.sub(r"\D", "", raw)
    return len(digits) == 12 and digits[:3] in VN_PROVINCE_CODES_63


def _validate_vn_phone_match(text: str, start: int, end: int, *, is_landline: bool) -> bool:
    raw = text[start:end]
    if _is_excluded_number_context(text, start, end):
        return False
    subscriber_part = re.sub(r"^(?:\+84|84)[ .-]?", "", raw)
    if not _has_uniform_separators(subscriber_part, " .-"):
        return False
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("84"):
        local = "0" + digits[2:]
    else:
        local = digits
    if is_landline:
        return len(local) == 11 and local.startswith("02")
    return len(local) == 10 and local[0] == "0" and local[1] in {"3", "5", "7", "8", "9"}


def _redact_string_regex_fast(text: str, found: list[str]) -> str:
    def _record(label: str) -> None:
        if label not in found:
            found.append(label)

    # 1. Email
    def _sub_email(m: re.Match[str]) -> str:
        _record("EMAIL")
        return "[REDACTED_EMAIL]"

    out = EMAIL_REGEX.sub(_sub_email, text)

    # 2. 12-digit VN CCCD (63 province codes) BEFORE phone so 12 digits are not clipped
    def _sub_cccd(m: re.Match[str]) -> str:
        if _validate_cccd_match(m.string, m.start(), m.end()):
            _record("VN_CCCD")
            return "[REDACTED_VN_CCCD]"
        return m.group(0)

    out = VN_CCCD_REGEX.sub(_sub_cccd, out)

    # 3. VN Landline (11 digits: 02x / +84 2x / 84 2x)
    def _sub_landline(m: re.Match[str]) -> str:
        if _validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=True):
            _record("VN_PHONE")
            return "[REDACTED_VN_PHONE]"
        return m.group(0)

    out = VN_LANDLINE_REGEX.sub(_sub_landline, out)

    # 4. VN Mobile (10 digits: 03/05/07/08/09 / +84 / 84)
    def _sub_mobile(m: re.Match[str]) -> str:
        if _validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=False):
            _record("VN_PHONE")
            return "[REDACTED_VN_PHONE]"
        return m.group(0)

    out = VN_MOBILE_REGEX.sub(_sub_mobile, out)

    # 5. Contextual 9-digit CMND
    def _sub_cmnd(m: re.Match[str]) -> str:
        if _has_uniform_separators(m.group(2), " -"):
            _record("VN_CMND")
            return f"{m.group(1)}[REDACTED_VN_CMND]"
        return m.group(0)

    out = VN_CMND_CONTEXT_REGEX.sub(_sub_cmnd, out)
    return out


def build_presidio_recognizers() -> list[Any]:
    """Build optional Microsoft Presidio PatternRecognizer instances for VN PII entities."""
    try:
        from presidio_analyzer import Pattern, PatternRecognizer
    except ImportError as exc:
        raise RuntimeError(
            "PII_ENGINE=presidio requires optional package 'presidio-analyzer' to be installed."
        ) from exc

    return [
        PatternRecognizer(
            supported_entity="EMAIL",
            patterns=[Pattern(name="email", regex=EMAIL_REGEX.pattern, score=0.95)],
        ),
        PatternRecognizer(
            supported_entity="VN_CCCD",
            patterns=[Pattern(name="vn_cccd_63", regex=VN_CCCD_REGEX.pattern, score=0.95)],
        ),
        PatternRecognizer(
            supported_entity="VN_PHONE",
            patterns=[
                Pattern(name="vn_landline", regex=VN_LANDLINE_REGEX.pattern, score=0.9),
                Pattern(name="vn_mobile", regex=VN_MOBILE_REGEX.pattern, score=0.9),
            ],
        ),
        PatternRecognizer(
            supported_entity="VN_CMND",
            patterns=[Pattern(name="vn_cmnd_ctx", regex=VN_CMND_CONTEXT_REGEX.pattern, score=0.85)],
        ),
    ]


def _redact_string_presidio(text: str, found: list[str], analyzer: Any | None = None) -> str:
    if analyzer is None:
        try:
            from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        except ImportError as exc:
            raise RuntimeError(
                "PII_ENGINE=presidio requires optional package 'presidio-analyzer' to be installed."
            ) from exc
        registry = RecognizerRegistry()
        for rec in build_presidio_recognizers():
            registry.add_recognizer(rec)
        analyzer = AnalyzerEngine(registry=registry)

    entities = ["EMAIL", "VN_CCCD", "VN_PHONE", "VN_CMND"]
    results = analyzer.analyze(text=text, entities=entities, language="en")
    spans: list[tuple[int, int, str]] = []
    for res in results:
        etype = str(res.entity_type)
        s, e = int(res.start), int(res.end)
        if etype == "VN_CCCD" and not _validate_cccd_match(text, s, e):
            continue
        if etype == "VN_PHONE":
            raw = text[s:e]
            is_ll = len(re.sub(r"\D", "", raw)) >= 11 and ("2" in raw[:4])
            if not (
                _validate_vn_phone_match(text, s, e, is_landline=is_ll)
                or _validate_vn_phone_match(text, s, e, is_landline=not is_ll)
            ):
                continue
        spans.append((s, e, etype))

    spans.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    filtered: list[tuple[int, int, str]] = []
    last_end = -1
    for s, e, etype in spans:
        if s >= last_end:
            filtered.append((s, e, etype))
            last_end = e

    out = text
    for s, e, etype in reversed(filtered):
        if etype not in found:
            found.append(etype)
        if etype == "VN_CMND":
            m = VN_CMND_CONTEXT_REGEX.match(out[s:e])
            repl = f"{m.group(1)}[REDACTED_VN_CMND]" if m else "[REDACTED_VN_CMND]"
        else:
            repl = f"[REDACTED_{etype}]"
        out = out[:s] + repl + out[e:]
    return out


def scan_and_redact_outbound_payload(
    payload: dict[str, Any],
    *,
    policy: str | None = None,
    engine: str | None = None,
    presidio_analyzer: Any | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Scan all string values in outbound JSON payload without altering structural keys."""
    active_policy = (policy or os.environ.get("PII_POLICY", "redact")).strip().lower()
    if active_policy not in _ALLOWED_POLICIES:
        raise ValueError(f"Unsupported PII policy: {active_policy!r}")

    active_engine = (engine or os.environ.get("PII_ENGINE", "regex_fast")).strip().lower()
    if active_engine not in _ALLOWED_ENGINES:
        raise ValueError(f"Unsupported PII_ENGINE: {active_engine!r}")

    found: list[str] = []

    def _walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [_walk(item) for item in node]
        if isinstance(node, str):
            if active_engine == "presidio":
                return _redact_string_presidio(node, found, analyzer=presidio_analyzer)
            return _redact_string_regex_fast(node, found)
        return node

    cleaned: dict[str, Any] = _walk(copy.deepcopy(payload))
    if found and active_policy == "block":
        raise PIIPolicyViolationError(found)

    if isinstance(cleaned.get("output_intent"), dict):
        cleaned["output_intent"]["pii_scan_status"] = "redacted_clean" if found else "passed_clean"

    # Re-scan check to ensure zero residual PII leaks in cleaned payload
    residual: list[str] = []

    def _verify(node: Any) -> None:
        if isinstance(node, dict):
            for v in node.values():
                _verify(v)
        elif isinstance(node, list):
            for item in node:
                _verify(item)
        elif isinstance(node, str):
            _redact_string_regex_fast(node, residual)

    _verify(cleaned)
    if residual:
        raise RuntimeError(f"Residual PII detected after redaction: {residual}")
    return cleaned, found


def scan_outbound_payload(
    payload: dict[str, Any],
    *,
    policy: str | None = None,
    engine: str | None = None,
    presidio_analyzer: Any | None = None,
) -> PIIScanResult:
    """Structured wrapper returning PIIScanResult metadata."""
    active_engine = (engine or os.environ.get("PII_ENGINE", "regex_fast")).strip().lower()
    cleaned, detected = scan_and_redact_outbound_payload(
        payload, policy=policy, engine=active_engine, presidio_analyzer=presidio_analyzer
    )
    status = "redacted_clean" if detected else "passed_clean"
    return PIIScanResult(
        cleaned_payload=cleaned,
        detected_types=tuple(detected),
        pii_scan_status=status,
        engine=active_engine,
    )
````

### `backend/decision_engine/layout_mapper.py` (Verbatim — 116 lines, 4700 chars)

````python
"""Deterministic OutputIntent + DataProfile mapper to 4 Superset 12-column layout presets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.verifier.intent_schema import OutputIntent, validate_output_intent

HIGH_CARDINALITY_THRESHOLD = 10000
ID_LIKE_SUFFIXES = ("_id", "id")
DRIFT_KEYWORDS = frozenset({"drift", "psi", "ks", "feature_store", "null_pct", "freshness"})

PRESET_GRID_BLUEPRINTS: dict[str, tuple[tuple[int, ...], ...]] = {
    "kpi_top_trend_grid": ((4, 8), (12,)),
    "executive_2x2": ((6, 6), (6, 6)),
    "feature_drift_split": ((6, 6), (12,)),
    "table_detail_focus": ((4, 4, 4), (12,)),
}


@dataclass(frozen=True)
class LayoutPlan:
    layout_preset: str
    dashboard_layer: str
    grid_rows: tuple[tuple[int, ...], ...]
    recommended_viz_slots: tuple[str, ...]
    high_cardinality_columns: tuple[str, ...]
    freshness_warning: bool
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "layout_preset": self.layout_preset,
            "dashboard_layer": self.dashboard_layer,
            "grid_rows": [list(row) for row in self.grid_rows],
            "recommended_viz_slots": list(self.recommended_viz_slots),
            "high_cardinality_columns": list(self.high_cardinality_columns),
            "freshness_warning": self.freshness_warning,
            "rationale": self.rationale,
        }


def detect_high_cardinality_dimensions(data_profile: dict[str, Any] | None) -> list[str]:
    """Identify non-ID categorical/string dimensions with distinct_count > 10,000 (TC04)."""
    if not data_profile:
        return []
    rls_col = str(data_profile.get("rls_tenant_column") or "tenant_id")
    hits: list[str] = []
    for col in data_profile.get("columns", []):
        name = str(col.get("name", ""))
        dtype = str(col.get("dtype", ""))
        distinct = int(col.get("distinct_count", 0))
        if name == rls_col or name.endswith(ID_LIKE_SUFFIXES):
            continue
        if dtype in {"string", "categorical"} and distinct > HIGH_CARDINALITY_THRESHOLD:
            hits.append(name)
    return sorted(hits)


def map_intent_to_layout(
    output_intent: OutputIntent | dict[str, Any],
    *,
    data_profile: dict[str, Any] | None = None,
    prefer_executive_2x2: bool = False,
    force_table_focus: bool = False,
) -> LayoutPlan:
    """Deterministically map OutputIntent & DataProfile into one of 4 schema-valid presets."""
    intent = (
        output_intent
        if isinstance(output_intent, OutputIntent)
        else validate_output_intent(output_intent)
    )
    high_card_cols = detect_high_cardinality_dimensions(data_profile)
    freshness = (data_profile or {}).get("freshness") or {}
    freshness_warning = bool(freshness.get("is_stale", False))

    goal_lower = intent.business_goal.lower()
    kpi_text = " ".join(intent.target_kpis).lower()
    is_drift_focus = any(tok in goal_lower or tok in kpi_text for tok in DRIFT_KEYWORDS)

    if force_table_focus or (high_card_cols and not prefer_executive_2x2 and intent.dashboard_layer == "business_kpis"):
        preset = "table_detail_focus"
        slots = ("big_number_total", "big_number_total", "big_number_total", "table")
        reason = (
            f"High-cardinality dimensions {high_card_cols} (> {HIGH_CARDINALITY_THRESHOLD}) "
            "require full-width server-paginated aggregate table."
        )
    elif intent.dashboard_layer == "feature_store" or (
        intent.dashboard_layer == "model_prod" and is_drift_focus
    ):
        preset = "feature_drift_split"
        slots = ("echarts_timeseries_line", "echarts_timeseries_bar", "table")
        reason = f"Layer '{intent.dashboard_layer}' routes deterministically to split drift/health layout."
    elif prefer_executive_2x2 or (
        intent.dashboard_layer == "business_kpis"
        and len(intent.target_kpis) >= 4
        and intent.time_column is None
    ):
        preset = "executive_2x2"
        slots = ("big_number_total", "echarts_timeseries_bar", "pie", "table")
        reason = "Balanced 2x2 executive grid selected for multi-KPI summary."
    else:
        preset = "kpi_top_trend_grid"
        slots = ("big_number_total", "echarts_timeseries_line", "pie")
        reason = f"Default 4+8 top KPI/trend + 12-col breakdown for '{intent.dashboard_layer}'."

    return LayoutPlan(
        layout_preset=preset,
        dashboard_layer=intent.dashboard_layer,
        grid_rows=PRESET_GRID_BLUEPRINTS[preset],
        recommended_viz_slots=slots,
        high_cardinality_columns=tuple(high_card_cols),
        freshness_warning=freshness_warning,
        rationale=reason,
    )
````

### `backend/api/wizard_routes.py` (Verbatim — 184 lines, 6844 chars)

````python
"""FastAPI Wizard Steps 1-2 API routes (/api/v1/wizard/profile & /api/v1/wizard/intent)."""

from __future__ import annotations

import os
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine.layout_mapper import map_intent_to_layout
from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pii_redactor import PIIPolicyViolationError, scan_and_redact_outbound_payload
from backend.verifier.verify_input import InputVerificationError, verify_and_profile_curated_view


class OutputIntentPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dashboard_layer: str = Field(..., min_length=1, max_length=32)
    business_goal: str = Field(..., min_length=1, max_length=240)
    target_kpis: list[str] = Field(..., min_length=1, max_length=12)
    time_column: str | None = Field(default=None, max_length=64)


class WizardProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(..., min_length=1, max_length=64)
    output_intent: OutputIntentPayload
    min_row_count: int = Field(default=1, ge=1)
    sla_hours: float = Field(default=24.0, gt=0.0)
    app_timeout_seconds: float = Field(default=10.0, gt=0.0, le=30.0)
    expected_numeric_columns: list[str] = Field(default_factory=list)
    pii_policy: str | None = Field(default=None)
    pii_engine: str | None = Field(default=None)


class WizardIntentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output_intent: OutputIntentPayload
    data_profile: dict[str, Any] | None = None
    prefer_executive_2x2: bool = False
    force_table_focus: bool = False
    pii_policy: str | None = Field(default=None)
    pii_engine: str | None = Field(default=None)


def create_wizard_router(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
) -> APIRouter:
    """Create FastAPI router for Wizard Step 1 (/profile) and Step 2 (/intent)."""
    router = APIRouter(prefix="/api/v1/wizard", tags=["wizard"])
    active_profiler = profile_fn or verify_and_profile_curated_view

    @router.post("/profile")
    def wizard_step1_profile(body: WizardProfileRequest, request: Request) -> JSONResponse:
        _ = request
        effective_dsn = db_dsn or os.environ.get("EMLP_RO_BI_DSN")
        intent_dict = body.output_intent.model_dump()
        try:
            profile = active_profiler(
                dataset_id=body.dataset_id,
                output_intent=intent_dict,
                dsn=effective_dsn,
                connection_factory=connection_factory,
                min_row_count=body.min_row_count,
                sla_hours=body.sla_hours,
                app_timeout_seconds=body.app_timeout_seconds,
                expected_numeric_columns=tuple(body.expected_numeric_columns),
                pii_policy=body.pii_policy,
                pii_engine=body.pii_engine,
            )
        except InputVerificationError as err:
            return JSONResponse(
                status_code=err.http_status,
                content={
                    "status": "error",
                    "error_code": err.code,
                    "message": err.message,
                    "details": err.details,
                },
            )
        except PIIPolicyViolationError as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "PII_BLOCKED",
                    "message": "Outbound PII detected and blocked by policy.",
                    "details": {"detected_types": err.detected_types},
                },
            )
        except (ValueError, PermissionError) as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "VALIDATION_ERROR",
                    "message": str(err),
                },
            )

        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "data_profile": profile,
                "freshness_warning": bool(profile["freshness"]["is_stale"]),
                "pii_scan_status": profile["output_intent"]["pii_scan_status"],
            },
        )

    @router.post("/intent")
    def wizard_step2_intent(body: WizardIntentRequest) -> JSONResponse:
        raw_payload = {"output_intent": body.output_intent.model_dump()}
        try:
            cleaned, detected = scan_and_redact_outbound_payload(
                raw_payload,
                policy=body.pii_policy,
                engine=body.pii_engine,
            )
            intent_dict = cleaned["output_intent"]
            validated = validate_output_intent(intent_dict)
            plan = map_intent_to_layout(
                validated,
                data_profile=body.data_profile,
                prefer_executive_2x2=body.prefer_executive_2x2,
                force_table_focus=body.force_table_focus,
            )
        except PIIPolicyViolationError as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "PII_BLOCKED",
                    "message": "Outbound PII detected in OutputIntent and blocked by policy.",
                    "details": {"detected_types": err.detected_types},
                },
            )
        except ValueError as err:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "INVALID_OUTPUT_INTENT",
                    "message": str(err),
                },
            )

        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "output_intent": intent_dict,
                "redacted_pii_types": detected,
                "layout_plan": plan.to_dict(),
            },
        )

    return router


def create_wizard_app(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
) -> FastAPI:
    """Create standalone FastAPI application exposing Wizard Steps 1-2 endpoints."""
    app = FastAPI(title="EMLP-P05 Wizard Steps 1-2 API", version="1.1.0")
    app.include_router(
        create_wizard_router(
            db_dsn=db_dsn,
            connection_factory=connection_factory,
            profile_fn=profile_fn,
        )
    )
    return app
````


---

## 5. Nội dung Nguyên văn (Verbatim) Bài Test Live Docker

### `tests/test_docker_dev_live.py` (Verbatim — 551 lines, 23555 chars)

````python
"""Live [DOCKER_DEV_LIVE] Integration Suite against real PostgreSQL 15+ and Apache Superset 6.1.0."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
import psycopg
import pytest

from backend.api.wizard_routes import create_wizard_app
from backend.superset_adapter.client import SupersetClient, build_paginated_table_payloads
from backend.verifier.verify_input import InputVerificationError, verify_and_profile_curated_view

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = REPO_ROOT / "infra" / "docker-compose.yml"

pytestmark = pytest.mark.docker_dev_live


def _env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None or not str(val).strip():
        pytest.fail(f"Missing required live Docker env var: {name}")
    return str(val).strip()


def _compose_cmd(*args: str) -> subprocess.CompletedProcess[str]:
    docker_exe = shutil.which("docker")
    assert docker_exe is not None, "docker executable not found in PATH"
    cmd = [docker_exe, "compose", "-f", str(COMPOSE_FILE), *args]
    return subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _pg_dsn(user: str, password: str) -> str:
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PG_HOST", "127.0.0.1"),
        port=int(os.environ.get("PG_HOST_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "emlp_analytics"),
        user=user,
        password=password,
    )


def _ro_dsn() -> str:
    return _pg_dsn("emlp_ro_bi", _env("EMLP_RO_BI_PASSWORD"))


def _admin_dsn() -> str:
    return _pg_dsn(os.environ.get("POSTGRES_USER", "postgres"), _env("POSTGRES_PASSWORD"))


# ---------------------------------------------------------------------------
# 1. PostgreSQL 15+ Migration 001 + 002 Idempotency & emlp_ro_bi Hardening
# ---------------------------------------------------------------------------
def test_live_pg_migrations_idempotent_and_ro_bi_hardening() -> None:
    """Run 001 + 002 twice on live PG 15+, verify emlp_ro_bi reads 4 views and is denied biz_orders_raw."""
    pg_user = os.environ.get("POSTGRES_USER", "postgres")
    pg_db = os.environ.get("POSTGRES_DB", "emlp_analytics")
    ro_pwd = _env("EMLP_RO_BI_PASSWORD")

    # Prove pg_proc SECURITY DEFINER revocation & ALTER DEFAULT PRIVILEGES on real functions
    with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                CREATE OR REPLACE FUNCTION public.fn_tc_audit_secdef_probe()
                RETURNS INTEGER
                LANGUAGE sql
                SECURITY DEFINER
                AS $$ SELECT 1; $$;
                GRANT EXECUTE ON FUNCTION public.fn_tc_audit_secdef_probe() TO PUBLIC;
                """
            )
            cur.execute(
                "SELECT has_function_privilege('public', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE')"
            )
            assert cur.fetchone()[0] is True

    try:
        for run_idx in (1, 2):
            r1 = _compose_cmd(
                "exec", "-T", "postgres",
                "psql", "-v", "ON_ERROR_STOP=1", "-U", pg_user, "-d", pg_db,
                "-f", "/migrations/001_drift_and_seed_contract.sql",
            )
            assert r1.returncode == 0, f"001 run #{run_idx} failed: {r1.stderr}"

            r2 = _compose_cmd(
                "exec", "-T", "postgres",
                "psql", "-v", "ON_ERROR_STOP=1",
                "-v", f"emlp_ro_bi_password={ro_pwd}",
                "-U", pg_user, "-d", pg_db,
                "-f", "/migrations/002_hardened_ro_role_and_grants.sql",
            )
            assert r2.returncode == 0, f"002 run #{run_idx} failed: {r2.stderr}"
            assert "ro_bi_password_loaded" in r2.stdout
            assert "ro_bi_password_cleared" in r2.stdout
            assert ro_pwd not in r2.stdout, "Migration 002 leaked emlp_ro_bi password to psql stdout!"
            assert ro_pwd not in r2.stderr, "Migration 002 leaked emlp_ro_bi password to psql stderr!"

        # Verify role hardening attributes & pg_proc SECURITY DEFINER revocation via admin connection
        with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT rolcanlogin, rolinherit, rolsuper, rolcreatedb, rolcreaterole,
                           rolconnlimit, pg_has_role('emlp_ro_bi', 'pg_read_all_data', 'MEMBER')
                    FROM pg_roles
                    WHERE rolname = 'emlp_ro_bi'
                    """
                )
                row = cur.fetchone()
                assert row == (True, False, False, False, False, 20, False)

                cur.execute(
                    """
                    SELECT
                        has_function_privilege('public', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE'),
                        has_function_privilege('emlp_ro_bi', 'public.fn_tc_audit_secdef_probe()', 'EXECUTE')
                    """
                )
                assert cur.fetchone() == (False, False)

                # Prove ALTER DEFAULT PRIVILEGES blocks PUBLIC execute on newly created functions
                cur.execute(
                    """
                    CREATE OR REPLACE FUNCTION public.fn_tc_default_priv_probe()
                    RETURNS INTEGER
                    LANGUAGE sql
                    AS $$ SELECT 2; $$;
                    """
                )
                cur.execute(
                    "SELECT has_function_privilege('public', 'public.fn_tc_default_priv_probe()', 'EXECUTE')"
                )
                assert cur.fetchone()[0] is False

                cur.execute(
                    """
                    SELECT count(*)
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE p.prosecdef = true
                      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                      AND (
                        has_function_privilege('public', p.oid, 'EXECUTE')
                        OR has_function_privilege('emlp_ro_bi', p.oid, 'EXECUTE')
                      )
                    """
                )
                assert cur.fetchone()[0] == 0
    finally:
        with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(
                    "DROP FUNCTION IF EXISTS public.fn_tc_audit_secdef_probe(), public.fn_tc_default_priv_probe();"
                )

    # Verify emlp_ro_bi session timeouts, 4 Curated Views readable, and 4 raw tables DENIED
    with psycopg.connect(_ro_dsn(), autocommit=True) as ro_conn:
        with ro_conn.cursor() as cur:
            cur.execute("SHOW statement_timeout")
            assert cur.fetchone()[0] == "15s"
            cur.execute("SHOW lock_timeout")
            assert cur.fetchone()[0] == "2s"

            expected_views = (
                "v_feature_store_health_no_pii",
                "v_ml_prod_predictions_daily_no_pii",
                "v_ml_prod_drift_no_pii",
                "v_biz_orders_daily_no_pii",
            )
            counts: dict[str, int] = {}
            for view_name in expected_views:
                cur.execute(f"SELECT COUNT(*) FROM public.{view_name}")
                counts[view_name] = int(cur.fetchone()[0])
                assert counts[view_name] > 0, f"Curated view {view_name} unexpectedly empty"
            assert counts["v_biz_orders_daily_no_pii"] >= 10500

            for raw_table in (
                "biz_orders_raw",
                "model_drift_metrics",
                "feature_store_health",
                "model_inference_logs",
            ):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(f"SELECT COUNT(*) FROM public.{raw_table}")


# ---------------------------------------------------------------------------
# 2. Apache Superset 6.1.0 TALISMAN_CONFIG & Hardened Config Smoke Check
# ---------------------------------------------------------------------------
def test_live_superset_talisman_defaults_and_config_via_shell() -> None:
    """Verify current_app.config via `superset shell` keeps all Superset 6.1.0 CSP defaults + frame-ancestors."""
    shell_script = (
        "import json\n"
        "from flask import current_app\n"
        "cfg = current_app.config\n"
        "out = {\n"
        "  'DEBUG': cfg.get('DEBUG'),\n"
        "  'PUBLIC_ROLE_LIKE': cfg.get('PUBLIC_ROLE_LIKE'),\n"
        "  'GUEST_ROLE_NAME': cfg.get('GUEST_ROLE_NAME'),\n"
        "  'GUEST_TOKEN_JWT_EXP_SECONDS': cfg.get('GUEST_TOKEN_JWT_EXP_SECONDS'),\n"
        "  'WTF_CSRF_ENABLED': cfg.get('WTF_CSRF_ENABLED'),\n"
        "  'TALISMAN_ENABLED': cfg.get('TALISMAN_ENABLED'),\n"
        "  'ENABLE_PROXY_FIX': cfg.get('ENABLE_PROXY_FIX'),\n"
        "  'SESSION_COOKIE_NAME': cfg.get('SESSION_COOKIE_NAME'),\n"
        "  'SESSION_COOKIE_HTTPONLY': cfg.get('SESSION_COOKIE_HTTPONLY'),\n"
        "  'FEATURE_FLAGS': cfg.get('FEATURE_FLAGS'),\n"
        "  'TALISMAN_CONFIG': cfg.get('TALISMAN_CONFIG'),\n"
        "}\n"
        "print('EMLP_SHELL_JSON:' + json.dumps(out))\n"
    )
    docker_exe = shutil.which("docker")
    assert docker_exe is not None
    proc = subprocess.run(
        [docker_exe, "compose", "-f", str(COMPOSE_FILE), "exec", "-T", "superset", "superset", "shell"],
        input=shell_script,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"superset shell failed: {proc.stderr}\n{proc.stdout}"
    marker_line = next(
        (line for line in proc.stdout.splitlines() if "EMLP_SHELL_JSON:" in line),
        None,
    )
    assert marker_line is not None, f"Missing JSON marker in superset shell output: {proc.stdout}"
    cfg = json.loads(marker_line.split("EMLP_SHELL_JSON:", 1)[1])

    assert cfg["DEBUG"] is False
    assert cfg["PUBLIC_ROLE_LIKE"] is None
    assert cfg["GUEST_ROLE_NAME"] == "EMLP_EMBEDDED_GUEST"
    assert cfg["GUEST_TOKEN_JWT_EXP_SECONDS"] == 300
    assert cfg["WTF_CSRF_ENABLED"] is True
    assert cfg["TALISMAN_ENABLED"] is True
    assert cfg["ENABLE_PROXY_FIX"] is True
    assert cfg["SESSION_COOKIE_NAME"] == "superset_session"
    assert cfg["SESSION_COOKIE_HTTPONLY"] is True

    flags = cfg["FEATURE_FLAGS"]
    assert flags["EMBEDDED_SUPERSET"] is True
    assert flags["AG_GRID_TABLE_ENABLED"] is False
    assert flags["GRANULAR_EXPORT_CONTROLS"] is False
    assert flags["GLOBAL_ASYNC_QUERIES"] is False
    assert flags["ENABLE_TEMPLATE_PROCESSING"] is False
    assert flags["ENABLE_JAVASCRIPT_CONTROLS"] is False
    assert flags["TAGGING_SYSTEM"] is False
    assert flags["ALLOW_FULL_CSV_EXPORT"] is False
    assert flags["CACHE_QUERY_BY_USER"] is True

    talisman = cfg["TALISMAN_CONFIG"]
    csp = talisman["content_security_policy"]
    for default_directive in (
        "base-uri",
        "default-src",
        "img-src",
        "worker-src",
        "connect-src",
        "object-src",
        "style-src",
        "font-src",
        "script-src",
        "frame-ancestors",
    ):
        assert default_directive in csp, f"Missing CSP directive {default_directive!r}"
    assert "script-src" in talisman["content_security_policy_nonce_in"]
    expected_origin = os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com")
    assert expected_origin in csp["frame-ancestors"]


# ---------------------------------------------------------------------------
# 3. Apache Superset 6.1.0 RBAC Bootstrap (Public=0, EMLP_EMBEDDED_GUEST)
# ---------------------------------------------------------------------------
def test_live_superset_rbac_bootstrap_idempotent() -> None:
    """Run bootstrap_rbac.py twice on live Superset 6.1.0 and assert Public=0 & guest allowlist."""
    for run_idx in (1, 2):
        proc = _compose_cmd(
            "exec", "-T", "superset", "python", "/app/pythonpath/bootstrap_rbac.py"
        )
        assert proc.returncode == 0, f"bootstrap_rbac run #{run_idx} failed: {proc.stderr}\n{proc.stdout}"
        json_start = proc.stdout.find("{")
        assert json_start != -1, f"No JSON in bootstrap output: {proc.stdout}"
        res = json.loads(proc.stdout[json_start:])
        assert res["status"] == "ok"
        assert res["public_role_permission_count"] == 0
        assert res["guest_role_name"] == "EMLP_EMBEDDED_GUEST"
        assert set(res["datasets"].keys()) == {
            "v_feature_store_health_no_pii",
            "v_ml_prod_predictions_daily_no_pii",
            "v_ml_prod_drift_no_pii",
            "v_biz_orders_daily_no_pii",
        }
        assert res["guest_role_permission_count"] == 14


# ---------------------------------------------------------------------------
# 4. Superset 6.1.0 REST API Session/CSRF + Paginated Table Page 2 Global Sort
# ---------------------------------------------------------------------------
def test_live_superset_client_paginated_table_page2_global_sorting() -> None:
    """Create aggregate paginated table chart on v_biz_orders_daily_no_pii & verify Page 2 global sort."""
    base_url = os.environ.get("SUPERSET_BASE_URL", "http://127.0.0.1:8088")
    admin_user = os.environ.get("SUPERSET_ADMIN_USERNAME", "admin")
    admin_pwd = _env("SUPERSET_ADMIN_PASSWORD")

    client = SupersetClient(base_url, timeout=30.0)
    created_chart_id: int | None = None
    try:
        tokens = client.login(admin_user, admin_pwd)
        assert tokens["access_token"]
        assert tokens["csrf_token"]

        ds = client.find_dataset("v_biz_orders_daily_no_pii")
        ds_id = int(ds["id"])

        params_p1, qctx_p1 = build_paginated_table_payloads(
            ds_id,
            groupby_column="product_sku",
            metric_column="net_revenue_vnd",
            aggregate="SUM",
            metric_label="total_net_revenue_vnd",
            page_length=50,
            row_limit=10000,
            row_offset=0,
            order_desc=True,
        )
        created = client.create_chart(
            slice_name="EMLP Live Pagination Test Table",
            viz_type="table",
            datasource_id=ds_id,
            params=params_p1,
            query_context=qctx_p1,
        )
        created_chart_id = int(created["id"])
        assert created_chart_id > 0

        # Query Page 1 (offset=0) and Page 2 (offset=50)
        res_p1 = client.query_chart_data(qctx_p1)
        rows_p1 = res_p1["result"][0]["data"]
        assert len(rows_p1) == 50

        _, qctx_p2 = build_paginated_table_payloads(
            ds_id,
            groupby_column="product_sku",
            metric_column="net_revenue_vnd",
            aggregate="SUM",
            metric_label="total_net_revenue_vnd",
            page_length=50,
            row_limit=10000,
            row_offset=50,
            order_desc=True,
        )
        res_p2 = client.query_chart_data(qctx_p2)
        rows_p2 = res_p2["result"][0]["data"]
        assert len(rows_p2) == 50

        vals_p1 = [float(r["total_net_revenue_vnd"]) for r in rows_p1]
        vals_p2 = [float(r["total_net_revenue_vnd"]) for r in rows_p2]
        skus_p1 = {str(r["product_sku"]) for r in rows_p1}
        skus_p2 = {str(r["product_sku"]) for r in rows_p2}

        assert vals_p1 == sorted(vals_p1, reverse=True), "Page 1 not sorted descending"
        assert vals_p2 == sorted(vals_p2, reverse=True), "Page 2 not sorted descending"
        assert min(vals_p1) >= max(vals_p2), (
            f"Global server pagination sort broken: min(page1)={min(vals_p1)} < max(page2)={max(vals_p2)}"
        )
        assert skus_p1.isdisjoint(skus_p2), "Page 1 and Page 2 returned overlapping SKUs"

        # Cross-verify Page 2 revenue bounds against live PostgreSQL ground truth
        with psycopg.connect(_ro_dsn(), autocommit=True) as ro_conn:
            with ro_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT SUM(net_revenue_vnd)::DOUBLE PRECISION AS rev
                    FROM public.v_biz_orders_daily_no_pii
                    GROUP BY product_sku
                    ORDER BY rev DESC
                    LIMIT 50 OFFSET 50
                    """
                )
                pg_p2_vals = [float(r[0]) for r in cur.fetchall()]
        assert len(pg_p2_vals) == 50
        assert vals_p2 == pytest.approx(pg_p2_vals, rel=1e-6)
    finally:
        if created_chart_id is not None:
            client.delete_chart(created_chart_id)
        client.close()


# ---------------------------------------------------------------------------
# 5. Live PostgreSQL 15+ Verification of TC02, TC03, TC07a & TC07b
# ---------------------------------------------------------------------------
def test_live_pg_tc02_tc03_tc07a_tc07b_end_to_end() -> None:
    """Verify TC02, TC03, TC07a, and TC07b against real PostgreSQL 15+ via emlp_ro_bi."""
    schema = json.loads(
        (REPO_ROOT / "contracts/data_profile.v1.1.0.schema.json").read_text(encoding="utf-8")
    )
    ro_dsn = _ro_dsn()

    # TC07a + TC07b + TC03 on live v_biz_orders_daily_no_pii via emlp_ro_bi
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
        dsn=ro_dsn,
        sla_hours=24.0,
        profiled_at=datetime(2026, 12, 27, 1, 30, 0, tzinfo=timezone.utc),
    )
    Draft202012Validator(schema).validate(profile)

    # TC07a: Exact row count >= 10,500, zero PII columns, strictly 5 keys/col
    assert profile["row_count"] == 10506
    col_names = {c["name"] for c in profile["columns"]}
    assert col_names == {"tenant_id", "order_date", "order_id", "net_revenue_vnd", "region_code", "product_sku"}
    for col in profile["columns"]:
        assert set(col.keys()) == {"name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"}

    # TC07b: Outbound PII redactor scrubbed all 4 types in business_goal
    goal = profile["output_intent"]["business_goal"]
    assert profile["output_intent"]["pii_scan_status"] == "redacted_clean"
    for raw_canary in ("canary.tenant_a@example.com", "0912-345-678", "3822 1234", "079 099 001 234", "123456789"):
        assert raw_canary not in goal
    assert "[REDACTED_EMAIL]" in goal
    assert "[REDACTED_VN_PHONE]" in goal
    assert "[REDACTED_VN_CCCD]" in goal
    assert "[REDACTED_VN_CMND]" in goal

    # TC03: Freshness lag > 24h flags is_stale=True
    assert profile["freshness"]["lag_hours"] > 24.0
    assert profile["freshness"]["is_stale"] is True

    # TC02 on live PG: empty view & all-NULL metric view blocked cleanly with friendly 422 (never 500)
    with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                CREATE OR REPLACE VIEW public.v_tc02_empty_test_no_pii
                WITH (security_barrier = true) AS
                SELECT tenant_id, order_date, net_revenue_vnd
                FROM public.biz_orders_raw
                WHERE 1 = 0;

                CREATE OR REPLACE VIEW public.v_tc02_all_null_test_no_pii
                WITH (security_barrier = true) AS
                SELECT tenant_id, order_date, NULL::DOUBLE PRECISION AS net_revenue_vnd
                FROM public.biz_orders_raw
                LIMIT 10;

                GRANT SELECT ON public.v_tc02_empty_test_no_pii, public.v_tc02_all_null_test_no_pii TO emlp_ro_bi;
                """
            )
    try:
        test_views = frozenset({"v_tc02_empty_test_no_pii", "v_tc02_all_null_test_no_pii"})
        with pytest.raises(InputVerificationError) as err_empty:
            verify_and_profile_curated_view(
                dataset_id="v_tc02_empty_test_no_pii",
                output_intent={
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Test empty",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                dsn=ro_dsn,
                allowed_views=test_views,
            )
        assert err_empty.value.code == "EMPTY_DATASET"

        with pytest.raises(InputVerificationError) as err_null:
            verify_and_profile_curated_view(
                dataset_id="v_tc02_all_null_test_no_pii",
                output_intent={
                    "dashboard_layer": "business_kpis",
                    "business_goal": "Test all null metric",
                    "target_kpis": ["net_revenue_vnd"],
                    "time_column": "order_date",
                },
                dsn=ro_dsn,
                allowed_views=test_views,
            )
        assert err_null.value.code == "ALL_NULL_METRIC_COLUMN"

        # Wizard API live check against emlp_ro_bi
        app = create_wizard_app(db_dsn=ro_dsn)
        api_client = TestClient(app)
        resp_live = api_client.post(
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
        # TC02 min_row_count friendly 422 via live Wizard API (10506 < 20000)
        assert resp_live.status_code == 422
        assert resp_live.json()["error_code"] == "INSUFFICIENT_ROWS"

        resp_live_ok = api_client.post(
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
        assert resp_live_ok.status_code == 200
        body = resp_live_ok.json()
        assert body["pii_scan_status"] == "redacted_clean"
        assert body["data_profile"]["row_count"] == 10506
    finally:
        with psycopg.connect(_admin_dsn(), autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(
                    "DROP VIEW IF EXISTS public.v_tc02_empty_test_no_pii, public.v_tc02_all_null_test_no_pii;"
                )
````


---

## 6. Ma trận Ánh xạ DoD Phase 2 & Trạng thái Rủi ro sau khi Vá 4 Blocker

### 6.1 Ma trận Ánh xạ Chi tiết Yêu cầu 1..9 & 4 Blocker Fixes

| Hạng mục | Mô tả yêu cầu Phase 2 | Trạng thái | Scope Tag | Bằng chứng (`file:line` & hàm/class) | Ghi chú trung thực |
| :-: | :--- | :-: | :-: | :--- | :--- |
| **Arch-1** | Không tạo `src/`; mã Python trong `backend/`; đồng bộ `arch/graph.yaml` + `tach.toml` (`0 orphan`) | **DONE** | `[UNIT/MOCK]` | `arch/graph.yaml`; `tach.toml`; `tools/arch_cli.py verify` (`exit=0`) | `0 orphan files`, `0 undeclared dependencies`. |
| **Arch-2** | Hợp nhất PII redactor, không phình `mod_profiler_pii`; mọi module Phase 2 `< 3500` tokens | **DONE** *(Phase 2 + `mod_profiler_pii`)* / **PARTIAL** *(5 node Phase 0.5 cũ)* | `[UNIT/MOCK]` | `mod_profiler_pii = 2990 < 3000`; 11/11 module Phase 2 mới `1608..3453 < 3500`; `tc_cluster_phase2_docker_live = exit 0` | 5 node module Phase 0.5 cũ & 2 `test_case` node sẽ tách ở Phase 3 (xem 6.2c). |
| **Arch-3** | Dùng chính xác 4 tên Curated Views từ `001` | **DONE** | `[DOCKER_DEV_LIVE]` | `002_hardened_ro_role_and_grants.sql:34-39,114-119`; `bootstrap_rbac.py:11-16`; `verify_input.py:21-28` | Khớp 100% 4 Curated Views. |
| **Req-1** | `infra/docker-compose.yml` ghim `apache/superset:6.1.0`, `postgres:15-alpine`, `redis:7-alpine` + healthcheck | **DONE** *(lưu ý supply-chain)* | `[DOCKER_DEV_LIVE]` | `infra/docker-compose.yml:4-180`; `docker compose ps` (3/3 healthy) | Nạp `psycopg2-binary==2.9.10` runtime trong `superset-init` (xem 6.2a). |
| **Req-2** | `002_hardened_ro_role_and_grants.sql`: role `emlp_ro_bi`, timeout, `REVOKE` 4 bảng gốc, `GRANT SELECT` 4 views, `pg_proc` + `ALTER DEFAULT PRIVILEGES`, không leak password stdout | **DONE** | `[DOCKER_DEV_LIVE]` | `db/migrations/002_hardened_ro_role_and_grants.sql:21,167`; `tests/test_docker_dev_live.py:71-203` | Đã vá Blocker #1: chỉ trả boolean `ro_bi_password_loaded = t` & `ro_bi_password_cleared = t` (`PASSWORD_IN_STDOUT: False`). |
| **Req-3** | `infra/superset/superset_config.py` bản v3 (`DEBUG=False`, `PUBLIC_ROLE_LIKE=None`, 9 flags, `TALISMAN_CONFIG` giữ nguyên directive mặc định + `frame-ancestors`) | **DONE** | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` | `infra/superset/superset_config.py:10-189`; `tests/test_phase2_verifier.py:733-800`; `tests/test_docker_dev_live.py:209-288` | Xác thực cả `SUPERSET_FORCE_HTTPS=true`, `false`, `SameSite=None -> Secure=True`, và `superset shell`. |
| **Req-4** | `infra/superset/bootstrap_rbac.py` đúng thứ tự A -> B -> C -> D (`Public = 0`, `EMLP_EMBEDDED_GUEST = 14`) | **DONE** | `[DOCKER_DEV_LIVE]` | `infra/superset/bootstrap_rbac.py:67-210`; `tests/test_docker_dev_live.py:294-313` | Chạy lặp 2 lần idempotent, 0 quyền export/explore/samples/SQLLab. |
| **Req-5** | `backend/superset_adapter/client.py` (1 `requests.Session` + CSRF + Referer) + test live `table` Trang 2 (`offset=50`) | **DONE** | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` | `backend/superset_adapter/client.py:24-244`; `tests/test_docker_dev_live.py:319-406` | `global_order_monotonic=true`, `page1_page2_skus_disjoint=true`, `exact_revenue_match_vs_pg=true`. |
| **Req-6** | `backend/verifier/verify_input.py` + `pg_metadata.py`: non-blocking app timeout, TC02/TC03/TC07a, Contract 1 `v1.1.0` | **DONE** | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` | `backend/verifier/pg_metadata.py:156-227`; `backend/verifier/verify_input.py:48-149`; `tests/test_phase2_verifier.py:215-386` | Đã vá Blocker #2: `pool.shutdown(wait=False, cancel_futures=True)` + `logger.warning` khi `cancel()` lỗi (test 5s hung trả `< 1.0s`). |
| **Req-7** | `backend/verifier/pii_redactor.py` hợp nhất với `profiler.py` (63 mã tỉnh CCCD, SĐT di động & cố định, CMND ngữ cảnh, `regex_fast` + adapter `presidio`) | **PARTIAL** *(Presidio runtime chưa cài)* | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` | `backend/verifier/pii_redactor.py:12-305`; `backend/verifier/profiler.py:1-58`; `tests/test_phase2_verifier.py:47-167,389-420` | Đã vá Blocker #3: đóng hoàn toàn phân kỳ `profiler.py` vs `pii_redactor.py`. `presidio-analyzer` runtime chưa cài (xem 6.2d). |
| **Req-8** | `backend/decision_engine/layout_mapper.py` & `backend/api/wizard_routes.py` (`/profile`, `/intent`) | **DONE** | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` | `backend/decision_engine/layout_mapper.py:23-116`; `backend/api/wizard_routes.py:18-184` | Đủ 4 `layout_preset` lưới 12 cột, chặn client `tenant_id`, 422 thân thiện. |
| **Req-9** | Khung đo Baseline Tuần 2 (`docs/benchmarks/manual_baseline_w2.json` & `scripts/measure_manual_baseline_w2.py`) + Flowchart Mục 2 trong Report v3 PDF | **PARTIAL** *(chờ bấm giờ người thật)* | `[UNIT/MOCK]` | `docs/benchmarks/manual_baseline_w2.json`; `scripts/measure_manual_baseline_w2.py`; `scripts/build_report_v3_pdf.py` | Script bấm giờ PASS; `run_count: 0`; Flowchart vector Mục 2 PASS `test_report_v3_pdf.py` 3/3. |

### 6.2 Khai báo Minh bạch các Rủi ro Còn lại & Các Blocker Đã Đóng

1. **(a) Runtime `uv pip install psycopg2-binary==2.9.10` trong `superset-init` [OPEN — Kế hoạch Phase 3]:** Image gốc `apache/superset:6.1.0` không có sẵn `psycopg2`; để giữ `image: apache/superset:6.1.0` trực tiếp trong `infra/docker-compose.yml`, `superset-init` cài vào volume `/app/superset_home/pydeps`. Trước STG/PROD sẽ đóng gói `Dockerfile.superset` từ `apache/superset:6.1.0@sha256:16b50bbef6648912a79e3293d418fefa743ce555d36c5af6b85d859119ed7f88` với `--require-hashes`.
2. **(b) Phân kỳ `profiler.py` vs `pii_redactor.py` [CLOSED / DONE]:** Đã thêm `mod_profiler_pii -> depends_on -> mod_pii_redactor`, xóa regex cũ trong `profiler.py`, ủy quyền hoàn toàn sang `pii_redactor.py`, và hạ `mod_profiler_pii` xuống `2990 < 3000` tokens.
3. **(c) 5 node module Phase 0.5 cũ & 2 `test_case` node vượt `3500` tokens [OPEN — Kế hoạch Phase 3]:** `mod_guardrails_5gates` (`7506`), `mod_superset_compiler` (`5210`), `mod_webhook_drift` (`4935`), `mod_drift_ddl_contract` (`4519`), `mod_superset_embed_rls` (`3601`), `tc_cluster_verifier_pii` (`10682`), `tc_cluster_phase2_docker_live` (`6372`). Kế hoạch Phase 3: tách `guardrails.py` thành 3 module mảnh, tách `compiler.py`, tách `Step4EmbeddedView.tsx` ra node riêng, và chia nhỏ `test_case` nodes.
4. **(d) `PII_ENGINE=presidio` & `manual_baseline_w2.json` [OPEN — Chờ runtime/đo thật]:** Nhánh `presidio` mới kiểm bằng stub `[UNIT/MOCK]` (`presidio-analyzer` + spaCy chưa cài trong `.venv`); `manual_baseline_w2.json` có `run_count: 0` chờ Nhân và Châu bấm giờ thực tế trên Superset 6.1.0.
5. **(e) Lỗi `002` in mật khẩu ra stdout & `pg_metadata` blocking timeout & `tc_cluster_phase2_docker_live` `arch slice` [ALL 3 CLOSED / DONE]:** Đã vá dứt điểm và xác thực bằng regression test tự động (cả unit lẫn live Docker).

---

## 7. Kiểm tra Sạch Secret & Governance Cuối cùng trên Báo cáo Audit

- **Đường dẫn tệp xuất:** `docs/audit/EMLP-P05_Technical_Mapping_Audit_Phase_2.md`

````text
$ gitleaks dir docs/audit/EMLP-P05_Technical_Mapping_Audit_Phase_2.md --ignore-gitleaks-allow --redact --no-banner --no-color
12:14PM INF scanned ~176932 bytes (176.93 KB) in 98.3ms
12:14PM INF no leaks found
EXIT_CODE=0

$ python tools/arch_cli.py validate
[PASS] arch validate: 40 nodes, 39 tree_edges, 75 dependency_edges valid.
EXIT_CODE=0

$ python tools/arch_cli.py guard
[PASS] arch guard: no locked paths modified and all frozen contract hashes match.
EXIT_CODE=0

$ python tools/arch_cli.py verify
[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.
EXIT_CODE=0
````
