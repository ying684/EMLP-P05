# Báo Cáo Kiểm Toán Kỹ Thuật EMLP-P05 (Chuẩn Hóa v3 — Phase 0.5)

- **Ngày cập nhật v3:** 25/12/2026
- **Dự án:** EMLP-P05 — Embedded Auto Dashboard (3 lớp dữ liệu: Feature Store, Model Production, Business KPIs)
- **Nhóm thực hiện (2 thành viên / 6 tuần):** Lê Nguyễn Anh Nhân (`nhan`) & Nguyễn Tấn Châu (`chau`)
- **Mentor hướng dẫn:** Nguyễn Tuấn Kiệt (`kietnt17`)
- **Phạm vi kiểm chứng:** Mọi kiểm định trong repo hiện tại dừng ở mức **Unit / Contract / Mock / Static Analysis** (chưa tuyên bố PASS STG E2E; STG E2E thuộc mốc Tuần 3–5).

---

## 1. Tổng Kết Nâng Cấp Kiến Trúc v3 (Sau Kiểm Toán VAR Toàn Diện)

Bản v3 xử lý triệt để 12 góp ý kiến trúc, 5 lỗi ẩn và 2 bẫy tương thích của Apache Superset 6.1.0:

1. **Luồng vòng kín 4 bước có Backend Re-Validation Gate (chống TOCTOU):**
   - Sau khi người dùng duyệt hoặc chỉnh sửa bản nháp ở Bước 3, Backend bắt buộc chạy lại toàn bộ **Chốt 1–4** (`revalidate_approved_spec_gates_1_to_4`) trên payload đã duyệt trước khi biên dịch sang Superset.
   - Chặn đứng tình huống TOCTOU (Time-of-Check to Time-of-Use) khi bản nháp bị chỉnh ngược ngưỡng `pie <= 5`, đổi sang bảng raw, hoặc chèn ký tự mẫu Jinja `{{ }}` / `{% %}` sau khi LLM đã qua kiểm duyệt ban đầu.
2. **2 Chế Độ Vòng Đời (`onboarding` & `incremental_auto_refresh`):**
   - `onboarding`: Tự dựng 2 lớp Tech (`feature_store`, `model_prod`) theo khung chuẩn + tạo bản nháp Business KPIs chờ duyệt tại Bước 3.
   - `incremental_auto_refresh`: Tự làm mới 2 lớp Tech + tái sử dụng Approved Business KPIs Spec theo `approved_spec_hash` lưu trong Contract 3; chỉ kích hoạt chế độ dự phòng (fallback) và đề xuất bản nháp mới khi Schema Drift làm gãy (xóa hoặc đổi kiểu) cột trong `column_snapshot`.
3. **Runtime Outbound PII Scanner & Redactor:**
   - Quét toàn bộ payload JSON rời vùng `EMLP_BACKEND_VERIFIER` gửi sang LLM, bao gồm cả chuỗi nhập liệu tự do `output_intent.business_goal` và `target_kpis`.
   - Tự động che dữ liệu canary PII tiếng Việt (Email, SĐT Việt Nam, CCCD 12 số) và gắn cờ `output_intent.pii_scan_status` (`passed_clean` | `redacted_clean`), kiểm tra lại lần hai đảm bảo 0 canary còn sót.
4. **Chuẩn Hóa 3 Hợp Đồng JSON Schema Draft 2020-12 v1.1.0 (`contracts/`):**
   - **Contract 1 (`contracts/data_profile.v1.1.0.schema.json`):** `additionalProperties: false`; bắt buộc khối `freshness` (`max_event_time`, `profiled_at`, `lag_hours`, `sla_hours`, `is_stale`) và `output_intent.pii_scan_status`; mỗi cột trong `columns` **CHỈ cho phép 5 khóa** (`name`, `dtype`, `null_pct` trong `0.0..100.0`, `distinct_count`, `is_pii_dropped: false`), **CẤM tuyệt đối** `min`, `max`, `mean`, `sample_values`.
   - **Contract 2 (`contracts/dashboard_spec.v1.1.0.schema.json`):** `additionalProperties: false`; thêm `freshness_warning: boolean`; `viz_type` khóa cứng 5 loại (`big_number_total`, `echarts_timeseries_line`, `echarts_timeseries_bar`, `pie`, `table`); ràng buộc `allOf`:
     - `pie`: bắt buộc `row_limit <= 5` (hạ từ 6 xuống 5 theo thang nhận thức thị giác Cleveland & McGill 1984 và Tamara Munzner).
     - `echarts_timeseries_bar`: bắt buộc `row_limit <= 10`, `order_desc: true`, `group_others_when_limit_reached: false` (tránh lỗi sinh SQL Apache Superset Issue `#46819`).
     - `table`: bắt buộc `query_mode: "aggregate"`, `server_pagination: true`, `server_page_length` (`10..200`) thay cho plugin bảng thử nghiệm ngoài danh sách chuẩn.
     - Mọi metric chỉ kiểu `SIMPLE` (`column`, `aggregate`, `label`), cấm `sqlExpression` và regex chặn cả `{{ }}` lẫn `{% %}` / `{# #}`.
   - **Contract 3 (`contracts/embed_publish_spec.v1.1.0.schema.json`):** Khóa đủ 15 trường chuẩn gồm `schema_version`, `dashboard_id`, `dashboard_slug`, `dashboard_layer`, `embedded_uuid`, `dataset_pk`, `dataset_id`, `rls_tenant_column`, `allowed_domains` (HTTPS không rỗng), `guest_role_name` (`const: "EMLP_EMBEDDED_GUEST"`), `token_ttl_seconds` (`60..300`), `approved_spec_hash` (SHA-256 thật của Contract 2), `schema_snapshot_hash` (SHA-256 thật của `column_snapshot`), `column_snapshot`, và `published_at`.
5. **Chốt Sớm DDL Bảng Drift PSI/KS & Dữ Liệu Seed Giả Lập (`db/migrations/001_drift_and_seed_contract.sql`):**
   - Định nghĩa DDL cho `model_drift_metrics`, `feature_store_health`, `model_inference_logs`, `biz_orders_raw` (có cột PII giả lập để kiểm thử lọc tại Curated View `v_biz_orders_daily_no_pii` gắn `WITH (security_barrier = true)`).
   - Seed sẵn 2 tenant (`tenant_a`, `tenant_b`), 5 `region_code` (`HN`, `HCM`, `DN`, `CT`, `HP`), `10.500` `product_sku` (`> 10.000` phục vụ TC04), canary PII tiếng Việt (TC07a), và 3 kịch bản drift (`stable`, `warning`, `critical`) để Nhân và Châu phát triển song song không tắc phụ thuộc Tuần 3.
6. **Xuất Báo Cáo PDF v3 Tự Động & Cổng Kiểm Định JSON Khứ Hồi:**
   - Script `scripts/build_report_v3_pdf.py` đọc `docs/report_v3/report_v3_content.md` và nạp trực tiếp 3 tệp ví dụ từ `contracts/examples/` sau khi kiểm định bằng `Draft202012Validator`, in mỗi khối JSON 1 cột đủ rộng để không vỡ dấu ngoặc.
   - Bài test `tests/test_report_v3_pdf.py` trích văn bản bằng `pdfminer.high_level.extract_text`, parse lại thành công 100% 3 khối JSON bằng `json.loads()` khớp dữ liệu gốc và xác nhận 0 lần xuất hiện chuỗi cấm của bản v2.

---

## 2. Trích Dẫn Khoa Học Đã Xác Thực

- **VisEval (Chen et al., IEEE VIS 2024 Best Paper, `arXiv:2407.00981`):** Trên 2.524 câu hỏi (146 CSDL), GPT-4 sinh mã Matplotlib đạt **75,27% tỷ lệ đạt (pass)**, tổng lỗi **24,73% = 3,29% invalid + 21,44% illegal**.
- **DracoGPT (Wang et al., IEEE VIS 2024, `arXiv:2408.06845`):** Trên thực nghiệm **1.152 cặp scatterplots 3 biến**, chứng minh LLM tồn tại **thiên lệch thiết kế (design biases / preferences)** so với quy chuẩn thực nghiệm con người; **không** diễn giải rằng JSON tốt hơn code.
- **Nhận thức thị giác:** **Cleveland & McGill (1984)** và hướng dẫn **`data.europa.eu`** (*"Save the pies for dessert"*: `> 5` lát bánh khó đọc hơn) củng cố nguyên tắc khóa ngưỡng biểu đồ tròn `pie <= 5` lát, chuyển nhóm lớn hơn sang biểu đồ cột Top-10 (`order_desc: true`, `group_others_when_limit_reached: false`) hoặc bảng tổng hợp phân trang phía server (`table`).

---

## 3. Đồng Bộ Vùng `control_plane_core` (Unfreeze Có Kiểm Toán & Re-Lock)

Đã thực hiện mở khóa có kiểm toán `python tools/arch_cli.py unfreeze control_plane_core --reason "Sync rules and CI workflow to v1.1.0 contracts and Superset 6.1.0 after VAR audit" --human-override`, đồng bộ `.agents/rules/*.md` (`python-backend-security.md`, `superset-embed-security.md`, `frontend-wizard-rules.md`, `release-security-audit.md`), `.github/workflows/ci-security-arch.yml` (cài `fonts-dejavu-core`, chạy `python scripts/build_report_v3_pdf.py` trước `pytest -vv`, mở rộng `bandit` sang `backend tools scripts`) và `.pre-commit-config.yaml`, rồi re-lock `control_plane_core` về trạng thái `IMMUTABLE_FROZEN` kèm bản ghi trong `arch/freeze-log.jsonl`.
