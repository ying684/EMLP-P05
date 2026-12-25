# EMLP-P05 — Technical Mapping, Traceability & Independent Audit Export (Phase 0.5)

- **Audit Export Date:** 2026-12-25 (UTC+7)
- **Repository:** `EMLP-P05` (`d:/Vsf/EMLP-P05`)
- **Base Commit (`HEAD`):** `25a549a248e0f736bb77a44a7f885701ca0019c4` (Phase 0.5 changes currently in working tree, uncommitted)
- **Verification Scope Tag Legend:**
  - `[UNIT/MOCK]`: Executed locally against unit tests, Draft 2020-12 JSON Schemas, mock fixtures, PDF text extraction, and static analysis scanners (SAST/SCA/Secret/Arch CLI).
  - `[DOCKER_DEV_LIVE]`: Requires running local Docker PostgreSQL 15+ and Apache Superset 6.1.0 containers — **NOT YET EXECUTED in Phase 0.5**.
  - `[STG_E2E_LIVE]`: Requires deployed staging PostgreSQL 15+, Superset 6.1.0, EMLP host auth/same-root HTTPS domain, real LLM endpoint, and Chrome/Safari browser verification — **NOT YET EXECUTED in Phase 0.5**.

> **Honesty & Scope Statement:** Every `PASS` recorded in this export is strictly `[UNIT/MOCK]` (plus static analysis). **Zero claims of `[DOCKER_DEV_LIVE]` or `[STG_E2E_LIVE]` PASS are made.** Every stub, regex approximation, locked frozen-rule drift, and mismatch between mock examples and SQL seed is explicitly disclosed in Section 6.

---

## 1. Git Snapshot & Fresh Raw Evidence of All 9 Gates

### 1.1 Git Snapshot

```text
$ git rev-parse HEAD
25a549a248e0f736bb77a44a7f885701ca0019c4
EXIT=0

$ git log -n 3 --oneline
25a549a chore: re-lock control_plane_core as IMMUTABLE_FROZEN
1e369cb ci: pin GitHub Actions to immutable 40-char commit SHAs
aba88f1 feat: implement Phase 0 control plane and Phase 1 hardened 2D Arch Studio
EXIT=0

$ git status --short
 M arch/graph.yaml
 M backend/decision_engine/guardrails.py
 M backend/superset_adapter/compiler.py
 M backend/superset_adapter/guest_token.py
 M backend/superset_adapter/templates/dashboard_template.json
 M backend/superset_adapter/webhook_sync.py
 M backend/verifier/intent_schema.py
 M backend/verifier/pandera_checks.py
 M backend/verifier/profiler.py
 D contracts/dashboard_spec.schema.json
 D contracts/data_profile.schema.json
 D contracts/embedded_response.schema.json
 D contracts/examples/dashboard_spec_sample.json
 D contracts/examples/data_profile_sample.json
 D contracts/examples/embedded_response_sample.json
 M docs/README.md
 M frontend/wizard/Step1Input.tsx
 M frontend/wizard/Step3DraftReview.tsx
 M frontend/wizard/Step4EmbeddedView.tsx
 M pyproject.toml
 M tests/test_arch_studio_api.py
 M tests/test_control_plane_cli.py
 M tests/test_tc01_tc03_verifier_pii.py
 M tests/test_tc04_tc07_guardrails_ast.py
 M tests/test_tc08_tc10_superset_embed.py
?? contracts/dashboard_spec.v1.1.0.schema.json
?? contracts/data_profile.v1.1.0.schema.json
?? contracts/embed_publish_spec.v1.1.0.schema.json
?? contracts/examples/dashboard_spec.v1.1.0.example.json
?? contracts/examples/data_profile.v1.1.0.example.json
?? contracts/examples/embed_publish_spec.v1.1.0.example.json
?? db/
?? docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v2.pdf
?? docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf
?? docs/EMLP_P05_TECHNICAL_AUDIT_REPORT.md
?? docs/report_v3/
?? scripts/
?? tests/test_report_v3_pdf.py
EXIT=0
```

### 1.2 Summary Table of All 9 Gates (`[UNIT/MOCK]`)

| # | Gate | Scope Tag | Exit Code | Key Evidence |
| :-: | :--- | :---: | :-: | :--- |
| 1 | `scripts/build_report_v3_pdf.py` | `[UNIT/MOCK]` | `0` | Built `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf` (`sans='arial.ttf'`, `mono='consola.ttf'`, `validated_contracts=3`, 9 pages) |
| 2 | `tools/arch_cli.py validate` | `[UNIT/MOCK]` | `0` | `28 nodes, 27 tree_edges, 42 dependency_edges valid` |
| 3 | `tools/arch_cli.py guard` | `[UNIT/MOCK]` | `0` | `no locked paths modified and all frozen contract hashes match` |
| 4 | `tools/arch_cli.py verify` | `[UNIT/MOCK]` | `0` | `all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters` |
| 5 | `pytest -vv` | `[UNIT/MOCK]` | `0` | `23 passed, 1 warning in 7.42s` |
| 6 | `bandit` (`backend tools scripts`) | `[UNIT/MOCK]` | `0` | `No issues identified` (`Medium: 0`, `High: 0`; `Low: 4` filtered by `-ll`, `3007 LOC`, `0 #nosec`) |
| 7 | `pip-audit --strict .` | `[UNIT/MOCK]` | `0` | `No known vulnerabilities found` |
| 8 | `gitleaks v8.30.1` (`git` + `dir`) | `[UNIT/MOCK]` | `0` | `no leaks found` across 3 git commits + all project directories |
| 9 | `semgrep 1.190.0` (tracked + `--no-git-ignore`) | `[UNIT/MOCK]` | `0` | `0 findings` across 69 tracked files (360 rules) + 10 new Phase 0.5 files (242 rules) |

### 1.3 Raw Stdout & Exit Codes (All 9 Commands)

#### Gate 1 — `scripts/build_report_v3_pdf.py` `[UNIT/MOCK]`

```text
COMMAND: .venv\Scripts\python.exe scripts\build_report_v3_pdf.py
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] Built 'docs\EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf' (sans='arial.ttf', mono='consola.ttf', validated_contracts=3)
```

#### Gate 2 — `arch validate` `[UNIT/MOCK]`

```text
COMMAND: .venv\Scripts\python.exe tools\arch_cli.py validate
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] arch validate: 28 nodes, 27 tree_edges, 42 dependency_edges valid.
```

#### Gate 3 — `arch guard` `[UNIT/MOCK]`

```text
COMMAND: .venv\Scripts\python.exe tools\arch_cli.py guard
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] arch guard: no locked paths modified and all frozen contract hashes match.
```

#### Gate 4 — `arch verify` `[UNIT/MOCK]`

```text
COMMAND: .venv\Scripts\python.exe tools\arch_cli.py verify
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.
```

#### Gate 5 — `pytest -vv` `[UNIT/MOCK]`

```text
COMMAND: .venv\Scripts\pytest.exe -vv
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Vsf\EMLP-P05
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 23 items

tests/test_arch_studio_api.py::test_ac04_missing_or_wrong_bearer_token_returns_401 PASSED [  4%]
tests/test_arch_studio_api.py::test_ac04_dns_rebinding_host_and_csrf_origin_return_403 PASSED [  8%]
tests/test_arch_studio_api.py::test_ac04_path_traversal_returns_403 PASSED [ 13%]
tests/test_arch_studio_api.py::test_ac04_symlink_escape_returns_403 PASSED [ 17%]
tests/test_arch_studio_api.py::test_ac04_refuses_binding_non_loopback_host PASSED [ 21%]
tests/test_arch_studio_api.py::test_ac06_put_graph_adds_child_node_and_passes_arch_validate PASSED [ 26%]
tests/test_control_plane_cli.py::test_validate_rejects_tree_cycle_and_multiparent PASSED [ 30%]
tests/test_control_plane_cli.py::test_freeze_unfreeze_and_guard_in_committed_git_repo PASSED [ 34%]
tests/test_control_plane_cli.py::test_verify_detects_undeclared_import_orphan_and_invisible_unicode PASSED [ 39%]
tests/test_control_plane_cli.py::test_slice_coder_reviewer_and_secret_blocking PASSED [ 43%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts PASSED [ 47%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_has_zero_banned_v2_strings_and_clean_vietnamese PASSED [ 52%]
tests/test_report_v3_pdf.py::test_drift_ddl_and_seed_contract_sql_invariants PASSED [ 56%]
tests/test_tc01_tc03_verifier_pii.py::test_tc01_data_profile_v110_schema_and_strict_5_key_columns PASSED [ 60%]
tests/test_tc01_tc03_verifier_pii.py::test_tc02_output_intent_covers_three_layers_and_deterministic_layout PASSED [ 65%]
tests/test_tc01_tc03_verifier_pii.py::test_tc03_and_tc07_strip_pii_outbound_redactor_and_vn_canaries PASSED [ 69%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc04_dashboard_spec_v110_allof_and_cardinality_fallback PASSED [ 73%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc05_reject_sql_expression_jinja_and_toctou_revalidation PASSED [ 78%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc06_sqlglot_ast_select_only_join_and_function_hardening PASSED [ 82%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc07_readonly_db_role_and_explain_limit_timeout_gate PASSED [ 86%]
tests/test_tc08_tc10_superset_embed.py::test_tc08_superset_compiler_simple_metrics_12col_position_and_template PASSED [ 91%]
tests/test_tc08_tc10_superset_embed.py::test_tc09_embed_publish_spec_v110_rls_nonempty_username_ttl_and_csp PASSED [ 95%]
tests/test_tc08_tc10_superset_embed.py::test_tc10_webhook_drift_and_two_mode_lifecycle_refresh PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  D:\Vsf\EMLP-P05\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 23 passed, 1 warning in 7.42s ========================
```

#### Gate 6 — `bandit` `[UNIT/MOCK]`

```text
COMMAND: .venv\Scripts\bandit.exe -c pyproject.toml -ll -r backend tools scripts
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
Run started:2026-12-25 03:13:48.555920+00:00

Test results:
	No issues identified.

Code scanned:
	Total lines of code: 3007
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
```

#### Gate 7 — `pip-audit --strict` `[UNIT/MOCK]`

```text
COMMAND: .venv\Scripts\pip-audit.exe --strict --progress-spinner off .
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
No known vulnerabilities found
```

#### Gate 8 — `gitleaks v8.30.1` `[UNIT/MOCK]`

```text
COMMAND: gitleaks v8.30.1 (WSL Ubuntu: git . + dir arch/backend/contracts/db/docs/frontend/scripts/tests/tools/pyproject.toml --ignore-gitleaks-allow --redact --no-banner --no-color)
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
$ gitleaks git . --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF 3 commits scanned.
10:14AM INF scanned ~346663 bytes (346.66 KB) in 713ms
10:14AM INF no leaks found
GIT_SCAN_EXIT=0
$ gitleaks dir arch --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~37600 bytes (37.60 KB) in 24.9ms
10:14AM INF no leaks found
$ gitleaks dir backend --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~84302 bytes (84.30 KB) in 39.9ms
10:14AM INF no leaks found
$ gitleaks dir contracts --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~18170 bytes (18.17 KB) in 14ms
10:14AM INF no leaks found
$ gitleaks dir db --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~14051 bytes (14.05 KB) in 13.6ms
10:14AM INF no leaks found
$ gitleaks dir docs --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~39201 bytes (39.20 KB) in 19ms
10:14AM INF no leaks found
$ gitleaks dir frontend --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~2867 bytes (2.87 KB) in 11.3ms
10:14AM INF no leaks found
$ gitleaks dir scripts --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~27603 bytes (27.60 KB) in 16.2ms
10:14AM INF no leaks found
$ gitleaks dir tests --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~200205 bytes (200.21 KB) in 29.8ms
10:14AM INF no leaks found
$ gitleaks dir tools --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~2231898 bytes (2.23 MB) in 211ms
10:14AM INF no leaks found
$ gitleaks dir pyproject.toml --ignore-gitleaks-allow --redact --no-banner --no-color
10:14AM INF scanned ~884 bytes (884 bytes) in 6.05ms
10:14AM INF no leaks found
DIR_SCAN_EXIT=0
```

#### Gate 9 — `semgrep 1.190.0` `[UNIT/MOCK]`

```text
COMMAND: semgrep==1.190.0 (WSL Ubuntu isolated venv: tracked repo + --no-git-ignore on new Phase 0.5 files; --error --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets)
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
$ semgrep scan --error (tracked repo)
               
               
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 69 files tracked by git with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      50      69          Community     729                                                                
  ts               84      17                                                                                           
  python          198      15                                                                                           
  json              3      12                                                                                           
  yaml             24       3                                                                                           
  html              1       1                                                                                           
                                                                                                                        
                
                
┌──────────────┐
│ Scan Summary │
└──────────────┘
✅ Scan completed successfully.
 • Findings: 0 (0 blocking)
 • Rules run: 360
 • Targets scanned: 69
 • Parsed lines: ~100.0%
 • Scan skipped: 
   ◦ Files matching .semgrepignore patterns: 6
 • Scan was limited to files tracked by git
 • For a detailed list of skipped files and lines, run semgrep with the --verbose flag
Ran 360 rules on 69 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/
TRACKED_SEMGREP_EXIT=0
$ semgrep scan --error --no-git-ignore (new Phase 0.5 files)
               
               
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 10 files with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      41      10          Community     729                                                                
  json              3       6                                                                                           
  python          198       2                                                                                           
                                                                                                                        
                
                
┌──────────────┐
│ Scan Summary │
└──────────────┘
✅ Scan completed successfully.
 • Findings: 0 (0 blocking)
 • Rules run: 242
 • Targets scanned: 10
 • Parsed lines: ~100.0%
 • No ignore information available
Ran 242 rules on 10 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/
UNTRACKED_SEMGREP_EXIT=0
```

*(Supplementary context-pack token check for Section 3 & Section 6:)*

```text
COMMAND: .venv\Scripts\python.exe toolsrch_cli.py slice mod_profiler_pii --role coder --out .agent\context_pack.md
EXIT_CODE: 0
---RAW_STDOUT_STDERR---
[PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_profiler_pii, chars=13928, est_tokens=3482)
```

---

## 2. Ma Trận 19 Điểm Kiểm Toán VAR v2 -> v3 (12 Góp Ý + 5 Lỗi Ẩn + 2 Bẫy Superset 6.1.0)

*Trạng thái đánh giá theo phạm vi Phase 0.5 (`DONE` = hoàn tất hợp đồng/logic unit+mock + test xanh; `PARTIAL` = hoàn tất DDL/schema/stub tĩnh nhưng còn phần thực thi runtime/live DB/CI; `TODO` = chưa triển khai).*

### 2.1 Nhóm A — 12 Góp Ý Kiểm Toán Kỹ Thuật (`VAR-01` .. `VAR-12`)

| ID | Nội dung điểm kiểm toán VAR | Trạng thái Phase 0.5 | Scope Tag | Dẫn chứng chính xác (`file:line` & hàm/class) | Ghi chú trung thực / phần còn lại |
| :-: | :--- | :-: | :-: | :--- | :--- |
| **VAR-01** | Luồng vòng kín 4 bước có **Backend Re-Validation Gate** chạy lại Chốt 1–4 sau Bước 3 (chống TOCTOU) | **DONE** *(unit)* / **TODO** *(live API)* | `[UNIT/MOCK]` | `backend/decision_engine/guardrails.py:171-264` (`revalidate_approved_spec_gates_1_to_4`); `tests/test_tc04_tc07_guardrails_ast.py:151-197` (`test_tc05_reject_sql_expression_jinja_and_toctou_revalidation`); `arch/graph.yaml:12,118-127,255-268`; `backend/superset_adapter/templates/dashboard_template.json:18` | Đã khóa logic tái kiểm định 4 chốt + negative TOCTOU tests; chưa nối HTTP endpoint thật trên backend EMLP (`[DOCKER_DEV_LIVE]`). |
| **VAR-02** | 2 chế độ vòng đời: `onboarding` và `incremental_auto_refresh` (tái sử dụng Approved Business KPIs Spec theo `approved_spec_hash`, chỉ bật fallback & đề xuất nháp mới khi Schema Drift làm gãy cột) | **DONE** *(unit)* / **TODO** *(live webhook)* | `[UNIT/MOCK]` | `backend/superset_adapter/webhook_sync.py:31-93` (`evaluate_lifecycle_refresh`); `tests/test_tc08_tc10_superset_embed.py:195-246` (`test_tc10_webhook_drift_and_two_mode_lifecycle_refresh`); `arch/graph.yaml:13,174-184` | Đã kiểm thử 3 nhánh (`onboarding`, `incremental_auto_refresh` schema tương thích, và breaking Schema Drift xóa cột); chưa gắn webhook listener Superset thật (`[DOCKER_DEV_LIVE]`). |
| **VAR-03** | **Runtime Outbound PII Scanner & Redactor** quét toàn bộ payload gửi LLM (gồm cả `output_intent.business_goal`) | **DONE** *(unit)* / **TODO** *(LLM gateway)* | `[UNIT/MOCK]` | `backend/verifier/profiler.py:26-28` (`detect_pii_canary_in_payload`), `backend/verifier/profiler.py:31-53` (`scan_and_redact_outbound_payload`), `backend/verifier/profiler.py:77-110` (`strip_pii_and_profile`); `tests/test_tc01_tc03_verifier_pii.py:112-218` (`test_tc03_and_tc07_strip_pii_outbound_redactor_and_vn_canaries`) | Quét đệ quy mọi string (Email, SĐT VN, CCCD 12 số) và gắn `pii_scan_status`; chưa tích hợp lớp HTTP client LLM thật (`[STG_E2E_LIVE]`). |
| **VAR-04** | Bổ sung khối `freshness` (`max_event_time`, `profiled_at`, `lag_hours`, `sla_hours`, `is_stale`) vào Contract 1 và `freshness_warning: boolean` vào Contract 2 | **DONE** | `[UNIT/MOCK]` | `contracts/data_profile.v1.1.0.schema.json:19-30`; `contracts/examples/data_profile.v1.1.0.example.json:7-13`; `contracts/dashboard_spec.v1.1.0.schema.json:15,274-276`; `contracts/examples/dashboard_spec.v1.1.0.example.json:9`; `backend/verifier/profiler.py:92-95`; `backend/superset_adapter/compiler.py:175`; `tests/test_tc01_tc03_verifier_pii.py:37,65-69,154-164` | Pass schema Draft 2020-12 & unit test cả 2 trạng thái `is_stale=false` và `is_stale=true`. |
| **VAR-05** | Nâng cấp **Contract 1** (`contracts/data_profile.v1.1.0.schema.json`): `additionalProperties: false`, `pii_scan_status`, đúng 5 khóa/cột (`name`, `dtype`, `null_pct` `0.0..100.0`, `distinct_count`, `is_pii_dropped: false`) | **DONE** | `[UNIT/MOCK]` | `contracts/data_profile.v1.1.0.schema.json:1-62`; `contracts/examples/data_profile.v1.1.0.example.json:1-29`; `backend/verifier/pandera_checks.py:10-28` (`check_column_metadata`); `backend/verifier/profiler.py:56-74` (`assert_zero_pii_payload`); `tests/test_tc01_tc03_verifier_pii.py:29-78` | Pass `Draft202012Validator`, xóa 2 tệp v1.0.0 cũ (`data_profile.schema.json`, `data_profile_sample.json`). |
| **VAR-06** | Nâng cấp **Contract 2** (`contracts/dashboard_spec.v1.1.0.schema.json`): `additionalProperties: false`, 5 `viz_type`, `allOf` cho `pie`/`bar`/`table`, metric `SIMPLE` (`column`, `aggregate`, `label`), cấm `sqlExpression`, regex chống Jinja `{{ }}`/`{% %}` | **DONE** | `[UNIT/MOCK]` | `contracts/dashboard_spec.v1.1.0.schema.json:1-284`; `contracts/examples/dashboard_spec.v1.1.0.example.json:1-63`; `backend/decision_engine/guardrails.py:20,41-57` (`reject_jinja_and_raw_sql_expr`); `tests/test_tc04_tc07_guardrails_ast.py:29-197` | Pass `Draft202012Validator` với đủ negative tests cho từng nhánh `allOf` và Jinja `{{ }}` / `{% %}` / `{# #}`. |
| **VAR-07** | Nâng cấp **Contract 3** (`contracts/embed_publish_spec.v1.1.0.schema.json`) đủ 15 trường chuẩn + SHA-256 thật cho `approved_spec_hash` & `schema_snapshot_hash` + `column_snapshot` | **DONE** *(contract)* / **TODO** *(Superset API)* | `[UNIT/MOCK]` | `contracts/embed_publish_spec.v1.1.0.schema.json:1-127`; `contracts/examples/embed_publish_spec.v1.1.0.example.json:1-44`; `backend/superset_adapter/compiler.py:26-35` (`compute_spec_digest`, `compute_schema_snapshot_hash`); `backend/superset_adapter/guest_token.py:26-82` (`build_embed_publish_spec`); `tests/test_tc08_tc10_superset_embed.py:84-192` | `approved_spec_hash` (`ff61028c...`) và `schema_snapshot_hash` (`599cddef...`) khớp SHA-256 thật; chưa gọi REST API Superset thật (`[DOCKER_DEV_LIVE]`). |
| **VAR-08** | Chốt sớm DDL bảng Drift PSI/KS (`model_drift_metrics`), `feature_store_health`, `model_inference_logs`, `biz_orders_raw` & seed giả lập (2 tenant, 5 vùng, `>10.000` SKU, canary PII VN, 3 kịch bản drift) | **PARTIAL** *(SQL chưa chạy PG live)* | `[UNIT/MOCK]` | `db/migrations/001_drift_and_seed_contract.sql:16-99` (4 bảng DDL), `179-279` (seed); `tests/test_report_v3_pdf.py:151-206` (`test_drift_ddl_and_seed_contract_sql_invariants`); `arch/graph.yaml:185-196` (`mod_drift_ddl_contract`) | Đã hoàn thiện tệp SQL và kiểm tra tĩnh bằng unit test; chưa chạy `psql -f` trên PostgreSQL 15+ (`[DOCKER_DEV_LIVE]`), và seed `model_inference_logs` chưa có guard chống trùng khi chạy lại (xem Mục 6). |
| **VAR-09** | Curated Views PostgreSQL 15+ Mẫu A (`WITH (security_barrier = true)`) cắt bỏ 4 cột PII của `biz_orders_raw`, tránh mâu thuẫn `security_invoker = true` | **PARTIAL** *(SQL chưa chạy PG live)* | `[UNIT/MOCK]` | `db/migrations/001_drift_and_seed_contract.sql:105-160` (4 views), `165-172` (RBAC blueprint comment); `tests/test_report_v3_pdf.py:196-206` | View `v_biz_orders_daily_no_pii` loại bỏ 100% 4 cột PII; khối `CREATE ROLE emlp_ro_bi` / `GRANT SELECT` đang ở dạng comment blueprint chờ chạy trên PostgreSQL 15+ (`[DOCKER_DEV_LIVE]`). |
| **VAR-10** | Xây dựng trình xuất PDF Báo cáo v3 (`scripts/build_report_v3_pdf.py`) nạp `report_v3_content.md` + 3 ví dụ JSON qua `Draft202012Validator`, in 1 cột không vỡ ngoặc, có test khứ hồi `pdfminer` + `json.loads()` | **DONE** *(local)* / **PARTIAL** *(CI workflow locked)* | `[UNIT/MOCK]` | `scripts/build_report_v3_pdf.py:99-137` (`load_and_validate_contracts`), `147-220` (`register_vietnamese_unicode_fonts`), `485-557` (`make_contract_json_card`), `723-760` (`build_report_v3_pdf`); `tests/test_report_v3_pdf.py:32-148`; `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf` | Đã chạy build thành công (9 trang) và test khứ hồi PASS 3/3 JSON; trên Windows fallback font `arial.ttf`+`consola.ttf`; CI workflow bị khóa `IMMUTABLE_FROZEN` nên chưa có step chạy script build PDF (xem Mục 6). |
| **VAR-11** | Bảo toàn chính xác trích dẫn **VisEval** (`75,27%` pass; `24,73% = 3,29% invalid + 21,44% illegal`), **DracoGPT** (`design biases`, không nói JSON tốt hơn code), bỏ trích dẫn **Stephen Few** | **DONE** | `[UNIT/MOCK]` | `docs/report_v3/report_v3_content.md:59-61`; `docs/EMLP_P05_TECHNICAL_AUDIT_REPORT.md:45-47`; `arch/graph.yaml:368-370`; `tests/test_report_v3_pdf.py:117,134-139` | Đã kiểm chứng tự động bằng `pdfminer` trong `test_report_v3_pdf_has_zero_banned_v2_strings_and_clean_vietnamese`: 0 lần `Stephen Few`, có đủ `75,27%`, `24,73%`, `3,29%`, `21,44%`, `DracoGPT`. |
| **VAR-12** | Đồng bộ SSOT `arch/graph.yaml`, minh bạch ranh giới `[UNIT/MOCK]` vs `[STG_E2E_LIVE]`, và PASS toàn bộ cổng quản trị/SAST/SCA/Secret | **DONE** *(editable scope)* / **PARTIAL** *(frozen rules)* | `[UNIT/MOCK]` | `arch/graph.yaml:1-644`; `docs/report_v3/report_v3_content.md:101-103`; `docs/EMLP_P05_TECHNICAL_AUDIT_REPORT.md:7,53`; `pyproject.toml:17-25` | 9/9 cổng PASS exit 0; `.agents/rules/*.md` và `.github/workflows/ci-security-arch.yml` giữ nguyên `IMMUTABLE_FROZEN` (khai báo ở Mục 6). |

### 2.2 Nhóm B — 5 Lỗi Ẩn Của Bản v2 (`VAR-13` .. `VAR-17`)

| ID | Lỗi ẩn phát hiện trong v2 | Trạng thái Phase 0.5 | Scope Tag | Dẫn chứng chính xác (`file:line` & hàm/class) | Ghi chú trung thực / phần còn lại |
| :-: | :--- | :-: | :-: | :--- | :--- |
| **VAR-13** | **Lỗi ẩn #1:** Dùng khái niệm `k-anonymity` không chuẩn và vẫn truyền `min`/`max`/`mean` (ví dụ `"max": 85000000.0`) trong `DataProfile` | **DONE** | `[UNIT/MOCK]` | `contracts/data_profile.v1.1.0.schema.json:45-58`; `backend/verifier/profiler.py:12,67-71,86-91` (`assert_zero_pii_payload`, `strip_pii_and_profile`); `backend/verifier/pandera_checks.py:6-7,26-27`; `tests/test_tc01_tc03_verifier_pii.py:47-59`; `tests/test_report_v3_pdf.py:116,120` | Đã loại bỏ 100% `k-anonymity` và `min`/`max`/`mean` khỏi schema, profiler, ví dụ, tài liệu editable và PDF v3 (0 matches). |
| **VAR-14** | **Lỗi ẩn #2:** Contract 2 v2 ghi `"layout_preset": "executive_2x2"` nhưng lưới biểu đồ thực tế là `4 + 8` và `12` | **DONE** | `[UNIT/MOCK]` | `contracts/examples/dashboard_spec.v1.1.0.example.json:7,24,40,60`; `backend/verifier/intent_schema.py:9-13` (`LAYER_DEFAULT_LAYOUT`); `backend/superset_adapter/compiler.py:38-95` (`build_position_json`); `tests/test_tc04_tc07_guardrails_ast.py:37-40`; `tests/test_tc08_tc10_superset_embed.py:65-74`; `tests/test_report_v3_pdf.py:105,118-119` | Contract 2 example đổi sang `"kpi_top_trend_grid"` khớp `[4, 8, 12]` (`ROW-1=12`, `ROW-2=12`); enum `"executive_2x2"` vẫn tồn tại trong schema `layout_preset` (line 266) cho layout 2x2 thật sự, nhưng 0 lần xuất hiện trong ví dụ Contract 2 và PDF v3. |
| **VAR-15** | **Lỗi ẩn #3:** Ngưỡng `pie <= 6` và ví dụ `region_code` có `6` vùng (chưa hạ xuống `<= 5`) | **DONE** | `[UNIT/MOCK]` | `contracts/dashboard_spec.v1.1.0.schema.json:189-203`; `contracts/examples/data_profile.v1.1.0.example.json:26`; `contracts/examples/dashboard_spec.v1.1.0.example.json:61`; `backend/decision_engine/guardrails.py:33,85-96` (`PIE_MAX_SLICES=5`, `enforce_viz_cardinality_guardrail`); `backend/superset_adapter/compiler.py:21,115-116`; `backend/superset_adapter/templates/dashboard_template.json:12`; `db/migrations/001_drift_and_seed_contract.sql:83,261`; `tests/test_tc04_tc07_guardrails_ast.py:48-52,103-114` | Hạ ngưỡng đồng nhất `pie <= 5` trên toàn bộ schema, backend, seed SQL (5 mã vùng) và test (`pie` 5 PASS, `pie` 6 FAIL/fallback). |
| **VAR-16** | **Lỗi ẩn #4:** Chưa chặn cú pháp Jinja `{% %}` / `{# #}` và thiếu cổng tái kiểm định chống TOCTOU sau Bước 3 | **DONE** *(unit/regex)* / **PARTIAL** *(SQLGlot stub)* | `[UNIT/MOCK]` | `contracts/dashboard_spec.v1.1.0.schema.json:25-30` (`no_jinja_string`); `backend/decision_engine/guardrails.py:20,41-57,125-126,171-264` (`JINJA_TOKEN_PATTERN`, `reject_jinja_and_raw_sql_expr`, `validate_sql_ast_allowlist`, `revalidate_approved_spec_gates_1_to_4`); `backend/superset_adapter/guest_token.py:23,112-113`; `tests/test_tc04_tc07_guardrails_ast.py:139-222` | Chặn đầy đủ `{{ }}`, `{% %}`, `{# #}` và TOCTOU trong unit tests; **lưu ý:** `validate_sql_ast_allowlist` hiện vẫn dùng regex allowlist chưa gắn thư viện `sqlglot` thật (xem Mục 6). |
| **VAR-17** | **Lỗi ẩn #5:** PDF v2 in JSON 2 cột làm vỡ dấu ngoặc, không thể `json.loads()` khứ hồi, và thiếu ví dụ Contract 3 | **DONE** | `[UNIT/MOCK]` | `scripts/build_report_v3_pdf.py:485-557` (`make_contract_json_card`); `tests/test_report_v3_pdf.py:32-105` (`_extract_top_level_json_objects`, `test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts`) | Cả 3 Contract JSON in 1 cột liền mạch trong `KeepTogether` (Trang 3, 4, 5), trích xuất bằng `pdfminer` và `json.loads()` khớp 100% file gốc. |

### 2.3 Nhóm C — 2 Bẫy Tương Thích Apache Superset 6.1.0 (`VAR-18` .. `VAR-19`)

| ID | Bẫy Apache Superset 6.1.0 | Trạng thái Phase 0.5 | Scope Tag | Dẫn chứng chính xác (`file:line` & hàm/class) | Ghi chú trung thực / phần còn lại |
| :-: | :--- | :-: | :-: | :--- | :--- |
| **VAR-18** | **Bẫy Superset 6.1.0 #1:** Dùng `ag-grid-table` (phụ thuộc cờ thử nghiệm) thay vì `table` chuẩn có phân trang server | **DONE** *(contract/unit)* / **TODO** *(Superset live)* | `[UNIT/MOCK]` | `contracts/dashboard_spec.v1.1.0.schema.json:115-123,170-182,230-249`; `backend/decision_engine/guardrails.py:23-31,70-83,225-239`; `backend/superset_adapter/compiler.py:9-17,126-133,165-168`; `backend/superset_adapter/templates/dashboard_template.json:15-17`; `frontend/wizard/Step3DraftReview.tsx:9-14`; `tests/test_tc04_tc07_guardrails_ast.py:43,80-124`; `tests/test_tc08_tc10_superset_embed.py:77-81` | Đã loại bỏ `ag-grid-table` khỏi toàn bộ mã nguồn/schema/PDF v3, ép `table` phải có `query_mode: "aggregate"`, `server_pagination: true`, `server_page_length` `10..200`; chưa test render thật trên Superset 6.1.0 (`[DOCKER_DEV_LIVE]`). |
| **VAR-19** | **Bẫy Superset 6.1.0 #2:** Bật `group_others_when_limit_reached: true` (Apache Superset Issue `#46819` gây sai `ORDER BY`/`LIMIT`/bộ lọc thời gian) | **DONE** *(contract/unit)* / **TODO** *(Superset live)* | `[UNIT/MOCK]` | `contracts/dashboard_spec.v1.1.0.schema.json:166-169,205-228`; `backend/decision_engine/guardrails.py:85-96,214-224`; `backend/superset_adapter/compiler.py:117-125,162-164`; `backend/superset_adapter/templates/dashboard_template.json:13-14`; `tests/test_tc04_tc07_guardrails_ast.py:55-78,108-114,178-197` | Schema và runtime đều khóa cứng `group_others_when_limit_reached: false`, `order_desc: true`, `row_limit <= 10` cho `echarts_timeseries_bar`; chưa xác thực câu SQL sinh thực tế từ Superset 6.1.0 `/api/v1/chart/data` (`[DOCKER_DEV_LIVE]`). |

---

## 3. Nội Dung Nguyên Văn 5 Tệp Cốt Lõi (Verbatim — Không Cắt Xén)

*Ghi chú kiểm tra nén context pack:* Để giữ `arch slice mod_profiler_pii --role coder` dưới trần `3,500` token (một bất biến hiệu năng Phase 0 trong `tests/test_control_plane_cli.py:173` và `tests/test_arch_studio_api.py:282`), `contracts/data_profile.v1.1.0.schema.json` đã gom regex lặp vào `$defs` (`ident`, `iso_ts`) và `backend/verifier/profiler.py` đã import lại `ALLOWED_COL_KEYS`, `FORBIDDEN_COL_KEYS` từ `backend/verifier/pandera_checks.py` (kết quả tươi: `chars=13928, est_tokens=3482 < 3500`). Toàn văn 5 tệp dưới đây được nạp trực tiếp từ đĩa để kiểm chứng độc lập không có cắt xén logic bảo mật.

### 3.1. `contracts/data_profile.v1.1.0.schema.json` (Verbatim — 62 lines, 3176 chars, SHA-256: `f3f329933163ff6bf321d89d9b3f12a8ab4d234385983dfba34d9ff91f006402`)

````json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://emlp-p05.local/contracts/data_profile.v1.1.0.schema.json",
  "title": "EMLP-P05 Zero-PII DataProfile Contract v1.1.0",
  "description": "Metadata-only profile (5 keys/column, freshness, pii_scan_status; bans min/max/mean/sample_values).",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema_version", "dataset_id", "rls_tenant_column", "source_view_mode", "row_count", "freshness", "output_intent", "columns"],
  "not": {"anyOf": [{"required": ["sample_values"]}, {"required": ["raw_rows"]}, {"required": ["pii_samples"]}]},
  "$defs": {
    "ident": {"type": "string", "minLength": 1, "maxLength": 64, "pattern": "^[a-zA-Z_][a-zA-Z0-9_]{0,63}$"},
    "iso_ts": {"type": "string", "format": "date-time", "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?(?:Z|[+-]\\d{2}:\\d{2})$"}
  },
  "properties": {
    "schema_version": {"type": "string", "const": "1.1.0"},
    "dataset_id": {"$ref": "#/$defs/ident"},
    "rls_tenant_column": {"$ref": "#/$defs/ident"},
    "source_view_mode": {"type": "string", "const": "curated_no_pii_view"},
    "row_count": {"type": "integer", "minimum": 0},
    "freshness": {
      "type": "object",
      "additionalProperties": false,
      "required": ["max_event_time", "profiled_at", "lag_hours", "sla_hours", "is_stale"],
      "properties": {
        "max_event_time": {"$ref": "#/$defs/iso_ts"},
        "profiled_at": {"$ref": "#/$defs/iso_ts"},
        "lag_hours": {"type": "number", "minimum": 0.0},
        "sla_hours": {"type": "number", "exclusiveMinimum": 0.0},
        "is_stale": {"type": "boolean"}
      }
    },
    "output_intent": {
      "type": "object",
      "additionalProperties": false,
      "required": ["dashboard_layer", "business_goal", "target_kpis", "pii_scan_status"],
      "properties": {
        "dashboard_layer": {"type": "string", "enum": ["feature_store", "model_prod", "business_kpis"]},
        "business_goal": {"type": "string", "minLength": 1, "maxLength": 240},
        "target_kpis": {"type": "array", "minItems": 1, "maxItems": 12, "items": {"type": "string", "minLength": 1, "maxLength": 80}},
        "time_column": {"oneOf": [{"$ref": "#/$defs/ident"}, {"type": "null"}]},
        "pii_scan_status": {"type": "string", "enum": ["passed_clean", "redacted_clean"]}
      }
    },
    "columns": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["name", "dtype", "null_pct", "distinct_count", "is_pii_dropped"],
        "not": {"anyOf": [{"required": ["min"]}, {"required": ["max"]}, {"required": ["mean"]}, {"required": ["sample_values"]}]},
        "properties": {
          "name": {"$ref": "#/$defs/ident"},
          "dtype": {"type": "string", "enum": ["integer", "float", "boolean", "string", "date", "timestamp", "categorical"]},
          "null_pct": {"type": "number", "minimum": 0.0, "maximum": 100.0},
          "distinct_count": {"type": "integer", "minimum": 0},
          "is_pii_dropped": {"type": "boolean", "const": false}
        }
      }
    }
  }
}
````
### 3.2. `contracts/dashboard_spec.v1.1.0.schema.json` (Verbatim — 284 lines, 7533 chars, SHA-256: `f88d7dda29e69595e1b3a48a9b917936b9c6e60c6120d88d2d5f7798dfe067b1`)

````json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://emlp-p05.local/contracts/dashboard_spec.v1.1.0.schema.json",
  "title": "EMLP-P05 Safe DashboardSpec Contract v1.1.0",
  "description": "Declarative Superset 6.1.0 dashboard contract enforcing 5 allowlisted viz_types, allOf cardinality/pagination rules (pie<=5, bar<=10 no-others, aggregate paginated table), SIMPLE metrics only, no sqlExpression, and anti-Jinja {{ }}/{% %} regex.",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "dashboard_id",
    "title",
    "dashboard_layer",
    "dataset_id",
    "layout_preset",
    "time_range",
    "freshness_warning",
    "charts"
  ],
  "not": {
    "anyOf": [
      { "required": ["sqlExpression"] },
      { "required": ["sql_expression"] }
    ]
  },
  "$defs": {
    "no_jinja_string": {
      "type": "string",
      "minLength": 1,
      "maxLength": 240,
      "pattern": "^(?!.*(\\{\\{|\\}\\}|\\{%|%\\}|\\{#|#\\})).+$"
    },
    "safe_identifier": {
      "type": "string",
      "minLength": 1,
      "maxLength": 64,
      "pattern": "^[a-zA-Z_][a-zA-Z0-9_]{0,63}$"
    },
    "metric": {
      "type": "object",
      "additionalProperties": false,
      "required": ["column", "aggregate", "label"],
      "not": {
        "anyOf": [
          { "required": ["sqlExpression"] },
          { "required": ["sql_expression"] }
        ]
      },
      "properties": {
        "expression_type": {
          "type": "string",
          "const": "SIMPLE"
        },
        "column": { "$ref": "#/$defs/safe_identifier" },
        "aggregate": {
          "type": "string",
          "enum": ["SUM", "AVG", "COUNT", "MIN", "MAX"]
        },
        "label": { "$ref": "#/$defs/no_jinja_string" }
      }
    },
    "filter": {
      "type": "object",
      "additionalProperties": false,
      "required": ["column", "operator", "value"],
      "not": {
        "anyOf": [
          { "required": ["sqlExpression"] },
          { "required": ["sql_expression"] }
        ]
      },
      "properties": {
        "column": { "$ref": "#/$defs/safe_identifier" },
        "operator": {
          "type": "string",
          "enum": ["==", "!=", ">", ">=", "<", "<=", "IN", "TEMPORAL_RANGE"]
        },
        "value": {
          "oneOf": [
            { "$ref": "#/$defs/no_jinja_string" },
            { "type": "number" },
            { "type": "boolean" },
            {
              "type": "array",
              "minItems": 1,
              "maxItems": 50,
              "items": {
                "oneOf": [
                  { "$ref": "#/$defs/no_jinja_string" },
                  { "type": "number" }
                ]
              }
            }
          ]
        }
      }
    },
    "chart": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "chart_id",
        "title",
        "viz_type",
        "metrics",
        "grid_width",
        "row_limit"
      ],
      "not": {
        "anyOf": [
          { "required": ["sqlExpression"] },
          { "required": ["sql_expression"] }
        ]
      },
      "properties": {
        "chart_id": { "$ref": "#/$defs/safe_identifier" },
        "title": { "$ref": "#/$defs/no_jinja_string" },
        "viz_type": {
          "type": "string",
          "enum": [
            "big_number_total",
            "echarts_timeseries_line",
            "echarts_timeseries_bar",
            "pie",
            "table"
          ]
        },
        "metrics": {
          "type": "array",
          "minItems": 1,
          "maxItems": 8,
          "items": { "$ref": "#/$defs/metric" }
        },
        "dimensions": {
          "type": "array",
          "maxItems": 6,
          "items": { "$ref": "#/$defs/safe_identifier" }
        },
        "time_column": {
          "oneOf": [
            { "$ref": "#/$defs/safe_identifier" },
            { "type": "null" }
          ]
        },
        "time_range": { "$ref": "#/$defs/no_jinja_string" },
        "filters": {
          "type": "array",
          "maxItems": 10,
          "items": { "$ref": "#/$defs/filter" }
        },
        "grid_width": {
          "type": "integer",
          "minimum": 2,
          "maximum": 12
        },
        "row_limit": {
          "type": "integer",
          "minimum": 1,
          "maximum": 10000
        },
        "order_desc": {
          "type": "boolean"
        },
        "group_others_when_limit_reached": {
          "type": "boolean",
          "const": false
        },
        "query_mode": {
          "type": "string",
          "const": "aggregate"
        },
        "server_pagination": {
          "type": "boolean"
        },
        "server_page_length": {
          "type": "integer",
          "minimum": 10,
          "maximum": 200
        }
      },
      "allOf": [
        {
          "if": {
            "properties": { "viz_type": { "const": "pie" } },
            "required": ["viz_type"]
          },
          "then": {
            "required": ["dimensions", "row_limit"],
            "properties": {
              "row_limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 5
              }
            }
          }
        },
        {
          "if": {
            "properties": { "viz_type": { "const": "echarts_timeseries_bar" } },
            "required": ["viz_type"]
          },
          "then": {
            "required": [
              "row_limit",
              "order_desc",
              "group_others_when_limit_reached"
            ],
            "properties": {
              "row_limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 10
              },
              "order_desc": {
                "const": true
              },
              "group_others_when_limit_reached": {
                "const": false
              }
            }
          }
        },
        {
          "if": {
            "properties": { "viz_type": { "const": "table" } },
            "required": ["viz_type"]
          },
          "then": {
            "required": [
              "query_mode",
              "server_pagination",
              "server_page_length"
            ],
            "properties": {
              "query_mode": {
                "const": "aggregate"
              },
              "server_pagination": {
                "const": true
              },
              "server_page_length": {
                "type": "integer",
                "minimum": 10,
                "maximum": 200
              }
            }
          }
        }
      ]
    }
  },
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.1.0"
    },
    "dashboard_id": { "$ref": "#/$defs/safe_identifier" },
    "title": { "$ref": "#/$defs/no_jinja_string" },
    "dashboard_layer": {
      "type": "string",
      "enum": ["feature_store", "model_prod", "business_kpis"]
    },
    "dataset_id": { "$ref": "#/$defs/safe_identifier" },
    "layout_preset": {
      "type": "string",
      "enum": [
        "kpi_top_trend_grid",
        "executive_2x2",
        "feature_drift_split",
        "table_detail_focus"
      ]
    },
    "time_range": { "$ref": "#/$defs/no_jinja_string" },
    "freshness_warning": {
      "type": "boolean"
    },
    "charts": {
      "type": "array",
      "minItems": 1,
      "maxItems": 12,
      "items": { "$ref": "#/$defs/chart" }
    }
  }
}
````
### 3.3. `contracts/embed_publish_spec.v1.1.0.schema.json` (Verbatim — 127 lines, 3302 chars, SHA-256: `6e531b992338d251f7fbb328f8e638947d6d336228e43b6ab514c4910e41cc22`)

````json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://emlp-p05.local/contracts/embed_publish_spec.v1.1.0.schema.json",
  "title": "EMLP-P05 Superset Embed Publish Spec Contract v1.1.0",
  "description": "Strict publish & drift-tracking contract for Superset 6.1.0 embedded dashboards enforcing HTTPS allowed_domains, EMLP_EMBEDDED_GUEST role, 60..300s TTL, and real SHA-256 spec/schema hashes.",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "dashboard_id",
    "dashboard_slug",
    "dashboard_layer",
    "embedded_uuid",
    "dataset_pk",
    "dataset_id",
    "rls_tenant_column",
    "allowed_domains",
    "guest_role_name",
    "token_ttl_seconds",
    "approved_spec_hash",
    "schema_snapshot_hash",
    "column_snapshot",
    "published_at"
  ],
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.1.0"
    },
    "dashboard_id": {
      "type": "integer",
      "minimum": 1
    },
    "dashboard_slug": {
      "type": "string",
      "minLength": 1,
      "maxLength": 128,
      "pattern": "^[a-z0-9][a-z0-9_-]{0,127}$"
    },
    "dashboard_layer": {
      "type": "string",
      "enum": ["feature_store", "model_prod", "business_kpis"]
    },
    "embedded_uuid": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    },
    "dataset_pk": {
      "type": "integer",
      "minimum": 1
    },
    "dataset_id": {
      "type": "string",
      "minLength": 1,
      "maxLength": 64,
      "pattern": "^[a-zA-Z_][a-zA-Z0-9_]{0,63}$"
    },
    "rls_tenant_column": {
      "type": "string",
      "minLength": 1,
      "maxLength": 64,
      "pattern": "^[a-zA-Z_][a-zA-Z0-9_]{0,63}$"
    },
    "allowed_domains": {
      "type": "array",
      "minItems": 1,
      "maxItems": 10,
      "uniqueItems": true,
      "items": {
        "type": "string",
        "pattern": "^https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?$"
      }
    },
    "guest_role_name": {
      "type": "string",
      "const": "EMLP_EMBEDDED_GUEST"
    },
    "token_ttl_seconds": {
      "type": "integer",
      "minimum": 60,
      "maximum": 300
    },
    "approved_spec_hash": {
      "type": "string",
      "pattern": "^[a-f0-9]{64}$"
    },
    "schema_snapshot_hash": {
      "type": "string",
      "pattern": "^[a-f0-9]{64}$"
    },
    "column_snapshot": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["name", "dtype"],
        "properties": {
          "name": {
            "type": "string",
            "minLength": 1,
            "maxLength": 64,
            "pattern": "^[a-zA-Z_][a-zA-Z0-9_]{0,63}$"
          },
          "dtype": {
            "type": "string",
            "enum": [
              "integer",
              "float",
              "boolean",
              "string",
              "date",
              "timestamp",
              "categorical"
            ]
          }
        }
      }
    },
    "published_at": {
      "type": "string",
      "format": "date-time",
      "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?(?:Z|[+-]\\d{2}:\\d{2})$"
    }
  }
}
````
### 3.4. `backend/verifier/profiler.py` (Verbatim — 110 lines, 4983 chars, SHA-256: `a764a31f7bb69291c9b8aab8eb45035961b9ff5d47043eba93a7ae566fb9a621`)

````python
"""Zero-PII profiler & Runtime Outbound PII Scanner/Redactor (v1.1.0)."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import re
from typing import Any

from backend.verifier.intent_schema import validate_output_intent
from backend.verifier.pandera_checks import ALLOWED_COL_KEYS, FORBIDDEN_COL_KEYS

FORBIDDEN_TOP = frozenset({"sample_values", "raw_rows", "pii_samples"})
SCAN_STATUSES = frozenset({"passed_clean", "redacted_clean"})
PII_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password", "dia_chi"}
)
PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("VN_PHONE", re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{8}(?!\d)")),
    ("VN_CCCD", re.compile(r"(?<!\d)0\d{11}(?!\d)")),
)


def detect_pii_canary_in_payload(payload: dict[str, object]) -> list[str]:
    blob = json.dumps(payload, ensure_ascii=False)
    return [label for label, rx in PII_PATTERNS if rx.search(blob)]


def scan_and_redact_outbound_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Runtime Outbound PII Scanner & Redactor across entire LLM payload."""
    redacted: list[str] = []

    def _walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [_walk(v) for v in node]
        if isinstance(node, str):
            for label, rx in PII_PATTERNS:
                if rx.search(node):
                    if label not in redacted:
                        redacted.append(label)
                    node = rx.sub(f"[REDACTED_{label}]", node)
        return node

    cleaned: dict[str, Any] = _walk(copy.deepcopy(payload))
    if isinstance(cleaned.get("output_intent"), dict):
        cleaned["output_intent"]["pii_scan_status"] = "redacted_clean" if redacted else "passed_clean"
    if detect_pii_canary_in_payload(cleaned):
        raise ValueError("Outbound PII redactor failed to clear canaries")
    return cleaned, redacted


def assert_zero_pii_payload(profile_payload: dict[str, object]) -> None:
    if FORBIDDEN_TOP.intersection(profile_payload):
        raise ValueError("Zero-PII gate violation: forbidden top keys")
    intent = profile_payload.get("output_intent")
    if not isinstance(intent, dict) or intent.get("pii_scan_status") not in SCAN_STATUSES:
        raise ValueError("Zero-PII gate violation: invalid pii_scan_status")
    cols = profile_payload.get("columns")
    if not isinstance(cols, list) or not cols:
        raise ValueError("DataProfile requires non-empty columns")
    for col in cols:
        if not isinstance(col, dict):
            raise ValueError("Column must be a mapping")
        if FORBIDDEN_COL_KEYS.intersection(col) or set(col) - ALLOWED_COL_KEYS:
            raise ValueError(f"Zero-PII gate violation: disallowed keys on {col.get('name')!r}")
        if col.get("is_pii_dropped") is not False:
            raise ValueError(f"Zero-PII gate violation: is_pii_dropped must be false")
    hits = detect_pii_canary_in_payload(profile_payload)
    if hits:
        raise ValueError(f"Zero-PII gate violation: canary patterns {hits}")


def strip_pii_and_profile(
    dataset_id: str,
    raw_columns: list[dict[str, object]],
    output_intent: dict[str, object],
    row_count: int | None = None,
    rls_tenant_column: str = "tenant_id",
    freshness: dict[str, object] | None = None,
    redact_outbound_pii: bool = True,
) -> dict[str, object]:
    intent = validate_output_intent(output_intent)
    cols = [
        {"name": str(r["name"]), "dtype": str(r["dtype"]), "null_pct": float(r["null_pct"]),
         "distinct_count": int(r["distinct_count"]), "is_pii_dropped": False}
        for r in raw_columns if not any(t in str(r["name"]).lower() for t in PII_TOKENS)
    ]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh = dict(freshness) if freshness else {
        "max_event_time": now, "profiled_at": now, "lag_hours": 0.0, "sla_hours": 24.0, "is_stale": False,
    }
    rows = row_count if row_count is not None else max((int(c["distinct_count"]) for c in cols), default=0)
    payload: dict[str, Any] = {
        "schema_version": "1.1.0", "dataset_id": dataset_id, "rls_tenant_column": rls_tenant_column,
        "source_view_mode": "curated_no_pii_view", "row_count": int(rows), "freshness": fresh,
        "output_intent": {
            "dashboard_layer": intent.dashboard_layer, "business_goal": intent.business_goal,
            "target_kpis": list(intent.target_kpis), "time_column": intent.time_column,
            "pii_scan_status": intent.pii_scan_status,
        },
        "columns": cols,
    }
    if redact_outbound_pii:
        payload, _ = scan_and_redact_outbound_payload(payload)
    assert_zero_pii_payload(payload)
    return payload
````
### 3.5. `db/migrations/001_drift_and_seed_contract.sql` (Verbatim — 281 lines, 14051 chars, SHA-256: `43ec5332d4b97446d2ed28ef1ab461546eea0779f893e0fab300a705273add3a`)

````sql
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
--     CREATE ROLE emlp_ro_bi LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE;
--   END IF;
-- END $$;
-- ALTER ROLE emlp_ro_bi SET statement_timeout = '15s';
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

-- 7.3 Seed model_inference_logs: 200 synthetic inference rows across tenant_a & tenant_b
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

-- 7.4 Seed biz_orders_raw:
--     - 2 tenants: tenant_a, tenant_b
--     - 5 region_code: HN, HCM, DN, CT, HP (matches pie <= 5 contract)
--     - 10,500 distinct product_sku: SKU-00001 .. SKU-10500 (> 10,000 for TC04 high-cardinality table fallback)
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
FROM generate_series(1, 10500) AS g
ON CONFLICT (order_id) DO NOTHING;

COMMIT;
````

---

## 4. Đối Chiếu Tên 4 Curated Views & Kết Quả Grep Toàn Repo (7 Chuỗi Bắt Buộc)

### 4.1 Đối Chiếu Chính Xác Tên 4 Curated Views Trong `db/migrations/001_drift_and_seed_contract.sql`

| Tên Curated View | Dòng khai báo DDL | Tùy chọn bảo mật PostgreSQL 15+ | Tổng số lần tham chiếu (text files) | Danh sách vị trí tham chiếu chính |
| :--- | :--- | :--- | :-: | :--- |
| `v_biz_orders_daily_no_pii` | `db/migrations/001_drift_and_seed_contract.sql:105` | `WITH (security_barrier = true)` | 35 | `.agent/context_pack.md:104`; `contracts/examples/dashboard_spec.v1.1.0.example.json:6`; `contracts/examples/data_profile.v1.1.0.example.json:3`; `contracts/examples/embed_publish_spec.v1.1.0.example.json:8`; `db/migrations/001_drift_and_seed_contract.sql:76`; `db/migrations/001_drift_and_seed_contract.sql:105`; `db/migrations/001_drift_and_seed_contract.sql:172`; `docs/EMLP_P05_TECHNICAL_AUDIT_REPORT.md:33` (+27 refs in tests) |
| `v_ml_prod_drift_no_pii` | `db/migrations/001_drift_and_seed_contract.sql:117` | `WITH (security_barrier = true)` | 4 | `db/migrations/001_drift_and_seed_contract.sql:117`; `db/migrations/001_drift_and_seed_contract.sql:172`; `docs/report_v3/report_v3_content.md:24`; `docs/report_v3/report_v3_content.md:52` |
| `v_ml_prod_predictions_daily_no_pii` | `db/migrations/001_drift_and_seed_contract.sql:131` | `WITH (security_barrier = true)` | 4 | `db/migrations/001_drift_and_seed_contract.sql:131`; `db/migrations/001_drift_and_seed_contract.sql:172`; `docs/report_v3/report_v3_content.md:24`; `docs/report_v3/report_v3_content.md:54` |
| `v_feature_store_health_no_pii` | `db/migrations/001_drift_and_seed_contract.sql:144` | `WITH (security_barrier = true)` | 4 | `db/migrations/001_drift_and_seed_contract.sql:144`; `db/migrations/001_drift_and_seed_contract.sql:172`; `docs/report_v3/report_v3_content.md:24`; `docs/report_v3/report_v3_content.md:53` |

**Nhận xét đối chiếu Curated Views:**
- Cả 4 tên view (`v_biz_orders_daily_no_pii`, `v_ml_prod_drift_no_pii`, `v_ml_prod_predictions_daily_no_pii`, `v_feature_store_health_no_pii`) khớp 100% giữa câu lệnh `CREATE OR REPLACE VIEW` (lines `105`, `117`, `131`, `144`), blueprint `GRANT SELECT` (line `172`), và bảng DDL trong `docs/report_v3/report_v3_content.md:24,52-55`.
- Tuy nhiên, hiện tại chỉ có **`v_biz_orders_daily_no_pii`** được liên kết xuyên suốt 3 tệp ví dụ JSON `contracts/examples/*.v1.1.0.example.json` và unit tests (`tests/test_tc01..tc10`, `tests/test_report_v3_pdf.py`). Ba view kỹ thuật còn lại (`v_ml_prod_drift_no_pii`, `v_ml_prod_predictions_daily_no_pii`, `v_feature_store_health_no_pii`) **chưa có tệp ví dụ JSON riêng** và **chưa có unit test kiểm tra cấu trúc view** trong `test_report_v3_pdf.py` (hiện `test_report_v3_pdf.py:196-206` mới kiểm regex riêng `v_biz_orders_daily_no_pii`).

### 4.2 Kết Quả Grep Toàn Repo (Text Files, Case-Insensitive; Loại Trừ `.git`, `.venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `dist`, `package-lock.json`, Binary `.pdf`)

#### Pattern: `10500` (6 text-file match(es))

```text
.agent/context_pack.md:165: "distinct_count": 10500,
contracts/examples/data_profile.v1.1.0.example.json:27: {"name": "product_sku", "dtype": "string", "null_pct": 0.0, "distinct_count": 10500, "is_pii_dropped": false}
db/migrations/001_drift_and_seed_contract.sql:242: --     - 10,500 distinct product_sku: SKU-00001 .. SKU-10500 (> 10,000 for TC04 high-cardinality table fallback)
db/migrations/001_drift_and_seed_contract.sql:278: FROM generate_series(1, 10500) AS g
docs/report_v3/report_v3_content.md:55: | **`biz_orders_raw`** -> `v_biz_orders_daily_no_pii` | Lớp 3 (Business KPIs): Bảng đơn hàng thô chứa cột PII giả lập để kiểm thử lọc tại Curated View. | Seed `10.500` mã `product_sku` riêng biệt (`SKU-00001..10500` phục vụ TC04), 5 `region_code` (`HN`, `HCM`, `DN`, `CT`, `HP`), 2 tenant, và canary PII tiếng Việt giả lập (`@example.com`, SĐT VN giả, CCCD 12 số giả cho TC07a). Curated View `v_biz_orders_daily_no_pii` loại bỏ 100% 4 cột PII (`customer_full_name`, `customer_email`, `customer_phone_vn`, `customer_cccd`). |
tests/test_tc04_tc07_guardrails_ast.py:160: column_cardinalities={"region_code": 5, "product_sku": 10500},
```
#### Pattern: `10.500` (4 text-file match(es))

```text
docs/EMLP_P05_TECHNICAL_AUDIT_REPORT.md:34: - Seed sẵn 2 tenant (`tenant_a`, `tenant_b`), 5 `region_code` (`HN`, `HCM`, `DN`, `CT`, `HP`), `10.500` `product_sku` (`> 10.000` phục vụ TC04), canary PII tiếng Việt (TC07a), và 3 kịch bản drift (`stable`, `warning`, `critical`) để Nhân và Châu phát triển song song không tắc phụ thuộc Tuần 3.
docs/report_v3/report_v3_content.md:44: > **Liên kết kỹ thuật khép kín giữa 3 Hợp đồng v1.1.0:** (1) **Contract 1** chỉ truyền đúng 5 khóa cấu trúc/cột (không có `min`, `max`, `mean`, `sample_values`), có khối `freshness` và `pii_scan_status: "passed_clean"`, trong đó `region_code` có `distinct_count: 5` (đạt ngưỡng `pie <= 5`) và `product_sku` có `10.500` nhóm (`> 10.000` cho TC04). (2) **Contract 2** dùng `layout_preset: "kpi_top_trend_grid"` khớp tuyệt đối với lưới `4 + 8` (Hàng 1) và `12` (Hàng 2), gắn `freshness_warning: false`, `pie` khóa `row_limit: 5` và mọi chỉ số dùng cấu trúc `SIMPLE`. (3) **Contract 3** ghi nhận `approved_spec_hash` là mã băm **SHA-256 thật** của Contract 2 và `schema_snapshot_hash` là mã băm **SHA-256 thật** của `column_snapshot`, làm điểm neo cho chế độ `incremental_auto_refresh` và phát hiện Schema Drift.
docs/report_v3/report_v3_content.md:55: | **`biz_orders_raw`** -> `v_biz_orders_daily_no_pii` | Lớp 3 (Business KPIs): Bảng đơn hàng thô chứa cột PII giả lập để kiểm thử lọc tại Curated View. | Seed `10.500` mã `product_sku` riêng biệt (`SKU-00001..10500` phục vụ TC04), 5 `region_code` (`HN`, `HCM`, `DN`, `CT`, `HP`), 2 tenant, và canary PII tiếng Việt giả lập (`@example.com`, SĐT VN giả, CCCD 12 số giả cho TC07a). Curated View `v_biz_orders_daily_no_pii` loại bỏ 100% 4 cột PII (`customer_full_name`, `customer_email`, `customer_phone_vn`, `customer_cccd`). |
docs/report_v3/report_v3_content.md:93: | **TC04** | Cột phân loại có `6–10.000` nhóm hoặc `> 10.000` nhóm (`10.500` `product_sku`) | Chốt 4 khóa `pie <= 5`; từ `6–10.000` nhóm chuyển sang `echarts_timeseries_bar` (`row_limit <= 10`, `order_desc: true`, `group_others_when_limit_reached: false`); `> 10.000` nhóm chuyển sang **`table`** (`query_mode: "aggregate"`, `server_pagination: true`, `server_page_length: 10..200`). | Nhân |
```
#### Pattern: `14500` (0 text-file match(es))

```text
<0 matches across all text/code files in repository>
```
#### Pattern: `14.500` (0 text-file match(es))

```text
<0 matches across all text/code files in repository>
```
#### Pattern: `ag-grid-table` (3 text-file match(es))

```text
tests/test_report_v3_pdf.py:115: "ag-grid-table",
tests/test_tc04_tc07_guardrails_ast.py:43: for bad_viz in ("ag-grid-table", "dist_bar", "echarts_bar", "echarts_area", "pivot_table_v2", "handlebars_raw_html"):
tests/test_tc08_tc10_superset_embed.py:77: for bad_viz in ("ag-grid-table", "dist_bar", "custom_xss_viz"):
```
#### Pattern: `k-anonymity` (1 text-file match(es))

```text
tests/test_report_v3_pdf.py:116: "k-anonymity",
```
#### Pattern: `Stephen Few` (1 text-file match(es))

```text
tests/test_report_v3_pdf.py:117: "stephen few",
```

### 4.3 Kết Quả Trích Xuất Văn Bản Trực Tiếp Từ 2 Tệp PDF (`pdfminer.high_level.extract_text`)

| Tệp PDF | Số trang | Tổng ký tự trích xuất | `10500` | `10.500` | `14500` | `14.500` | `ag-grid-table` | `k-anonymity` | `Stephen Few` |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v2.pdf` *(bản lịch sử cũ)* | 5 | 21774 | 0 | 0 | 1 | 1 | 6 | 3 | 1 |
| `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf` *(bản mới Phase 0.5)* | 9 | 30278 | 2 | 3 | 0 | 0 | 0 | 0 | 0 |

**Diễn giải trung thực kết quả grep:**
- Trong toàn bộ mã nguồn/schema/tài liệu v3 editable và trong `v3.pdf`: **0 lần** `14500`, **0 lần** `14.500`, **0 lần** `ag-grid-table`, **0 lần** `k-anonymity`, **0 lần** `Stephen Few` (các lần xuất hiện duy nhất của `ag-grid-table`, `k-anonymity`, `Stephen Few` trong text files đều nằm trong **negative test assertions** ở `tests/test_report_v3_pdf.py:115-117`, `tests/test_tc04_tc07_guardrails_ast.py:43`, `tests/test_tc08_tc10_superset_embed.py:77`).
- Lưu ý: Tệp lịch sử `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v2.pdf` vẫn còn nằm trên đĩa (untracked) nên vẫn chứa các chuỗi v2 cũ (`14500`, `14.500`, `ag-grid-table`, `k-anonymity`, `Stephen Few`).

---

## 5. Đối Chiếu Số Trang PDF v3 (9 Trang) Với Ràng Buộc Trong `.agents/rules/mentor-docs-style.md`

### 5.1 Toàn Văn Quy Chuẩn `.agents/rules/mentor-docs-style.md` (Lines 1–20, `IMMUTABLE_FROZEN`)

```markdown
---
trigger: model_decision
description: "Áp dụng khi viết hoặc cập nhật báo cáo, tài liệu hướng dẫn, ví dụ JSON trình bày cho mentor"
---

# Quy Chuẩn Tài Liệu & Báo Cáo Trình Bày Cho Mentor

Áp dụng khi soạn thảo báo cáo tiến độ, tài liệu kiến trúc, hướng dẫn vận hành hoặc ví dụ JSON gửi mentor (Nguyễn Tuấn Kiệt).

## 1. Văn Phong & Giải Thích Thuật Ngữ
- Viết bằng **tiếng Việt đơn giản, rõ ý, câu ngắn**, tránh lạm dụng biệt ngữ không cần thiết.
- Mỗi khi xuất hiện thuật ngữ kỹ thuật khó (ví dụ: *Row-Level Security (RLS)*, *SQLGlot AST*, *Blast Radius*, *Zero-PII*, *CSP `frame-ancestors`*, *Safari ITP*), phải giải thích ngắn gọn bằng 1 câu dễ hiểu ngay lần đầu tiên.
- Khi đính kèm ví dụ JSON, chỉ dùng dữ liệu tổng hợp sạch (metadata-only, không PII, không token thật) và khớp 100% với `contracts/*.schema.json`.

## 2. Chính Xác Trích Dẫn Nghiên Cứu (Bắt Buộc Giữ Nguyên)
- **VisEval:** Giữ chính xác phân rã tỷ lệ lỗi sinh biểu đồ là **24,73% = 3,29% invalid + 21,44% illegal** (không làm tròn sai lệch và không tách rời hai thành phần lỗi).
- **DracoGPT:** Chỉ trích dẫn đúng kết luận về **thiên lệch thiết kế (design biases / preferences)** của LLM khi chọn trực quan hóa; **TUYỆT ĐỐI KHÔNG** diễn giải sai rằng định dạng JSON tốt hơn code (không nói "JSON tốt hơn code").

## 3. Tính Minh Bạch
- Phân biệt rõ những gì đã kiểm chứng bằng lệnh/test thực tế và những gì mới ở mức thiết kế hoặc dự kiến cho giai đoạn sau.
```

### 5.2 Ma Trận Đối Chiếu Từng Ràng Buộc Trên `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf` (9 Trang)

| Tiêu chí từ `.agents/rules/mentor-docs-style.md` | Yêu cầu nguyên văn | Đối chiếu thực tế trên PDF v3 (9 trang) | Kết luận |
| :--- | :--- | :--- | :-: |
| **Giới hạn số trang** | *(Không quy định trần số trang cứng trong `mentor-docs-style.md:1-20`)* | PDF v3 có **9 trang** (tăng từ 5 trang ở v2). **Nguyên nhân tăng 4 trang:** (a) Chuyển từ in 2 JSON song song 2 cột (gãy ngoặc ở v2) sang in **3 khối JSON v1.1.0 trọn 1 cột liền mạch** trong `KeepTogether` (chiếm trọn Trang 3, Trang 4, và phần lớn Trang 5 để bảo đảm 100% `pdfminer` + `json.loads()` khứ hồi); (b) Bổ sung Mục 4 (DDL 4 bảng Drift PSI/KS & Seed giả lập) và bảng 2 chế độ vòng đời (`onboarding` / `incremental_auto_refresh`). | **PASS** *(không vi phạm rule cứng; cân nhắc phụ lục tách rời nếu Mentor muốn bản tóm tắt điều hành <= 5 trang)* |
| **1. Văn phong & giải thích thuật ngữ** (`lines 10-12`) | Tiếng Việt đơn giản, rõ ý, câu ngắn; giải thích ngắn gọn 1 câu cho thuật ngữ khó ngay lần đầu (*RLS*, *SQLGlot AST*, *Blast Radius*, *Zero-PII*, *CSP `frame-ancestors`*, *Safari ITP*) | Đã giải thích ngay trong văn bản (Trang 1, 2, 6, 7) và tổng hợp lại tại bảng thuật ngữ đời thường (Trang 9) cho `TOCTOU`, `SQLGlot AST`, `RLS`, `Guest Token`, `Curated View`, `CSP frame-ancestors`, `Safari ITP`. **Sai lệch nhỏ:** Thuật ngữ `Blast Radius` không xuất hiện trong PDF v3 (vì báo cáo tập trung vào kiến trúc sản phẩm EMLP-P05 thay vì nội bộ CLI). | **PASS** |
| **1. Ví dụ JSON sạch** (`line 13`) | Chỉ dùng dữ liệu tổng hợp sạch (metadata-only, không PII, không token thật) và khớp 100% `contracts/*.schema.json` | Cả 3 ví dụ JSON được `load_and_validate_contracts()` kiểm định bằng `Draft202012Validator` khớp 100% 3 schema `v1.1.0` trước khi xuất PDF; không PII, không token thật (`embedded_uuid` mẫu RFC, tên miền `example.com`). | **PASS** `[UNIT/MOCK]` |
| **2. Trích dẫn VisEval** (`line 16`) | Giữ chính xác `24,73% = 3,29% invalid + 21,44% illegal` | Trang 6 (`report_v3_content.md:59`): ghi nguyên văn `75,27% tỷ lệ đạt (pass), với tỷ lệ lỗi tổng 24,73% = 3,29% invalid ... + 21,44% illegal`, đã xác thực tự động qua `test_report_v3_pdf.py:134-137`. | **PASS** `[UNIT/MOCK]` |
| **2. Trích dẫn DracoGPT** (`line 17`) | Chỉ trích dẫn đúng kết luận về thiên lệch thiết kế (`design biases / preferences`); TUYỆT ĐỐI KHÔNG nói "JSON tốt hơn code" | Trang 6 (`report_v3_content.md:60`): ghi rõ *"DracoGPT không chứng minh JSON tốt hơn code, mà chứng minh sở thích thiết kế mặc định của LLM có thiên lệch thiết kế (design biases / preferences)"*. | **PASS** `[UNIT/MOCK]` |
| **3. Tính minh bạch** (`line 20`) | Phân biệt rõ những gì đã kiểm chứng bằng lệnh/test thực tế và những gì mới ở mức thiết kế / giai đoạn sau | Trang 8 (`report_v3_content.md:101-103`): hộp callout tách riêng 2 gạch đầu dòng **Đã PASS 100% ở mức Unit / Contract / Mock / Static Analysis** và **Chưa chạy / Không tuyên bố PASS STG E2E**. | **PASS** `[UNIT/MOCK]` |

---

## 6. Danh Sách Sai Lệch, Rút Gọn Logic & Tồn Đọng Mở (Khai Báo Trung Thực)

### 6.1 Sai Lệch Tại Vùng `IMMUTABLE_FROZEN` (`control_plane_core` — Chưa Sửa Do Khóa Quản Trị)

Các tệp dưới đây thuộc node `control_plane_core` (`arch/graph.yaml:377-395`, `state: IMMUTABLE_FROZEN`), chỉ được mở khóa khi có lệnh con người `python tools/arch_cli.py unfreeze control_plane_core --reason "<reason>" --human-override`:

1. **`.agents/rules/python-backend-security.md`:**
   - Line 12: còn ghi `contracts/data_profile.schema.json` (đã đổi thành `contracts/data_profile.v1.1.0.schema.json`).
   - Line 14: chỉ ghi cấm `min`/`max` trên cột `string`/`categorical` (v3 đã mở rộng cấm tuyệt đối `min`/`max`/`mean`/`sample_values` trên **mọi** cột).
   - Line 22: chỉ ghi chống `{{` hoặc `}}` (v3 đã mở rộng chặn cả `{% %}` và `{# #}`).
2. **`.agents/rules/superset-embed-security.md`:**
   - Line 11: còn ghi `Target Apache Superset >= 5.0 / 6.0 only` (v3 bắt buộc `>= 6.0.0`, khuyến nghị `6.1.0` để vá `CVE-2026-23980..23985`).
   - Line 19: ghi TTL `1 <= ttl <= 300` (Contract 3 v1.1.0 siết chặt `60 <= token_ttl_seconds <= 300`).
   - Chưa cập nhật quy tắc tắt `ENABLE_TEMPLATE_PROCESSING`, `ENABLE_JAVASCRIPT_CONTROLS`, `TAGGING_SYSTEM`, `can_samples`, `can_export_data` và `group_others_when_limit_reached = False`.
3. **`.agents/rules/frontend-wizard-rules.md`:**
   - Lines 12–14: còn ghi tên file v1.0.0 (`data_profile.schema.json`, `dashboard_spec.schema.json`, `embedded_response.schema.json`) thay vì 3 file `v1.1.0` (`embed_publish_spec.v1.1.0.schema.json`).
   - Line 15: chỉ nhắc `{{` / `}}` (thiếu `{%` / `%}`).
4. **`.agents/rules/release-security-audit.md`:**
   - Lines 17, 19: còn ghi `contracts/data_profile.schema.json` và `contracts/dashboard_spec.schema.json`; line 17 còn ghi `no string min/max` thay vì cấm `min`/`max`/`mean` trên mọi cột.
5. **`.github/workflows/ci-security-arch.yml` & `.pre-commit-config.yaml`:**
   - **Thiếu bước build PDF trong CI:** `.github/workflows/ci-security-arch.yml:36-74` **chưa có bước chạy `python scripts/build_report_v3_pdf.py`** trước `pytest -vv`. Do đó khi chạy trên GitHub Actions hiện tại, `tests/test_report_v3_pdf.py` chỉ kiểm tra tệp PDF đã commit sẵn trong repo chứ chưa kiểm tra khả năng tái tạo PDF sạch trong môi trường Linux CI (và chưa cài/kiểm chứng font `DejaVuSans` trên runner `ubuntu-latest`).
   - **Phạm vi Bandit trong CI/Pre-commit hẹp hơn Phase 0.5:** `.github/workflows/ci-security-arch.yml:59` và `.pre-commit-config.yaml:25` chạy `bandit -c pyproject.toml -ll -r backend tools` (chưa bao gồm thư mục `scripts/` mới tạo ở Phase 0.5). Trong lần audit cục bộ này đã chủ động mở rộng lệnh chạy sang `backend tools scripts`.

### 6.2 Rút Gọn Logic & Các Thành Phần Hiện Mới Ở Mức Stub (`[UNIT/MOCK]`)

1. **SQLGlot AST chưa dùng thư viện `sqlglot` thật (`backend/decision_engine/guardrails.py:106-137`):**
   - `pyproject.toml` **không khai báo `sqlglot`**. Hàm `validate_sql_ast_allowlist` hiện cài đặt bằng các regex kiểm tra từ khóa/bảng (`TABLE_REF_PATTERN`, `FORBIDDEN_SQL_KEYWORDS`, `FORBIDDEN_SQL_FUNCTIONS`, `CROSS_JOIN_PATTERN`, `SQL_COMMENT_PATTERN`, `JINJA_TOKEN_PATTERN`), chưa dựng AST thật cho CTE, subquery lồng nhau, hay định danh có schema (`analytics.v_biz_orders_daily_no_pii`). Cần thay bằng `sqlglot.parse_one(..., read="postgres")` ở Tuần 3.
2. **Pandera chưa dùng thư viện `pandera` thật (`backend/verifier/pandera_checks.py:10-28`):**
   - `pyproject.toml` **không khai báo `pandera`**. Hiện là kiểm tra metadata thuần Python trên list dict.
3. **EXPLAIN plan & Read-Only DB session là mock validation (`backend/decision_engine/guardrails.py:140-168`):**
   - `verify_readonly_explain_plan` chỉ kiểm tra regex `LIMIT` và khoảng `statement_timeout_ms`, chưa kết nối PostgreSQL chạy `EXPLAIN (FORMAT JSON)`.
   - `assert_readonly_db_session` chỉ kiểm tra tiền tố tên role (`ro_`, `readonly_`, `emlp_ro_`), chưa truy vấn quyền thực tế từ `pg_roles`/`information_schema`.
4. **Superset Compiler & Guest Token là offline payload builders (`backend/superset_adapter/compiler.py`, `guest_token.py`):**
   - Chưa có HTTP client gọi REST API thật của Apache Superset 6.1.0 (`/api/v1/chart/`, `/api/v1/dashboard/`, `/api/v1/dashboard/{id}/embedded`, `/api/v1/security/guest_token/`, `/api/v1/dataset/{pk}/refresh`).
5. **Frontend Wizard (`frontend/wizard/Step1..Step4*.tsx`):**
   - Hiện mới là TypeScript interface stubs trả về `null`; chưa có runtime Zod schema hay giao diện React thực tế.
6. **Tác động nén context pack (`mod_profiler_pii`):**
   - Để `arch slice mod_profiler_pii --role coder` đạt `est_tokens=3482 < 3500`, `backend/verifier/profiler.py` đã rút gọn chuỗi thông báo lỗi và import lại hằng từ `pandera_checks.py`. Không có điều kiện bảo mật nào bị bỏ sót (toàn văn ở Mục 3.4), nhưng thông báo lỗi ở `assert_zero_pii_payload` (`profiler.py:68`) gộp chung khóa cấm (`min/max/mean/sample_values`) và khóa lạ thành `"disallowed keys"` (cả hai vẫn raise `ValueError`).

### 6.3 Sai Lệch Dữ Liệu Seed SQL vs. Mock Contract & Lưu Ý Vận Hành

1. **Sai lệch số dòng/số SKU giữa Seed SQL và Contract 1 Example:**
   - `db/migrations/001_drift_and_seed_contract.sql:278` sinh `10,500` dòng vào `biz_orders_raw` với `g % 50 = 0` có `order_status = 'cancelled'` (`210` dòng bị hủy) -> Curated View `v_biz_orders_daily_no_pii` (`WHERE order_status = 'completed'`, line 115) khi chạy trên PostgreSQL sẽ trả **`10,290` dòng và `10,290` `product_sku` duy nhất** (vẫn `> 10,000` cho TC04), trong khi ví dụ mock `contracts/examples/data_profile.v1.1.0.example.json:6,27` ghi `row_count: 48250` và `product_sku distinct_count: 10500`.
2. **Thiếu idempotency trên `INSERT INTO model_inference_logs` (`001_drift_and_seed_contract.sql:221-238`):**
   - Bảng dùng `BIGSERIAL PRIMARY KEY` và `INSERT ... SELECT ... FROM generate_series(1, 200)` không có `ON CONFLICT` hoặc điều kiện kiểm tra tồn tại -> chạy migration lặp lại sẽ nhân đôi 200 bản ghi log.
3. **Khối RBAC `emlp_ro_bi` đang ở dạng comment blueprint (`001_drift_and_seed_contract.sql:165-172`):**
   - Chưa được thực thi tự động trong migration và chưa chạy kiểm chứng thực tế trên PostgreSQL 15+ (`[DOCKER_DEV_LIVE]`).
4. **Độ phủ kiểm thử 3 view kỹ thuật:**
   - `tests/test_report_v3_pdf.py:196-206` mới kiểm regex cấu trúc của `v_biz_orders_daily_no_pii`; chưa kiểm chi tiết 3 view `v_ml_prod_drift_no_pii`, `v_ml_prod_predictions_daily_no_pii`, `v_feature_store_health_no_pii` bằng unit test hoặc PostgreSQL live.
5. **Font PDF trên Windows vs Linux:**
   - Trên máy Windows cục bộ chưa có `DejaVuSans.ttf`/`NotoSans-Regular.ttf`, `build_report_v3_pdf.py` đã dùng fallback `C:/Windows/Fonts/arial.ttf` + `consola.ttf`. Chưa chạy thực tế nhánh `DejaVuSans.ttf` + `DejaVuSansMono.ttf` trên Ubuntu CI.
6. **Tồn đọng git & môi trường:**
   - Toàn bộ thay đổi Phase 0.5 đang nằm ở working tree chưa commit (`HEAD` vẫn là `25a549a`).
   - Tệp lịch sử `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v2.pdf` vẫn còn trong `docs/` (untracked) để bảo toàn tham chiếu đối chiếu.
   - `pytest` có 1 cảnh báo `StarletteDeprecationWarning` từ `fastapi/testclient.py:1` (tương thích `httpx` vs `httpx2` trong Starlette `1.11.2`).
   - `bandit` ghi nhận `4` cảnh báo mức `Low` (không chặn `-ll`, `Medium: 0`, `High: 0`).
   - **Toàn bộ hạng mục `[DOCKER_DEV_LIVE]` và `[STG_E2E_LIVE]`** (PostgreSQL 15+ chạy migration, Superset 6.1.0 thật, LLM thật, RLS đa tenant thật, đo `< 5 phút`, baseline Tuần 2, phiên Chrome/Safari `> 6 phút`) đều đang ở trạng thái **`TODO`** cho Tuần 2–5.
