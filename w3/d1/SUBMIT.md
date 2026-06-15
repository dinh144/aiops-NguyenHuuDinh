# W3-D1 Submission — Nguyễn Hữu Dinh

## 3 thứ tôi học được
1. **MWMBR (Multi-Window Multi-Burn-Rate):** Phương pháp này kết hợp cực kỳ hiệu quả cả short window và long window, giúp loại bỏ các spike nhiễu chớp nhoáng (loại bỏ false positive) trong khi vẫn duy trì được thời gian phát hiện lỗi nhanh (MTTD) ở những sự cố thực sự nghiêm trọng.
2. **Loại trừ lỗi do người dùng (4xx):** Rút kinh nghiệm từ thực tiễn để không tính HTTP 4xx (ngoại trừ 429) vào SLI nhằm tránh việc SLI và Error Budget bị phá vỡ vì crawler/bot hoặc dữ liệu input lỗi của người dùng, giúp phản ánh đúng user pain.
3. **Cách phân bổ Tier và Burn Rate:** Việc chia thành các cấp độ báo động (Page ngay vs. Ticket) với burn-rate tương ứng (ví dụ 14.4 cho 1h và 1 cho 3 days) giúp giảm mệt mỏi cho team trực hệ thống (alert fatigue) và xử lý triệt để được khái niệm Error Budget.

## 1 thứ vẫn chưa rõ
Làm thế nào để scale mô hình MWMBR cho một microservices architecture cực lớn (hàng trăm API services) mà không làm ngập lụt Prometheus server bằng hàng ngàn alert rules cần phải đánh giá liên tục? Việc gom nhóm alert theo service tag hay duy trì từng rule độc lập sẽ khả thi hơn trong thực tế?

## 1 trade-off trong SLO decision của tôi mà tôi không chắc
Đặt Latency threshold p99 ở mốc 500ms cho API. Mặc dù nó tạo đủ buffer so với p99 baseline (156ms) giúp giảm nhiễu, nhưng nếu có các ứng dụng đòi hỏi độ trễ cực thấp trong hệ sinh thái (ví dụ < 200ms) thì ngưỡng 500ms này có thể dẫn đến việc hệ thống bỏ lỡ (hoặc dung túng) tình trạng chậm cục bộ trước khi bị cháy error budget.

## Validation report
- noise_reduction_pct: 86.4%
- mttd_delta_s: 60s
- false_negative: 0
- verdict: pass

## Bonus: Thực hành Prometheus & Grafana
Dưới đây là hình ảnh chứng thực hệ thống Prometheus đã tải thành công các rule cảnh báo (Alerts) và nhận được metric replay (Graph):

### 1. Prometheus Alerts
![Prometheus Alerts](bonus_prometheus_alerts.png)

### 2. Prometheus Graph (Replay Data)
![Prometheus Graph](bonus_prometheus_graph.png)

### 3. Grafana Dashboard (SLO Metrics)
![Grafana Dashboard](bonus_grafana.png)
