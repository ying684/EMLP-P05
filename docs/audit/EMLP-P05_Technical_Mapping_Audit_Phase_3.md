# EMLP-P05 — Technical Mapping, Traceability & Independent Audit Export (Phase 3: Week 3 — Post-Fix Final)

- **Audit Export Date:** 2026-12-25 (UTC+7)
- **Repository:** `EMLP-P05` (`d:/Vsf/EMLP-P05`)
- **Active Branch:** `dev` (zero direct edits/commits to `main`, zero `src/` directory)
- **Audited Commit (`HEAD`):** `6a91b8f177e77fae32ff4ef7b8c2b15bf7b46a9f` (bao gồm đầy đủ Phase 3 + bản vá 3 Blocker bảo mật, 2 Warning logic & tách 2 node token; CI run `51744351984` `conclusion=success`)
- **Phase 2 Base Commit:** `2d943d093e7e81e6d9c0a12a0d8cec273323ceec`
- **Giải thích thuật ngữ ngắn gọn (theo chuẩn trình bày mentor):**
  - **Zero-PII:** Chính sách tuyệt đối không gửi dữ liệu cá nhân định danh (email, số điện thoại, CCCD/CMND) hoặc dòng dữ liệu thô sang mô hình LLM hay báo cáo đầu ra.
  - **SQLGlot AST:** Cây cú pháp trừu tượng được phân tích bởi thư viện `sqlglot` giúp kiểm tra an toàn từng thành phần của câu lệnh SQL (chặn ghi/xóa, hàm nguy hiểm, bảng ngoài danh sách cho phép) trước khi chạm cơ sở dữ liệu.
  - **Row-Level Security (RLS):** Cơ chế lọc dữ liệu ở mức từng dòng theo `tenant_id` phía máy chủ để hai khách hàng khác nhau trên cùng một dashboard nhúng không thể nhìn thấy dữ liệu của nhau.
  - **TOCTOU (Time-of-Check to Time-of-Use):** Lỗ hổng xảy ra khi dữ liệu bị sửa đổi trong khoảng giữa bước kiểm tra nháp và bước thực thi thật; được khóa bằng cổng tái kiểm định bắt buộc phía backend (`revalidation_gate.py`).
  - **Blast Radius:** Phạm vi các module và bộ test bị ảnh hưởng trong bán kính 1–2 bước phụ thuộc trên đồ thị kiến trúc `arch/graph.yaml`.
  - **CSP `frame-ancestors` & Safari ITP:** Chính sách HTTP giới hạn trang web nào được phép nhúng iframe dashboard, và cơ chế chặn cookie bên thứ ba của trình duyệt Safari (yêu cầu cùng tên miền gốc HTTPS khi triển khai staging/production).
- **Verification Scope Tag Legend:**
  - `[UNIT/MOCK]`: Kiểm chứng cục bộ bằng unit test, JSON Schema Draft 2020-12, fixture giả lập, bộ kiểm tra kiến trúc (`arch`) và công cụ quét tĩnh/chuỗi cung ứng (`bandit`, `pip-audit`, `gitleaks`, `semgrep`) + GitHub Actions CI.
  - `[DOCKER_DEV_LIVE]`: Kiểm chứng trực tiếp trên Docker Compose cục bộ (`postgres:15-alpine`, `redis:7-alpine`, `apache/superset:6.1.0`) với thông tin xác thực tạm thời chỉ tồn tại trong bộ nhớ (không in hay lưu đĩa) và dọn sạch bằng `docker compose down -v --remove-orphans`.
  - `[STG_E2E_LIVE]`: Yêu cầu môi trường staging PostgreSQL 15+, Superset 6.1.0 cùng tên miền gốc HTTPS, gói Node/TypeScript `@superset-ui/embedded-sdk@0.4.0`, nhà cung cấp LLM thật và kiểm thử trình duyệt Chrome/Safari `> 6 phút` — **CHƯA THỰC THI trong Phase 3 Tuần 3** (dành cho Phase 4).

> **Zero-Trust Audit Statement:** Không có bất kỳ tệp mã nguồn, test hay lịch sử Git nào bị chỉnh sửa trong đợt xuất audit này. Toàn bộ raw stdout, exit code và kết quả Docker live bên dưới đều được chạy tươi trên commit `6a91b8f177e77fae32ff4ef7b8c2b15bf7b46a9f`, và toàn bộ 21 tệp mã nguồn/test ở các Mục 3–5 được dán nguyên văn từ đĩa (không rút gọn).

---

## 1. Git Snapshot & Diff các tệp nền tảng đã sửa (`[UNIT/MOCK]`)

````text
### git branch --show-current
dev
EXIT_CODE=0

### git rev-parse HEAD
6a91b8f177e77fae32ff4ef7b8c2b15bf7b46a9f
EXIT_CODE=0

### git log -n 2 --oneline
6a91b8f feat(phase-3): deep 5 guardrails (SQLGlot AST + EXPLAIN), anti-TOCTOU gate, drift PSI/KS job, Superset compiler, tech templates & guest token RLS
2d943d0 fix(pdf): verify Vietnamese glyph coverage before selecting monospace font on Linux CI
EXIT_CODE=0

### git status --short
?? docs/audit/EMLP-P05_Technical_Mapping_Audit_Phase_3.md
EXIT_CODE=0

### git diff pyproject.toml infra/superset/superset_config.py infra/docker-compose.yml (working tree vs HEAD)
(no unstaged diff against HEAD 6a91b8f)
EXIT_CODE=0

### git diff 2d943d093e7e81e6d9c0a12a0d8cec273323ceec..HEAD -- pyproject.toml infra/superset/superset_config.py infra/docker-compose.yml
diff --git a/infra/docker-compose.yml b/infra/docker-compose.yml
index a703f4e..695e398 100644
--- a/infra/docker-compose.yml
+++ b/infra/docker-compose.yml
@@ -57,6 +57,7 @@ services:
       PYTHONPATH: "/app/pythonpath:/app/superset_home/pydeps"
       SUPERSET_SECRET_KEY: "${SUPERSET_SECRET_KEY:?Set SUPERSET_SECRET_KEY in environment}"
       GUEST_TOKEN_JWT_SECRET: "${GUEST_TOKEN_JWT_SECRET:?Set GUEST_TOKEN_JWT_SECRET in environment}"
+      GUEST_TOKEN_JWT_AUDIENCE: "${GUEST_TOKEN_JWT_AUDIENCE:-emlp-p05-superset}"
       SUPERSET_FORCE_HTTPS: "${SUPERSET_FORCE_HTTPS:-false}"
       EMLP_APP_ORIGIN: "${EMLP_APP_ORIGIN:-https://app.emlp.example.com}"
       SUPERSET_META_DB_HOST: "postgres"
@@ -133,6 +134,7 @@ services:
       PYTHONPATH: "/app/pythonpath:/app/superset_home/pydeps"
       SUPERSET_SECRET_KEY: "${SUPERSET_SECRET_KEY:?Set SUPERSET_SECRET_KEY in environment}"
       GUEST_TOKEN_JWT_SECRET: "${GUEST_TOKEN_JWT_SECRET:?Set GUEST_TOKEN_JWT_SECRET in environment}"
+      GUEST_TOKEN_JWT_AUDIENCE: "${GUEST_TOKEN_JWT_AUDIENCE:-emlp-p05-superset}"
       SUPERSET_FORCE_HTTPS: "${SUPERSET_FORCE_HTTPS:-false}"
       EMLP_APP_ORIGIN: "${EMLP_APP_ORIGIN:-https://app.emlp.example.com}"
       SUPERSET_META_DB_HOST: "postgres"
diff --git a/infra/superset/superset_config.py b/infra/superset/superset_config.py
index bdf771b..cee10eb 100644
--- a/infra/superset/superset_config.py
+++ b/infra/superset/superset_config.py
@@ -73,6 +73,9 @@ FEATURE_FLAGS: dict[str, bool] = {
 GUEST_ROLE_NAME = "EMLP_EMBEDDED_GUEST"
 GUEST_TOKEN_JWT_EXP_SECONDS = 300
 GUEST_TOKEN_JWT_SECRET = _require_env("GUEST_TOKEN_JWT_SECRET")
+GUEST_TOKEN_JWT_AUDIENCE = (
+    os.environ.get("GUEST_TOKEN_JWT_AUDIENCE", "emlp-p05-superset").strip() or "emlp-p05-superset"
+)
 
 # ---------------------------------------------------------------------------
 # Proxy, Session Cookie, CSRF & Safe Local HTTP vs Production HTTPS Switch
diff --git a/pyproject.toml b/pyproject.toml
index 9e52e18..2effa33 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -15,6 +15,9 @@ dependencies = [
     "requests==2.34.2",
     "psycopg==3.3.11",
     "psycopg-binary==3.3.11",
+    "sqlglot==30.41.0",
+    "scipy==1.18.1",
+    "numpy==2.5.5",
 ]
 
 [project.optional-dependencies]
EXIT_CODE=0
````

---

## 2. Raw Stdout & Exit Code tươi của toàn bộ cổng kiểm tra

### 2.1 Architecture Control Plane (`validate`, `guard`, `verify`) (`[UNIT/MOCK]`)

````text
$ python tools/arch_cli.py validate
[PASS] arch validate: 69 nodes, 68 tree_edges, 169 dependency_edges valid.
EXIT_CODE=0

$ python tools/arch_cli.py guard
[PASS] arch guard: no locked paths modified and all frozen contract hashes match.
EXIT_CODE=0

$ python tools/arch_cli.py verify
[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.
EXIT_CODE=0
````

### 2.2 Context Slice Token Audit toàn bộ 69 node (`arch slice <node> --role coder`) (`[UNIT/MOCK]`)

````text
Total nodes in arch/graph.yaml: 69
Key token checks:
  - mod_gate2_sqlglot_ast     : exit=0, est_tokens=3195
  - mod_pii_redactor          : exit=0, est_tokens=2491 (< 3000 PASS; split from 3556)
  - mod_vn_pii_patterns       : exit=0, est_tokens=1530
  - mod_superset_api_client   : exit=0, est_tokens=2310 (< 2500 PASS; split from 3491)
  - mod_superset_http_session : exit=0, est_tokens=2104
  - mod_wizard_api            : exit=0, est_tokens=3467
  - mod_embed_api             : exit=0, est_tokens=2642
Nodes with est_tokens >= 3500 (1): mod_drift_ddl_contract(ACTIVE=4743)
Nodes with exit != 0 (1): control_plane_core(IMMUTABLE_FROZEN, exit=1)

Full 69-node raw output (`python tools/arch_cli.py slice <node> --role coder`):
01. root_e2e_output                    state=ACTIVE           exit=0 est_tokens=535   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=root_e2e_output, chars=2140, est_tokens=535)
02. cluster_nhan_verifier_wizard       state=ACTIVE           exit=0 est_tokens=376   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=cluster_nhan_verifier_wizard, chars=1501, est_tokens=376)
03. cluster_chau_superset_embed        state=ACTIVE           exit=0 est_tokens=387   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=cluster_chau_superset_embed, chars=1545, est_tokens=387)
04. cluster_contracts                  state=ACTIVE           exit=0 est_tokens=371   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=cluster_contracts, chars=1482, est_tokens=371)
05. cluster_security_gates             state=ACTIVE           exit=0 est_tokens=368   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=cluster_security_gates, chars=1472, est_tokens=368)
06. cluster_verification_tests         state=ACTIVE           exit=0 est_tokens=377   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=cluster_verification_tests, chars=1505, est_tokens=377)
07. cluster_governance_control         state=ACTIVE           exit=0 est_tokens=371   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=cluster_governance_control, chars=1484, est_tokens=371)
08. mod_profiler_pii                   state=ACTIVE           exit=0 est_tokens=3079  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_profiler_pii, chars=12316, est_tokens=3079)
09. mod_output_intent                  state=ACTIVE           exit=0 est_tokens=1351  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_output_intent, chars=5402, est_tokens=1351)
10. mod_guardrails_5gates              state=ACTIVE           exit=0 est_tokens=3238  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_guardrails_5gates, chars=12952, est_tokens=3238)
11. mod_wizard_draft_review            state=ACTIVE           exit=0 est_tokens=3468  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_wizard_draft_review, chars=13872, est_tokens=3468)
12. mod_superset_compiler              state=ACTIVE           exit=0 est_tokens=3350  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_compiler, chars=13397, est_tokens=3350)
13. mod_superset_embed_rls             state=ACTIVE           exit=0 est_tokens=2417  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_embed_rls, chars=9668, est_tokens=2417)
14. mod_webhook_drift                  state=ACTIVE           exit=0 est_tokens=2571  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_webhook_drift, chars=10281, est_tokens=2571)
15. mod_drift_ddl_contract             state=ACTIVE           exit=0 est_tokens=4743  [>=3500] | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_drift_ddl_contract, chars=18969, est_tokens=4743)
16. mod_pg_hardened_ro_grants          state=ACTIVE           exit=0 est_tokens=2675  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_pg_hardened_ro_grants, chars=10700, est_tokens=2675)
17. mod_infra_docker_stack             state=ACTIVE           exit=0 est_tokens=2186  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_infra_docker_stack, chars=8744, est_tokens=2186)
18. mod_superset_hardened_config       state=ACTIVE           exit=0 est_tokens=2706  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_hardened_config, chars=10822, est_tokens=2706)
19. mod_superset_rbac_bootstrap        state=ACTIVE           exit=0 est_tokens=3002  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_rbac_bootstrap, chars=12007, est_tokens=3002)
20. mod_superset_api_client            state=ACTIVE           exit=0 est_tokens=2310  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_api_client, chars=9240, est_tokens=2310)
21. mod_pii_redactor                   state=ACTIVE           exit=0 est_tokens=2491  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_pii_redactor, chars=9962, est_tokens=2491)
22. mod_pg_metadata_reader             state=ACTIVE           exit=0 est_tokens=2939  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_pg_metadata_reader, chars=11754, est_tokens=2939)
23. mod_verify_input                   state=ACTIVE           exit=0 est_tokens=3483  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_verify_input, chars=13932, est_tokens=3483)
24. mod_layout_mapper                  state=ACTIVE           exit=0 est_tokens=2121  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_layout_mapper, chars=8483, est_tokens=2121)
25. mod_wizard_api                     state=ACTIVE           exit=0 est_tokens=3467  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_wizard_api, chars=13865, est_tokens=3467)
26. mod_manual_baseline_w2             state=ACTIVE           exit=0 est_tokens=2422  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_manual_baseline_w2, chars=9685, est_tokens=2422)
27. contract_data_profile              state=ACTIVE           exit=0 est_tokens=1969  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=contract_data_profile, chars=7876, est_tokens=1969)
28. contract_dashboard_spec            state=ACTIVE           exit=0 est_tokens=3219  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=contract_dashboard_spec, chars=12876, est_tokens=3219)
29. contract_embedded_token            state=ACTIVE           exit=0 est_tokens=2030  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=contract_embedded_token, chars=8119, est_tokens=2030)
30. gate_zero_pii                      state=ACTIVE           exit=0 est_tokens=661   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=gate_zero_pii, chars=2641, est_tokens=661)
31. gate_sqlglot_ast                   state=ACTIVE           exit=0 est_tokens=631   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=gate_sqlglot_ast, chars=2521, est_tokens=631)
32. gate_readonly_db                   state=ACTIVE           exit=0 est_tokens=737   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=gate_readonly_db, chars=2948, est_tokens=737)
33. gate_rls_csp_embed                 state=ACTIVE           exit=0 est_tokens=555   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=gate_rls_csp_embed, chars=2218, est_tokens=555)
34. tc_cluster_verifier_pii            state=ACTIVE           exit=0 est_tokens=2695  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_cluster_verifier_pii, chars=10779, est_tokens=2695)
35. tc_cluster_guardrails_ast          state=ACTIVE           exit=0 est_tokens=3314  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_cluster_guardrails_ast, chars=13254, est_tokens=3314)
36. tc_cluster_superset_embed_drift    state=ACTIVE           exit=0 est_tokens=3235  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_cluster_superset_embed_drift, chars=12939, est_tokens=3235)
37. tc_cluster_report_v3_and_ddl       state=ACTIVE           exit=0 est_tokens=3161  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_cluster_report_v3_and_ddl, chars=12642, est_tokens=3161)
38. tc_cluster_phase2_docker_live      state=ACTIVE           exit=0 est_tokens=2346  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_cluster_phase2_docker_live, chars=9384, est_tokens=2346)
39. fb_mentor_w1                       state=ACTIVE           exit=0 est_tokens=384   | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=fb_mentor_w1, chars=1533, est_tokens=384)
40. control_plane_core                 state=IMMUTABLE_FROZEN exit=1 est_tokens=N/A   [EXIT!=0] | [FAIL] Role 'coder' requires node state ACTIVE; 'control_plane_core' is 'IMMUTABLE_FROZEN'.
41. mod_gate1_schema                   state=ACTIVE           exit=0 est_tokens=3463  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_gate1_schema, chars=13850, est_tokens=3463)
42. mod_gate2_sqlglot_ast              state=ACTIVE           exit=0 est_tokens=3195  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_gate2_sqlglot_ast, chars=12779, est_tokens=3195)
43. mod_gate3_explain                  state=ACTIVE           exit=0 est_tokens=2640  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_gate3_explain, chars=10558, est_tokens=2640)
44. mod_gate4_cardinality              state=ACTIVE           exit=0 est_tokens=2396  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_gate4_cardinality, chars=9584, est_tokens=2396)
45. mod_gate5_fallback                 state=ACTIVE           exit=0 est_tokens=2355  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_gate5_fallback, chars=9420, est_tokens=2355)
46. mod_revalidation_gate              state=ACTIVE           exit=0 est_tokens=2314  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_revalidation_gate, chars=9253, est_tokens=2314)
47. mod_drift_batch_job                state=ACTIVE           exit=0 est_tokens=2487  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_drift_batch_job, chars=9948, est_tokens=2487)
48. mod_superset_position_grid         state=ACTIVE           exit=0 est_tokens=1576  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_position_grid, chars=6303, est_tokens=1576)
49. mod_superset_chart_builder         state=ACTIVE           exit=0 est_tokens=3200  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_chart_builder, chars=12797, est_tokens=3200)
50. mod_superset_templates_feature_store state=ACTIVE           exit=0 est_tokens=2148  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_templates_feature_store, chars=8591, est_tokens=2148)
51. mod_superset_templates_model_prod  state=ACTIVE           exit=0 est_tokens=2511  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_templates_model_prod, chars=10042, est_tokens=2511)
52. mod_embed_api                      state=ACTIVE           exit=0 est_tokens=2642  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_embed_api, chars=10566, est_tokens=2642)
53. mod_wizard_step4_embed_ui          state=ACTIVE           exit=0 est_tokens=1872  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_wizard_step4_embed_ui, chars=7486, est_tokens=1872)
54. tc_phase2_pii_redactor             state=ACTIVE           exit=0 est_tokens=2291  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase2_pii_redactor, chars=9161, est_tokens=2291)
55. tc_phase2_verify_input             state=ACTIVE           exit=0 est_tokens=2835  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase2_verify_input, chars=11339, est_tokens=2835)
56. tc_phase2_wizard_layout            state=ACTIVE           exit=0 est_tokens=1926  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase2_wizard_layout, chars=7702, est_tokens=1926)
57. tc_phase2_superset_infra           state=ACTIVE           exit=0 est_tokens=2512  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase2_superset_infra, chars=10047, est_tokens=2512)
58. tc_live_phase2_superset            state=ACTIVE           exit=0 est_tokens=2134  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_live_phase2_superset, chars=8535, est_tokens=2134)
59. tc_live_phase2_verifier            state=ACTIVE           exit=0 est_tokens=2001  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_live_phase2_verifier, chars=8001, est_tokens=2001)
60. tc_phase3_guardrails_unit          state=ACTIVE           exit=0 est_tokens=3163  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase3_guardrails_unit, chars=12650, est_tokens=3163)
61. tc_phase3_drift_job_unit           state=ACTIVE           exit=0 est_tokens=1785  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase3_drift_job_unit, chars=7138, est_tokens=1785)
62. tc_phase3_compiler_embed_unit      state=ACTIVE           exit=0 est_tokens=3036  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase3_compiler_embed_unit, chars=12141, est_tokens=3036)
63. tc_live_phase3_guardrails          state=ACTIVE           exit=0 est_tokens=3384  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_live_phase3_guardrails, chars=13536, est_tokens=3384)
64. tc_live_phase3_compiler_rls        state=ACTIVE           exit=0 est_tokens=3322  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_live_phase3_compiler_rls, chars=13286, est_tokens=3322)
65. mod_superset_publish_spec          state=ACTIVE           exit=0 est_tokens=3078  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_publish_spec, chars=12311, est_tokens=3078)
66. mod_superset_publisher             state=ACTIVE           exit=0 est_tokens=1883  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_publisher, chars=7531, est_tokens=1883)
67. tc_phase3_wizard_approve           state=ACTIVE           exit=0 est_tokens=2102  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=tc_phase3_wizard_approve, chars=8405, est_tokens=2102)
68. mod_vn_pii_patterns                state=ACTIVE           exit=0 est_tokens=1530  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_vn_pii_patterns, chars=6118, est_tokens=1530)
69. mod_superset_http_session          state=ACTIVE           exit=0 est_tokens=2104  | [PASS] Wrote context pack to '.agent/context_pack.md' (role=coder, node=mod_superset_http_session, chars=8415, est_tokens=2104)
````

### 2.3 Offline CI Verification Suite (`pytest -vv`) (`[UNIT/MOCK]`)

````text
$ pytest -vv
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Vsf\EMLP-P05
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 81 items / 9 deselected / 72 selected

tests/test_arch_studio_api.py::test_ac04_missing_or_wrong_bearer_token_returns_401 PASSED [  1%]
tests/test_arch_studio_api.py::test_ac04_dns_rebinding_host_and_csrf_origin_return_403 PASSED [  2%]
tests/test_arch_studio_api.py::test_ac04_path_traversal_returns_403 PASSED [  4%]
tests/test_arch_studio_api.py::test_ac04_symlink_escape_returns_403 PASSED [  5%]
tests/test_arch_studio_api.py::test_ac04_refuses_binding_non_loopback_host PASSED [  6%]
tests/test_arch_studio_api.py::test_ac06_put_graph_adds_child_node_and_passes_arch_validate PASSED [  8%]
tests/test_control_plane_cli.py::test_validate_rejects_tree_cycle_and_multiparent PASSED [  9%]
tests/test_control_plane_cli.py::test_freeze_unfreeze_and_guard_in_committed_git_repo PASSED [ 11%]
tests/test_control_plane_cli.py::test_verify_detects_undeclared_import_orphan_and_invisible_unicode PASSED [ 12%]
tests/test_control_plane_cli.py::test_slice_coder_reviewer_and_secret_blocking PASSED [ 13%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_has_exact_63_vn_province_codes PASSED [ 15%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Contact canary.tenant_a@example.com for report-[REDACTED_EMAIL]-EMAIL] PASSED [ 16%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912345678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 18%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 19%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912.345.678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 20%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Mobile 0912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 22%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912 345 678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 23%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84-912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 25%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl +84 912-345-678 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 26%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Intl 84 987 654 321 revenue-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 27%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 024 3825 1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 29%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 028-3822-1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 30%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline +84 28 3822 1234 HCM-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 31%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Landline 84.24.3825.1234 HN-[REDACTED_VN_PHONE]-VN_PHONE] PASSED [ 33%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 079099001234 HCM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 34%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 001 098 004 321 HN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 36%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 048-095-123-456 DN-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 37%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[CCCD 096 090 112 233 CM-[REDACTED_VN_CCCD]-VN_CCCD] PASSED [ 38%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[So CMND: 123456789 khach hang-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 40%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_positive_detection_tc07a_tc07b[Chung minh nhan dan 123-456-789-[REDACTED_VN_CMND]-VN_CMND] PASSED [ 41%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Doanh thu thang 12 dat 850000000 VND va 84.900.000.000 VND] PASSED [ 43%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Muc tieu 450000000 dong cho 5 khu vuc HN HCM DN CT HP] PASSED [ 44%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Ma gia lap khong phai CCCD: 000099001234 va 099099001234 va 003123456789] PASSED [ 45%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Don hang ORD-000001 ORD-079099001234 va SKU-10506] PASSED [ 47%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Timestamp 2026-12-25T01:30:00Z va window 2026-12-24] PASSED [ 48%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_zero_false_positives[Model drift PSI=0.348 KS=0.294 p_value=0.0006 lag_hours=31.5] PASSED [ 50%]
tests/test_phase2_pii_redactor.py::test_pii_redactor_block_policy_and_presidio_adapter PASSED [ 51%]
tests/test_phase2_pii_redactor.py::test_profiler_delegates_to_unified_pii_redactor_63_province_and_landline PASSED [ 52%]
tests/test_phase2_superset_infra.py::test_superset_client_enforces_single_session_csrf_and_referer PASSED [ 54%]
tests/test_phase2_superset_infra.py::test_manual_baseline_w2_json_and_stopwatch_harness PASSED [ 55%]
tests/test_phase2_superset_infra.py::test_infra_compose_and_sql_002_static_invariants PASSED [ 56%]
tests/test_phase2_superset_infra.py::test_superset_config_https_default_vs_local_http_and_samesite PASSED [ 58%]
tests/test_phase2_verify_input.py::test_verify_input_tc02_empty_min_rows_all_null_bad_dtype_and_timeout PASSED [ 59%]
tests/test_phase2_verify_input.py::test_verify_input_non_blocking_timeout_on_hung_connect_and_cancel_warning PASSED [ 61%]
tests/test_phase2_verify_input.py::test_verify_input_tc03_freshness_and_contract_v110_output PASSED [ 62%]
tests/test_phase2_wizard_layout.py::test_layout_mapper_covers_all_four_presets_deterministically PASSED [ 63%]
tests/test_phase2_wizard_layout.py::test_wizard_routes_step1_and_step2_api PASSED [ 65%]
tests/test_phase3_compiler_embed.py::test_position_grid_v2_column_hierarchy_and_all_5_viz_payloads PASSED [ 66%]
tests/test_phase3_compiler_embed.py::test_compiler_publish_flow_and_tech_dashboard_templates PASSED [ 68%]
tests/test_phase3_compiler_embed.py::test_guest_token_api_server_session_and_step4_tsx_contract PASSED [ 69%]
tests/test_phase3_drift_job.py::test_psi_10_bins_eps_and_threshold_classification PASSED [ 70%]
tests/test_phase3_drift_job.py::test_compute_feature_drift_ks_and_writer_role_separation PASSED [ 72%]
tests/test_phase3_drift_job.py::test_run_drift_batch_job_idempotent_upsert_sql_and_commit PASSED [ 73%]
tests/test_phase3_guardrails_unit.py::test_gate1_column_existence_and_semantic_dtype_checks PASSED [ 75%]
tests/test_phase3_guardrails_unit.py::test_gate2_sqlglot_ast_recursive_mutations_functions_and_niladic PASSED [ 76%]
tests/test_phase3_guardrails_unit.py::test_gate3_explain_cost_limit_no_analyze_and_nonblocking_timeout PASSED [ 77%]
tests/test_phase3_guardrails_unit.py::test_gate4_remap_layout_and_gate5_retry_fallback_tc08 PASSED [ 79%]
tests/test_phase3_wizard_approve.py::test_wizard_approve_anti_toctou_and_intent_contract1_check PASSED [ 80%]
tests/test_phase3_wizard_approve.py::test_wizard_approve_server_profile_resolver_blocks_forged_cardinality_and_client_sql PASSED [ 81%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_exists_and_round_trips_all_3_json_contracts PASSED [ 83%]
tests/test_report_v3_pdf.py::test_report_v3_pdf_has_zero_banned_v2_strings_and_required_v3_hardening PASSED [ 84%]
tests/test_report_v3_pdf.py::test_drift_ddl_and_seed_contract_sql_invariants PASSED [ 86%]
tests/test_tc01_tc03_verifier_pii.py::test_tc01_data_profile_v110_schema_and_strict_5_key_columns PASSED [ 87%]
tests/test_tc01_tc03_verifier_pii.py::test_tc02_output_intent_covers_three_layers_and_deterministic_layout PASSED [ 88%]
tests/test_tc01_tc03_verifier_pii.py::test_tc03_and_tc07_strip_pii_outbound_redactor_and_vn_canaries PASSED [ 90%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc04_dashboard_spec_v110_allof_and_cardinality_fallback PASSED [ 91%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc05_reject_sql_expression_jinja_and_toctou_revalidation PASSED [ 93%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc06_sqlglot_ast_select_only_join_and_function_hardening PASSED [ 94%]
tests/test_tc04_tc07_guardrails_ast.py::test_tc07_readonly_db_role_and_explain_limit_timeout_gate PASSED [ 95%]
tests/test_tc08_tc10_superset_embed.py::test_tc08_superset_compiler_simple_metrics_12col_position_and_template PASSED [ 97%]
tests/test_tc08_tc10_superset_embed.py::test_tc09_embed_publish_spec_v110_rls_nonempty_username_ttl_and_csp PASSED [ 98%]
tests/test_tc08_tc10_superset_embed.py::test_tc10_webhook_drift_and_two_mode_lifecycle_refresh PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  D:\Vsf\EMLP-P05\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================ 72 passed, 9 deselected, 1 warning in 13.82s =================
EXIT_CODE=0
````

### 2.4 Bandit Python SAST (`bandit -c pyproject.toml -ll -r backend tools scripts infra`) (`[UNIT/MOCK]`)

````text
$ bandit -c pyproject.toml -ll -r backend tools scripts infra
Run started:2026-12-25 07:10:29.249215+00:00

Test results:
	No issues identified.

Code scanned:
	Total lines of code: 6520
	Total lines skipped (#nosec): 0
	Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 0

Run metrics:
	Total issues (by severity):
		Undefined: 0
		Low: 5
		Medium: 0
		High: 0
	Total issues (by confidence):
		Undefined: 0
		Low: 0
		Medium: 0
		High: 5
Files skipped (0):
[main]	INFO	profile include tests: None
[main]	INFO	profile exclude tests: None
[main]	INFO	cli include tests: None
[main]	INFO	cli exclude tests: None
[main]	INFO	using config: pyproject.toml
[main]	INFO	running on Python 3.12.10
EXIT_CODE=0
````

### 2.5 Dependency Supply-Chain Audit (`pip-audit --strict --progress-spinner off .`) (`[UNIT/MOCK]`)

````text
$ pip-audit --strict --progress-spinner off .
No known vulnerabilities found
EXIT_CODE=0
````

### 2.6 Gitleaks v8.30.1 (`git` + `dir` toàn bộ 10 thư mục mã nguồn) (`[UNIT/MOCK]`)

````text
$ docker run --rm -v <repo>:/repo:ro zricethezav/gitleaks:v8.30.1 git /repo --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF 8 commits scanned.
7:09AM INF scanned ~1242012 bytes (1.24 MB) in 2.1s
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir backend --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~365084 bytes (365.08 KB) in 138ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir frontend --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~6635 bytes (6.64 KB) in 28.5ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir tests --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~773560 bytes (773.56 KB) in 142ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir infra --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~29316 bytes (29.32 KB) in 34.5ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir db --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~21771 bytes (21.77 KB) in 15.7ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir arch --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~76350 bytes (76.35 KB) in 86.7ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir contracts --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~18170 bytes (18.17 KB) in 13ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir tools --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~2231898 bytes (2.23 MB) in 1.23s
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir scripts --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~100612 bytes (100.61 KB) in 40.2ms
7:09AM INF no leaks found
EXIT_CODE=0

$ gitleaks dir docs --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:09AM INF scanned ~500643 bytes (500.64 KB) in 237ms
7:09AM INF no leaks found
EXIT_CODE=0
````

### 2.7 Semgrep Security Scan (đủ 2 lượt: Tracked CI + `--no-git-ignore` toàn bộ Phase 3) (`[UNIT/MOCK]`)

````text
### Pass (a): Tracked repository scan matching GitHub Actions CI
$ semgrep scan --error --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 103 files tracked by git with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      50     103          Community     729                                                                
  python          198      43                                                                                           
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
 • Targets scanned: 103
 • Parsed lines: ~100.0%
 • Scan skipped: 
   ◦ Files matching .semgrepignore patterns: 20
 • Scan was limited to files tracked by git
 • For a detailed list of skipped files and lines, run semgrep with the --verbose flag
Ran 360 rules on 103 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/
EXIT_CODE=0

### Pass (b): --no-git-ignore full Phase 3 coverage (backend/, frontend/, infra/, arch/, pyproject.toml, tests/*.py)
$ semgrep scan --no-git-ignore --error --exclude __pycache__ --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets backend frontend infra arch pyproject.toml tests/*.py
┌─────────────┐
│ Scan Status │
└─────────────┘
  Scanning 68 files with 729 Code rules:
                                                                                                                        
  Language      Rules   Files          Origin      Rules                                                                
 ─────────────────────────────        ───────────────────                                                               
  <multilang>      43      68          Community     729                                                                
  python          198      58                                                                                           
  ts               84       4                                                                                           
  yaml             24       2                                                                                           
  json              3       2                                                                                           
                                                                                                                        
                
                
┌──────────────┐
│ Scan Summary │
└──────────────┘
✅ Scan completed successfully.
 • Findings: 0 (0 blocking)
 • Rules run: 352
 • Targets scanned: 68
 • Parsed lines: ~100.0%
 • Scan skipped: 
   ◦ Matching --exclude patterns: 8
 • For a detailed list of skipped files and lines, run semgrep with the --verbose flag
Ran 352 rules on 68 files: 0 findings.
(need more rules? `semgrep login` for additional free Semgrep Registry rules)

If Semgrep missed a finding, please send us feedback to let us know!
See https://semgrep.dev/docs/reporting-false-negatives/
EXIT_CODE=0
````

### 2.8 Live Docker Stack (`pytest -vv -m docker_dev_live`, Telemetry SQL/TC09/Drift & Teardown) (`[DOCKER_DEV_LIVE]`)

#### 2.8.1 Fresh `pytest -vv -m docker_dev_live` Raw Stdout

````text
$ pytest -vv -m docker_dev_live
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Vsf\EMLP-P05\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: d:\Vsf\EMLP-P05
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, platformdirs-4.16.0
collecting ... collected 81 items / 72 deselected / 9 selected

tests/test_live_pg_hardening.py::test_live_pg_migrations_idempotent_and_ro_bi_hardening PASSED [ 11%]
tests/test_live_pg_verifier.py::test_live_pg_tc02_tc03_tc07a_tc07b_end_to_end PASSED [ 22%]
tests/test_live_phase3_compiler_rls.py::test_live_tc09_guest_token_rls_isolation_export_deny_and_zero_false_403 PASSED [ 33%]
tests/test_live_phase3_compiler_rls.py::test_live_tech_dashboards_under_5_minutes_and_drift_batch_job_idempotent PASSED [ 44%]
tests/test_live_phase3_guardrails.py::test_live_tc04_all_5_viz_sql_ast_explain_top10_bar_10506_sku_and_toctou_422 PASSED [ 55%]
tests/test_live_phase3_guardrails.py::test_live_tc05_tc06_tc08_ast_before_explain_and_fallback PASSED [ 66%]
tests/test_live_superset_rbac.py::test_live_superset_talisman_defaults_and_config_via_shell PASSED [ 77%]
tests/test_live_superset_rbac.py::test_live_superset_rbac_bootstrap_idempotent PASSED [ 88%]
tests/test_live_superset_rbac.py::test_live_superset_client_paginated_table_page2_global_sorting PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  D:\Vsf\EMLP-P05\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================ 9 passed, 72 deselected, 1 warning in 29.90s =================
EXIT_CODE=0
````

#### 2.8.2 Telemetry Trực tiếp trên PostgreSQL 15+ & Apache Superset 6.1.0 (Timing, SQL thật, TC09 `X-GuestToken` & Drift 2 lượt)

````text
### (1) Tech Dashboards Build Timing on Live Apache Superset 6.1.0
- Feature Store Health (`v_feature_store_health_no_pii`, 4 charts): 0.312s
- Model Prod Predictions + Drift PSI/KS (4 + 3 charts): 0.578s
- Total combined elapsed: 0.89s (< 300.0s threshold: True)

### (2) Real Compiled SQL from Superset 6.1.0 (`POST /api/v1/chart/data`, `result_type='query'`) + Gate 2 AST + Gate 3 EXPLAIN (FORMAT JSON)
- [probe_kpi] viz_type=big_number_total | time_range=No filter | Gate2=PASS | Gate3_LIMIT=1 | Gate3_TotalCost=243.41 | EXPLAIN_ANALYZE=False
  SQL:
    SELECT sum(net_revenue_vnd) AS rev 
    FROM public.v_biz_orders_daily_no_pii 
     LIMIT 1;
- [probe_line_30d] viz_type=echarts_timeseries_line | time_range=Last 30 days | Gate2=PASS | Gate3_LIMIT=1000 | Gate3_TotalCost=89.01 | EXPLAIN_ANALYZE=False
  SQL:
    SELECT order_date AS order_date, sum(net_revenue_vnd) AS rev 
    FROM public.v_biz_orders_daily_no_pii 
    WHERE order_date >= TO_DATE('2026-11-25', 'YYYY-MM-DD') AND order_date < TO_DATE('2026-12-25', 'YYYY-MM-DD') GROUP BY order_date ORDER BY rev DESC 
     LIMIT 1000;
- [probe_pie] viz_type=pie | time_range=No filter | Gate2=PASS | Gate3_LIMIT=5 | Gate3_TotalCost=243.65 | EXPLAIN_ANALYZE=False
  SQL:
    SELECT region_code AS region_code, count(order_id) AS orders 
    FROM public.v_biz_orders_daily_no_pii GROUP BY region_code ORDER BY orders DESC 
     LIMIT 5;
- [probe_bar_top10] viz_type=echarts_timeseries_bar | time_range=No filter | Gate2=PASS | Gate3_LIMIT=10 | Gate3_TotalCost=243.66 | EXPLAIN_ANALYZE=False
  SQL:
    SELECT order_date AS order_date, sum(net_revenue_vnd) AS rev 
    FROM public.v_biz_orders_daily_no_pii GROUP BY order_date ORDER BY rev DESC 
     LIMIT 10;
- [probe_table_sku] viz_type=table | time_range=No filter | Gate2=PASS | Gate3_LIMIT=50 | Gate3_TotalCost=243.66 | EXPLAIN_ANALYZE=False
  SQL:
    SELECT product_sku AS product_sku, sum(net_revenue_vnd) AS rev 
    FROM public.v_biz_orders_daily_no_pii GROUP BY product_sku ORDER BY rev DESC 
     LIMIT 50;

### (3) TC09 Live Verification (`X-GuestToken`-only HTTP sessions, ZERO admin JWT)
- PostgreSQL ground truth (`v_biz_orders_daily_no_pii`): {"tenant_a": {"order_cnt": 5360, "total_rev": 12629902400.0}, "tenant_b": {"order_cnt": 5146, "total_rev": 12128338490.0}}
- `/api/v1/embed/guest-token` rejecting client `tenant_id` in body: HTTP 422
- `/api/v1/embed/guest-token` rejecting client `rls_tenant_column` in body (Blocker #1): HTTP 422
- Session `tenant_a` (X-GuestToken ONLY):
    * POST /api/v1/chart/data (KPI JSON): {"status": 200, "total_rev": 12629902400.0, "matches_pg": true}
    * POST /api/v1/chart/data (Pie JSON): {"status": 200, "order_cnt_sum": 5360, "regions": 5, "matches_pg": true}
    * GET /api/v1/me/roles/: {"status": 200, "body_summary": "{\"result\":{\"firstName\":\"EMLP\",\"isActive\":true,\"isAnonymous\":false,\"lastName\":\"EmbeddedGuest\",\"permissions\":{\"datasource_access\":[\"[emlp_analytics_ro].[v_ml_prod"}
    * POST /superset/log/?explode=events: {"status": 200, "body_summary": ""}
    * GET /api/v1/sqllab/: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * POST /api/v1/sqllab/execute/: {"status": 400, "body_summary": "{\"errors\": [{\"message\": \"400 Bad Request: The CSRF token is missing.\", \"error_type\": \"GENERIC_BACKEND_ERROR\", \"level\": \"error\", \"extra\": {\"issue_codes\": [{\"code"}
    * GET /api/v1/security/csrf_token/: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * POST /datasource/samples: {"status": 403, "body_summary": "{\"message\":\"Access is Denied\",\"severity\":\"danger\"}\n"}
    * GET /api/v1/datasource/table/<pk>/column/region_code/values/: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * POST /api/v1/chart/data (result_format=csv): {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * GET /api/v1/dataset/export/?q=[<pk>]: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
- Session `tenant_b` (X-GuestToken ONLY):
    * POST /api/v1/chart/data (KPI JSON): {"status": 200, "total_rev": 12128338490.0, "matches_pg": true}
    * POST /api/v1/chart/data (Pie JSON): {"status": 200, "order_cnt_sum": 5146, "regions": 5, "matches_pg": true}
    * GET /api/v1/me/roles/: {"status": 200, "body_summary": "{\"result\":{\"firstName\":\"EMLP\",\"isActive\":true,\"isAnonymous\":false,\"lastName\":\"EmbeddedGuest\",\"permissions\":{\"datasource_access\":[\"[emlp_analytics_ro].[v_ml_prod"}
    * POST /superset/log/?explode=events: {"status": 200, "body_summary": ""}
    * GET /api/v1/sqllab/: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * POST /api/v1/sqllab/execute/: {"status": 400, "body_summary": "{\"errors\": [{\"message\": \"400 Bad Request: The CSRF token is missing.\", \"error_type\": \"GENERIC_BACKEND_ERROR\", \"level\": \"error\", \"extra\": {\"issue_codes\": [{\"code"}
    * GET /api/v1/security/csrf_token/: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * POST /datasource/samples: {"status": 403, "body_summary": "{\"message\":\"Access is Denied\",\"severity\":\"danger\"}\n"}
    * GET /api/v1/datasource/table/<pk>/column/region_code/values/: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * POST /api/v1/chart/data (result_format=csv): {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}
    * GET /api/v1/dataset/export/?q=[<pk>]: {"status": 403, "body_summary": "{\"message\":\"Forbidden\"}\n"}

### (4) Drift Batch Job (`drift_batch_job.py`) Idempotent 2-Run Proof on Live PostgreSQL (with NaN/inf inputs)
{
  "run1_records": 2,
  "run2_records": 2,
  "rows_in_view_after_2_runs": 2,
  "rows": [
    {
      "tenant_id": "tenant_a",
      "psi_value": 1.905091,
      "ks_stat": 0.5475,
      "ks_p_value": 0.0,
      "drift_status": "critical",
      "computed_at": "2026-12-27T02:00:00+00:00"
    },
    {
      "tenant_id": "tenant_b",
      "psi_value": 0.024154,
      "ks_stat": 0.035,
      "ks_p_value": 0.967406,
      "drift_status": "stable",
      "computed_at": "2026-12-27T02:00:00+00:00"
    }
  ]
}
````

#### 2.8.3 Dọn sạch Docker Stack (`docker compose down -v --remove-orphans` & `docker ps -a`)

````text
$ docker compose -f infra/docker-compose.yml down -v --remove-orphans
Container emlp-p05-dev-superset-1 Stopping 
 Container emlp-p05-dev-superset-1 Stopped 
 Container emlp-p05-dev-superset-1 Removing 
 Container emlp-p05-dev-superset-1 Removed 
 Container emlp-p05-dev-superset-init-1 Stopping 
 Container emlp-p05-dev-superset-init-1 Stopped 
 Container emlp-p05-dev-superset-init-1 Removing 
 Container emlp-p05-dev-superset-init-1 Removed 
 Container emlp-p05-dev-postgres-1 Stopping 
 Container emlp-p05-dev-redis-1 Stopping 
 Container emlp-p05-dev-redis-1 Stopped 
 Container emlp-p05-dev-redis-1 Removing 
 Container emlp-p05-dev-redis-1 Removed 
 Container emlp-p05-dev-postgres-1 Stopped 
 Container emlp-p05-dev-postgres-1 Removing 
 Container emlp-p05-dev-postgres-1 Removed 
 Volume emlp-p05-dev_pg_data Removing 
 Volume emlp-p05-dev_redis_data Removing 
 Volume emlp-p05-dev_superset_home Removing 
 Network emlp-p05-dev_emlp_net Removing 
 Volume emlp-p05-dev_pg_data Removed 
 Volume emlp-p05-dev_redis_data Removed 
 Volume emlp-p05-dev_superset_home Removed 
 Network emlp-p05-dev_emlp_net Removed
EXIT_CODE=0

$ docker ps -a --filter name=emlp-p05
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
EXIT_CODE=0
````

### 2.9 GitHub Actions CI Verification Snapshot (`dev` @ `6a91b8f177e77fae32ff4ef7b8c2b15bf7b46a9f`) (`[UNIT/MOCK]`)

````text
$ gh run view 51744351984 --json databaseId,workflowName,headSha,status,conclusion,url,jobs
Workflow : EMLP-P05 Security & Architecture Control Plane CI
Run ID   : 51744351984
Head SHA : 6a91b8f177e77fae32ff4ef7b8c2b15bf7b46a9f
Status   : completed | Conclusion: success
URL      : https://github.com/ying684/EMLP-P05/actions/runs/51744351984
Steps:
  Job security-and-arch-gates (ID 159962401830): completed / success
    01. [success] Set up job
    02. [success] Checkout full history for Gitleaks and Guard
    03. [success] Install Gitleaks v8.30.1 (checksum verified) and scan git history
    04. [success] Set up Python 3.12
    05. [success] Install DejaVu Unicode fonts for PDF v3 build
    06. [success] Install pinned dependencies
    07. [success] Architecture SSOT Validate
    08. [success] Architecture Freeze & Contract Hash Guard
    09. [success] Architecture Boundaries, Tach & Invisible Unicode Verify
    10. [success] Bandit Python SAST
    11. [success] Dependency Vulnerability Audit (pip-audit --strict .)
    12. [success] Semgrep Security Scan (isolated venv)
    13. [success] Build Report v3 PDF (Draft 2020-12 Schema Gate)
    14. [success] Run Verification Test Suite (TC01-TC10 + Control Plane + PDF v3 Round-Trip)
    27. [success] Post Set up Python 3.12
    28. [success] Post Checkout full history for Gitleaks and Guard
    29. [success] Complete job
EXIT_CODE=0
````

---

## 3. Dán nguyên văn (verbatim) các tệp Guardrails, Layout Mapper, Drift Job & PII Split (Nhân)


### `backend/decision_engine/gate1_schema.py` (123 lines — verbatim)

````python
"""Gate 1: Contract 2 v1.1.0 schema, Contract 1 column/dtype semantics & anti-Jinja/sqlExpression gate."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from jsonschema import Draft202012Validator, ValidationError

ALLOWED_CURATED_VIEWS: frozenset[str] = frozenset(
    {
        "v_feature_store_health_no_pii",
        "v_ml_prod_predictions_daily_no_pii",
        "v_ml_prod_drift_no_pii",
        "v_biz_orders_daily_no_pii",
    }
)
SAFE_VIZ_TYPES: frozenset[str] = frozenset(
    {"big_number_total", "echarts_timeseries_line", "echarts_timeseries_bar", "pie", "table"}
)
SAFE_AGGREGATES: frozenset[str] = frozenset({"SUM", "AVG", "COUNT", "MIN", "MAX"})
NUMERIC_DTYPES: frozenset[str] = frozenset({"integer", "float"})
TEMPORAL_DTYPES: frozenset[str] = frozenset({"date", "timestamp"})
JINJA_TOKEN_PATTERN = re.compile(r"\{\{|\}\}|\{%|%\}|\{#|#\}")

_CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
_C1_VALIDATOR = Draft202012Validator(json.loads((_CONTRACTS / "data_profile.v1.1.0.schema.json").read_text(encoding="utf-8")))
_C2_VALIDATOR = Draft202012Validator(json.loads((_CONTRACTS / "dashboard_spec.v1.1.0.schema.json").read_text(encoding="utf-8")))


class GuardrailError(ValueError):
    """Structured guardrail violation (subclasses ValueError for backward compatibility)."""

    def __init__(self, gate: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.gate = gate
        self.code = code
        self.message = message
        self.details = details or {}


def _fmt_path(err: ValidationError) -> str:
    return ".".join(str(p) for p in err.path) or "<root>"


def validate_data_profile_v110(data_profile: dict[str, Any]) -> dict[str, Any]:
    try:
        _C1_VALIDATOR.validate(data_profile)
    except ValidationError as exc:
        loc = _fmt_path(exc)
        raise GuardrailError(1, "INVALID_DATA_PROFILE", f"Contract 1 error at '{loc}': {exc.message}", {"path": loc}) from exc
    return data_profile


def reject_jinja_and_raw_sql_expr(dashboard_spec: dict[str, Any]) -> None:
    def _walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {"sqlExpression", "sql_expression"}:
                    raise GuardrailError(1, "FORBIDDEN_SQL_EXPRESSION", f"Forbidden key '{key}' at {path}", {"path": path})
                _walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                _walk(item, f"{path}[{idx}]")
        elif isinstance(node, str) and JINJA_TOKEN_PATTERN.search(node):
            raise GuardrailError(1, "FORBIDDEN_JINJA", f"Jinja delimiter detected at {path}", {"path": path})

    _walk(dashboard_spec, "$")


def validate_gate1_dashboard_spec(
    dashboard_spec: dict[str, Any],
    data_profile: dict[str, Any] | None = None,
    *,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
) -> dict[str, Any]:
    reject_jinja_and_raw_sql_expr(dashboard_spec)
    try:
        _C2_VALIDATOR.validate(dashboard_spec)
    except ValidationError as exc:
        loc = _fmt_path(exc)
        raise GuardrailError(1, "CONTRACT2_SCHEMA_VIOLATION", f"Gate 1 Contract 2 error at '{loc}': {exc.message}", {"path": loc}) from exc

    dataset_id = str(dashboard_spec.get("dataset_id", ""))
    if dataset_id not in allowed_views:
        raise GuardrailError(1, "DATASET_NOT_ALLOWLISTED", f"Gate 1: dataset_id {dataset_id!r} not in allowlist", {"dataset_id": dataset_id})

    if data_profile is None:
        return {"gate": 1, "passed": True, "dataset_id": dataset_id, "columns_checked": False}

    validate_data_profile_v110(data_profile)
    profile_ds = str(data_profile.get("dataset_id", ""))
    if profile_ds != dataset_id:
        raise GuardrailError(1, "DATASET_MISMATCH", f"Gate 1: spec dataset_id {dataset_id!r} != {profile_ds!r}")

    col_types = {str(c["name"]): str(c["dtype"]) for c in data_profile.get("columns", [])}
    for chart in dashboard_spec.get("charts", []):
        cid = str(chart.get("chart_id", ""))
        for m in chart.get("metrics", []):
            col, agg = str(m["column"]), str(m["aggregate"])
            if col not in col_types:
                raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} unknown metric {col!r}", {"column": col})
            dt = col_types[col]
            if agg in {"SUM", "AVG"} and dt not in NUMERIC_DTYPES:
                raise GuardrailError(1, "INVALID_NUMERIC_AGGREGATE", f"Gate 1: {agg} forbidden on {col!r} ({dt})", {"column": col, "aggregate": agg})
            if agg in {"MIN", "MAX"} and dt not in (NUMERIC_DTYPES | TEMPORAL_DTYPES):
                raise GuardrailError(1, "INVALID_ORDERABLE_AGGREGATE", f"Gate 1: {agg} forbidden on {col!r} ({dt})")
        for dim in chart.get("dimensions", []) or []:
            if dim not in col_types:
                raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} unknown dim {dim!r}", {"column": dim})
        tcol = chart.get("time_column")
        if tcol is not None:
            if tcol not in col_types:
                raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} unknown time_column {tcol!r}")
            if col_types[tcol] not in TEMPORAL_DTYPES:
                raise GuardrailError(1, "INVALID_TIME_COLUMN_DTYPE", f"Gate 1: time_column {tcol!r} not temporal ({col_types[tcol]})")
        for flt in chart.get("filters", []) or []:
            if str(flt["column"]) not in col_types:
                raise GuardrailError(1, "UNKNOWN_COLUMN", f"Gate 1: {cid} filter unknown col {flt['column']!r}")

    return {"gate": 1, "passed": True, "dataset_id": dataset_id, "columns_checked": True}
````

### `backend/decision_engine/gate2_sqlglot_ast.py` (200 lines — verbatim)

````python
"""Gate 2: Recursive SQLGlot PostgreSQL AST Security Gate (MUST run BEFORE Gate 3 EXPLAIN)."""

from __future__ import annotations

import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.tokens import TokenType

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    JINJA_TOKEN_PATTERN,
)

SQL_COMMENT_PATTERN = re.compile(r"--|/\*|\*/")
ALLOWED_SCHEMAS: frozenset[str] = frozenset({"public"})

_MUTATION_CLASS_NAMES = (
    "Insert", "Update", "Delete", "Drop", "Alter", "TruncateTable", "Copy", "Grant", "Revoke",
    "Create", "Command", "Transaction", "Commit", "Rollback", "Execute", "Analyze", "Into",
    "Lock", "Set", "Merge", "Pragma", "Use",
)
FORBIDDEN_MUTATION_NODES: tuple[type[exp.Expression], ...] = tuple(
    c for n in _MUTATION_CLASS_NAMES if (c := getattr(exp, n, None)) is not None
)

# Strict function allowlist (PostgreSQL dialect via SQLGlot 30.x)
ALLOWED_FUNCTION_NAMES: frozenset[str] = frozenset(
    {"SUM", "COUNT", "AVG", "MIN", "MAX", "COALESCE", "DATE_TRUNC", "TIMESTAMP_TRUNC", "CAST", "CASE", "NULLIF"}
)
_ALLOWED_FUNC_CLASS_NAMES = (
    "Sum", "Count", "Avg", "Min", "Max", "Coalesce", "DateTrunc", "TimestampTrunc", "Cast", "Case", "Nullif"
)
ALLOWED_FUNC_CLASSES: tuple[type[exp.Expression], ...] = tuple(
    c for n in _ALLOWED_FUNC_CLASS_NAMES if (c := getattr(exp, n, None)) is not None
)
NILADIC_FORBIDDEN_KEYWORDS: frozenset[str] = frozenset(
    {"USER", "CURRENT_USER", "CURRENT_ROLE", "SESSION_USER", "CURRENT_CATALOG", "CURRENT_SCHEMA"}
)
_NILADIC_CLASS_NAMES = ("CurrentUser", "CurrentRole", "SessionUser", "CurrentCatalog", "CurrentSchema")
NILADIC_FORBIDDEN_CLASSES: tuple[type[exp.Expression], ...] = tuple(
    c for n in _NILADIC_CLASS_NAMES if (c := getattr(exp, n, None)) is not None
)


def _is_lexically_visible_cte(table_node: exp.Table) -> bool:
    """Check PostgreSQL lexical CTE visibility via ancestor Select/Union with_ clauses."""
    target = (table_node.name or "").strip().lower()
    if not target:
        return False
    prev: exp.Expression = table_node
    curr, own_cte = table_node.parent, None
    while curr is not None:
        if isinstance(curr, exp.CTE) and own_cte is None:
            own_cte = curr
        if isinstance(curr, (exp.Select, exp.Union)):
            with_clause = curr.args.get("with_")
            if isinstance(with_clause, exp.With):
                for cte in with_clause.expressions:
                    if prev is with_clause and cte is own_cte:
                        break
                    if (cte.alias_or_name or "").strip().lower() == target:
                        return True
            own_cte = None
        prev, curr = curr, curr.parent
    return False


def parse_single_select(sql: str, dialect: str = "postgres") -> exp.Select:
    """Parse SQL via SQLGlot and enforce single SELECT statement without comments or Jinja."""
    stripped = sql.strip()
    if not stripped:
        raise GuardrailError(2, "EMPTY_SQL", "Gate 2: SQL query must not be empty")
    if JINJA_TOKEN_PATTERN.search(stripped):
        raise GuardrailError(2, "FORBIDDEN_JINJA_SQL", "Gate 2: Jinja template tokens are forbidden in SQL")
    if SQL_COMMENT_PATTERN.search(stripped):
        raise GuardrailError(2, "SQL_COMMENT_FORBIDDEN", "Gate 2: SQL comments are forbidden in generated queries")

    try:
        tokens = sqlglot.tokenize(stripped, read=dialect)
    except SqlglotError as exc:
        raise GuardrailError(2, "SQL_TOKENIZE_ERROR", f"Gate 2: SQL tokenize failed: {exc}") from exc

    semi_indices = [i for i, tok in enumerate(tokens) if tok.token_type == TokenType.SEMICOLON]
    if len(semi_indices) > 1 or (len(semi_indices) == 1 and semi_indices[0] != len(tokens) - 1):
        raise GuardrailError(2, "MULTI_STATEMENT_SQL", "Gate 2: Stacked/multi-statement SQL is forbidden")

    try:
        statements = sqlglot.parse(stripped, read=dialect)
    except SqlglotError as exc:
        raise GuardrailError(2, "SQL_PARSE_ERROR", f"Gate 2: SQLGlot parse error: {exc}") from exc

    if len(statements) != 1 or statements[0] is None:
        raise GuardrailError(2, "MULTI_STATEMENT_SQL", "Gate 2: Exactly one SQL statement is required")

    root = statements[0]
    if not isinstance(root, exp.Select):
        raise GuardrailError(
            2,
            "NON_SELECT_ROOT",
            f"Gate 2: Only a single root SELECT statement is permitted (got {type(root).__name__})",
        )
    return root


def validate_sql_ast_allowlist(
    sql: str,
    allowed_tables: frozenset[str] = ALLOWED_CURATED_VIEWS,
    dialect: str = "postgres",
) -> str:
    """Gate 2: Recursively inspect entire SQLGlot Postgres AST for mutations, joins, views & functions."""
    root = parse_single_select(sql, dialect=dialect)
    allowed_norm = {tbl.strip().lower() for tbl in allowed_tables}

    for with_node in root.find_all(exp.With):
        if bool(with_node.args.get("recursive")):
            raise GuardrailError(
                2, "WITH_RECURSIVE_FORBIDDEN", "Gate 2: WITH RECURSIVE CTE is forbidden"
            )
        if with_node.parent is not root:
            raise GuardrailError(
                2, "NESTED_CTE_FORBIDDEN", "Gate 2: Nested WITH/CTE inside subqueries is forbidden"
            )

    real_tables_seen: set[str] = set()

    for node in root.walk():
        if getattr(node, "comments", None):
            raise GuardrailError(2, "SQL_COMMENT_FORBIDDEN", "Gate 2: AST comments are forbidden")

        if isinstance(node, FORBIDDEN_MUTATION_NODES):
            raise GuardrailError(
                2,
                "FORBIDDEN_AST_NODE",
                f"Gate 2: Disallowed mutation/lock/control AST node {type(node).__name__} detected",
                {"node_type": type(node).__name__},
            )

        if isinstance(node, exp.Join):
            kind = str(node.args.get("kind") or "").strip().upper()
            has_condition = bool(node.args.get("on") or node.args.get("using"))
            if kind == "CROSS" or (not kind and not has_condition):
                raise GuardrailError(
                    2, "CROSS_JOIN_FORBIDDEN", "Gate 2: CROSS JOIN / implicit cartesian join is forbidden"
                )

        if isinstance(node, exp.Table):
            if node.catalog:
                raise GuardrailError(2, "CROSS_DB_TABLE_FORBIDDEN", f"Gate 2: Cross-catalog table {node.sql(dialect)!r} forbidden")
            schema = (node.db or "").strip().lower()
            table_name = (node.name or "").strip().lower()
            if not table_name:
                raise GuardrailError(2, "INVALID_TABLE_REF", "Gate 2: Empty table reference")
            if not schema and _is_lexically_visible_cte(node):
                continue
            if schema and schema not in ALLOWED_SCHEMAS:
                raise GuardrailError(2, "DISALLOWED_SCHEMA", f"Gate 2: Schema {schema!r} not in allowlist")
            if table_name not in allowed_norm:
                raise GuardrailError(2, "TABLE_NOT_ALLOWLISTED", f"Gate 2: Table {table_name!r} not in Curated Views", {"table": table_name})
            real_tables_seen.add(table_name)

        if isinstance(node, NILADIC_FORBIDDEN_CLASSES):
            raise GuardrailError(2, "FORBIDDEN_NILADIC_FUNC", f"Gate 2: Niladic function {type(node).__name__} forbidden")

        if isinstance(node, exp.Column):
            ident = node.this
            col_upper = (node.name or "").strip().upper()
            is_quoted = bool(isinstance(ident, exp.Identifier) and ident.quoted)
            if not node.table and not is_quoted and col_upper in NILADIC_FORBIDDEN_KEYWORDS:
                raise GuardrailError(2, "FORBIDDEN_NILADIC_FUNC", f"Gate 2: Niladic keyword {col_upper!r} forbidden")

        if isinstance(node, exp.Dot) and isinstance(node.expression, exp.Func):
            raise GuardrailError(2, "SCHEMA_QUALIFIED_FUNC_FORBIDDEN", f"Gate 2: Schema-qualified call {node.sql(dialect)!r} forbidden")

        if isinstance(node, exp.Func):
            if isinstance(node, exp.Connector) or (isinstance(node, exp.If) and isinstance(node.parent, exp.Case)):
                continue
            if isinstance(node, (exp.StrToDate, exp.StrToTime)):
                args = [v for v in (node.this, node.args.get("format")) if v is not None]
                if args and all(isinstance(a, exp.Literal) and a.is_string for a in args):
                    continue
                raise GuardrailError(2, "FUNCTION_NOT_ALLOWLISTED", f"Gate 2: {type(node).__name__} requires constant date literals")
            if isinstance(node, exp.Anonymous):
                fname = (node.name or "").strip().upper()
                if fname not in ALLOWED_FUNCTION_NAMES:
                    raise GuardrailError(2, "FUNCTION_NOT_ALLOWLISTED", f"Gate 2: Function {fname!r} not in allowlist", {"function": fname})
            elif not isinstance(node, ALLOWED_FUNC_CLASSES):
                fname = (node.sql_name() or type(node).__name__).strip().upper()
                if fname not in ALLOWED_FUNCTION_NAMES:
                    raise GuardrailError(2, "FUNCTION_NOT_ALLOWLISTED", f"Gate 2: SQL function {fname!r} ({type(node).__name__}) not in allowlist", {"function": fname})

    if not real_tables_seen:
        raise GuardrailError(
            2, "NO_ALLOWLISTED_TABLE", "Gate 2: SELECT query must reference an allowlisted Curated View"
        )

    return sql.strip()
````

### `backend/decision_engine/gate3_explain.py` (191 lines — verbatim)

````python
"""Gate 3: Read-Only EXPLAIN (FORMAT JSON) Cost, LIMIT & Non-Blocking Timeout Gate (runs AFTER Gate 2)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import json
import logging
import re
from typing import Any, Callable
from urllib.parse import urlparse

import psycopg
from sqlglot import exp

from backend.decision_engine.gate1_schema import GuardrailError
from backend.decision_engine.gate2_sqlglot_ast import parse_single_select

logger = logging.getLogger(__name__)

READONLY_ROLE_PREFIXES = ("ro_", "readonly_", "emlp_ro_")
EXPLAIN_ANALYZE_RE = re.compile(r"\bEXPLAIN\b|\bANALYZE\b", re.IGNORECASE)
DEFAULT_MAX_TOTAL_COST = 100_000.0
DEFAULT_APP_TIMEOUT_SECONDS = 10.0


def assert_readonly_db_session(connection_role: str) -> None:
    """Enforce dedicated read-only database role in READONLY_DB_ZONE."""
    role = connection_role.strip().lower()
    if not role or not role.startswith(READONLY_ROLE_PREFIXES):
        raise PermissionError(
            f"Database role {connection_role!r} is not an approved read-only role"
        )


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


def extract_bounded_limit(sql: str, max_rows: int = 10000, dialect: str = "postgres") -> int:
    """Verify SQL root SELECT carries an explicit integer LIMIT in 1..max_rows via SQLGlot AST."""
    if EXPLAIN_ANALYZE_RE.search(sql):
        raise GuardrailError(
            3, "EXPLAIN_ANALYZE_FORBIDDEN", "Gate 3: Raw EXPLAIN/ANALYZE input is strictly forbidden"
        )
    root = parse_single_select(sql, dialect=dialect)
    limit_clause = root.args.get("limit")
    if limit_clause is None or not isinstance(limit_clause, exp.Limit):
        raise GuardrailError(3, "MISSING_LIMIT", "Gate 3: Query must include an explicit LIMIT clause")

    expr = limit_clause.expression
    if not isinstance(expr, exp.Literal) or expr.is_string:
        raise GuardrailError(3, "INVALID_LIMIT", "Gate 3: LIMIT must be a positive integer literal")
    try:
        limit_value = int(expr.this)
    except (TypeError, ValueError) as exc:
        raise GuardrailError(3, "INVALID_LIMIT", "Gate 3: LIMIT must be an integer literal") from exc

    if limit_value < 1 or limit_value > max_rows:
        raise GuardrailError(
            3,
            "LIMIT_OUT_OF_RANGE",
            f"Gate 3: LIMIT {limit_value} exceeds allowed range 1..{max_rows}",
            {"limit": limit_value, "max_rows": max_rows},
        )
    return limit_value


def _execute_explain_json(conn: Any, sql_stmt: str) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute("SELECT current_user")
        db_user = str(cur.fetchone()[0])
        assert_readonly_db_session(db_user)
        # Strictly EXPLAIN (FORMAT JSON) — NEVER EXPLAIN ANALYZE
        cur.execute(f"EXPLAIN (FORMAT JSON) {sql_stmt.rstrip(';')}")
        row = cur.fetchone()
    raw_plan = row[0] if row else None
    if isinstance(raw_plan, str):
        raw_plan = json.loads(raw_plan)
    if not isinstance(raw_plan, list) or not raw_plan or "Plan" not in raw_plan[0]:
        raise GuardrailError(3, "INVALID_EXPLAIN_OUTPUT", "Gate 3: Unexpected EXPLAIN (FORMAT JSON) payload")
    plan = raw_plan[0]["Plan"]
    return {
        "db_user": db_user,
        "node_type": str(plan.get("Node Type", "")),
        "total_cost": float(plan.get("Total Cost", 0.0)),
        "startup_cost": float(plan.get("Startup Cost", 0.0)),
        "plan_rows": float(plan.get("Plan Rows", 0.0)),
    }


def verify_readonly_explain_plan(
    sql: str,
    max_rows: int = 10000,
    statement_timeout_ms: int = 15000,
    *,
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    max_total_cost: float = DEFAULT_MAX_TOTAL_COST,
    app_timeout_seconds: float = DEFAULT_APP_TIMEOUT_SECONDS,
) -> dict[str, object]:
    """Verify LIMIT <= max_rows, statement_timeout, and optionally execute EXPLAIN (FORMAT JSON) on emlp_ro_bi."""
    if not (1000 <= statement_timeout_ms <= 30000):
        raise GuardrailError(
            3, "INVALID_STATEMENT_TIMEOUT", "statement_timeout_ms must be within 1000..30000"
        )
    if max_total_cost <= 0:
        raise GuardrailError(3, "INVALID_COST_THRESHOLD", "max_total_cost must be > 0")
    if app_timeout_seconds <= 0:
        raise GuardrailError(3, "INVALID_APP_TIMEOUT", "app_timeout_seconds must be > 0")

    limit_value = extract_bounded_limit(sql, max_rows=max_rows)
    base_result: dict[str, object] = {
        "explain_format": "JSON",
        "explain_analyze_used": False,
        "limit": limit_value,
        "statement_timeout_ms": statement_timeout_ms,
        "readonly_verified": True,
        "explain_executed": False,
    }
    if dsn is None and connection_factory is None:
        return base_result

    if connection_factory is None and dsn is not None:
        dsn_user = _extract_dsn_username(dsn)
        if dsn_user:
            assert_readonly_db_session(dsn_user)

        def _default_connect() -> Any:
            return psycopg.connect(dsn, connect_timeout=max(1, int(app_timeout_seconds)), autocommit=True)

        connection_factory = _default_connect

    conn_holder: dict[str, Any] = {}

    def _run() -> dict[str, Any]:
        assert connection_factory is not None
        conn = connection_factory()
        conn_holder["conn"] = conn
        try:
            return _execute_explain_json(conn, sql)
        finally:
            conn.close()

    pool = ThreadPoolExecutor(max_workers=1)
    try:
        fut = pool.submit(_run)
        try:
            explain_stats = fut.result(timeout=app_timeout_seconds)
        except FutureTimeoutError as exc:
            active = conn_holder.get("conn")
            if active is not None and hasattr(active, "cancel"):
                try:
                    active.cancel()
                except Exception as cancel_exc:
                    logger.warning("Failed to cancel timed-out EXPLAIN connection: %s", cancel_exc, exc_info=True)
            raise GuardrailError(
                3,
                "EXPLAIN_TIMEOUT",
                f"Gate 3: EXPLAIN (FORMAT JSON) exceeded app timeout ({app_timeout_seconds}s)",
                {"timeout_seconds": app_timeout_seconds},
            ) from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    total_cost = float(explain_stats["total_cost"])
    if total_cost > max_total_cost:
        raise GuardrailError(
            3,
            "EXPLAIN_COST_EXCEEDED",
            f"Gate 3: EXPLAIN Total Cost {total_cost:.2f} exceeds max {max_total_cost:.2f}",
            {"total_cost": total_cost, "max_total_cost": max_total_cost},
        )

    base_result.update(
        {
            "explain_executed": True,
            "total_cost": total_cost,
            "plan_rows": float(explain_stats["plan_rows"]),
            "node_type": str(explain_stats["node_type"]),
            "db_user": str(explain_stats["db_user"]),
        }
    )
    return base_result
````

### `backend/decision_engine/gate4_cardinality.py` (144 lines — verbatim)

````python
"""Gate 4: Perceptual Cardinality Guardrail & Deterministic Layout Preset Re-Mapping."""

from __future__ import annotations

import copy
from typing import Any

from backend.decision_engine.gate1_schema import GuardrailError
from backend.decision_engine.layout_mapper import map_intent_to_layout

PIE_MAX_SLICES = 5
HIGH_CARDINALITY_TABLE_THRESHOLD = 10000
BAR_TOP_N_DEFAULT = 10
TABLE_ROW_LIMIT_DEFAULT = 10000
TABLE_PAGE_LENGTH_MIN = 10
TABLE_PAGE_LENGTH_MAX = 200
TABLE_PAGE_LENGTH_DEFAULT = 50


def enforce_viz_cardinality_guardrail(viz_type: str, distinct_count: int) -> dict[str, object]:
    """Gate 4 deterministic fallback chain (Superset 6.1.0 safe):

    - pie: allowed only when distinct_count <= 5 (row_limit <= 5).
    - 6 <= distinct_count <= 10000 (when pie requested): route to echarts_timeseries_bar Top-10
      descending (row_limit=10, order_desc=True, group_others_when_limit_reached=False, Issue #46819).
    - distinct_count > 10000: route to aggregate server-paginated table
      (query_mode='aggregate', server_pagination=True, server_page_length=50, row_limit=10000).
    """
    if distinct_count < 0:
        raise GuardrailError(4, "NEGATIVE_CARDINALITY", "distinct_count must be non-negative")

    if distinct_count > HIGH_CARDINALITY_TABLE_THRESHOLD and viz_type not in {"big_number_total", "table"}:
        return {
            "viz_type": "table",
            "fallback_applied": True,
            "reason": (
                f"Cardinality {distinct_count} exceeds {HIGH_CARDINALITY_TABLE_THRESHOLD}; "
                "routed to aggregate server-paginated table."
            ),
            "query_mode": "aggregate",
            "server_pagination": True,
            "server_page_length": TABLE_PAGE_LENGTH_DEFAULT,
            "row_limit": TABLE_ROW_LIMIT_DEFAULT,
        }

    if viz_type == "pie" and distinct_count > PIE_MAX_SLICES:
        return {
            "viz_type": "echarts_timeseries_bar",
            "fallback_applied": True,
            "reason": (
                f"Pie chart exceeds max {PIE_MAX_SLICES} slices ({distinct_count} categories); "
                f"routed to Top-{BAR_TOP_N_DEFAULT} ordered bar with group_others_when_limit_reached=False."
            ),
            "row_limit": BAR_TOP_N_DEFAULT,
            "order_desc": True,
            "group_others_when_limit_reached": False,
        }

    return {
        "viz_type": viz_type,
        "fallback_applied": False,
        "reason": "Chart type within perceptual cardinality threshold.",
    }


def apply_gate4_and_remap_layout(
    dashboard_spec: dict[str, Any],
    data_profile: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Rewrite charts violating Gate 4 cardinality bounds and deterministically re-select layout_preset."""
    updated = copy.deepcopy(dashboard_spec)
    col_cardinalities = {
        str(col["name"]): int(col["distinct_count"])
        for col in data_profile.get("columns", [])
    }
    adjustments: list[dict[str, Any]] = []

    for chart in updated.get("charts", []):
        dims = list(chart.get("dimensions") or [])
        max_card = max((col_cardinalities.get(d, 0) for d in dims), default=0)
        orig_viz = str(chart.get("viz_type", ""))
        verdict = enforce_viz_cardinality_guardrail(orig_viz, max_card)

        if verdict["fallback_applied"]:
            new_viz = str(verdict["viz_type"])
            chart["viz_type"] = new_viz
            chart["row_limit"] = int(verdict["row_limit"])
            if new_viz == "echarts_timeseries_bar":
                chart["order_desc"] = True
                chart["group_others_when_limit_reached"] = False
                for key in ("query_mode", "server_pagination", "server_page_length"):
                    chart.pop(key, None)
            elif new_viz == "table":
                chart["query_mode"] = "aggregate"
                chart["server_pagination"] = True
                chart["server_page_length"] = TABLE_PAGE_LENGTH_DEFAULT
                chart["row_limit"] = TABLE_ROW_LIMIT_DEFAULT
                chart["grid_width"] = 12
                chart.pop("group_others_when_limit_reached", None)
            adjustments.append(
                {
                    "chart_id": str(chart.get("chart_id", "")),
                    "from_viz_type": orig_viz,
                    "to_viz_type": new_viz,
                    "max_distinct_count": max_card,
                    "reason": str(verdict["reason"]),
                }
            )
        elif orig_viz == "pie":
            chart["row_limit"] = min(int(chart.get("row_limit", PIE_MAX_SLICES)), PIE_MAX_SLICES)
        elif orig_viz == "echarts_timeseries_bar":
            chart["row_limit"] = min(int(chart.get("row_limit", BAR_TOP_N_DEFAULT)), BAR_TOP_N_DEFAULT)
            chart["order_desc"] = True
            chart["group_others_when_limit_reached"] = False
        elif orig_viz == "table":
            chart["query_mode"] = "aggregate"
            chart["server_pagination"] = True
            page_len = int(chart.get("server_page_length", TABLE_PAGE_LENGTH_DEFAULT))
            chart["server_page_length"] = max(TABLE_PAGE_LENGTH_MIN, min(TABLE_PAGE_LENGTH_MAX, page_len))
            chart["row_limit"] = min(int(chart.get("row_limit", TABLE_ROW_LIMIT_DEFAULT)), TABLE_ROW_LIMIT_DEFAULT)

    charts = updated.get("charts", [])
    has_detail_table = any(c.get("viz_type") == "table" for c in charts)
    used_cols: set[str] = set()
    for c in charts:
        used_cols.update(str(d) for d in (c.get("dimensions") or []))
        used_cols.update(str(m.get("column", "")) for m in (c.get("metrics") or []))
        if c.get("time_column"):
            used_cols.add(str(c["time_column"]))
        used_cols.update(str(f.get("column", "")) for f in (c.get("filters") or []))

    output_intent = data_profile.get("output_intent")
    if isinstance(output_intent, dict):
        plan = map_intent_to_layout(
            output_intent,
            data_profile=data_profile,
            force_table_focus=has_detail_table,
            used_columns=used_cols,
        )
        updated["layout_preset"] = plan.layout_preset
    elif has_detail_table:
        updated["layout_preset"] = "table_detail_focus"

    return updated, adjustments
````

### `backend/decision_engine/gate5_fallback.py` (172 lines — verbatim)

````python
"""Gate 5: Bounded 2-Round Retry Controller & Safe Zero-PII 3-Chart Fallback (TC08)."""

from __future__ import annotations

from typing import Any, Callable

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    NUMERIC_DTYPES,
    TEMPORAL_DTYPES,
    validate_data_profile_v110,
    validate_gate1_dashboard_spec,
)

MAX_RETRY_ROUNDS = 2
PII_NAME_TOKENS = frozenset(
    {"email", "phone", "so_dien_thoai", "sdt", "full_name", "ho_ten", "cccd", "cmnd", "ssn", "password"}
)


def build_safe_fallback_dashboard_spec(
    data_profile: dict[str, Any],
    *,
    dashboard_id: str | None = None,
    title: str | None = None,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
) -> dict[str, Any]:
    """Build deterministic Zero-PII 3-chart fallback spec (big_number_total + line + paginated table)."""
    validate_data_profile_v110(data_profile)
    dataset_id = str(data_profile["dataset_id"])
    if dataset_id not in allowed_views:
        raise GuardrailError(
            5,
            "FALLBACK_VIEW_NOT_ALLOWED",
            f"Gate 5: Fallback refuses non-allowlisted dataset {dataset_id!r}",
        )

    rls_col = str(data_profile.get("rls_tenant_column") or "tenant_id")
    safe_cols = [
        col
        for col in data_profile["columns"]
        if not any(tok in str(col["name"]).lower() for tok in PII_NAME_TOKENS)
    ]
    if not safe_cols:
        raise GuardrailError(5, "NO_SAFE_COLUMNS", "Gate 5: No non-PII columns available for fallback")

    intent = data_profile["output_intent"]
    layer = str(intent["dashboard_layer"])
    numeric_cols = [c["name"] for c in safe_cols if c["dtype"] in NUMERIC_DTYPES]
    temporal_cols = [c["name"] for c in safe_cols if c["dtype"] in TEMPORAL_DTYPES]
    dim_cols = [
        c["name"]
        for c in safe_cols
        if c["name"] != rls_col and c["dtype"] in {"string", "categorical"}
    ]

    metric_col = next((k for k in intent.get("target_kpis", []) if k in numeric_cols), None)
    if metric_col is not None:
        metric_agg = "SUM"
    elif numeric_cols:
        metric_col = numeric_cols[0]
        metric_agg = "SUM"
    else:
        metric_col = safe_cols[0]["name"]
        metric_agg = "COUNT"

    time_col = intent.get("time_column")
    if time_col not in temporal_cols:
        time_col = temporal_cols[0] if temporal_cols else None

    dim_col = dim_cols[0] if dim_cols else (temporal_cols[0] if temporal_cols else safe_cols[0]["name"])
    safe_dash_id = dashboard_id or f"fallback_{dataset_id[:48]}"
    safe_title = title or f"Safe Fallback Dashboard ({dataset_id})"
    is_stale = bool(data_profile.get("freshness", {}).get("is_stale", False))

    kpi_chart: dict[str, Any] = {
        "chart_id": "fallback_kpi_total",
        "title": f"Total {metric_col}",
        "viz_type": "big_number_total",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "time_range": "No filter",
        "grid_width": 4,
        "row_limit": 1,
    }
    line_chart: dict[str, Any] = {
        "chart_id": "fallback_trend_line",
        "title": f"Trend of {metric_col}",
        "viz_type": "echarts_timeseries_line",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "time_range": "No filter",
        "grid_width": 8,
        "row_limit": 1000,
    }
    if time_col is not None:
        kpi_chart["time_column"] = time_col
        line_chart["time_column"] = time_col
    else:
        line_chart["dimensions"] = [dim_col]

    table_chart: dict[str, Any] = {
        "chart_id": "fallback_detail_table",
        "title": f"Aggregated Detail by {dim_col}",
        "viz_type": "table",
        "metrics": [{"column": metric_col, "aggregate": metric_agg, "label": f"{metric_agg} {metric_col}"}],
        "dimensions": [dim_col],
        "time_range": "No filter",
        "grid_width": 12,
        "row_limit": 10000,
        "query_mode": "aggregate",
        "server_pagination": True,
        "server_page_length": 50,
    }
    if time_col is not None:
        table_chart["time_column"] = time_col

    fallback_spec: dict[str, Any] = {
        "schema_version": "1.1.0",
        "dashboard_id": safe_dash_id,
        "title": safe_title,
        "dashboard_layer": layer,
        "dataset_id": dataset_id,
        "layout_preset": "table_detail_focus",
        "time_range": "No filter",
        "freshness_warning": is_stale,
        "charts": [kpi_chart, line_chart, table_chart],
    }
    validate_gate1_dashboard_spec(fallback_spec, data_profile, allowed_views=allowed_views)
    return fallback_spec


def run_with_retry_and_fallback(
    *,
    generate_fn: Callable[[int, str | None], dict[str, Any]],
    validate_fn: Callable[[dict[str, Any]], dict[str, Any]],
    data_profile: dict[str, Any],
    max_retries: int = MAX_RETRY_ROUNDS,
    allowed_views: frozenset[str] = ALLOWED_CURATED_VIEWS,
) -> dict[str, Any]:
    """Execute guarded generation with at most 2 retry rounds; fallback to safe 3-chart spec on exhaustion."""
    if not (0 <= max_retries <= MAX_RETRY_ROUNDS):
        raise GuardrailError(
            5, "INVALID_RETRY_BUDGET", f"Gate 5: max_retries must be in 0..{MAX_RETRY_ROUNDS}"
        )

    errors: list[str] = []
    last_error: str | None = None
    total_attempts = max_retries + 1

    for attempt_idx in range(total_attempts):
        try:
            candidate = generate_fn(attempt_idx, last_error)
            validated = validate_fn(candidate)
            return {
                "dashboard_spec": validated,
                "fallback_triggered": False,
                "attempts": attempt_idx + 1,
                "retries_used": attempt_idx,
                "errors": errors,
            }
        except Exception as exc:
            last_error = str(exc)
            errors.append(last_error)

    fallback = build_safe_fallback_dashboard_spec(data_profile, allowed_views=allowed_views)
    return {
        "dashboard_spec": fallback,
        "fallback_triggered": True,
        "attempts": total_attempts,
        "retries_used": max_retries,
        "errors": errors,
    }
````

### `backend/decision_engine/layout_mapper.py` (147 lines — verbatim)

````python
"""Deterministic OutputIntent + DataProfile mapper to 4 Superset 12-column layout presets."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable

from backend.verifier.intent_schema import OutputIntent, validate_output_intent

HIGH_CARDINALITY_THRESHOLD = 10000
ID_LIKE_SUFFIXES = ("_id", "id")
DRIFT_KEYWORDS = frozenset({"drift", "psi", "ks", "feature_store", "null_pct", "freshness"})
_GENERIC_COL_PARTS = frozenset({"product", "customer", "user", "order", "item", "data", "code", "name", "type", "value", "date", "time"})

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


def _referenced_high_card_cols(high_card_cols: list[str], goal_lower: str, kpi_text: str) -> list[str]:
    """Return only high-cardinality columns actually referenced in target_kpis or business_goal."""
    combined = f"{goal_lower} {kpi_text}"
    matched: list[str] = []
    for col in high_card_cols:
        col_low = col.lower()
        tokens = [col_low] + [
            part for part in col_low.split("_") if len(part) >= 3 and part not in _GENERIC_COL_PARTS
        ]
        if any(re.search(rf"(?<![a-z0-9_]){re.escape(tok)}(?![a-z0-9_])", combined) for tok in tokens):
            matched.append(col)
    return matched


def map_intent_to_layout(
    output_intent: OutputIntent | dict[str, Any],
    *,
    data_profile: dict[str, Any] | None = None,
    prefer_executive_2x2: bool = False,
    force_table_focus: bool = False,
    used_columns: Iterable[str] | None = None,
) -> LayoutPlan:
    """Deterministically map OutputIntent & DataProfile into one of 4 schema-valid presets.

    Never forces table_detail_focus merely because an unused >10,000 column exists in data_profile:
    only chooses table_detail_focus when force_table_focus=True (actual detail table after Gate 4)
    or when a >10,000 column is explicitly referenced in target_kpis / business_goal (and not
    excluded by used_columns).
    """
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

    if used_columns is not None:
        used_set = {str(c) for c in used_columns}
        active_high_card = [c for c in high_card_cols if c in used_set]
    else:
        active_high_card = _referenced_high_card_cols(high_card_cols, goal_lower, kpi_text)

    if force_table_focus or (
        active_high_card and not prefer_executive_2x2 and intent.dashboard_layer == "business_kpis"
    ):
        preset = "table_detail_focus"
        slots = ("big_number_total", "big_number_total", "big_number_total", "table")
        reason = (
            f"Detail table or referenced high-cardinality dimensions {active_high_card} "
            f"(> {HIGH_CARDINALITY_THRESHOLD}) require full-width server-paginated aggregate table."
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

### `backend/decision_engine/revalidation_gate.py` (115 lines — verbatim)

````python
"""Mandatory Backend Re-Validation Gate (Pass-2 anti-TOCTOU running Gates 1 -> 4 after Step 3)."""

from __future__ import annotations

from typing import Any, Callable

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    validate_gate1_dashboard_spec,
)
from backend.decision_engine.gate2_sqlglot_ast import validate_sql_ast_allowlist
from backend.decision_engine.gate3_explain import (
    DEFAULT_APP_TIMEOUT_SECONDS,
    DEFAULT_MAX_TOTAL_COST,
    assert_readonly_db_session,
    verify_readonly_explain_plan,
)
from backend.decision_engine.gate4_cardinality import enforce_viz_cardinality_guardrail


def revalidate_approved_spec_gates_1_to_4(
    dashboard_spec: dict[str, Any],
    column_cardinalities: dict[str, int],
    compiled_sqls: list[str] | None,
    allowed_tables: frozenset[str] = ALLOWED_CURATED_VIEWS,
    connection_role: str = "emlp_ro_bi",
    max_rows: int = 10000,
    statement_timeout_ms: int = 15000,
    *,
    data_profile: dict[str, Any] | None = None,
    sql_resolver: Callable[[dict[str, Any]], list[str]] | None = None,
    dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    max_total_cost: float = DEFAULT_MAX_TOTAL_COST,
    app_timeout_seconds: float = DEFAULT_APP_TIMEOUT_SECONDS,
) -> dict[str, object]:
    """Backend Re-Validation Gate executed AFTER Step 3 Draft Approval (anti-TOCTOU).

    Strictly enforces:
      1. Gate 1: Contract 2 v1.1.0 schema, anti-Jinja, no sqlExpression, column existence & SUM/AVG semantics.
      2. Gate 4: Live cardinality check (pie <= 5, 6..10000 bar Top-10 no-others, > 10000 aggregate paginated table).
      3. Gate 2 (MUST run BEFORE Gate 3): Recursive SQLGlot Postgres AST allowlist on every compiled SQL.
      4. Gate 3 (ONLY after Gate 2 PASS): Read-only role + LIMIT <= max_rows + EXPLAIN (FORMAT JSON) cost/timeout.
    """
    # Gate 1: Contract 2 schema + anti-Jinja/sqlExpression + column existence & numeric semantics
    validate_gate1_dashboard_spec(
        dashboard_spec,
        data_profile=data_profile,
        allowed_views=allowed_tables,
    )

    merged_cardinalities: dict[str, int] = dict(column_cardinalities)
    if data_profile is not None:
        for col in data_profile.get("columns", []):
            merged_cardinalities.setdefault(str(col["name"]), int(col["distinct_count"]))

    charts = dashboard_spec.get("charts") or []
    # Gate 4: Cardinality anti-TOCTOU check across all chart dimensions
    for chart in charts:
        viz_type = str(chart.get("viz_type", ""))
        row_limit = int(chart.get("row_limit", 0))
        if row_limit > max_rows:
            raise GuardrailError(
                1,
                "ROW_LIMIT_EXCEEDED",
                f"Backend Re-Validation Gate (Gate 1): row_limit {row_limit} exceeds {max_rows}",
            )
        for dim in chart.get("dimensions", []) or []:
            if dim in merged_cardinalities:
                verdict = enforce_viz_cardinality_guardrail(viz_type, int(merged_cardinalities[dim]))
                if verdict["fallback_applied"]:
                    raise GuardrailError(
                        4,
                        "TOCTOU_CARDINALITY_VIOLATION",
                        f"Backend Re-Validation Gate (Gate 4 TOCTOU): chart {chart.get('chart_id')!r} "
                        f"dimension {dim!r} violates cardinality guardrail ({verdict['reason']})",
                        {"chart_id": chart.get("chart_id"), "dimension": dim, "viz_type": viz_type},
                    )

    # Gate 2 MUST run BEFORE Gate 3 on every compiled SQL (resolve SQL only after Gates 1 & 4 pass)
    assert_readonly_db_session(connection_role)
    resolved_sqls = sql_resolver(dashboard_spec) if sql_resolver is not None else list(compiled_sqls or [])
    if not resolved_sqls:
        raise GuardrailError(
            2, "MISSING_COMPILED_SQL", "Backend Re-Validation Gate (Gate 2/3): compiled_sqls must be non-empty"
        )

    validated_sqls: list[str] = []
    for sql_stmt in resolved_sqls:
        validated_sqls.append(validate_sql_ast_allowlist(sql_stmt, allowed_tables=allowed_tables))

    # Gate 3 runs ONLY after ALL SQL statements pass Gate 2 AST
    explain_results: list[dict[str, object]] = []
    for safe_sql in validated_sqls:
        explain_results.append(
            verify_readonly_explain_plan(
                safe_sql,
                max_rows=max_rows,
                statement_timeout_ms=statement_timeout_ms,
                dsn=dsn,
                connection_factory=connection_factory,
                max_total_cost=max_total_cost,
                app_timeout_seconds=app_timeout_seconds,
            )
        )

    return {
        "revalidated": True,
        "anti_toctou": True,
        "gates_passed": [1, 2, 3, 4],
        "chart_count": len(charts),
        "sql_count": len(validated_sqls),
        "explain_plans": explain_results,
    }
````

### `backend/jobs/drift_batch_job.py` (229 lines — verbatim)

````python
"""Batch Drift PSI/KS Job writing idempotently to PostgreSQL model_drift_metrics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import math
from typing import Any, Callable, Sequence
from urllib.parse import urlparse

import numpy as np
import psycopg
from scipy.stats import ks_2samp

DEFAULT_NUM_BINS = 10
DEFAULT_EPS = 1e-6
PSI_WARNING_THRESHOLD = 0.10
PSI_CRITICAL_THRESHOLD = 0.25
READONLY_ROLE_PREFIXES = ("emlp_ro_", "ro_", "readonly_")

UPSERT_DRIFT_SQL = """
INSERT INTO model_drift_metrics (
    tenant_id, model_id, feature_name, window_date,
    psi_value, ks_stat, ks_p_value, drift_status, computed_at
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (tenant_id, model_id, feature_name, window_date) DO UPDATE SET
    psi_value    = EXCLUDED.psi_value,
    ks_stat      = EXCLUDED.ks_stat,
    ks_p_value   = EXCLUDED.ks_p_value,
    drift_status = EXCLUDED.drift_status,
    computed_at  = EXCLUDED.computed_at
"""


@dataclass(frozen=True)
class DriftMetricRecord:
    tenant_id: str
    model_id: str
    feature_name: str
    window_date: date
    psi_value: float
    ks_stat: float
    ks_p_value: float
    drift_status: str
    computed_at: datetime

    def as_db_tuple(self) -> tuple[Any, ...]:
        return (
            self.tenant_id,
            self.model_id,
            self.feature_name,
            self.window_date,
            self.psi_value,
            self.ks_stat,
            self.ks_p_value,
            self.drift_status,
            self.computed_at,
        )


def assert_batch_writer_role(role_name: str) -> None:
    """Enforce dedicated batch writer account strictly separated from read-only emlp_ro_bi."""
    norm = role_name.strip().lower()
    if not norm or norm.startswith(READONLY_ROLE_PREFIXES):
        raise PermissionError(
            f"Drift batch writer MUST NOT use read-only BI role {role_name!r}; use a dedicated writer account."
        )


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


def classify_psi(psi_value: float) -> str:
    """Classify PSI into stable (<0.10), warning (0.10..0.25), or critical (>=0.25)."""
    if not math.isfinite(psi_value) or psi_value < 0.0:
        raise ValueError(f"psi_value must be finite and >= 0.0, got {psi_value!r}")
    if psi_value < PSI_WARNING_THRESHOLD:
        return "stable"
    if psi_value < PSI_CRITICAL_THRESHOLD:
        return "warning"
    return "critical"


def compute_psi(
    baseline: Sequence[float],
    production: Sequence[float],
    *,
    num_bins: int = DEFAULT_NUM_BINS,
    eps: float = DEFAULT_EPS,
) -> float:
    """Compute Population Stability Index using baseline quantile bins and eps=1e-6 floor."""
    if num_bins < 2:
        raise ValueError("num_bins must be >= 2")
    if eps <= 0.0:
        raise ValueError("eps must be > 0")

    base_arr = np.asarray(baseline, dtype=np.float64)
    prod_arr = np.asarray(production, dtype=np.float64)
    base_arr = base_arr[np.isfinite(base_arr)]
    prod_arr = prod_arr[np.isfinite(prod_arr)]
    if base_arr.size < 2 or prod_arr.size < 2:
        raise ValueError("baseline and production must each contain at least 2 finite numeric samples")

    quantiles = np.linspace(0.0, 1.0, num_bins + 1)
    raw_edges = np.quantile(base_arr, quantiles)
    inner_edges = np.unique(raw_edges[1:-1])
    edges = np.concatenate(([-np.inf], inner_edges, [np.inf]))

    base_counts, _ = np.histogram(base_arr, bins=edges)
    prod_counts, _ = np.histogram(prod_arr, bins=edges)

    expected_pct = np.maximum(base_counts.astype(np.float64) / float(base_arr.size), eps)
    actual_pct = np.maximum(prod_counts.astype(np.float64) / float(prod_arr.size), eps)

    psi = float(np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct)))
    return round(max(0.0, psi), 6)


def compute_feature_drift(
    *,
    tenant_id: str,
    model_id: str,
    feature_name: str,
    window_date: date,
    baseline: Sequence[float],
    production: Sequence[float],
    num_bins: int = DEFAULT_NUM_BINS,
    eps: float = DEFAULT_EPS,
    computed_at: datetime | None = None,
) -> DriftMetricRecord:
    """Compute PSI (10 quantile bins) and 2-sample KS test on finite numeric samples."""
    base_arr = np.asarray(baseline, dtype=np.float64)
    prod_arr = np.asarray(production, dtype=np.float64)
    base_clean = base_arr[np.isfinite(base_arr)]
    prod_clean = prod_arr[np.isfinite(prod_arr)]
    if base_clean.size < 2 or prod_clean.size < 2:
        raise ValueError("baseline and production must each contain at least 2 finite numeric samples")

    psi_val = compute_psi(base_clean, prod_clean, num_bins=num_bins, eps=eps)
    ks_res = ks_2samp(base_clean, prod_clean)
    ks_stat = round(min(1.0, max(0.0, float(ks_res.statistic))), 6)
    ks_p = round(min(1.0, max(0.0, float(ks_res.pvalue))), 6)
    ts = computed_at or datetime.now(timezone.utc)
    return DriftMetricRecord(
        tenant_id=tenant_id.strip(),
        model_id=model_id.strip(),
        feature_name=feature_name.strip(),
        window_date=window_date,
        psi_value=psi_val,
        ks_stat=ks_stat,
        ks_p_value=ks_p,
        drift_status=classify_psi(psi_val),
        computed_at=ts,
    )


def upsert_drift_metrics(
    records: Sequence[DriftMetricRecord],
    *,
    writer_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
) -> int:
    """Idempotently upsert DriftMetricRecord items into model_drift_metrics via dedicated writer DB role."""
    if not records:
        return 0
    if connection_factory is None:
        if not writer_dsn:
            raise ValueError("writer_dsn or connection_factory is required")
        dsn_user = _extract_dsn_username(writer_dsn)
        if dsn_user:
            assert_batch_writer_role(dsn_user)

        def _connect() -> Any:
            return psycopg.connect(writer_dsn, connect_timeout=10, autocommit=False)

        connection_factory = _connect

    conn = connection_factory()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_user")
            db_user = str(cur.fetchone()[0])
            assert_batch_writer_role(db_user)
            for rec in records:
                cur.execute(UPSERT_DRIFT_SQL, rec.as_db_tuple())
        conn.commit()
    except Exception:
        if hasattr(conn, "rollback"):
            conn.rollback()
        raise
    finally:
        conn.close()
    return len(records)


def run_drift_batch_job(
    tenant_feature_samples: Sequence[dict[str, Any]],
    *,
    window_date: date,
    writer_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    computed_at: datetime | None = None,
) -> list[DriftMetricRecord]:
    """Compute PSI/KS per tenant/feature and idempotently persist into model_drift_metrics."""
    ts = computed_at or datetime.now(timezone.utc)
    records = [
        compute_feature_drift(
            tenant_id=str(item["tenant_id"]),
            model_id=str(item["model_id"]),
            feature_name=str(item["feature_name"]),
            window_date=window_date,
            baseline=item["baseline"],
            production=item["production"],
            computed_at=ts,
        )
        for item in tenant_feature_samples
    ]
    upsert_drift_metrics(records, writer_dsn=writer_dsn, connection_factory=connection_factory)
    return records
````

### `backend/verifier/vn_pii_patterns.py` (94 lines — verbatim)

````python
"""Vietnamese 63-Province CCCD, Phone, CMND & Email PII Regex Patterns and Validators."""

from __future__ import annotations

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


def has_uniform_separators(raw: str, allowed_seps: str) -> bool:
    seps = {ch for ch in raw if ch in allowed_seps}
    return len(seps) <= 1


def is_excluded_number_context(text: str, start: int, end: int) -> bool:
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


def validate_cccd_match(text: str, start: int, end: int) -> bool:
    raw = text[start:end]
    if is_excluded_number_context(text, start, end):
        return False
    if not has_uniform_separators(raw, " -"):
        return False
    digits = re.sub(r"\D", "", raw)
    return len(digits) == 12 and digits[:3] in VN_PROVINCE_CODES_63


def validate_vn_phone_match(text: str, start: int, end: int, *, is_landline: bool) -> bool:
    raw = text[start:end]
    if is_excluded_number_context(text, start, end):
        return False
    subscriber_part = re.sub(r"^(?:\+84|84)[ .-]?", "", raw)
    if not has_uniform_separators(subscriber_part, " .-"):
        return False
    digits = re.sub(r"\D", "", raw)
    local = ("0" + digits[2:]) if digits.startswith("84") else digits
    if is_landline:
        return len(local) == 11 and local.startswith("02")
    return len(local) == 10 and local[0] == "0" and local[1] in {"3", "5", "7", "8", "9"}


def build_presidio_recognizers() -> list[Any]:
    """Build optional Microsoft Presidio PatternRecognizer instances for VN PII entities."""
    try:
        from presidio_analyzer import Pattern, PatternRecognizer
    except ImportError as exc:
        raise RuntimeError(
            "PII_ENGINE=presidio requires optional package 'presidio-analyzer' to be installed."
        ) from exc

    return [
        PatternRecognizer(supported_entity="EMAIL", patterns=[Pattern(name="email", regex=EMAIL_REGEX.pattern, score=0.95)]),
        PatternRecognizer(supported_entity="VN_CCCD", patterns=[Pattern(name="vn_cccd_63", regex=VN_CCCD_REGEX.pattern, score=0.95)]),
        PatternRecognizer(
            supported_entity="VN_PHONE",
            patterns=[
                Pattern(name="vn_landline", regex=VN_LANDLINE_REGEX.pattern, score=0.9),
                Pattern(name="vn_mobile", regex=VN_MOBILE_REGEX.pattern, score=0.9),
            ],
        ),
        PatternRecognizer(supported_entity="VN_CMND", patterns=[Pattern(name="vn_cmnd_ctx", regex=VN_CMND_CONTEXT_REGEX.pattern, score=0.85)]),
    ]
````

### `backend/verifier/pii_redactor.py` (203 lines — verbatim)

````python
"""Runtime Outbound PII Scanner & Redactor (regex_fast + optional Presidio adapter)."""

from __future__ import annotations

import copy
from dataclasses import dataclass
import os
import re
from typing import Any

from backend.verifier.vn_pii_patterns import (
    EMAIL_REGEX,
    VN_CCCD_REGEX,
    VN_CMND_CONTEXT_REGEX,
    VN_LANDLINE_REGEX,
    VN_MOBILE_REGEX,
    VN_PROVINCE_CODES_63,
    build_presidio_recognizers,
    has_uniform_separators,
    validate_cccd_match,
    validate_vn_phone_match,
)

_ALLOWED_POLICIES = frozenset({"redact", "block"})
_ALLOWED_ENGINES = frozenset({"regex_fast", "presidio"})

__all__ = [
    "EMAIL_REGEX",
    "PIIPolicyViolationError",
    "PIIScanResult",
    "VN_CCCD_REGEX",
    "VN_CMND_CONTEXT_REGEX",
    "VN_LANDLINE_REGEX",
    "VN_MOBILE_REGEX",
    "VN_PROVINCE_CODES_63",
    "build_presidio_recognizers",
    "scan_and_redact_outbound_payload",
    "scan_outbound_payload",
]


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


def _redact_string_regex_fast(text: str, found: list[str]) -> str:
    def _record(label: str) -> None:
        if label not in found:
            found.append(label)

    out = EMAIL_REGEX.sub(lambda _m: (_record("EMAIL") or "[REDACTED_EMAIL]"), text)
    out = VN_CCCD_REGEX.sub(
        lambda m: (_record("VN_CCCD") or "[REDACTED_VN_CCCD]")
        if validate_cccd_match(m.string, m.start(), m.end())
        else m.group(0),
        out,
    )
    out = VN_LANDLINE_REGEX.sub(
        lambda m: (_record("VN_PHONE") or "[REDACTED_VN_PHONE]")
        if validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=True)
        else m.group(0),
        out,
    )
    out = VN_MOBILE_REGEX.sub(
        lambda m: (_record("VN_PHONE") or "[REDACTED_VN_PHONE]")
        if validate_vn_phone_match(m.string, m.start(), m.end(), is_landline=False)
        else m.group(0),
        out,
    )
    out = VN_CMND_CONTEXT_REGEX.sub(
        lambda m: (_record("VN_CMND") or f"{m.group(1)}[REDACTED_VN_CMND]")
        if has_uniform_separators(m.group(2), " -")
        else m.group(0),
        out,
    )
    return out


def _redact_string_presidio(text: str, found: list[str], analyzer: Any | None = None) -> str:
    if analyzer is None:
        try:
            from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        except ImportError as exc:
            raise RuntimeError("PII_ENGINE=presidio requires optional package 'presidio-analyzer'.") from exc
        registry = RecognizerRegistry()
        for rec in build_presidio_recognizers():
            registry.add_recognizer(rec)
        analyzer = AnalyzerEngine(registry=registry)

    results = analyzer.analyze(text=text, entities=["EMAIL", "VN_CCCD", "VN_PHONE", "VN_CMND"], language="en")
    spans: list[tuple[int, int, str]] = []
    for res in results:
        etype, s, e = str(res.entity_type), int(res.start), int(res.end)
        if etype == "VN_CCCD" and not validate_cccd_match(text, s, e):
            continue
        if etype == "VN_PHONE":
            raw = text[s:e]
            is_ll = len(re.sub(r"\D", "", raw)) >= 11 and ("2" in raw[:4])
            if not (validate_vn_phone_match(text, s, e, is_landline=is_ll) or validate_vn_phone_match(text, s, e, is_landline=not is_ll)):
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
            return _redact_string_presidio(node, found, analyzer=presidio_analyzer) if active_engine == "presidio" else _redact_string_regex_fast(node, found)
        return node

    cleaned: dict[str, Any] = _walk(copy.deepcopy(payload))
    if found and active_policy == "block":
        raise PIIPolicyViolationError(found)
    if isinstance(cleaned.get("output_intent"), dict):
        cleaned["output_intent"]["pii_scan_status"] = "redacted_clean" if found else "passed_clean"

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
    return PIIScanResult(
        cleaned_payload=cleaned,
        detected_types=tuple(detected),
        pii_scan_status="redacted_clean" if detected else "passed_clean",
        engine=active_engine,
    )
````


---

## 4. Dán nguyên văn (verbatim) các tệp HTTP Session, Compiler, API, Embed & Frontend (Châu + Shared)


### `backend/superset_adapter/http_session.py` (131 lines — verbatim)

````python
"""Apache Superset 6.1.0 HTTP Session, JWT Login, CSRF Token & Referer Transport Base."""

from __future__ import annotations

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


class SupersetSessionBase:
    """Manage a single requests.Session with Bearer JWT, X-CSRFToken, and Referer headers."""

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
            json={"username": username, "password": password, "provider": provider, "refresh": True},
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=self.timeout,
        )
        data = self._parse_response(resp)
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise SupersetAPIError(resp.status_code, "Login response missing access_token", payload=data)
        self._access_token = token
        return {"access_token": token, "csrf_token": self.fetch_csrf_token()}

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
````

### `backend/superset_adapter/client.py` (134 lines — verbatim)

````python
"""Apache Superset 6.1.0 REST API Domain Client built on SupersetSessionBase."""

from __future__ import annotations

import copy
import json
from typing import Any

from backend.superset_adapter.chart_builder import build_paginated_table_payloads
from backend.superset_adapter.http_session import (
    DEFAULT_TIMEOUT_SECONDS,
    WRITE_METHODS,
    SupersetAPIError,
    SupersetSessionBase,
)

__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "SupersetAPIError",
    "SupersetClient",
    "WRITE_METHODS",
    "build_paginated_table_payloads",
]


class SupersetClient(SupersetSessionBase):
    """Domain REST operations on Apache Superset 6.1.0 (datasets, charts, dashboards, embed, guest tokens)."""

    def find_dataset(self, table_name: str) -> dict[str, Any]:
        """Look up a registered Superset dataset by exact table/view name."""
        q = json.dumps({"filters": [{"col": "table_name", "opr": "eq", "value": table_name}]})
        items = self.request("GET", "/api/v1/dataset/", params={"q": q}).get("result") or []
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

    def update_chart_dashboards(
        self,
        chart_id: int,
        dashboard_ids: list[int],
        *,
        params: dict[str, Any] | None = None,
        query_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update chart dashboard links via PUT /api/v1/chart/{id} (avoids Issue #32966 chart drop)."""
        payload: dict[str, Any] = {"dashboards": [int(d) for d in dashboard_ids]}
        if params is not None:
            payload["params"] = json.dumps(params, sort_keys=True)
        if query_context is not None:
            payload["query_context"] = json.dumps(query_context, sort_keys=True)
        return self.request("PUT", f"/api/v1/chart/{int(chart_id)}", json_body=payload)

    def create_dashboard(
        self,
        *,
        dashboard_title: str,
        slug: str,
        position_json: dict[str, Any],
        published: bool = True,
        json_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a Superset 6.1.0 dashboard via POST /api/v1/dashboard/."""
        payload: dict[str, Any] = {
            "dashboard_title": dashboard_title,
            "slug": slug,
            "position_json": json.dumps(position_json, sort_keys=True),
            "published": bool(published),
        }
        if json_metadata is not None:
            payload["json_metadata"] = json.dumps(json_metadata, sort_keys=True)
        return self.request("POST", "/api/v1/dashboard/", json_body=payload)

    def enable_embedded_dashboard(self, dashboard_id: int, allowed_domains: list[str]) -> dict[str, Any]:
        """Enable embedded mode on dashboard via POST /api/v1/dashboard/{id}/embedded."""
        if not allowed_domains:
            raise ValueError("allowed_domains must be non-empty")
        return self.request("POST", f"/api/v1/dashboard/{int(dashboard_id)}/embedded", json_body={"allowed_domains": list(allowed_domains)})

    def query_chart_sql(self, query_context: dict[str, Any]) -> list[str]:
        """Compile real SQL via POST /api/v1/chart/data with result_type='query' (no DB execution)."""
        payload = copy.deepcopy(query_context)
        payload["result_type"] = "query"
        data = self.request("POST", "/api/v1/chart/data", json_body=payload)
        sqls = [str(item["query"]).strip() for item in (data.get("result") or []) if item.get("query")]
        if not sqls:
            raise SupersetAPIError(500, "Superset result_type='query' returned no SQL statements", payload=data)
        return sqls

    def query_chart_data(self, query_context: dict[str, Any]) -> dict[str, Any]:
        """Execute POST /api/v1/chart/data using the active session and CSRF headers."""
        return self.request("POST", "/api/v1/chart/data", json_body=query_context)

    def issue_guest_token(
        self,
        *,
        user: dict[str, str],
        resources: list[dict[str, str]],
        rls: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Mint a Superset 6.1.0 Guest Token via POST /api/v1/security/guest_token/."""
        return self.request("POST", "/api/v1/security/guest_token/", json_body={"user": user, "resources": resources, "rls": rls})

    def delete_chart(self, chart_id: int) -> dict[str, Any]:
        return self.request("DELETE", f"/api/v1/chart/{int(chart_id)}")

    def delete_dashboard(self, dashboard_id: int) -> dict[str, Any]:
        return self.request("DELETE", f"/api/v1/dashboard/{int(dashboard_id)}")
````

### `backend/superset_adapter/chart_builder.py` (187 lines — verbatim)

````python
"""Superset 6.1.0 Chart Builder emitting SIMPLE params + query_context for all 5 allowlisted viz_types."""

from __future__ import annotations

from typing import Any

SAFE_VIZ_TYPES: frozenset[str] = frozenset(
    {"big_number_total", "echarts_timeseries_line", "echarts_timeseries_bar", "pie", "table"}
)
SAFE_AGGREGATES: frozenset[str] = frozenset({"SUM", "AVG", "COUNT", "MIN", "MAX"})
PIE_MAX_ROW_LIMIT = 5
BAR_MAX_ROW_LIMIT = 10


def _compile_simple_metrics(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("Chart must include at least one metric")
    compiled: list[dict[str, Any]] = []
    for m in metrics:
        if "sqlExpression" in m or "sql_expression" in m:
            raise ValueError("Metric sqlExpression is strictly forbidden")
        agg = m.get("aggregate")
        if agg not in SAFE_AGGREGATES:
            raise ValueError(f"Unsupported metric aggregate: {agg!r}")
        col = str(m["column"])
        compiled.append({"expressionType": "SIMPLE", "column": {"column_name": col}, "aggregate": str(agg), "label": str(m.get("label") or f"{agg}({col})")})
    return compiled


def compile_chart_spec(chart: dict[str, Any]) -> dict[str, Any]:
    """Validate and compile one DashboardSpec chart into deterministic Superset SIMPLE structures."""
    viz = chart.get("viz_type")
    if viz not in SAFE_VIZ_TYPES:
        raise ValueError(f"Unsafe viz_type: {viz!r}")
    if "sqlExpression" in chart or "sql_expression" in chart:
        raise ValueError("sqlExpression is strictly forbidden")

    row_limit = int(chart["row_limit"])
    if not (1 <= row_limit <= 10000):
        raise ValueError(f"row_limit {row_limit} out of range 1..10000")
    if viz == "pie" and row_limit > PIE_MAX_ROW_LIMIT:
        raise ValueError(f"Pie row_limit {row_limit} exceeds max {PIE_MAX_ROW_LIMIT}")
    if viz == "echarts_timeseries_bar":
        if row_limit > BAR_MAX_ROW_LIMIT:
            raise ValueError(f"Bar row_limit {row_limit} exceeds max {BAR_MAX_ROW_LIMIT}")
        if chart.get("order_desc") is not True:
            raise ValueError("echarts_timeseries_bar requires order_desc=True")
        if chart.get("group_others_when_limit_reached") is not False:
            raise ValueError("echarts_timeseries_bar requires group_others_when_limit_reached=False (Issue #46819)")
    if viz == "table":
        if chart.get("query_mode") != "aggregate" or chart.get("server_pagination") is not True:
            raise ValueError("table requires query_mode='aggregate' and server_pagination=True")
        page_len = chart.get("server_page_length")
        if not isinstance(page_len, int) or isinstance(page_len, bool) or not (10 <= page_len <= 200):
            raise ValueError("table requires server_page_length within 10..200")

    entry: dict[str, Any] = {
        "chart_id": str(chart["chart_id"]),
        "title": str(chart.get("title") or chart["chart_id"]),
        "viz_type": str(viz),
        "metrics": _compile_simple_metrics(chart.get("metrics", [])),
        "row_limit": row_limit,
    }
    if chart.get("dimensions"):
        entry["dimensions"] = [str(d) for d in chart["dimensions"]]
    if chart.get("time_column") is not None:
        entry["time_column"] = str(chart["time_column"])
    if "grid_width" in chart:
        entry["grid_width"] = int(chart["grid_width"])
    if "time_range" in chart:
        entry["time_range"] = str(chart["time_range"])
    if chart.get("filters"):
        entry["filters"] = list(chart["filters"])
    if viz == "echarts_timeseries_bar":
        entry["order_desc"] = True
        entry["group_others_when_limit_reached"] = False
    if viz == "table":
        entry["query_mode"] = "aggregate"
        entry["server_pagination"] = True
        entry["server_page_length"] = int(chart["server_page_length"])
    return entry


def _compile_filters(filters: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    adhoc, qfilters = [], []
    for flt in filters:
        if "sqlExpression" in flt or "sql_expression" in flt:
            raise ValueError("Filter sqlExpression is strictly forbidden")
        col, op, val = str(flt["column"]), str(flt["operator"]), flt["value"]
        adhoc.append({"clause": "WHERE", "expressionType": "SIMPLE", "subject": col, "operator": op, "comparator": val})
        qfilters.append({"col": col, "op": op, "val": val})
    return adhoc, qfilters


def build_chart_superset_payloads(
    chart: dict[str, Any],
    datasource_id: int,
    *,
    default_time_range: str = "No filter",
    dashboard_id: int | None = None,
    slice_id: int | None = None,
    row_offset: int = 0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build Superset 6.1.0 params (SIMPLE) AND query_context for any of the 5 allowlisted viz_types."""
    compiled = compile_chart_spec(chart) if "expressionType" not in (chart.get("metrics") or [{}])[0] else chart
    viz, metrics = str(compiled["viz_type"]), list(compiled["metrics"])
    dims = list(compiled.get("dimensions") or [])
    time_col = compiled.get("time_column")
    time_range = str(compiled.get("time_range") or default_time_range)
    row_limit = int(compiled["row_limit"])
    adhoc_filters, qfilters = _compile_filters(list(compiled.get("filters") or []))

    params: dict[str, Any] = {"datasource": f"{int(datasource_id)}__table", "viz_type": viz, "adhoc_filters": adhoc_filters, "time_range": time_range}
    if time_col:
        params["granularity_sqla"] = time_col
    if dashboard_id is not None:
        params["dashboardId"] = int(dashboard_id)
    if slice_id is not None:
        params["slice_id"] = int(slice_id)

    qobj: dict[str, Any] = {"extras": {"having": "", "where": ""}, "filters": qfilters, "time_range": time_range}
    if time_col and time_range != "No filter":
        qobj["granularity"] = time_col

    if viz == "big_number_total":
        params.update({"metric": metrics[0], "row_limit": row_limit})
        qobj.update({"columns": [], "metrics": [metrics[0]], "row_limit": row_limit})
    elif viz == "echarts_timeseries_line":
        x_col = time_col or (dims[0] if dims else None)
        q_cols = ([x_col] if x_col else []) + [d for d in dims if d != x_col]
        params.update({"x_axis": x_col, "metrics": metrics, "groupby": dims, "row_limit": row_limit, "order_desc": True})
        qobj.update({"columns": q_cols, "metrics": metrics, "orderby": [[metrics[0], False]], "row_limit": row_limit, "order_desc": True})
    elif viz == "echarts_timeseries_bar":
        x_col = dims[0] if dims else time_col
        q_cols = list(dims) if dims else ([time_col] if time_col else [])
        params.update({"x_axis": x_col, "metrics": metrics, "groupby": dims[1:] if len(dims) > 1 else [], "row_limit": row_limit, "order_desc": True, "group_others_when_limit_reached": False})
        qobj.update({"columns": q_cols, "metrics": metrics, "orderby": [[metrics[0], False]], "row_limit": row_limit, "order_desc": True})
    elif viz == "pie":
        params.update({"groupby": dims, "metric": metrics[0], "row_limit": row_limit, "sort_by_metric": True})
        qobj.update({"columns": dims, "metrics": [metrics[0]], "orderby": [[metrics[0], False]], "row_limit": row_limit, "order_desc": True})
    elif viz == "table":
        page_len = int(compiled["server_page_length"])
        params.update({"query_mode": "aggregate", "groupby": dims, "metrics": metrics, "order_desc": True, "server_pagination": True, "server_page_length": page_len, "row_limit": row_limit})
        qobj.update({"columns": dims, "metrics": metrics, "orderby": [[metrics[0], False]], "row_limit": page_len, "row_offset": int(row_offset), "is_rowcount": False})

    qctx: dict[str, Any] = {
        "datasource": {"id": int(datasource_id), "type": "table"},
        "force": False,
        "form_data": params,
        "result_format": "json",
        "result_type": "full",
        "queries": [qobj],
    }
    return params, qctx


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
    metric = {"expressionType": "SIMPLE", "column": {"column_name": metric_column}, "aggregate": aggregate, "label": metric_label}
    params: dict[str, Any] = {
        "datasource": f"{int(datasource_id)}__table", "viz_type": "table", "query_mode": "aggregate",
        "groupby": [groupby_column], "metrics": [metric], "order_desc": order_desc,
        "server_pagination": True, "server_page_length": int(page_length), "row_limit": int(row_limit), "adhoc_filters": [],
    }
    qctx: dict[str, Any] = {
        "datasource": {"id": int(datasource_id), "type": "table"}, "force": False, "form_data": params,
        "result_format": "json", "result_type": "full",
        "queries": [{"columns": [groupby_column], "metrics": [metric], "orderby": [[metric, not order_desc]], "row_limit": int(page_length), "row_offset": int(row_offset), "extras": {"having": "", "where": ""}, "filters": [], "is_rowcount": False}],
    }
    return params, qctx
````

### `backend/superset_adapter/publisher.py` (105 lines — verbatim)

````python
"""Live Superset 6.1.0 Dashboard Publisher emitting validated Contract 3 EmbedPublishSpec."""

from __future__ import annotations

import os
from typing import Any

from backend.superset_adapter.chart_builder import build_chart_superset_payloads, compile_chart_spec
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.position_grid import SAFE_LAYOUT_PRESETS, build_position_json
from backend.superset_adapter.publish_spec import (
    build_embed_publish_spec,
    validate_embed_publish_spec,
)


def _resolve_allowed_domains(allowed_domains: list[str] | None) -> list[str]:
    if allowed_domains is not None:
        return list(allowed_domains)
    raw = os.environ.get("EMLP_APP_ORIGIN", "https://app.emlp.example.com")
    return [o.strip() for o in raw.split(",") if o.strip()]


def publish_dashboard_to_superset(
    client: SupersetClient,
    dashboard_spec: dict[str, Any],
    *,
    column_snapshot: list[dict[str, str]],
    allowed_domains: list[str] | None = None,
    rls_tenant_column: str = "tenant_id",
    token_ttl_seconds: int = 300,
    slug_override: str | None = None,
) -> dict[str, Any]:
    """Compile & publish DashboardSpec to Superset 6.1.0 and return validated Contract 3 EmbedPublishSpec."""
    charts_raw = dashboard_spec.get("charts")
    if not isinstance(charts_raw, list) or not charts_raw:
        raise ValueError("DashboardSpec must contain at least one chart")
    layout_preset = str(dashboard_spec.get("layout_preset") or "kpi_top_trend_grid")
    if layout_preset not in SAFE_LAYOUT_PRESETS:
        raise ValueError(f"Unsupported layout_preset: {layout_preset!r}")

    compiled_charts = [compile_chart_spec(c) for c in charts_raw]
    dataset_id = str(dashboard_spec["dataset_id"])
    dataset_pk = int(client.find_dataset(dataset_id)["id"])
    default_tr = str(dashboard_spec.get("time_range") or "No filter")

    created_charts: list[dict[str, Any]] = []
    for entry in compiled_charts:
        params, qctx = build_chart_superset_payloads(entry, dataset_pk, default_time_range=default_tr)
        resp = client.create_chart(
            slice_name=str(entry["title"]),
            viz_type=str(entry["viz_type"]),
            datasource_id=dataset_pk,
            params=params,
            query_context=qctx,
        )
        created_charts.append({**entry, "superset_chart_id": int(resp["id"]), "params": params, "query_context": qctx})

    position_json = build_position_json(created_charts, layout_preset)
    slug = (slug_override or str(dashboard_spec["dashboard_id"])).lower()
    dash_resp = client.create_dashboard(
        dashboard_title=str(dashboard_spec["title"]),
        slug=slug,
        position_json=position_json,
        published=True,
    )
    dashboard_pk = int(dash_resp["id"])

    # Link charts -> dashboard & refresh form_data dashboardId/slice_id (Issues #32966/#27177/#47651)
    for ch in created_charts:
        cid = int(ch["superset_chart_id"])
        params, qctx = build_chart_superset_payloads(
            ch, dataset_pk, default_time_range=default_tr, dashboard_id=dashboard_pk, slice_id=cid
        )
        client.update_chart_dashboards(cid, [dashboard_pk], params=params, query_context=qctx)
        ch["params"] = params
        ch["query_context"] = qctx

    domains = _resolve_allowed_domains(allowed_domains)
    embed_resp = client.enable_embedded_dashboard(dashboard_pk, domains)
    embed_result = embed_resp.get("result") if isinstance(embed_resp.get("result"), dict) else embed_resp
    embedded_uuid = str(embed_result["uuid"])

    publish_spec = build_embed_publish_spec(
        dashboard_id=dashboard_pk,
        dashboard_slug=slug,
        dashboard_layer=str(dashboard_spec["dashboard_layer"]),
        embedded_uuid=embedded_uuid,
        dataset_pk=dataset_pk,
        dataset_id=dataset_id,
        rls_tenant_column=rls_tenant_column,
        allowed_domains=domains,
        approved_spec=dashboard_spec,
        column_snapshot=column_snapshot,
        token_ttl_seconds=token_ttl_seconds,
    )
    validate_embed_publish_spec(publish_spec)
    return {
        "publish_spec": publish_spec,
        "dashboard_pk": dashboard_pk,
        "embedded_uuid": embedded_uuid,
        "dataset_pk": dataset_pk,
        "position_json": position_json,
        "charts": created_charts,
    }
````

### `backend/superset_adapter/publish_spec.py` (105 lines — verbatim)

````python
"""Contract 3 EmbedPublishSpec v1.1.0 Builder, Validator & Narrow CSP Header Helper."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

from jsonschema import Draft202012Validator

from backend.superset_adapter.position_grid import (
    compute_schema_snapshot_hash,
    compute_spec_digest,
)

REQUIRED_GUEST_ROLE = "EMLP_EMBEDDED_GUEST"
MIN_GUEST_TOKEN_TTL_SECONDS = 60
MAX_GUEST_TOKEN_TTL_SECONDS = 300
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
HTTPS_DOMAIN_PATTERN = re.compile(r"^https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?$")

_C3_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "contracts" / "embed_publish_spec.v1.1.0.schema.json"
)
_C3_VALIDATOR = Draft202012Validator(json.loads(_C3_SCHEMA_PATH.read_text(encoding="utf-8")))


def validate_embed_publish_spec(publish_spec: dict[str, Any]) -> dict[str, Any]:
    """Validate Contract 3 EmbedPublishSpec v1.1.0 using Draft202012Validator."""
    _C3_VALIDATOR.validate(publish_spec)
    return publish_spec


def build_embed_publish_spec(
    *,
    dashboard_id: int,
    dashboard_slug: str,
    dashboard_layer: str,
    embedded_uuid: str,
    dataset_pk: int,
    dataset_id: str,
    rls_tenant_column: str,
    allowed_domains: list[str],
    approved_spec: dict[str, Any],
    column_snapshot: list[dict[str, str]],
    token_ttl_seconds: int = 300,
    guest_role_name: str = REQUIRED_GUEST_ROLE,
    published_at: str | None = None,
) -> dict[str, object]:
    """Build strict Contract 3 (embed_publish_spec.v1.1.0) payload with real SHA-256 hashes."""
    if not isinstance(dashboard_id, int) or isinstance(dashboard_id, bool) or dashboard_id < 1:
        raise ValueError("dashboard_id must be a positive integer")
    if not isinstance(dataset_pk, int) or isinstance(dataset_pk, bool) or dataset_pk < 1:
        raise ValueError("dataset_pk must be a positive integer")
    if not UUID_PATTERN.match(embedded_uuid):
        raise ValueError(f"embedded_uuid must be a valid UUID: {embedded_uuid!r}")
    if guest_role_name != REQUIRED_GUEST_ROLE:
        raise PermissionError(f"guest_role_name must be '{REQUIRED_GUEST_ROLE}', got {guest_role_name!r}")
    if not (MIN_GUEST_TOKEN_TTL_SECONDS <= token_ttl_seconds <= MAX_GUEST_TOKEN_TTL_SECONDS):
        raise ValueError(
            f"token_ttl_seconds must be within {MIN_GUEST_TOKEN_TTL_SECONDS}..{MAX_GUEST_TOKEN_TTL_SECONDS}"
        )
    if not allowed_domains:
        raise ValueError("allowed_domains must be a non-empty list of HTTPS origins")
    for domain in allowed_domains:
        if not HTTPS_DOMAIN_PATTERN.match(domain) or "*" in domain:
            raise ValueError(f"Unsafe allowed_domains entry: {domain!r}")
    if not column_snapshot:
        raise ValueError("column_snapshot must be non-empty")

    ts = published_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema_version": "1.1.0",
        "dashboard_id": dashboard_id,
        "dashboard_slug": dashboard_slug,
        "dashboard_layer": dashboard_layer,
        "embedded_uuid": embedded_uuid,
        "dataset_pk": dataset_pk,
        "dataset_id": dataset_id,
        "rls_tenant_column": rls_tenant_column,
        "allowed_domains": list(allowed_domains),
        "guest_role_name": REQUIRED_GUEST_ROLE,
        "token_ttl_seconds": token_ttl_seconds,
        "approved_spec_hash": compute_spec_digest(approved_spec),
        "schema_snapshot_hash": compute_schema_snapshot_hash(column_snapshot),
        "column_snapshot": list(column_snapshot),
        "published_at": ts,
    }


def build_embed_csp_headers(allowed_frame_ancestors: tuple[str, ...]) -> dict[str, str]:
    """Build narrow Talisman CSP frame-ancestors header for HTTPS host origins."""
    if not allowed_frame_ancestors:
        raise ValueError("At least one HTTPS frame-ancestors origin is required")
    for origin in allowed_frame_ancestors:
        if not origin.startswith("https://") or "*" in origin:
            raise ValueError(f"Unsafe frame-ancestors origin: {origin!r}")
    return {
        "Content-Security-Policy": f"frame-ancestors {' '.join(allowed_frame_ancestors)};",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    }
````

### `backend/superset_adapter/guest_token.py` (149 lines — verbatim)

````python
"""Superset 6.1.0 Guest Token RLS Service & Runtime Validation (non-empty username, tenant allowlist)."""

from __future__ import annotations

import re
from typing import Any

from backend.superset_adapter.chart_builder import SAFE_VIZ_TYPES
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.publish_spec import (
    MAX_GUEST_TOKEN_TTL_SECONDS,
    MIN_GUEST_TOKEN_TTL_SECONDS,
    REQUIRED_GUEST_ROLE,
    UUID_PATTERN,
    build_embed_csp_headers,
    build_embed_publish_spec,
    validate_embed_publish_spec,
)

SUPPORTED_EMBED_VIZ_COUNT = len(SAFE_VIZ_TYPES)
JINJA_TOKEN_PATTERN = re.compile(r"\{\{|\}\}|\{%|%\}|\{#|#\}")
TENANT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
USER_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")
IDENT_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")

__all__ = [
    "MAX_GUEST_TOKEN_TTL_SECONDS",
    "MIN_GUEST_TOKEN_TTL_SECONDS",
    "REQUIRED_GUEST_ROLE",
    "SUPPORTED_EMBED_VIZ_COUNT",
    "build_embed_csp_headers",
    "build_embed_publish_spec",
    "build_guest_token_request_payload",
    "mint_superset_guest_token",
    "request_superset_guest_token",
    "validate_embed_publish_spec",
    "validate_tenant_id",
    "validate_user_id",
]


def validate_tenant_id(tenant_id: str) -> str:
    """Validate server-derived tenant_id strictly against ^[a-zA-Z0-9_-]{1,64}$."""
    clean = tenant_id.strip() if isinstance(tenant_id, str) else ""
    if not TENANT_ID_PATTERN.match(clean):
        raise ValueError(f"Invalid tenant_id format: {tenant_id!r}")
    return clean


def validate_user_id(user_id: str) -> str:
    """Validate server-derived user_id against ^[a-zA-Z0-9_.-]{1,64}$."""
    clean = user_id.strip() if isinstance(user_id, str) else ""
    if not USER_ID_PATTERN.match(clean):
        raise ValueError(f"Invalid user_id format: {user_id!r}")
    return clean


def build_guest_token_request_payload(
    *,
    tenant_id: str,
    user_id: str,
    embedded_uuid: str,
    dataset_pk: int,
    rls_tenant_column: str = "tenant_id",
) -> dict[str, Any]:
    """Build hardened Superset 6.1.0 POST /api/v1/security/guest_token/ payload from server session."""
    safe_tenant = validate_tenant_id(tenant_id)
    safe_user = validate_user_id(user_id)
    if not UUID_PATTERN.match(embedded_uuid):
        raise ValueError(f"embedded_uuid must be a valid UUID: {embedded_uuid!r}")
    if not isinstance(dataset_pk, int) or isinstance(dataset_pk, bool) or dataset_pk < 1:
        raise ValueError("dataset_pk must be a positive integer")
    if not IDENT_PATTERN.match(rls_tenant_column):
        raise ValueError(f"Invalid rls_tenant_column: {rls_tenant_column!r}")
    return {
        "user": {"username": f"emlp_t{safe_tenant}_u{safe_user}", "first_name": "EMLP", "last_name": "EmbeddedGuest"},
        "resources": [{"type": "dashboard", "id": embedded_uuid}],
        "rls": [{"dataset": int(dataset_pk), "clause": f"{rls_tenant_column} = '{safe_tenant}'"}],
    }


def request_superset_guest_token(
    client: SupersetClient,
    *,
    tenant_id: str,
    user_id: str,
    embedded_uuid: str,
    dataset_pk: int,
    rls_tenant_column: str = "tenant_id",
) -> dict[str, Any]:
    """Mint a real tenant-scoped Superset 6.1.0 Guest Token with mandatory non-empty username and RLS."""
    payload = build_guest_token_request_payload(
        tenant_id=tenant_id, user_id=user_id, embedded_uuid=embedded_uuid,
        dataset_pk=dataset_pk, rls_tenant_column=rls_tenant_column,
    )
    resp = client.issue_guest_token(user=payload["user"], resources=payload["resources"], rls=payload["rls"])
    token = resp.get("token")
    if not isinstance(token, str) or not token.strip():
        raise RuntimeError("Superset guest_token response missing non-empty 'token'")
    return {
        "token": token,
        "guest_username": payload["user"]["username"],
        "embedded_uuid": embedded_uuid,
        "dataset_pk": int(dataset_pk),
        "guest_role": REQUIRED_GUEST_ROLE,
        "rls_enforced": True,
    }


def mint_superset_guest_token(
    embedded_uuid: str,
    superset_domain: str,
    guest_username: str,
    rls_clauses: list[dict[str, object]],
    ttl_seconds: int = 300,
    guest_role: str = REQUIRED_GUEST_ROLE,
) -> dict[str, object]:
    """Validate embedded guest token contract constraints for Superset >= 6.0.0 (6.1.0)."""
    if not guest_username or not guest_username.strip():
        raise ValueError("guest_username must be non-empty to prevent Superset 5.0/6.x RLS bypass")
    if not superset_domain.startswith("https://"):
        raise ValueError("superset_domain must use HTTPS (same-root for Safari ITP)")
    if guest_role != REQUIRED_GUEST_ROLE:
        raise PermissionError(f"Guest role must be '{REQUIRED_GUEST_ROLE}', got {guest_role!r}")
    if not (MIN_GUEST_TOKEN_TTL_SECONDS <= ttl_seconds <= MAX_GUEST_TOKEN_TTL_SECONDS):
        raise ValueError(
            f"guest_token_ttl_seconds must be within {MIN_GUEST_TOKEN_TTL_SECONDS}..{MAX_GUEST_TOKEN_TTL_SECONDS}"
        )
    if not rls_clauses:
        raise ValueError("At least one server-side RLS clause is required")

    for idx, rule in enumerate(rls_clauses):
        clause = rule.get("clause")
        if not isinstance(clause, str) or not clause.strip():
            raise ValueError(f"rls_clauses[{idx}] must contain a non-empty 'clause'")
        if ";" in clause or JINJA_TOKEN_PATTERN.search(clause):
            raise ValueError(f"rls_clauses[{idx}] contains forbidden SQL/Jinja tokens")
        if "dataset" in rule and (not isinstance(rule["dataset"], int) or isinstance(rule["dataset"], bool)):
            raise ValueError(f"rls_clauses[{idx}]['dataset'] must be an integer dataset ID")

    return {
        "embedded_uuid": embedded_uuid,
        "superset_domain": superset_domain.rstrip("/"),
        "guest_token_ttl_seconds": ttl_seconds,
        "rls_enforced": True,
        "guest_username": guest_username.strip(),
        "guest_role": REQUIRED_GUEST_ROLE,
        "rls_clause_count": len(rls_clauses),
    }
````

### `backend/api/wizard_routes.py` (240 lines — verbatim)

````python
"""FastAPI Wizard Steps 1-3 API routes (/profile, /intent, /approve with anti-TOCTOU gate)."""

from __future__ import annotations

import os
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine.gate1_schema import (
    ALLOWED_CURATED_VIEWS,
    GuardrailError,
    validate_data_profile_v110,
)
from backend.decision_engine.layout_mapper import map_intent_to_layout
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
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


class WizardApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dashboard_spec: dict[str, Any]
    data_profile: dict[str, Any] | None = None
    compiled_sqls: list[str] | None = None
    max_total_cost: float = Field(default=100_000.0, gt=0.0)
    app_timeout_seconds: float = Field(default=10.0, gt=0.0, le=30.0)
    pii_policy: str | None = Field(default=None)


def _err_422(code: str, message: str, *, gate: int | None = None, details: dict[str, Any] | None = None) -> JSONResponse:
    content: dict[str, Any] = {"status": "error", "error_code": code, "message": message}
    if gate is not None:
        content["gate"] = gate
    if details:
        content["details"] = details
    return JSONResponse(status_code=422, content=content)


def create_wizard_router(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
    profile_resolver: Callable[[str], dict[str, Any]] | None = None,
    query_sql_fn: Callable[[dict[str, Any]], list[str]] | None = None,
    compile_fn: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
) -> APIRouter:
    """Create FastAPI router for Wizard Step 1 (/profile), Step 2 (/intent), and Step 3 (/approve)."""
    router = APIRouter(prefix="/api/v1/wizard", tags=["wizard"])
    active_profiler = profile_fn or verify_and_profile_curated_view

    @router.post("/profile")
    def wizard_step1_profile(body: WizardProfileRequest, request: Request) -> JSONResponse:
        _ = request
        effective_dsn = db_dsn or os.environ.get("EMLP_RO_BI_DSN")
        try:
            profile = active_profiler(
                dataset_id=body.dataset_id,
                output_intent=body.output_intent.model_dump(),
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
                content={"status": "error", "error_code": err.code, "message": err.message, "details": err.details},
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "Outbound PII detected and blocked by policy.", details={"detected_types": err.detected_types})
        except (ValueError, PermissionError) as err:
            return _err_422("VALIDATION_ERROR", str(err))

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
        try:
            cleaned, detected = scan_and_redact_outbound_payload(
                {"output_intent": body.output_intent.model_dump()},
                policy=body.pii_policy,
                engine=body.pii_engine,
            )
            intent_dict = cleaned["output_intent"]
            validated = validate_output_intent(intent_dict)

            validated_profile: dict[str, Any] | None = None
            profile_pii_types: list[str] = []
            if body.data_profile is not None:
                cleaned_profile, profile_pii_types = scan_and_redact_outbound_payload(
                    body.data_profile,
                    policy=body.pii_policy,
                    engine=body.pii_engine,
                )
                validated_profile = validate_data_profile_v110(cleaned_profile)

            plan = map_intent_to_layout(
                validated,
                data_profile=validated_profile,
                prefer_executive_2x2=body.prefer_executive_2x2,
                force_table_focus=body.force_table_focus,
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "Outbound PII detected and blocked by policy.", details={"detected_types": err.detected_types})
        except GuardrailError as err:
            return _err_422(err.code, err.message, gate=err.gate, details=err.details)
        except ValueError as err:
            return _err_422("INVALID_OUTPUT_INTENT", str(err))

        all_redacted = sorted(set(detected) | set(profile_pii_types))
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "output_intent": intent_dict,
                "redacted_pii_types": all_redacted,
                "layout_plan": plan.to_dict(),
            },
        )

    @router.post("/approve")
    def wizard_step3_approve(body: WizardApproveRequest, request: Request) -> JSONResponse:
        if "tenant_id" in request.query_params:
            return _err_422("CLIENT_TENANT_FORBIDDEN", "Client-supplied tenant_id is forbidden.")
        if query_sql_fn is not None and body.compiled_sqls is not None:
            return _err_422("CLIENT_SQL_FORBIDDEN", "Client compiled_sqls forbidden when server query_sql_fn is set.")
        effective_dsn = db_dsn or os.environ.get("EMLP_RO_BI_DSN")
        try:
            if profile_resolver is not None:
                spec_ds = str(body.dashboard_spec.get("dataset_id") or "").strip()
                if not spec_ds:
                    return _err_422("INVALID_DASHBOARD_SPEC", "dashboard_spec.dataset_id is required.")
                authoritative_profile = profile_resolver(spec_ds)
            else:
                if body.data_profile is None:
                    return _err_422("MISSING_DATA_PROFILE", "data_profile is required.")
                authoritative_profile = body.data_profile

            cleaned_profile, _ = scan_and_redact_outbound_payload(authoritative_profile, policy=body.pii_policy or "block")
            validated_profile = validate_data_profile_v110(cleaned_profile)
            cardinalities = {str(c["name"]): int(c["distinct_count"]) for c in validated_profile.get("columns", [])}
            reval = revalidate_approved_spec_gates_1_to_4(
                dashboard_spec=body.dashboard_spec,
                column_cardinalities=cardinalities,
                compiled_sqls=None if query_sql_fn is not None else body.compiled_sqls,
                allowed_tables=ALLOWED_CURATED_VIEWS,
                connection_role="emlp_ro_bi",
                data_profile=validated_profile,
                sql_resolver=query_sql_fn,
                dsn=effective_dsn,
                connection_factory=connection_factory,
                max_total_cost=body.max_total_cost,
                app_timeout_seconds=body.app_timeout_seconds,
            )
        except PIIPolicyViolationError as err:
            return _err_422("PII_BLOCKED", "PII detected in data_profile.", details={"detected_types": err.detected_types})
        except GuardrailError as err:
            return _err_422(err.code, err.message, gate=err.gate, details=err.details)
        except (ValueError, PermissionError) as err:
            return _err_422("REVALIDATION_FAILED", str(err))

        compiled = compile_fn(body.dashboard_spec, validated_profile) if compile_fn is not None else None
        return JSONResponse(status_code=200, content={"status": "ok", "revalidation": reval, "compiled": compiled})

    return router


def create_wizard_app(
    *,
    db_dsn: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
    profile_fn: Callable[..., dict[str, Any]] | None = None,
    profile_resolver: Callable[[str], dict[str, Any]] | None = None,
    query_sql_fn: Callable[[dict[str, Any]], list[str]] | None = None,
    compile_fn: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
) -> FastAPI:
    """Create standalone FastAPI application exposing Wizard Steps 1-3 endpoints."""
    app = FastAPI(title="EMLP-P05 Wizard Steps 1-3 API", version="1.1.0")
    app.include_router(
        create_wizard_router(
            db_dsn=db_dsn,
            connection_factory=connection_factory,
            profile_fn=profile_fn,
            profile_resolver=profile_resolver,
            query_sql_fn=query_sql_fn,
            compile_fn=compile_fn,
        )
    )
    return app
````

### `backend/api/embed_routes.py` (181 lines — verbatim)

````python
"""FastAPI Embedded Guest Token route (/api/v1/embed/guest-token) with server-side tenant & RLS column."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.superset_adapter.client import SupersetAPIError, SupersetClient
from backend.superset_adapter.guest_token import (
    IDENT_PATTERN,
    MAX_GUEST_TOKEN_TTL_SECONDS,
    REQUIRED_GUEST_ROLE,
    request_superset_guest_token,
    validate_tenant_id,
    validate_user_id,
)

FORBIDDEN_CLIENT_QUERY_PARAMS = frozenset({"tenant_id", "user_id", "rls_tenant_column"})


class GuestTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    embedded_uuid: str = Field(..., min_length=36, max_length=36)
    dataset_pk: int | None = Field(default=None, ge=1)


def _default_session_resolver(request: Request) -> tuple[str, str]:
    tenant_id = getattr(request.state, "session_tenant_id", None)
    user_id = getattr(request.state, "session_user_id", None)
    if not tenant_id or not user_id:
        raise PermissionError("Authenticated server-side session is required")
    return str(tenant_id), str(user_id)


def _resolve_publish_binding(
    embedded_uuid: str,
    client_dataset_pk: int | None,
    publish_resolver: Callable[[str], tuple[int, str] | dict[str, Any]] | None,
    default_rls_tenant_column: str,
) -> tuple[int, str]:
    """Resolve (dataset_pk, rls_tenant_column) strictly on the server (never from client)."""
    if publish_resolver is not None:
        binding = publish_resolver(embedded_uuid)
        if isinstance(binding, dict):
            resolved_pk = int(binding["dataset_pk"])
            resolved_col = str(binding.get("rls_tenant_column") or default_rls_tenant_column)
        else:
            resolved_pk, resolved_col = int(binding[0]), str(binding[1])
        if client_dataset_pk is not None and int(client_dataset_pk) != resolved_pk:
            raise ValueError(
                f"Client dataset_pk {client_dataset_pk} does not match server publish spec {resolved_pk}"
            )
    else:
        if client_dataset_pk is None:
            raise ValueError("dataset_pk is required when publish_resolver is not configured")
        resolved_pk = int(client_dataset_pk)
        resolved_col = default_rls_tenant_column

    if not IDENT_PATTERN.match(resolved_col):
        raise ValueError(f"Invalid server rls_tenant_column: {resolved_col!r}")
    return resolved_pk, resolved_col


def create_embed_router(
    *,
    superset_client: SupersetClient | None = None,
    session_resolver: Callable[[Request], tuple[str, str]] | None = None,
    publish_resolver: Callable[[str], tuple[int, str] | dict[str, Any]] | None = None,
    default_rls_tenant_column: str = "tenant_id",
    issue_token_fn: Callable[..., dict[str, Any]] | None = None,
) -> APIRouter:
    """Create FastAPI router for Wizard Step 4 Guest Token minting (never trusts client tenant or RLS column)."""
    if not IDENT_PATTERN.match(default_rls_tenant_column):
        raise ValueError(f"Invalid default_rls_tenant_column: {default_rls_tenant_column!r}")

    router = APIRouter(prefix="/api/v1/embed", tags=["embed"])
    resolve_session = session_resolver or _default_session_resolver

    @router.post("/guest-token")
    def mint_embedded_guest_token(body: GuestTokenRequest, request: Request) -> JSONResponse:
        forbidden_qp = FORBIDDEN_CLIENT_QUERY_PARAMS.intersection(request.query_params.keys())
        if forbidden_qp:
            return JSONResponse(
                status_code=422,
                content={
                    "status": "error",
                    "error_code": "CLIENT_RLS_PARAM_FORBIDDEN",
                    "message": f"Client-supplied {sorted(forbidden_qp)} is strictly forbidden.",
                },
            )
        try:
            raw_tenant, raw_user = resolve_session(request)
            safe_tenant = validate_tenant_id(raw_tenant)
            safe_user = validate_user_id(raw_user)
        except PermissionError as err:
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error_code": "UNAUTHENTICATED", "message": str(err)},
            )
        except ValueError as err:
            return JSONResponse(
                status_code=422,
                content={"status": "error", "error_code": "INVALID_SESSION_IDENTITY", "message": str(err)},
            )

        try:
            dataset_pk, rls_col = _resolve_publish_binding(
                body.embedded_uuid,
                body.dataset_pk,
                publish_resolver,
                default_rls_tenant_column,
            )
            if issue_token_fn is not None:
                issued = issue_token_fn(
                    tenant_id=safe_tenant,
                    user_id=safe_user,
                    embedded_uuid=body.embedded_uuid,
                    dataset_pk=dataset_pk,
                    rls_tenant_column=rls_col,
                )
            else:
                if superset_client is None:
                    raise RuntimeError("SupersetClient is not configured for guest token service")
                issued = request_superset_guest_token(
                    superset_client,
                    tenant_id=safe_tenant,
                    user_id=safe_user,
                    embedded_uuid=body.embedded_uuid,
                    dataset_pk=dataset_pk,
                    rls_tenant_column=rls_col,
                )
        except (ValueError, LookupError) as err:
            return JSONResponse(
                status_code=422,
                content={"status": "error", "error_code": "INVALID_EMBED_REQUEST", "message": str(err)},
            )
        except SupersetAPIError as err:
            return JSONResponse(
                status_code=502,
                content={"status": "error", "error_code": "SUPERSET_UPSTREAM_ERROR", "message": str(err)},
            )

        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "token": str(issued["token"]),
                "embedded_uuid": body.embedded_uuid,
                "guest_role": REQUIRED_GUEST_ROLE,
                "ttl_seconds": MAX_GUEST_TOKEN_TTL_SECONDS,
                "rls_enforced": True,
            },
        )

    return router


def create_embed_app(
    *,
    superset_client: SupersetClient | None = None,
    session_resolver: Callable[[Request], tuple[str, str]] | None = None,
    publish_resolver: Callable[[str], tuple[int, str] | dict[str, Any]] | None = None,
    default_rls_tenant_column: str = "tenant_id",
    issue_token_fn: Callable[..., dict[str, Any]] | None = None,
) -> FastAPI:
    """Create standalone FastAPI app exposing /api/v1/embed/guest-token."""
    app = FastAPI(title="EMLP-P05 Embedded Guest Token API", version="1.1.0")
    app.include_router(
        create_embed_router(
            superset_client=superset_client,
            session_resolver=session_resolver,
            publish_resolver=publish_resolver,
            default_rls_tenant_column=default_rls_tenant_column,
            issue_token_fn=issue_token_fn,
        )
    )
    return app
````

### `frontend/wizard/Step4EmbeddedView.tsx` (126 lines — verbatim)

````tsx
/**
 * Wizard Step 4 (owner: chau) - Superset 6.1.0 Embedded Dashboard View.
 * Integrates @superset-ui/embedded-sdk (0.4.0) with EMLP_EMBEDDED_GUEST role (TTL 60..300s).
 * Never transmits tenant_id or user_id from the browser client; server derives tenant from session.
 */

import { embedDashboard } from "@superset-ui/embedded-sdk";

export type EmbedViewStatus = "idle" | "loading" | "mounted" | "error" | "timeout";

export interface Step4EmbeddedViewProps {
  readonly embeddedUuid: string;
  readonly datasetPk: number;
  readonly supersetDomain: string;
  readonly guestTokenEndpoint?: string;
  readonly timeoutMs?: number;
  readonly rlsEnforced: true;
  readonly onStatusChange?: (status: EmbedViewStatus, errorMessage?: string) => void;
}

export interface EmbeddedMountHandle {
  readonly unmount: () => void;
}

const DEFAULT_GUEST_TOKEN_ENDPOINT = "/api/v1/embed/guest-token";
const DEFAULT_TIMEOUT_MS = 10_000;

export async function fetchGuestTokenFromBackend(
  embeddedUuid: string,
  datasetPk: number,
  endpoint: string = DEFAULT_GUEST_TOKEN_ENDPOINT,
  timeoutMs: number = DEFAULT_TIMEOUT_MS,
): Promise<string> {
  const controller = new AbortController();
  const timerId = globalThis.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(endpoint, {
      method: "POST",
      credentials: "include",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      // Strictly omit tenant_id / user_id; backend extracts them from server session.
      body: JSON.stringify({
        embedded_uuid: embeddedUuid,
        dataset_pk: datasetPk,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`Guest token request failed with HTTP ${response.status}`);
    }

    const payload = (await response.json()) as { readonly token?: unknown };
    if (typeof payload.token !== "string" || payload.token.trim().length === 0) {
      throw new Error("Guest token response did not include a valid token string");
    }
    return payload.token;
  } catch (err: unknown) {
    if (err instanceof Error && err.name === "AbortError") {
      throw new Error(`Guest token request timed out after ${timeoutMs}ms`);
    }
    throw err;
  } finally {
    globalThis.clearTimeout(timerId);
  }
}

export async function mountSupersetEmbeddedDashboard(
  mountPoint: HTMLElement,
  props: Step4EmbeddedViewProps,
): Promise<EmbeddedMountHandle> {
  const endpoint = props.guestTokenEndpoint ?? DEFAULT_GUEST_TOKEN_ENDPOINT;
  const timeoutMs = props.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  props.onStatusChange?.("loading");

  try {
    const mounted = await embedDashboard({
      id: props.embeddedUuid,
      supersetDomain: props.supersetDomain,
      mountPoint,
      fetchGuestToken: () =>
        fetchGuestTokenFromBackend(props.embeddedUuid, props.datasetPk, endpoint, timeoutMs),
      dashboardUiConfig: {
        hideTitle: false,
        hideChartControls: true,
      },
    });
    props.onStatusChange?.("mounted");
    return {
      unmount: () => {
        if (mounted && typeof mounted.unmount === "function") {
          mounted.unmount();
        }
      },
    };
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : "Failed to mount Superset dashboard";
    const status: EmbedViewStatus = message.includes("timed out") ? "timeout" : "error";
    props.onStatusChange?.(status, message);
    throw err;
  }
}

export function Step4EmbeddedView(props: Step4EmbeddedViewProps): {
  readonly embeddedUuid: string;
  readonly supersetDomain: string;
  readonly dashboardUiConfig: { readonly hideTitle: false; readonly hideChartControls: true };
  readonly fetchGuestToken: () => Promise<string>;
} {
  const endpoint = props.guestTokenEndpoint ?? DEFAULT_GUEST_TOKEN_ENDPOINT;
  const timeoutMs = props.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  return {
    embeddedUuid: props.embeddedUuid,
    supersetDomain: props.supersetDomain,
    dashboardUiConfig: {
      hideTitle: false,
      hideChartControls: true,
    },
    fetchGuestToken: () =>
      fetchGuestTokenFromBackend(props.embeddedUuid, props.datasetPk, endpoint, timeoutMs),
  };
}
````


---

## 5. Dán nguyên văn (verbatim) 2 tệp Integration Test Live Phase 3


### `tests/test_live_phase3_guardrails.py` (228 lines — verbatim)

````python
"""Live [DOCKER_DEV_LIVE] Phase 3 Guardrails: TC04, TC05, TC06 & TC08 on PG 15+ & Superset 6.1.0."""

from __future__ import annotations

import copy
import json
import os
import re
from typing import Any

from fastapi.testclient import TestClient
import pytest

from backend.api.wizard_routes import create_wizard_app
from backend.decision_engine.gate1_schema import ALLOWED_CURATED_VIEWS, GuardrailError
from backend.decision_engine.gate2_sqlglot_ast import validate_sql_ast_allowlist
from backend.decision_engine.gate3_explain import verify_readonly_explain_plan
from backend.decision_engine.gate4_cardinality import apply_gate4_and_remap_layout
from backend.decision_engine.gate5_fallback import run_with_retry_and_fallback
from backend.decision_engine.revalidation_gate import revalidate_approved_spec_gates_1_to_4
from backend.superset_adapter.chart_builder import build_chart_superset_payloads
from backend.superset_adapter.client import SupersetClient
from backend.verifier.verify_input import verify_and_profile_curated_view
from tests.live_test_utils import require_env, ro_dsn, superset_base_url

pytestmark = pytest.mark.docker_dev_live


def _admin_client() -> SupersetClient:
    client = SupersetClient(superset_base_url(), timeout=30.0)
    client.login(os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"), require_env("SUPERSET_ADMIN_PASSWORD"))
    return client


def test_live_tc04_all_5_viz_sql_ast_explain_top10_bar_10506_sku_and_toctou_422() -> None:
    """TC04 live: verify Superset 6.1.0 SQL for all 5 viz_types, bar Top-10 ORDER+LIMIT 10, 10506 SKU table, TOCTOU 422."""
    dsn = ro_dsn()
    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii",
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "Theo doi doanh thu theo khu vuc va SKU",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        dsn=dsn,
    )
    assert profile["row_count"] == 10506
    sku_col = next(c for c in profile["columns"] if c["name"] == "product_sku")
    assert sku_col["distinct_count"] == 10506

    # Build a spec covering ALL 5 viz_types on live v_biz_orders_daily_no_pii
    spec_5viz: dict[str, Any] = {
        "schema_version": "1.1.0",
        "dashboard_id": "live_tc04_5viz_check",
        "title": "TC04 Live 5 Viz Guardrail Check",
        "dashboard_layer": "business_kpis",
        "dataset_id": "v_biz_orders_daily_no_pii",
        "layout_preset": "table_detail_focus",
        "time_range": "No filter",
        "freshness_warning": False,
        "charts": [
            {
                "chart_id": "c_kpi", "title": "Total Revenue", "viz_type": "big_number_total",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "time_column": "order_date", "time_range": "No filter", "grid_width": 4, "row_limit": 1,
            },
            {
                "chart_id": "c_line", "title": "Daily Revenue", "viz_type": "echarts_timeseries_line",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "time_column": "order_date", "time_range": "Last 30 days", "grid_width": 8, "row_limit": 1000,
            },
            {
                "chart_id": "c_pie", "title": "Region Share", "viz_type": "pie",
                "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "orders"}],
                "dimensions": ["region_code"], "time_column": "order_date", "time_range": "No filter",
                "grid_width": 6, "row_limit": 5,
            },
            {
                "chart_id": "c_bar", "title": "Top 10 Order Dates", "viz_type": "echarts_timeseries_bar",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "dimensions": ["order_date"], "time_column": "order_date", "time_range": "No filter",
                "grid_width": 6, "row_limit": 10, "order_desc": True, "group_others_when_limit_reached": False,
            },
            {
                "chart_id": "c_table", "title": "SKU Detail Table", "viz_type": "table",
                "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
                "dimensions": ["product_sku"], "time_column": "order_date", "time_range": "No filter",
                "grid_width": 12, "row_limit": 10000, "query_mode": "aggregate",
                "server_pagination": True, "server_page_length": 50,
            },
        ],
    }

    # Gate 4 check: 6..10000 (order_date=30) pie -> bar Top-10; >10000 (product_sku=10506) -> table
    mid_pie_spec = copy.deepcopy(spec_5viz)
    mid_pie_spec["charts"] = [
        {
            "chart_id": "mid_pie", "title": "Pie on 30 dates", "viz_type": "pie",
            "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
            "dimensions": ["order_date"], "grid_width": 12, "row_limit": 5,
        },
        {
            "chart_id": "sku_bar", "title": "Bar on 10506 SKUs", "viz_type": "echarts_timeseries_bar",
            "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
            "dimensions": ["product_sku"], "grid_width": 12, "row_limit": 10,
            "order_desc": True, "group_others_when_limit_reached": False,
        },
    ]
    rewritten, _ = apply_gate4_and_remap_layout(mid_pie_spec, profile)
    assert rewritten["charts"][0]["viz_type"] == "echarts_timeseries_bar"
    assert rewritten["charts"][0]["row_limit"] == 10
    assert rewritten["charts"][0]["order_desc"] is True
    assert rewritten["charts"][0]["group_others_when_limit_reached"] is False
    assert rewritten["charts"][1]["viz_type"] == "table"
    assert rewritten["charts"][1]["server_pagination"] is True
    assert rewritten["layout_preset"] == "table_detail_focus"

    client = _admin_client()
    try:
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        compiled_sqls: list[str] = []
        bar_sql = ""
        for ch in spec_5viz["charts"]:
            _, qctx = build_chart_superset_payloads(ch, ds_pk, default_time_range="No filter")
            sqls = client.query_chart_sql(qctx)
            for s in sqls:
                validate_sql_ast_allowlist(s, ALLOWED_CURATED_VIEWS)
                plan = verify_readonly_explain_plan(s, dsn=dsn, max_total_cost=100_000.0)
                assert plan["explain_executed"] is True and plan["explain_analyze_used"] is False
                compiled_sqls.append(s)
            if ch["chart_id"] == "c_bar":
                bar_sql = sqls[0]

        # TC04 Issue #46819 proof: Superset 6.1.0 compiled bar Top-10 SQL retains ORDER BY and LIMIT 10
        assert re.search(r"\bORDER\s+BY\b", bar_sql, re.IGNORECASE), f"Missing ORDER BY in bar SQL: {bar_sql}"
        assert re.search(r"\bLIMIT\s+10\b", bar_sql, re.IGNORECASE), f"Missing LIMIT 10 in bar SQL: {bar_sql}"

        # Live POST /api/v1/wizard/approve: valid spec passes; TOCTOU revert to pie on product_sku -> HTTP 422
        def _resolve_sqls(spec: dict[str, Any]) -> list[str]:
            out: list[str] = []
            for c in spec["charts"]:
                _, qc = build_chart_superset_payloads(c, ds_pk, default_time_range="No filter")
                out.extend(client.query_chart_sql(qc))
            return out

        api = TestClient(create_wizard_app(db_dsn=dsn, query_sql_fn=_resolve_sqls))
        r_ok = api.post("/api/v1/wizard/approve", json={"dashboard_spec": spec_5viz, "data_profile": profile})
        assert r_ok.status_code == 200, r_ok.text
        assert r_ok.json()["revalidation"]["gates_passed"] == [1, 2, 3, 4]

        toctou = copy.deepcopy(spec_5viz)
        toctou["charts"][4] = {
            "chart_id": "c_table", "title": "Tampered Pie on 10506 SKUs", "viz_type": "pie",
            "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "rev"}],
            "dimensions": ["product_sku"], "grid_width": 12, "row_limit": 5,
        }
        r_422 = api.post("/api/v1/wizard/approve", json={"dashboard_spec": toctou, "data_profile": profile})
        assert r_422.status_code == 422
        assert r_422.json()["error_code"] == "TOCTOU_CARDINALITY_VIOLATION"
    finally:
        client.close()


def test_live_tc05_tc06_tc08_ast_before_explain_and_fallback() -> None:
    """TC05/TC06/TC08 live: Gate 2 blocks dangerous SQL BEFORE Gate 3 EXPLAIN on emlp_ro_bi; 2-retry fallback works."""
    dsn = ro_dsn()
    profile = verify_and_profile_curated_view(
        dataset_id="v_biz_orders_daily_no_pii",
        output_intent={
            "dashboard_layer": "business_kpis",
            "business_goal": "TC05/TC06/TC08 live verification",
            "target_kpis": ["net_revenue_vnd"],
            "time_column": "order_date",
        },
        dsn=dsn,
    )

    # TC08 live: 2 failed retries -> 3-chart fallback verified via live Superset SQL + Gate 2 + Gate 3
    fb_result = run_with_retry_and_fallback(
        generate_fn=lambda i, _e: (_ for _ in ()).throw(ValueError(f"llm fail {i}")),
        validate_fn=lambda s: s,
        data_profile=profile,
        max_retries=2,
    )
    assert fb_result["fallback_triggered"] is True and fb_result["retries_used"] == 2
    fb_spec = fb_result["dashboard_spec"]
    assert [c["viz_type"] for c in fb_spec["charts"]] == ["big_number_total", "echarts_timeseries_line", "table"]

    client = _admin_client()
    try:
        ds_pk = int(client.find_dataset("v_biz_orders_daily_no_pii")["id"])
        fb_sqls: list[str] = []
        for ch in fb_spec["charts"]:
            _, qc = build_chart_superset_payloads(ch, ds_pk, default_time_range="No filter")
            fb_sqls.extend(client.query_chart_sql(qc))
        reval = revalidate_approved_spec_gates_1_to_4(
            dashboard_spec=fb_spec,
            column_cardinalities={c["name"]: int(c["distinct_count"]) for c in profile["columns"]},
            compiled_sqls=fb_sqls,
            allowed_tables=ALLOWED_CURATED_VIEWS,
            data_profile=profile,
            dsn=dsn,
        )
        assert reval["revalidated"] is True
        assert all(p["explain_executed"] is True and p["explain_analyze_used"] is False for p in reval["explain_plans"])

        # TC06 live: Gate 2 MUST block pg_sleep/CROSS JOIN/WITH RECURSIVE/CTE DML BEFORE touching live PG EXPLAIN
        for dangerous_sql in (
            "WITH x AS (DELETE FROM v_biz_orders_daily_no_pii RETURNING *) SELECT * FROM x LIMIT 1",
            "SELECT * FROM v_biz_orders_daily_no_pii CROSS JOIN v_biz_orders_daily_no_pii LIMIT 5",
            "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r WHERE n < 5) SELECT * FROM r LIMIT 5",
            "SELECT set_config('app.tenant', 'evil', true) FROM v_biz_orders_daily_no_pii LIMIT 1",
            "SELECT pg_sleep(10) FROM v_biz_orders_daily_no_pii LIMIT 1",
            "SELECT pg_read_file('/etc/passwd') FROM v_biz_orders_daily_no_pii LIMIT 1",
        ):
            with pytest.raises(GuardrailError) as err:
                revalidate_approved_spec_gates_1_to_4(
                    dashboard_spec=fb_spec,
                    column_cardinalities={},
                    compiled_sqls=[dangerous_sql],
                    allowed_tables=ALLOWED_CURATED_VIEWS,
                    data_profile=profile,
                    dsn=dsn,
                )
            assert err.value.gate == 2
    finally:
        client.close()
````

### `tests/test_live_phase3_compiler_rls.py` (211 lines — verbatim)

````python
"""Live [DOCKER_DEV_LIVE] Phase 3 Compiler, 2 Tech Dashboards (<5m), Drift Batch Job & TC09 RLS."""

from __future__ import annotations

from datetime import date, datetime, timezone
import os
import time
from typing import Any

from fastapi.testclient import TestClient
import numpy as np
import psycopg
import pytest
import requests

from backend.api.embed_routes import create_embed_app
from backend.jobs.drift_batch_job import run_drift_batch_job
from backend.superset_adapter.client import SupersetClient
from backend.superset_adapter.compiler import publish_dashboard_to_superset
from backend.superset_adapter.templates.feature_store import build_and_publish_feature_store_dashboard
from backend.superset_adapter.templates.model_prod import build_and_publish_model_prod_dashboards
from tests.live_test_utils import admin_dsn, require_env, ro_dsn, superset_base_url

pytestmark = pytest.mark.docker_dev_live


def _admin_client() -> SupersetClient:
    client = SupersetClient(superset_base_url(), timeout=30.0)
    client.login(os.environ.get("SUPERSET_ADMIN_USERNAME", "admin"), require_env("SUPERSET_ADMIN_PASSWORD"))
    return client


def _cleanup(client: SupersetClient, pub: dict[str, Any]) -> None:
    try:
        client.delete_dashboard(int(pub["dashboard_pk"]))
    except Exception:
        pass
    for ch in pub.get("charts", []):
        try:
            client.delete_chart(int(ch["superset_chart_id"]))
        except Exception:
            pass


def test_live_tc09_guest_token_rls_isolation_export_deny_and_zero_false_403() -> None:
    """TC09 real Superset 6.1.0: X-GuestToken ONLY session proves 0 cross-tenant leak, 403 on SQL Lab/samples/CSV, 0 false 403."""
    base_url = superset_base_url()
    admin_client = _admin_client()
    published: dict[str, Any] | None = None
    try:
        spec = {
            "schema_version": "1.1.0",
            "dashboard_id": "live_tc09_rls_biz_orders",
            "title": "TC09 Live Business Orders RLS Test",
            "dashboard_layer": "business_kpis",
            "dataset_id": "v_biz_orders_daily_no_pii",
            "layout_preset": "kpi_top_trend_grid",
            "time_range": "No filter",
            "freshness_warning": False,
            "charts": [
                {
                    "chart_id": "tc09_total_rev", "title": "Total Revenue", "viz_type": "big_number_total",
                    "metrics": [{"column": "net_revenue_vnd", "aggregate": "SUM", "label": "total_rev"}],
                    "time_column": "order_date", "time_range": "No filter", "grid_width": 4, "row_limit": 1,
                },
                {
                    "chart_id": "tc09_region_pie", "title": "Orders by Region", "viz_type": "pie",
                    "metrics": [{"column": "order_id", "aggregate": "COUNT", "label": "order_cnt"}],
                    "dimensions": ["region_code"], "time_column": "order_date", "time_range": "No filter",
                    "grid_width": 8, "row_limit": 5,
                },
            ],
        }
        col_snap = [
            {"name": "tenant_id", "dtype": "string"}, {"name": "order_date", "dtype": "date"},
            {"name": "order_id", "dtype": "string"}, {"name": "net_revenue_vnd", "dtype": "float"},
            {"name": "region_code", "dtype": "string"}, {"name": "product_sku", "dtype": "string"},
        ]
        published = publish_dashboard_to_superset(
            admin_client, spec, column_snapshot=col_snap,
            allowed_domains=["https://app.emlp.example.com"],
            slug_override=f"tc09-rls-{int(time.time())}",
        )
        embedded_uuid, dataset_pk = published["embedded_uuid"], int(published["dataset_pk"])
        rev_qctx, pie_qctx = published["charts"][0]["query_context"], published["charts"][1]["query_context"]

        pg_truth: dict[str, tuple[float, int]] = {}
        with psycopg.connect(ro_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                for tid in ("tenant_a", "tenant_b"):
                    cur.execute(
                        "SELECT SUM(net_revenue_vnd)::DOUBLE PRECISION, COUNT(order_id)::BIGINT "
                        "FROM public.v_biz_orders_daily_no_pii WHERE tenant_id = %s", (tid,),
                    )
                    row = cur.fetchone()
                    pg_truth[tid] = (float(row[0]), int(row[1]))
        assert pg_truth["tenant_a"] != pg_truth["tenant_b"]

        # Mint guest tokens via real /api/v1/embed/guest-token API (server-side session) & verify client tenant_id -> 422
        active_session = {"tenant_id": "tenant_a", "user_id": "ua1"}
        embed_api = TestClient(
            create_embed_app(
                superset_client=admin_client,
                session_resolver=lambda _r: (active_session["tenant_id"], active_session["user_id"]),
            )
        )
        assert embed_api.post(
            "/api/v1/embed/guest-token",
            json={"embedded_uuid": embedded_uuid, "dataset_pk": dataset_pk, "tenant_id": "tenant_b"},
        ).status_code == 422

        tokens: dict[str, str] = {}
        for tid, uid in (("tenant_a", "ua1"), ("tenant_b", "ub1")):
            active_session.update({"tenant_id": tid, "user_id": uid})
            r_tok = embed_api.post("/api/v1/embed/guest-token", json={"embedded_uuid": embedded_uuid, "dataset_pk": dataset_pk})
            assert r_tok.status_code == 200, r_tok.text
            tokens[tid] = r_tok.json()["token"]

        # Independent HTTP sessions carrying ONLY X-GuestToken (NO admin JWT)
        for tid, gtok in tokens.items():
            sess = requests.Session()
            headers = {"X-GuestToken": gtok, "Accept": "application/json", "Content-Type": "application/json"}
            try:
                r_rev = sess.post(f"{base_url}/api/v1/chart/data", json=rev_qctx, headers=headers, timeout=20)
                assert r_rev.status_code == 200, f"{tid} rev: {r_rev.status_code} {r_rev.text}"
                assert float(r_rev.json()["result"][0]["data"][0]["total_rev"]) == pytest.approx(pg_truth[tid][0], rel=1e-6)

                r_pie = sess.post(f"{base_url}/api/v1/chart/data", json=pie_qctx, headers=headers, timeout=20)
                assert r_pie.status_code == 200, f"{tid} pie: {r_pie.status_code} {r_pie.text}"
                assert sum(int(r["order_cnt"]) for r in r_pie.json()["result"][0]["data"]) == pg_truth[tid][1]

                # Zero false 403 on /api/v1/me/roles/ and /superset/log/
                assert sess.get(f"{base_url}/api/v1/me/roles/", headers={"X-GuestToken": gtok}, timeout=15).status_code == 200
                r_log = sess.post(
                    f"{base_url}/superset/log/?explode=events",
                    data={"events": "[]"},
                    headers={"X-GuestToken": gtok, "Referer": f"{base_url}/"},
                    timeout=15,
                )
                assert r_log.status_code == 200, f"/superset/log/ returned {r_log.status_code}: {r_log.text}"

                # Forbidden actions MUST return HTTP 403
                assert sess.get(f"{base_url}/api/v1/sqllab/", headers={"X-GuestToken": gtok}, timeout=15).status_code == 403
                assert sess.post(
                    f"{base_url}/datasource/samples?datasource_type=table&datasource_id={dataset_pk}",
                    json={"filters": []}, headers=headers, timeout=15,
                ).status_code == 403
                assert sess.get(
                    f"{base_url}/api/v1/datasource/table/{dataset_pk}/column/region_code/values/",
                    headers={"X-GuestToken": gtok}, timeout=15,
                ).status_code == 403
                assert sess.post(
                    f"{base_url}/api/v1/chart/data", json={**pie_qctx, "result_format": "csv"}, headers=headers, timeout=15,
                ).status_code == 403
            finally:
                sess.close()
    finally:
        if published is not None:
            _cleanup(admin_client, published)
        admin_client.close()


def test_live_tech_dashboards_under_5_minutes_and_drift_batch_job_idempotent() -> None:
    """Build 2 Tech Dashboards via Compiler (<5 min) & run drift_batch_job idempotently on live PG."""
    test_window = date(2026, 12, 26)
    rng = np.random.default_rng(123)
    samples = [
        {"tenant_id": "tenant_a", "model_id": "churn_xgb_v2", "feature_name": "live_psi_probe",
         "baseline": rng.normal(10.0, 2.0, 400).tolist(), "production": rng.normal(13.0, 2.0, 400).tolist()},
        {"tenant_id": "tenant_b", "model_id": "churn_xgb_v2", "feature_name": "live_psi_probe",
         "baseline": rng.normal(10.0, 2.0, 400).tolist(), "production": rng.normal(10.1, 2.0, 400).tolist()},
    ]
    with pytest.raises(PermissionError):
        run_drift_batch_job(samples, window_date=test_window, writer_dsn=ro_dsn())

    try:
        r1 = run_drift_batch_job(samples, window_date=test_window, writer_dsn=admin_dsn(), computed_at=datetime(2026, 12, 26, 1, 0, tzinfo=timezone.utc))
        r2 = run_drift_batch_job(samples, window_date=test_window, writer_dsn=admin_dsn(), computed_at=datetime(2026, 12, 26, 2, 0, tzinfo=timezone.utc))
        assert len(r1) == 2 and len(r2) == 2
        with psycopg.connect(ro_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT tenant_id, drift_status FROM public.v_ml_prod_drift_no_pii "
                    "WHERE feature_name = 'live_psi_probe' AND window_date = %s ORDER BY tenant_id", (test_window,),
                )
                assert cur.fetchall() == [("tenant_a", "critical"), ("tenant_b", "stable")]
    finally:
        with psycopg.connect(admin_dsn(), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM public.model_drift_metrics WHERE feature_name = 'live_psi_probe' AND window_date = %s", (test_window,))

    client = _admin_client()
    ts_tag = int(time.time())
    fs_pub: dict[str, Any] | None = None
    mp_pub: dict[str, Any] | None = None
    try:
        t0 = time.monotonic()
        fs_pub = build_and_publish_feature_store_dashboard(client, allowed_domains=["https://app.emlp.example.com"], slug_override=f"live-fs-{ts_tag}")
        mp_pub = build_and_publish_model_prod_dashboards(client, allowed_domains=["https://app.emlp.example.com"], slug_prefix=f"live-mp-{ts_tag}")
        total_elapsed = time.monotonic() - t0
        assert total_elapsed < 300.0, f"Tech dashboards took {total_elapsed:.1f}s (>= 300s)"
        assert fs_pub["publish_spec"]["dashboard_layer"] == "feature_store"
        assert mp_pub["predictions"]["publish_spec"]["dashboard_layer"] == "model_prod"
        assert mp_pub["drift"]["publish_spec"]["dashboard_layer"] == "model_prod"
    finally:
        if fs_pub is not None:
            _cleanup(client, fs_pub)
        if mp_pub is not None:
            _cleanup(client, mp_pub["predictions"])
            _cleanup(client, mp_pub["drift"])
        client.close()
````


---

## 6. Ma trận Ánh xạ DoD Phase 3, Bản vá Post-Audit & Khai báo Minh bạch Sai lệch / Rủi ro Mở

### 6.1 Ma trận Traceability DoD Phase 3 (Yêu cầu 1–6 & TC04, TC05, TC06, TC08, TC09)

| Hạng mục | Yêu cầu DoD Phase 3 | Ánh xạ mã nguồn (`file:line` & hàm/class) | Bằng chứng kiểm thử (`file:line`) | Trạng thái | Phạm vi xác thực |
|---|---|---|---|---|---|
| **Ràng buộc 0a** | Nhánh `dev`, không tạo `src/`, `0 orphan`, đồng bộ `arch/graph.yaml` & `tach.toml` | `arch/graph.yaml`, `tach.toml` | Section 2.1 (`arch validate/guard/verify` `exit=0`), Section 2.9 (CI run `51744351984` `success`) | `DONE` | `[UNIT/MOCK]` |
| **Ràng buộc 0b** | Tách các node vượt trần `< 3500` tokens; 0 node `ACTIVE` trả `exit=1` | `arch/graph.yaml` (`69` nodes, `68` `tree_edges`, `169` `dependency_edges`); tách thêm `mod_vn_pii_patterns` & `mod_superset_http_session` | Section 2.2: `68/68` `ACTIVE` `exit=0`; `mod_gate2_sqlglot_ast=3195`; `mod_pii_redactor=2491`; `mod_superset_api_client=2310`; chỉ còn 1 node Phase 1/2 SQL DDL `mod_drift_ddl_contract=4743` | `DONE` | `[UNIT/MOCK]` |
| **Ràng buộc 0c** | Ghim `sqlglot`, `scipy` (và `numpy`) + `pip-audit --strict` 0 CVE | `pyproject.toml:L18-L20` (`sqlglot==30.41.0`, `scipy==1.18.1`, `numpy==2.5.5`) | Section 2.5 (`No known vulnerabilities found`, `exit=0`) | `DONE` | `[UNIT/MOCK]` |
| **Req 1 – Gate 1** | Contract 2 `v1.1.0` Draft 2020-12, cột tồn tại Contract 1, cấm `SUM`/`AVG` không phải số, anti-Jinja/sqlExpression, khóa 4 Curated Views | `backend/decision_engine/gate1_schema.py:L13-L123` (`GuardrailError`, `validate_data_profile_v110`, `reject_jinja_and_raw_sql_expr`, `validate_gate1_dashboard_spec`); facade `backend/decision_engine/guardrails.py:L1-L29` | `tests/test_phase3_guardrails_unit.py:L34-L59`, `tests/test_tc04_tc07_guardrails_ast.py` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 1 – Gate 2** | `sqlglot` (`postgres`) chạy trước Gate 3; 1 `exp.Select`, chặn đột biến mọi độ sâu, `WITH RECURSIVE`, `CROSS JOIN`, 4 Curated Views, phạm vi lexical CTE, Function Allowlist + chặn niladic (`USER`, `CURRENT_USER`, `CURRENT_ROLE`, `SESSION_USER`, `CURRENT_CATALOG`, `CURRENT_SCHEMA`) | `backend/decision_engine/gate2_sqlglot_ast.py:L21-L200` (`FORBIDDEN_MUTATION_NODES`, `ALLOWED_FUNCTION_NAMES`, `NILADIC_FORBIDDEN_KEYWORDS`, `_is_lexically_visible_cte`, `parse_single_select`, `validate_sql_ast_allowlist`) | `tests/test_phase3_guardrails_unit.py:L62-L123`, `tests/test_live_phase3_guardrails.py:L35-L228`, Section 2.8.2 | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 1 – Gate 3** | Chỉ chạy sau Gate 2; `EXPLAIN (FORMAT JSON)` (cấm `EXPLAIN ANALYZE`) trên `emlp_ro_bi`, timeout non-blocking, ngưỡng `Total Cost`, `LIMIT <= 10000` | `backend/decision_engine/gate3_explain.py:L26-L191` (`assert_readonly_db_session`, `extract_bounded_limit`, `_execute_explain_json`, `verify_readonly_explain_plan`) | `tests/test_phase3_guardrails_unit.py:L126-L191`, `tests/test_live_phase3_guardrails.py:L113-L228` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 1 – Gate 4** | `pie <= 5`; `6..10000` -> `echarts_timeseries_bar` Top-10 (`order_desc=True`, `group_others_when_limit_reached=False`); `> 10000` -> `table` phân trang server (`row_limit=10000`); gọi `layout_mapper.py` chỉ chọn `table_detail_focus` khi có bảng chi tiết hoặc cột `> 10000` được dùng | `backend/decision_engine/gate4_cardinality.py:L20-L144` (`enforce_viz_cardinality_guardrail`, `apply_gate4_and_remap_layout`); `backend/decision_engine/layout_mapper.py:L62-L147` (`_referenced_high_card_cols`, `map_intent_to_layout`) | `tests/test_phase3_guardrails_unit.py:L194-L212`, `tests/test_live_phase3_guardrails.py:L88-L108` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 1 – Gate 5** | Giới hạn tối đa 2 vòng retry; thất bại -> 3 biểu đồ dự phòng sạch PII từ Curated View | `backend/decision_engine/gate5_fallback.py:L22-L172` (`build_safe_fallback_dashboard_spec`, `run_with_retry_and_fallback`) | `tests/test_phase3_guardrails_unit.py:L214-L235`, `tests/test_live_phase3_guardrails.py:L179-L208` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 2** | Mandatory Backend Re-Validation Gate gắn `POST /api/v1/wizard/approve` (HTTP `422` chống TOCTOU, ưu tiên `profile_resolver` phía server, cấm client gửi `compiled_sqls` khi có `query_sql_fn`) + validate Contract 1 & PII ở `/intent` | `backend/decision_engine/revalidation_gate.py:L22-L115` (`revalidate_approved_spec_gates_1_to_4`); `backend/api/wizard_routes.py:L55-L240` (`WizardApproveRequest`, `wizard_step2_intent`, `wizard_step3_approve`) | `tests/test_phase3_wizard_approve.py:L24-L144`, `tests/test_live_phase3_guardrails.py:L131-L160` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 3** | Drift PSI (10 quantile bins, `eps=1e-6`, `stable/warning/critical`) & 2-sample KS (`scipy.stats.ks_2samp` lọc `np.isfinite`), ghi idempotent `ON CONFLICT` bằng writer riêng tách khỏi `emlp_ro_bi` | `backend/jobs/drift_batch_job.py:L37-L229` (`DriftMetricRecord`, `assert_batch_writer_role`, `classify_psi`, `compute_psi`, `compute_feature_drift`, `upsert_drift_metrics`, `run_drift_batch_job`) | `tests/test_phase3_drift_job.py:L22-L154`, `tests/test_live_phase3_compiler_rls.py:L163-L190`, Section 2.8.2 (chạy lặp 2 lần trên PG live với `NaN`/`inf`) | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 4** | Mở rộng `SupersetClient` (tách `http_session.py` giữ 1 `Session` + CSRF/Referer), Compiler tách `position_grid.py` (v2 `ROW -> COLUMN -> CHART`, tổng 12), `chart_builder.py` (5 `viz_type`, `params`+`query_context`), `publisher.py` + `publish_spec.py` (PUT `dashboards`, embedded HTTPS, Contract 3 `Draft202012Validator` + SHA-256) | `backend/superset_adapter/http_session.py:L14-L131`, `client.py:L26-L134`, `position_grid.py:L14-L106`, `chart_builder.py:L15-L187`, `publish_spec.py:L32-L105`, `publisher.py:L17-L105`, `compiler.py:L23-L41` | `tests/test_phase3_compiler_embed.py:L39-L136`, `tests/test_tc08_tc10_superset_embed.py`, `tests/test_live_phase3_compiler_rls.py:L45-L211` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 5** | Tự động hóa 2 bộ Tech Dashboards (`Feature Store Health` + `Model Prod & Drift PSI/KS`) qua Compiler trên Superset 6.1.0, đo `< 5 phút` | `backend/superset_adapter/templates/feature_store.py:L28-L139`, `backend/superset_adapter/templates/model_prod.py:L38-L194` | `tests/test_live_phase3_compiler_rls.py:L192-L211`, Section 2.8.2: `feature_store=0.312s`, `model_prod=0.578s`, **tổng `0.89s < 300s`** | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 6a** | Guest Token RLS backend (`POST /api/v1/embed/guest-token`, rút `tenant_id`, `user_id` & `rls_tenant_column` hoàn toàn từ server, HTTP `422` khi client gửi `tenant_id` hoặc `rls_tenant_column`, regex allowlist) + `GUEST_TOKEN_JWT_AUDIENCE` | `backend/superset_adapter/guest_token.py:L42-L149`, `backend/api/embed_routes.py:L20-L181`, `infra/superset/superset_config.py:L76-L78`, `infra/docker-compose.yml:L60,L137` | `tests/test_phase3_compiler_embed.py:L139-L225`, `tests/test_live_phase3_compiler_rls.py:L91-L157`, `tests/test_live_superset_rbac.py` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **Req 6b** | `frontend/wizard/Step4EmbeddedView.tsx` tích hợp `@superset-ui/embedded-sdk` (`0.4.0`), `hideTitle: false`, `hideChartControls: true`, `fetchGuestToken` trả `token` thuần, timeout `AbortController` | `frontend/wizard/Step4EmbeddedView.tsx:L7-L126` (`fetchGuestTokenFromBackend`, `mountSupersetEmbeddedDashboard`, `Step4EmbeddedView`) | `tests/test_phase3_compiler_embed.py:L219-L225`, Semgrep TS (`0` findings); **chưa chạy `tsc`/browser render** (xem mục 6.3d) | `PARTIAL` | `[UNIT/MOCK]` (thiếu `[STG_E2E_LIVE]` build/browser) |
| **TC04** | `6..10000` -> bar Top-10 giữ `ORDER BY` & `LIMIT 10` (Issue #46819); `10,506` SKUs -> `table` phân trang server; TOCTOU đổi ngược `pie` vào `/approve` -> `422` | `gate4_cardinality.py:L20-L144`, `chart_builder.py:L95-L154`, `revalidation_gate.py:L22-L115`, `wizard_routes.py:L168-L215` | `tests/test_live_phase3_guardrails.py:L35-L162`, Section 2.8.2 (`ORDER BY ... DESC LIMIT 10`) | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **TC05** | Chặn cột ảo, `DROP`/`DELETE`, CTE DML `WITH x AS (DELETE...)`, `JOIN` bảng lạ, `sqlExpression`, Jinja `{{ }}`/`{% %}`, `SUM` lên cột chuỗi | `gate1_schema.py:L57-L123`, `gate2_sqlglot_ast.py:L109-L200` | `tests/test_phase3_guardrails_unit.py:L34-L123`, `tests/test_live_phase3_guardrails.py:L165-L228` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **TC06** | Chặn `CROSS JOIN`, `WITH RECURSIVE`, `set_config`, `pg_sleep`, `pg_read_file` ở Gate 2 trước Gate 3 `EXPLAIN (FORMAT JSON)`; cấm `EXPLAIN ANALYZE` | `gate2_sqlglot_ast.py:L109-L200`, `gate3_explain.py:L47-L191`, `revalidation_gate.py:L84-L108` | `tests/test_phase3_wizard_approve.py:L43-L56`, `tests/test_live_phase3_guardrails.py:L210-L226` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **TC08** | 2 vòng retry thất bại -> fallback 3 biểu đồ sạch PII (`big_number_total`, `echarts_timeseries_line`, `table` phân trang server) | `gate5_fallback.py:L22-L172` | `tests/test_phase3_guardrails_unit.py:L214-L235`, `tests/test_live_phase3_guardrails.py:L179-L208` | `DONE` | `[UNIT/MOCK]` + `[DOCKER_DEV_LIVE]` |
| **TC09** | Phiên HTTP độc lập chỉ mang `X-GuestToken` (0 admin JWT): `tenant_a` vs `tenant_b` 0 rò rỉ khớp PG; SQL Lab/samples/CSV -> `403`; `/superset/log`, `/api/v1/me/roles/`, `/api/v1/chart/data` -> `200` (0 lỗi 403 giả) | `guest_token.py:L58-L107`, `embed_routes.py:L38-L154`, `publisher.py:L67-L75`, `infra/superset/bootstrap_rbac.py` | `tests/test_live_phase3_compiler_rls.py:L45-L160`, Section 2.8.2 (`tenant_a`: `5360` đơn / `12,629,902,400`, `tenant_b`: `5146` đơn / `12,128,338,490`) | `DONE` | `[DOCKER_DEV_LIVE]` (browser iframe + Safari ITP thuộc `[STG_E2E_LIVE]`) |

---

### 6.2 Tổng hợp Bản vá Post-Audit đã Hợp nhất trong Commit `6a91b8f177e77fae32ff4ef7b8c2b15bf7b46a9f`

| Hạng mục vá | Tệp áp dụng (`file:line`) | Cơ chế khắc phục | Kiểm chứng (`file:line`) |
|---|---|---|---|
| **Blocker #1** | `backend/api/embed_routes.py:L20-L115` | Xóa `rls_tenant_column` khỏi `GuestTokenRequest` (`extra="forbid"`) và chặn trong query params (HTTP `422`); rút `(dataset_pk, rls_tenant_column)` phía server qua `_resolve_publish_binding()` (`publish_resolver` hoặc `"tenant_id"`). | `tests/test_phase3_compiler_embed.py:L173-L216` & Section 2.8.2 (`HTTP 422`) |
| **Blocker #2** | `backend/decision_engine/gate2_sqlglot_ast.py:L39-L67,L117-L162` | Thay `cte_names` toàn cục bằng `_is_lexically_visible_cte()` đúng thứ tự lexical PostgreSQL + chặn mọi `exp.With` lồng subquery (`NESTED_CTE_FORBIDDEN`); bổ sung `CURRENT_CATALOG` & `CURRENT_SCHEMA` vào danh sách niladic bị cấm. | `tests/test_phase3_guardrails_unit.py:L98-L122` (counterexample `JOIN (WITH biz_orders_raw ...)`) |
| **Blocker #3** | `backend/api/wizard_routes.py:L76-L86,L168-L215` | Bổ sung `profile_resolver` server-side cho `/api/v1/wizard/approve` (không tin `distinct_count` do client sửa trong request); trả HTTP `422` (`CLIENT_SQL_FORBIDDEN`) nếu client gửi `compiled_sqls` khi `query_sql_fn` đã cấu hình. | `tests/test_phase3_wizard_approve.py:L92-L144` (giả mạo `product_sku.distinct_count=3` vẫn bị chặn `422`) |
| **Warning #1** | `backend/decision_engine/layout_mapper.py:L62-L116`, `gate4_cardinality.py:L121-L144` | Không ép `table_detail_focus` khi cột `> 10000` (`product_sku`) không được dùng trong biểu đồ hay mục tiêu; giữ nguyên `kpi_top_trend_grid` cho 3 biểu đồ (KPI + Line + Pie trên `region_code`). | `tests/test_phase3_guardrails_unit.py:L194-L200` |
| **Warning #2** | `backend/jobs/drift_batch_job.py:L139-L148` | Lọc `np.isfinite` cho `baseline` và `production` trong `compute_feature_drift()` trước khi truyền vào `scipy.stats.ks_2samp` (đồng bộ với `compute_psi`). | `tests/test_phase3_drift_job.py:L64-L75` & Section 2.8.2 (`NaN`/`inf` không làm `ks_stat` rơi về `0.0`) |
| **Token Split #1** | `backend/verifier/vn_pii_patterns.py:L1-L94`, `pii_redactor.py:L1-L203` | Tách 63 mã tỉnh & regex VN PII sang `mod_vn_pii_patterns` (`1530` tokens) -> kéo `mod_pii_redactor` từ `3556` xuống **`2491` tokens** (`< 3000`). | Section 2.2 (`exit=0`) & `tests/test_phase2_pii_redactor.py` |
| **Token Split #2** | `backend/superset_adapter/http_session.py:L1-L131`, `client.py:L1-L134` | Tách `SupersetSessionBase` + `SupersetAPIError` sang `mod_superset_http_session` (`2104` tokens) -> kéo `mod_superset_api_client` từ `3491` xuống **`2310` tokens** (`< 2500`). | Section 2.2 (`exit=0`) & `tests/test_phase2_superset_infra.py` |

---

### 6.3 Khai báo Minh bạch Sai lệch, Ngoại lệ & Rủi ro Mở

#### (a) Các ngoại lệ tương thích `sqlglot==30.41.0` & khóa phạm vi CTE trong `backend/decision_engine/gate2_sqlglot_ast.py`
1. **`exp.Connector` (`AND`, `OR`, `XOR`) kế thừa `exp.Func`**: Trong `sqlglot==30.41.0`, `issubclass(exp.And, exp.Func)` là `True`; `gate2_sqlglot_ast.py:L175-L176` bỏ qua toán tử logic `exp.Connector`.
2. **`exp.If` lồng bên trong `exp.Case`**: Chỉ bỏ qua `exp.If` khi `isinstance(node.parent, exp.Case)` (`gate2_sqlglot_ast.py:L175-L176`), vẫn chặn gọi hàm `IF(...)` độc lập.
3. **`exp.StrToDate` (`TO_DATE`) & `exp.StrToTime` (`TO_TIMESTAMP`) do Superset 6.1.0 sinh cho `Last 30 days`**: Chỉ cho phép khi mọi đối số đều là hằng chuỗi `exp.Literal` (`a.is_string == True`, `gate2_sqlglot_ast.py:L177-L181`).
4. **Hàm niladic PostgreSQL & CTE scoping**: Chặn đủ 6 từ khóa niladic (`USER`, `CURRENT_USER`, `CURRENT_ROLE`, `SESSION_USER`, `CURRENT_CATALOG`, `CURRENT_SCHEMA`) ở cả hai dạng class AST lẫn `exp.Column` không trích dẫn (`L39-L45, L161-L169`), và khóa phạm vi lexical CTE bằng `_is_lexically_visible_cte()` + cấm `exp.With` lồng subquery (`L48-L67, L117-L125`).

#### (b) Cơ chế từ chối TOCTOU (`HTTP 422`) so với tự động rewrite ở `revalidation_gate.py` & `wizard_routes.py`
- **Pass-1 (Draft Generation):** `gate4_cardinality.py::apply_gate4_and_remap_layout` (`L66-L144`) tự động rewrite biểu đồ vi phạm ngưỡng cardinality và chỉ chuyển sang `table_detail_focus` khi xuất hiện chart `table` thực tế hoặc cột `> 10000` thực sự được dùng.
- **Pass-2 (Post-Step-3 Approval Anti-TOCTOU):** `revalidation_gate.py::revalidate_approved_spec_gates_1_to_4` (`L22-L115`) hoạt động fail-closed (trả HTTP `422`, không âm thầm rewrite). Trên `wizard_routes.py:L168-L215`, khi máy chủ gắn `profile_resolver` và `query_sql_fn`, endpoint `/approve` tuyệt đối không tin `distinct_count` hay `compiled_sqls` từ body client.

#### (c) Thực tế hành vi CSRF so với RBAC `403` trên Apache Superset 6.1.0 cho `TC09`
Thử nghiệm tươi bằng phiên HTTP chỉ mang `X-GuestToken` (0 admin JWT, Section 2.8.2):
1. `POST /datasource/samples?datasource_type=table&datasource_id=<pk>` -> **HTTP `403`**; `GET /api/v1/datasource/table/<pk>/column/region_code/values/` -> **HTTP `403`**.
2. `GET /api/v1/sqllab/` -> **HTTP `403`** (RBAC); `POST /api/v1/sqllab/execute/` -> **HTTP `400`** (CSRF thiếu) và `GET /api/v1/security/csrf_token/` -> **HTTP `403`** (RBAC), khóa kín 2 lớp không cho guest chạy SQL Lab.
3. `POST /api/v1/chart/data` (`result_format="csv"`) và `GET /api/v1/dataset/export/?q=[<pk>]` -> **HTTP `403`**.
4. `GET /api/v1/me/roles/`, `POST /superset/log/?explode=events`, và `POST /api/v1/chart/data` (JSON) -> **HTTP `200`** (0 lỗi `403` giả), tổng doanh thu và số đơn hàng từng tenant khớp tuyệt đối PostgreSQL (`0` rò rỉ xuyên tenant).

#### (d) Trạng thái cài đặt & typecheck `@superset-ui/embedded-sdk 0.4.0` cho `frontend/wizard/Step4EmbeddedView.tsx`
- Thư mục `frontend/` hiện chưa có `package.json`, `tsconfig.json` hay `node_modules/@superset-ui/embedded-sdk`; mới xác thực tĩnh (`tests/test_phase3_compiler_embed.py:L219-L225` + Semgrep TS `0` findings) nên giữ trạng thái `PARTIAL` (`[UNIT/MOCK]`).
- Ở Phase 4 (`[STG_E2E_LIVE]`): cần khởi tạo `frontend/package.json` ghim `@superset-ui/embedded-sdk@0.4.0`, chạy `tsc --noEmit`, build Vite và kiểm thử trình duyệt thật (Chrome + Safari ITP `> 6 phút`, kiểm tra CSP `frame-ancestors`).

#### (e) Trạng thái ngân sách token trước Phase 4 (ĐÃ HOÀN TẤT tách 2 node)
- `mod_pii_redactor`: đã kéo từ `3556` xuống **`2491` tokens** (`< 3000`, `exit=0`) nhờ tách `mod_vn_pii_patterns` (`1530` tokens).
- `mod_superset_api_client`: đã kéo từ `3491` xuống **`2310` tokens** (`< 2500`, `exit=0`, dư ngân sách cho Phase 4 `/refresh`) nhờ tách `mod_superset_http_session` (`2104` tokens).
- Toàn bộ `68/68` node `ACTIVE` đều slice `exit=0`; chỉ còn duy nhất 1 node SQL DDL/seed Phase 1/2 (`mod_drift_ddl_contract = 4743` tokens, ngoài phạm vi mã Phase 3) có `est_tokens >= 3500`.

---

## 7. Kiểm tra sạch secret & governance cuối cùng trên tệp Audit (`[UNIT/MOCK]`)

````text
$ gitleaks dir docs/audit/EMLP-P05_Technical_Mapping_Audit_Phase_3.md --ignore-gitleaks-allow --redact
○
    │╲
    │ ○
    ○ ░
    ░    gitleaks

7:15AM INF scanned ~221722 bytes (221.72 KB) in 218ms
7:15AM INF no leaks found
EXIT_CODE=0

$ python tools/arch_cli.py validate
[PASS] arch validate: 69 nodes, 68 tree_edges, 169 dependency_edges valid.
EXIT_CODE=0

$ python tools/arch_cli.py guard
[PASS] arch guard: no locked paths modified and all frozen contract hashes match.
EXIT_CODE=0

$ python tools/arch_cli.py verify
[PASS] arch verify: all declared paths exist, 0 orphan files, tach.toml synced & AST boundaries clean, 0 invisible Unicode characters.
EXIT_CODE=0

AUDIT_REPORT_PATH: docs/audit/EMLP-P05_Technical_Mapping_Audit_Phase_3.md
````
