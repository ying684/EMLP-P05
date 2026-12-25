# Runbook Vận Hành & Demo Cá Nhân (10 Phút) — Nhánh Châu (`chau`)

- **Phụ trách:** Nguyễn Tấn Châu (`chau`)
- **Phạm vi:** Apache Superset 6.1.0 & `superset_config.py`, PostgreSQL 15+ `emlp_ro_bi` + 4 `security_barrier` views + `pg_proc`, RBAC `EMLP_EMBEDDED_GUEST`, Compiler & 2 Tech Templates, Guest Token RLS & Step 4 UI, Schema Drift Webhook HMAC & 2-Mode Lifecycle, Baseline Tuần 2, Contract 3 (`v1.1.0`).

## 1. Thuật ngữ & Căn cứ khoa học

- **Row-Level Security (RLS):** Lọc dữ liệu tự động theo dòng dựa trên `tenant_id` phía máy chủ để cô lập tuyệt đối giữa các đơn vị dùng chung dashboard.
- **Curated View (`security_barrier = true`):** Khung nhìn PostgreSQL 15+ đã cắt bỏ 100% cột PII và ngăn hàm rò rỉ dữ liệu.
- **CSP `frame-ancestors`:** HTTP header khóa danh sách tên miền HTTPS được phép nhúng iframe Superset (không dùng wildcard `*`).
- **Safari ITP (*Intelligent Tracking Prevention*):** Cơ chế Safari chặn cookie chéo miền; yêu cầu EMLP và Superset dùng 2 tên miền phụ cùng gốc HTTPS (`app.emlp.<domain>` và `bi.emlp.<domain>`).
- **HMAC-SHA256 (`X-EMLP-Signature`):** Chữ ký xác thực webhook Schema Drift kiểm tra bằng `hmac.compare_digest`.

> **Trích dẫn bắt buộc:** **VisEval** (Chen et al., IEEE VIS 2024, `arXiv:2407.00981`) chỉ ra tỷ lệ lỗi sinh biểu đồ tự do bằng code là **24,73% = 3,29% invalid + 21,44% illegal** (pass `75,27%`). **DracoGPT** (Wang et al., IEEE VIS 2024, `arXiv:2408.06845`) chứng minh **thiên lệch thiết kế (design biases / preferences)** của LLM khi chọn biểu đồ, là cơ sở khóa cứng 5 `viz_type` và lưới 12 cột trong Compiler.

## 2. Triển khai Apache Superset 6.1.0 & Xử lý 6 Issue đã biết

- **Tệp nguồn:** `infra/docker-compose.yml`, `infra/superset/superset_config.py`, `backend/superset_adapter/` (`http_session.py`, `chart_builder.py`, `publisher.py`, `drift_columns.py`, `publish_spec.py`), `frontend/wizard/Step4EmbeddedView.tsx`.
- Ghim cứng phiên bản: `apache/superset:6.1.0`, `postgres:15-alpine`, `redis:7-alpine`, `@superset-ui/embedded-sdk@0.4.0`. Nạp mật khẩu từ secret manager (không lưu `.env` trong Git).

| Issue Superset | Rủi ro | Biện pháp khóa cứng trong EMLP-P05 |
| :--- | :--- | :--- |
| **#41153** | `PUBLIC_ROLE_LIKE = "Public"` làm hỏng Bearer JWT trên 6.1.0. | Đặt `PUBLIC_ROLE_LIKE = None` (`superset_config.py`) và làm rỗng role `Public` (`bootstrap_rbac.py`). |
| **#46819** | Bar Top-10 bật gộp `Others` làm mất `ORDER BY` / `LIMIT`. | Khóa `group_others_when_limit_reached = False`, `order_desc = True`, `row_limit <= 10` (`chart_builder.py`, TC04). |
| **#24136** | `PUT /api/v1/dataset/{pk}/refresh` reset cờ `filterable`/`groupby`. | `drift_workflow.py` chụp trước -> refresh -> `detect_filterable_groupby_resets()` -> `PUT /api/v1/dataset/{pk}` khôi phục 2 chiều. |
| **#27177 / #47651** | Chart thiếu `query_context` gây lỗi `403` cho guest embed. | Luôn gửi đủ cả `params` và `query_context` khi gọi `POST /api/v1/chart/` (`publisher.py`). |
| **#32966** | Chart chưa liên kết `dashboards` làm hỏng quyền Guest Token. | Gọi `PUT /api/v1/chart/{id}` gắn `dashboards: [dashboard_pk]` ngay sau khi tạo Dashboard. |
| **#29902** | Đứt mạng thoáng qua làm chết vòng làm mới Guest Token. | Ghim `@superset-ui/embedded-sdk@0.4.0` có retry sau lỗi mạng/timeout; kiểm chứng ngắt mạng `5s` trong TC10. |

- **CSRF, Talisman & Contract 3 HTTPS:** Giữ `WTF_CSRF_ENABLED = True` (dùng 1 `requests.Session()` gắn Bearer + `X-CSRFToken` + `Referer`), giữ `TALISMAN_ENABLED = True` kế thừa đủ CSP mặc định của Superset 6.1.0 + `frame-ancestors`. **Tuyệt đối không** nới lỏng regex `^https://` của Contract 3 (`embed_publish_spec.v1.1.0.schema.json` / `publish_spec.py`); chạy cục bộ qua HTTPS proxy tự ký (`tests/e2e_stg/local_https_proxy.py`).

## 3. PostgreSQL 15+ `emlp_ro_bi`, RBAC Allowlist & Guest Token RLS (TC09 / TC10)

- **PostgreSQL 15+ (`001` & `002` migrations):** Tạo vai trò `emlp_ro_bi` (`statement_timeout=15s`, `lock_timeout=2s`, `CONNECTION LIMIT 20`, không `pg_read_all_data`), `REVOKE ALL` trên bảng gốc (`biz_orders_raw`), chỉ `GRANT SELECT` trên 4 `security_barrier` views, kiểm toán `pg_proc` (`prosecdef = true`) và thu hồi `EXECUTE` khỏi `PUBLIC`.
- **RBAC `EMLP_EMBEDDED_GUEST` (`infra/superset/bootstrap_rbac.py`):** Đăng ký DB + 4 Curated View datasets trước -> làm rỗng `Public` (0 quyền) -> dựng role trắng `EMLP_EMBEDDED_GUEST`: tước `can_csv`, `can_export_data`, `can_export_image`, `can_copy_clipboard`, `can_samples`, `can_explore`, `can_export`, toàn bộ `SQLLab`; giữ `can_log` và `CurrentUserRestApi` để tránh `403` giả.
- **Guest Token RLS & Safari ITP (`embed_routes.py`, `guest_token.py`):** Lấy `tenant_id`/`user_id` duy nhất từ phiên máy chủ (trả `422` nếu client gửi), ép `username` khác rỗng, TTL `60..300s`, `dataset` số nguyên, `GLOBAL_ASYNC_QUERIES=False`, `CACHE_QUERY_BY_USER=True`. Trên STG dùng cùng gốc HTTPS (`app.emlp.<domain>` & `bi.emlp.<domain>`). *Lưu ý:* WebKit trên Windows/Linux là `[DOCKER_DEV_LIVE_BROWSER]`, chưa thay thế kiểm thử Safari ITP native macOS/iOS ở `[STG_E2E_LIVE]`.

## 4. Schema Drift Webhook HMAC & Khóa `409` khi mất `tenant_id` (TC01)

- **Endpoint:** `POST /api/v1/webhooks/schema-drift` (`webhook_routes.py`, `drift_workflow.py`).
- Sai `X-EMLP-Signature` -> HTTP `401`. Đúng chữ ký -> chụp cờ -> `PUT /refresh` -> khôi phục Issue `#24136` -> so khớp cột đang vẽ:
  - *Non-breaking:* cập nhật `schema_snapshot_hash`, giữ nguyên dashboard (`0` LLM).
  - *Breaking cột thường (vd `region_code`):* xuất bản 3 biểu đồ dự phòng Gate 5 dùng cột còn sống + tạo nháp `pending_approval` (HTTP `200`).
  - *Mất cột `tenant_id`:* đánh dấu `stale`, ghi audit `rls_column_broken_blocked`, **khóa fallback** và trả **HTTP `409`** (`rls_blocked=true`).
- **Xử lý sự cố `409`:** Khôi phục cột `tenant_id` trên Curated View PostgreSQL 15+ -> xác nhận `emlp_ro_bi` đọc được -> gửi lại webhook có chữ ký HMAC hợp lệ -> duyệt lại dashboard Bước 3 -> Bước 4.

## 5. Hướng dẫn đo Baseline Tuần 2 (Chống bịa số liệu)

`docs/benchmarks/manual_baseline_w2.json` giữ `run_count: 0` (`KPI 2` xuất `PENDING_HUMAN_BASELINE`). Khi thành viên bấm giờ làm tay thật 7 bước (`S01..S07`) trên Superset 6.1.0:

```powershell
.\.venv\Scripts\python.exe scripts\measure_manual_baseline_w2.py --mode interactive --operator chau --output docs\benchmarks\manual_baseline_w2.json --notes "Manual baseline run 1"
.\.venv\Scripts\python.exe scripts\measure_manual_baseline_w2.py --mode report --output docs\benchmarks\manual_baseline_w2.json --auto-seconds 4.5
.\.venv\Scripts\python.exe scripts\run_kpi_benchmark.py
```

## 6. Lệnh vận hành & Kịch bản Demo Cá nhân (10 Phút — Nguyễn Tấn Châu)

> **5 biến môi trường bắt buộc trước khi chạy Docker Compose** (nạp từ secret manager vào phiên hiện tại, không lưu `.env` trong Git): `POSTGRES_PASSWORD`, `SUPERSET_SECRET_KEY`, `GUEST_TOKEN_JWT_SECRET`, `EMLP_RO_BI_PASSWORD`, `SUPERSET_ADMIN_PASSWORD`.

```powershell
# Khai báo sẵn 5 biến bắt buộc: POSTGRES_PASSWORD, SUPERSET_SECRET_KEY, GUEST_TOKEN_JWT_SECRET, EMLP_RO_BI_PASSWORD, SUPERSET_ADMIN_PASSWORD
docker compose -f infra\docker-compose.yml up -d
docker compose -f infra\docker-compose.yml exec -T superset /app/.venv/bin/python /app/pythonpath/bootstrap_rbac.py
.\.venv\Scripts\python.exe -m pytest -vv -m stg_live tests\e2e_stg\test_stg_tc09_tc10_browser.py
docker compose -f infra\docker-compose.yml down -v --remove-orphans
```

| Phút | Trình diễn trực tiếp | Minh chứng cần nhấn mạnh |
| :--- | :--- | :--- |
| **00–02** | PG 15+ Hardening & Superset 6.1.0 RBAC | `emlp_ro_bi` bị từ chối bảng gốc `biz_orders_raw`; `PUBLIC_ROLE_LIKE=None`; `Public` 0 quyền; `EMLP_EMBEDDED_GUEST` tước `can_csv`/`can_export_data`/`SQLLab`. |
| **02–04** | Tự dựng 2 Tech Dashboards `< 5 phút` (KPI 1) | Chạy `feature_store` + `model_prod` templates, đối chiếu `< 300s` và SHA-256 Contract 3 trong `stg_kpi_report.json`. |
| **04–06** | Nhúng iframe thật, RLS 2 Tenant & Chặn Export (TC09) | 2 context Playwright `tenant_a`/`tenant_b` mở chung `embedded_uuid` qua HTTPS: 0 dòng rò rỉ, SQL Lab/samples/CSV trả `403`, 0 lỗi `403` giả trên `/superset/log`, `/api/v1/me/roles/`, `/api/v1/chart/data`. |
| **06–08** | Schema Drift Webhook HMAC + `409` (TC01) & Incremental Refresh | `ALTER VIEW` -> `401` sai HMAC, `200` fallback 3 biểu đồ sống + `pending_approval`, `409` khi mất `tenant_id`; `incremental_auto_refresh` đạt `llm_call_count=0`. |
| **08–10** | Token Refresh `> 6 phút` (TC10) & Baseline Tuần 2 (KPI 2) | Chromium + WebKit tự gia hạn (`0` lỗi `401`), phục hồi sau ngắt mạng `5s` (#29902); nêu rõ giới hạn WebKit vs Safari ITP native và trạng thái trung thực `PENDING_HUMAN_BASELINE`. |
