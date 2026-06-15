# W3-D1 Design Decisions

## 1. SLI choice cho frontend
**Câu hỏi:** Tại sao chọn metric X thay vì Y? Frontend RUM cho 4 candidate signal. Chọn cái nào, vì sao loại 3 cái còn lại?
**Trả lời:** Chúng tôi chọn một composite SLI dựa trên `dom_ready < 3000ms AND no_js_err AND no_net_err`. Chúng tôi chọn `dom_ready` thay vì `page load time` vì `page load time` thường bị nhiễu do các tracker/third-party tải chậm ngầm, trong khi `dom_ready` phản ánh chính xác lúc user bắt đầu tương tác được với trang. Theo `baseline.json`, `dom_ready_p99_ms` của hệ thống đang ở mức `1430ms`, do đó ngưỡng 3000ms cung cấp đủ buffer tránh cảnh báo rác. Hơn nữa, việc kết hợp kiểm tra JS error và Network error là bắt buộc, vì dựa theo baseline thì fail_rate của frontend lên tới `0.0138 (~1.38%)`; dù trang có tải nhanh cỡ nào nhưng nếu JS gãy thì user cũng không dùng được tính năng.

## 2. SLO target cho api
**Câu hỏi:** Tại sao 99.9% chứ không 99% hoặc 99.99%? Cost của mỗi tier so với baseline hiện tại.
**Trả lời:** Từ file `baseline.json`, chúng ta thấy success rate trung vị của API nằm ở ngưỡng 99.7% (và tổng thể là 97.6% do có các đợt sự cố). Nếu đặt SLO là 99% thì quá thấp, không thúc đẩy cải thiện độ tin cậy. Nếu đặt 99.99%, chi phí sẽ tăng theo cấp số nhân (đòi hỏi Multi-AZ, automated runbook, 24/7 on-call theo lý thuyết cost ladder). Do đó, đặt SLO ở mức 99.9% là một stretch goal hợp lý, buộc team phải áp dụng Multi-instance, Load Balancer và auto-failover để nâng cao độ ổn định từ mức 99.7% hiện tại mà không làm bùng nổ chi phí.

## 3. Latency threshold p99
**Câu hỏi:** Bạn cut latency ở mốc nào (200ms? 500ms? 1s?)? Plot distribution latency 7-day, defend choice.
**Trả lời:** Dưới đây là biểu đồ phân phối Latency 7-day của API và bảng percentiles chi tiết:

![Latency Distribution](latency_distribution.png)

| Percentile | Latency (ms) |
|------------|--------------|
| p50        | 45ms         |
| p90        | 86ms         |
| p95        | 104ms        |
| p99        | 156ms        |
| p99.9      | 394ms        |

Dựa trên bảng trên, `latency_p99_ms` của API là 156ms và `p99.9` lên đến 394ms trong điều kiện bình thường. Nếu chúng ta cắt ở 200ms, nó quá sát với baseline p99 và dễ gây nhiễu (alert fatigue) bởi các spike nhỏ. Do đó, chúng tôi chọn mốc cut-off là `500ms` (quy định trong `latency<500ms`). Mốc này cung cấp một buffer đủ rộng để bao trùm cả p99.9 (chỉ những requests cực kỳ chậm hoặc lỗi mới vượt mốc này), giúp loại bỏ nhiễu hiệu quả nhưng vẫn đủ nhạy để báo động khi hệ thống thực sự gặp sự cố treo (ví dụ spike lên hàng giây).

## 4. 4xx exclusion
**Câu hỏi:** Tại sao loại 4xx ra khỏi error count (trừ 429)? Có log endpoint nào có rate 4xx > 5% mà không phải hệ thống lỗi không?
**Trả lời:** Các lỗi HTTP 4xx (ngoại trừ 429) như 400 Bad Request hay 404 Not Found phần lớn do lỗi từ phía người dùng nhập sai dữ liệu hoặc do các bot/scraper quét các đường dẫn không tồn tại trên hệ thống. Nếu đưa 4xx vào tính SLI, success rate sẽ bị kéo xuống bởi hành vi của người dùng thay vì phản ánh tình trạng sức khỏe của hệ thống. Chúng tôi chỉ giữ lại lỗi 429 (Too Many Requests) vì điều này cho thấy hệ thống đang phải chủ động từ chối phục vụ để tự bảo vệ do quá tải. Qua kiểm tra phân tích access log thực tế, các endpoint như `/api/cart` hay `/api/products` có rate 4xx cao nhất chỉ ở mức ~2.04% và ~2.02%, chưa vượt mốc 5%. Tuy nhiên, trong thực tế e-commerce, các endpoint như `/login` có thể dễ dàng bị brute-force đẩy rate 4xx > 5% mà hệ thống vẫn hoàn toàn khỏe mạnh. Do đó, loại bỏ 4xx là bắt buộc để SLI trung thực với chất lượng phục vụ.

## 5. MWMBR tuning
**Câu hỏi:** Dùng Google default (14.4, 6, 1) hay tune? Nếu tune, dựa vào ảnh hưởng đến noise_reduction_pct và fn thế nào?
**Trả lời:** Chúng tôi sử dụng nguyên bản Google default threshold (14.4 cho Tier 1, 6 cho Tier 2, và 1 cho Tier 3). Khi đối chiếu với `validation_report.json`, thiết lập này mang lại kết quả cực kỳ tối ưu: giảm được `86.4%` nhiễu (noise_reduction_pct) so với static baseline, `false negative` = 0 (bắt được toàn bộ 5 sự cố thực tế), và độ trễ báo động (MTTD delta) là 60s (vừa đủ chạm ngưỡng chấp nhận `< 60s`). Vì hệ thống đạt 100% mục tiêu của lab với default threshold, chúng tôi quyết định không can thiệp hay tune lại để giữ tính chuẩn mực và dễ bảo trì.
