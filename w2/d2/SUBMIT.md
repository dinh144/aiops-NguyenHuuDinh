# SUBMIT.md — W2-D2 Checkpoint

**Author:** Nguyen Huu Dinh
**Date:** 2026-06-20

## 1. Confidence của top-1 trong cluster lớn nhất bạn xử lý là bao nhiêu? Nếu phải set threshold để auto-rollback (không cần SRE confirm), bạn pick số nào? Lý do?

- **Confidence của top-1** (`payment-svc`) trong cluster lớn nhất (`c-000-000`) là: **0.61**.
- **Nếu phải set threshold để auto-rollback, tôi sẽ pick**: **0.85**.
- **Lý do**: Tín hiệu đồ thị (Graph) và thời gian (Temporal) cho thấy `payment-svc` có khả năng cao là root cause (score graph+temporal = 0.991), nhưng độ tự tin tổng hợp bị kéo xuống do điểm tương đồng với lịch sử incident (retrieval similarity) chỉ đạt mức thấp (~0.238). Rollback tự động khi dự đoán sai service root cause có thể gây gián đoạn cho một service đang hoạt động khỏe mạnh, khiến cho outage càng kéo dài thêm. Do đó, tôi chỉ đồng ý đánh đổi (trade-off) việc tự động rollback khi mô hình đạt độ tự tin cao (>= 0.85) dựa trên cả tín hiệu đồ thị chắc chắn lẫn một lịch sử incident có mức độ tương đồng mạnh mẽ.

## 2. Variant bạn chọn cho classifier (A rule-based / B free LLM / C paid LLM). Chạy thực tế ra sao? Trade-off với variant bạn không chọn?

- **Variant đã chọn**: **Rule-based (kNN-style retrieval + Graph & Temporal fallback)**.
- **Chạy thực tế ra sao**: Nhanh, độ trễ gần như bằng 0, dễ dàng tìm ra đúng class `connection_pool_exhaustion` trùng khớp với `INC-2025-11-08` nhờ token-level mapping (keyword retrieval). Nó rất minh bạch và dễ trace logic.
- **Trade-off với variant không chọn (LLM)**: Nếu dùng LLM (Free/Paid), hệ thống có khả năng tự suy luận sâu hơn về ngữ nghĩa các metrics mới, và tổng hợp được logic phân tích trôi chảy trong trường hợp lỗi mới tinh (zero-day/chưa từng xuất hiện trong history). Bù lại, LLM enrichment tiềm ẩn độ trễ lớn khi gọi API, tốn kém chi phí nếu scale cho lượng lớn alert, và luôn có rủi ro hallucination (ví dụ khuyên rollback một service không hề có mặt trong cluster). Mô hình Rule-based an toàn, ổn định với volume cao nhưng bù lại sẽ kém linh hoạt trước các sự cố hoàn toàn mới so với những gì đã lưu trong cơ sở dữ liệu incidents.

## 3. Đọc bảng Industry landscape (§6) — pipeline bạn xây gần product nào nhất? Trong domain GeekShop (e-commerce, alert volume cao, service map tương đối ổn định), lựa chọn đó hợp lý hay nên đổi?

- **Pipeline đã xây gần product nào nhất**: **Dynatrace Davis**. (Pipeline giả định topology/service graph làm ground truth. Việc duyệt đồ thị từ các cảnh báo rồi kết hợp thêm luồng classification/retrieval gần giống với cách Dynatrace ánh xạ cảnh báo lên Smartscape topology để truy gốc).
- **Lựa chọn đó hợp lý hay nên đổi**: Lựa chọn này là **rất hợp lý** cho GeekShop. GeekShop là domain e-commerce với volume alert cực cao, do đó việc dựa trên một service map tương đối ổn định sẽ giúp giảm nhiễu (noise) nhanh chóng, gom cụm chuẩn và duyệt topology tìm root cause tức thì mà không cần chạy những mô hình Causal inference đắt đỏ đòi hỏi historical time-series cực dài (như Causely). Sử dụng topology graph để "shortcut" (đốt cháy giai đoạn) tìm nguyên nhân là bước đi thực dụng và tối ưu nhất để giảm MTTR cho môi trường ít có sự biến động lớn về kiến trúc.
