# Runbook Vận Hành & Demo Cá Nhân (10 Phút) — Nhánh Nhân (`nhan`)

- **Phụ trách:** Lê Nguyễn Anh Nhân (`nhan`)
- **Phạm vi:** Wizard Bước 1–3, Verify Input (TC02/TC03), Outbound PII Redactor 63 mã tỉnh + Presidio, `LLM_PROVIDER`, 5 Chốt Guardrails + Pass-2 Anti-TOCTOU + chống State Poisoning, Drift PSI/KS Batch Job, Contract 1 & 2 (`v1.1.0`).

## 1. Thuật ngữ & Căn cứ khoa học

- **Zero-PII:** Không gửi dữ liệu cá nhân (email, SĐT, CCCD/CMND), dòng thô, `sample_values` hay `min`/`max`/`mean` sang mô hình AI.
- **SQLGlot AST:** Chuyển SQL thành cây cú pháp để kiểm duyệt đệ quy cấu trúc truy vấn trước khi chạm DB.
- **TOCTOU (*Time-of-Check to Time-of-Use*):** Lỗi bản nháp bị sửa lén giữa lúc kiểm tra (Bước 2) và lúc xuất bản thật (Bước 4).
- **Blast Radius:** Tập mô-đun, hợp đồng và test nằm trong 1–2 bước phụ thuộc chịu ảnh hưởng khi sửa một node trong `arch/graph.yaml`.
- **PSI & KS:** Hai chỉ số thống kê đo mức độ trôi phân phối giữa dữ liệu nền và dữ liệu vận hành của mô hình ML.

> **Trích dẫn bắt buộc:** **VisEval** (Chen et al., IEEE VIS 2024, `arXiv:2407.00981`) ghi nhận tỷ lệ lỗi sinh biểu đồ tự do là **24,73% = 3,29% invalid + 21,44% illegal** (pass `75,27%`). **DracoGPT** (Wang et al., IEEE VIS 2024, `arXiv:2408.06845`) chứng minh LLM có **thiên lệch thiết kế (design biases / preferences)** khi chọn biểu đồ so với quy chuẩn dễ đọc của con người.

## 2. Quy trình vận hành & Xử lý sự cố

### 2.1. Verify Input & Freshness SLA (TC02 / TC03)
- **Tệp nguồn:** `backend/verifier/verify_input.py`, `backend/verifier/freshness.py`, `backend/verifier/pg_metadata.py`, `backend/api/wizard_routes.py`, `backend/api/wizard_schemas.py`.
- Khóa cứng 4 Curated Views (`ALLOWED_CURATED_VIEWS`), đọc qua `emlp_ro_bi` kèm `app_timeout_seconds` (mặc định `10s`).
- Trả HTTP `422` thân thiện (không `500`) khi gặp: bảng rỗng (`EMPTY_DATASET`), thiếu dòng (`INSUFFICIENT_ROWS`), cột chỉ số toàn `NULL` (`ALL_NULL_METRIC_COLUMN`), sai kiểu (`INVALID_COLUMN_DTYPE`), hoặc thiếu `tenant_id` (`MISSING_RLS_COLUMN`).
- Tính `freshness` theo UTC: khi `lag_hours > sla_hours` (`24h`) tự bật `is_stale = true` và `freshness_warning = true` (TC03).
- *Sự cố:* `CLIENT_TENANT_FORBIDDEN` (422) xảy ra khi client gửi thừa `tenant_id`; xóa khỏi request vì backend luôn dùng phiên máy chủ.

### 2.2. Outbound PII Redactor (63 mã tỉnh + Presidio Adapter — TC07a/b)
- **Tệp nguồn:** `backend/verifier/pii_redactor.py`, `backend/verifier/vn_pii_patterns.py`, `backend/decision_engine/outbound_audit.py`.
- Quét toàn bộ payload trước khi gọi LLM, gồm cả `output_intent.business_goal`: nhận diện Email, SĐT di động/cố định VN, CCCD 12 số khớp đúng **63 mã tỉnh/thành** (0 báo nhầm VND/mã đơn), và CMND 9 số theo ngữ cảnh.
- Biến cấu hình: `PII_POLICY=redact|block` (`redact` gắn `pii_scan_status="redacted_clean"`; `block` trả `422 PII_BLOCKED`); `PII_ENGINE=regex_fast|presidio` (adapter Microsoft Presidio tùy chọn).
- Kiểm tra `outbound_audit`: bắt buộc `raw_rows_sent == 0`, `forbidden_stats_keys_sent == 0`, `pii_leaks_detected == 0`.

### 2.3. Chuyển đổi `LLM_PROVIDER` (API ngoài vs Self-hosted vLLM/Ollama)
- **Tệp nguồn:** `backend/decision_engine/llm_client.py`, `backend/decision_engine/deterministic_planner.py`.
  - **Offline / Harness:** `$env:LLM_PROVIDER = "mock_deterministic"` (chỉ cho `HARNESS_PASS_PENDING_REAL_LLM`, không tuyên bố đạt KPI 3 STG).
  - **API ngoài (OpenAI-compatible):** `$env:LLM_PROVIDER = "openai_compatible"`, `$env:LLM_BASE_URL = "https://api.openai.com/v1"`, `$env:LLM_MODEL = "gpt-4o-mini"`, `$env:LLM_API_KEY = "<secret>"`.
  - **Self-hosted vLLM / Ollama:** `$env:LLM_PROVIDER = "openai_compatible"`, `$env:LLM_BASE_URL = "http://127.0.0.1:11434/v1"` (hoặc endpoint vLLM nội bộ), `$env:LLM_MODEL = "qwen2.5:14b"`.
- Không ghi `LLM_API_KEY` vào Git hay exception; khi lỗi timeout/HTTP quá 2 lần retry, Chốt 5 kích hoạt fallback (TC08).

### 2.4. 5 Chốt Guardrails, Pass-2 Anti-TOCTOU & Chống State Poisoning
- **Thứ tự Pass-1 (`spec_generator.py`):**
  1. **Chốt 1 (`gate1_schema.py` + `gate1_validators.py`):** Contract 2 Draft 2020-12, tồn tại cột Contract 1, cấm `SUM`/`AVG` trên cột chữ, cấm `sqlExpression` và Jinja `{{ }}`/`{% %}`/`{# #}`.
  2. **Chốt 4 (`gate4_cardinality.py` + `layout_mapper.py`):** `pie <= 5`; `6..10.000` -> `echarts_timeseries_bar` Top-10 (`order_desc=True`, `group_others_when_limit_reached=False`); `> 10.000` -> `table` (`query_mode="aggregate"`, `server_pagination=True`).
  3. **Biên dịch SQL Superset:** `POST /api/v1/chart/data` (`result_type="query"`).
  4. **Chốt 2 (`gate2_sqlglot_ast.py` — BẮT BUỘC TRƯỚC Chốt 3):** 1 `SELECT` trên 4 Curated Views, chặn CTE DML, `WITH RECURSIVE`, `CROSS JOIN`, `FOR UPDATE`, `SELECT INTO`, niladic và mọi hàm ngoài `ALLOWED_FUNCTION_NAMES` (`pg_sleep`, `set_config`, `pg_read_file`).
  5. **Chốt 3 (`gate3_explain.py`):** `EXPLAIN (FORMAT JSON)` (cấm `EXPLAIN ANALYZE`) qua `emlp_ro_bi`, kiểm `Total Cost` & `LIMIT <= 10.000`.
  6. **Chốt 5 (`gate5_fallback.py`):** Tối đa 2 lần retry; rơi về 3 biểu đồ an toàn (`big_number_total`, `echarts_timeseries_line`, `table`) trên Curated View sạch PII.
- **Pass-2 Anti-TOCTOU & Chống State Poisoning (`revalidation_gate.py`, `wizard_routes.py`, `state_store.py`):** Khi `profile_resolver` + `query_sql_fn` gắn phía máy chủ, `/api/v1/wizard/approve` từ chối `compiled_sqls` từ client, đọc `DataProfile` lưu server-side, chạy lại Chốt 1–4 và trả `422 TOCTOU_CARDINALITY_VIOLATION` nếu bị sửa lén (ví dụ ép `product_sku` về `pie`).

### 2.5. Job Batch Drift PSI/KS (Tách Writer khỏi `emlp_ro_bi`)
- **Tệp nguồn:** `backend/jobs/drift_batch_job.py`.
- Tính PSI 10 khoảng phân vị (`eps=1e-6`, `stable < 0.1`, `warning 0.1..0.25`, `critical >= 0.25`) + `scipy.stats.ks_2samp`, upsert idempotent (`ON CONFLICT DO UPDATE`) vào `model_drift_metrics`.
- **Chặn cứng nhầm role:** Nếu truyền DSN có user bắt đầu bằng `emlp_ro_`, hàm ném `PermissionError`; bắt buộc dùng tài khoản writer riêng.

## 3. Lệnh kiểm tra thực tế trong kho mã nguồn

```powershell
.\.venv\Scripts\python.exe tools\arch_cli.py validate
.\.venv\Scripts\python.exe tools\arch_cli.py guard
.\.venv\Scripts\python.exe tools\arch_cli.py verify
.\.venv\Scripts\python.exe -m pytest -vv
.\.venv\Scripts\bandit.exe -c pyproject.toml -ll -r backend tools scripts infra
.\.venv\Scripts\pip-audit.exe --strict --progress-spinner off .
.\.venv\Scripts\python.exe -m pytest -vv -m stg_live tests\e2e_stg\test_stg_tc01_tc04.py tests\e2e_stg\test_stg_tc05_tc08.py
.\.venv\Scripts\python.exe scripts\run_kpi_benchmark.py
```

## 4. Kịch bản Demo Cá nhân (10 Phút — Lê Nguyễn Anh Nhân)

| Phút | Trình diễn trực tiếp | Minh chứng cần nhấn mạnh |
| :--- | :--- | :--- |
| **00–02** | Control Plane SSOT & Căn cứ khoa học | `arch validate/guard/verify` (0 orphan, 0 invisible Unicode), `arch slice` `< 3200` tokens; nhắc VisEval (`24,73% = 3,29% invalid + 21,44% illegal`) và DracoGPT. |
| **02–04** | Verify Input (TC02/TC03) & Outbound PII (TC07a/b) | HTTP `422` trên view rỗng/toàn `NULL`/sai kiểu; `is_stale=true` khi trễ `> 24h`; che sạch Email/SĐT VN/CCCD 63 mã tỉnh/CMND trong `business_goal` (`pii_leaks_detected=0`). |
| **04–06** | 5 Chốt Guardrails (TC04–TC06 & TC08) | Chặn `SUM(region_code)`, `sqlExpression`, Jinja ở Chốt 1; chặn `CROSS JOIN`, `WITH RECURSIVE`, `pg_sleep(20)` ở Chốt 2 trước `EXPLAIN` (`explain_analyze_used=false`); 2 lần retry lỗi rơi về 3 biểu đồ dự phòng chạy sống trên Superset 6.1.0. |
| **06–08** | Wizard Bước 3 & Pass-2 Anti-TOCTOU | Gửi payload sửa lén `product_sku` về `pie` vào `/api/v1/wizard/approve` -> HTTP `422 TOCTOU_CARDINALITY_VIOLATION`, chặn trước Compiler. |
| **08–10** | Drift PSI/KS Batch Job & KPI 3 (25 câu VisEval) | Chứng minh từ chối `emlp_ro_bi`, upsert idempotent; mở `docs/benchmarks/stg_kpi_report.json` giải thích minh bạch `HARNESS_PASS_PENDING_REAL_LLM` vs `KPI3_STG_PASS`. |
