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
