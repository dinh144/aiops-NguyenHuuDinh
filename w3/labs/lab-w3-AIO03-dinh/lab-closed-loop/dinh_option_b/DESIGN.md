# DESIGN.md — Ronki Closed-Loop Orchestrator

## 1. Decision engine: Rule-based hay LLM-based?

**Chọn: LLM-based (Option B) với Rule-based Fallback.**

Lý do: Trong một hệ thống linh hoạt, các cảnh báo (alert) đôi khi không chỉ dừng lại ở các nhãn (labels) tĩnh mà có thể đi kèm với các mô tả (description) phức tạp, logs lỗi đa dạng, và bối cảnh (context) thay đổi. Một LLM-based orchestrator (sử dụng DeepSeek-V4-Pro) có khả năng đọc hiểu ngữ cảnh tự nhiên của lỗi, đối chiếu với danh sách các runbook có sẵn và "suy luận" ra script phù hợp nhất. 

Tuy nhiên, để đảm bảo tính an toàn (Reliability), hệ thống được thiết kế với cơ chế **Fallback (kế hoạch dự phòng)**. Nếu LLM phản hồi chậm, API bị lỗi, hoặc độ tự tin (confidence) < 0.6, hệ thống sẽ tự động rơi về cơ chế Rule-based truyền thống. Điều này kết hợp được sức mạnh của AI (linh hoạt, thông minh) và tính an toàn của Rule-based.

Trade-off:

| | Rule-based | LLM-based |
|---|---|---|
| Mở rộng & Thích ứng | Cần cập nhật map thủ công | Tự suy luận runbook cho các cảnh báo mới hoặc mơ hồ |
| Latency quyết định | < 1ms | ~1-2 giây (API round-trip) |
| Determinism | 100% | Phụ thuộc temperature (đã cấu hình temp=0.0 để giảm hallucination) |
| Fallback khi offline | Không cần | Tích hợp sẵn Rule-based Fallback |

Kết luận: Sử dụng LLM-based đem lại khả năng tự động hóa ở mức cao hơn (AIOps), đặc biệt khi hệ thống mở rộng quy mô. Cơ chế Fallback chặt chẽ và bước Verify tự động giúp loại bỏ hoàn toàn các rủi ro chết người của AI.

## 2. Blast-radius config

```yaml
blast_radius:
  max_actions_per_minute: 3
  max_restarts_per_service_per_hour: 5
```

**Lý do chọn giá trị:**

- `max_actions_per_minute: 3` — stack có 5 service. Nếu cascade failure xảy ra, tối đa 3 action/phút tránh orchestrator restart đồng loạt tất cả service và làm tăng tải database. Con số này đủ phản ứng nhanh (3 service trong 1 phút) mà không gây thundering herd.
- `max_restarts_per_service_per_hour: 5` — nếu một service bị restart > 5 lần trong 1 giờ mà vẫn fail, đây là dấu hiệu của lỗi không tự phục hồi được (OOM liên tục, config sai, dependency down). Tiếp tục restart vô ích — cần human escalation.

Khi vượt ngưỡng: orchestrator log `BLAST_RADIUS_EXCEEDED` và không thực hiện action, để alert tiếp tục firing cho đến khi human can thiệp.

## 3. Verify step

**Metric kiểm tra:** p99 latency (ms) VÀ `up` (1/0).

**Threshold:**
- `latency_p99_max_ms: 500` — từ `baseline.json`, p99 bình thường dao động 72–230ms tùy service. Chọn 500ms = khoảng 2x baseline p99 của service chậm nhất (checkout-svc: 230ms), đủ rộng để tránh false negative nhưng vẫn phát hiện nếu action không có tác dụng.
- `up_required: 1` — service phải reachable trước khi verify latency có ý nghĩa.

**Timeout và polling:**
- `verify_timeout_seconds: 60` — restart container mất 5–10s, sau đó cần thêm 15–20s để metric ổn định trong Prometheus (scrape interval 10s). 60s = đủ thời gian cho 3 scrape cycle sau khi container up.
- `verify_poll_interval_seconds: 10` — match với scrape interval của Prometheus.
- `verify_min_samples: 3` — yêu cầu 3 sample liên tiếp đều pass trước khi kết luận verify thành công. Tránh false positive do một sample may mắn tốt.

## 4. Circuit breaker reset

**Reset mode: manual.**

Lý do: circuit breaker mở khi 3 consecutive failure xảy ra. Đây là trạng thái bất thường nghiêm trọng — orchestrator đã thử và thất bại 3 lần liên tiếp. Nếu tự động reset sau N phút, có nguy cơ orchestrator tiếp tục loop vô hạn và gây thêm disruption (thundering herd, database connection exhaustion, v.v.).

Manual reset đảm bảo: một kỹ sư xem xét log, xác định nguyên nhân gốc rễ, xác nhận fix xong trước khi automation tiếp tục. Chi phí của manual reset (vài phút delay) thấp hơn rủi ro của automated reset sai lúc.

Cách reset: `Ctrl+C` dừng orchestrator, fix issue, khởi động lại `uv run python closed_loop.py --config config.yaml`.

Nếu muốn automatic reset: thêm `cool_down_seconds: 1800` (30 phút) vào config và implement time-based reset. Nhưng phải có alert riêng để notify on-call khi circuit mở.

## 5. Mutex strategy (Stress 2 — concurrent alert race)

**Thiết kế**: một `threading.Lock` riêng biệt cho mỗi service name, lưu trong dict `_service_locks` bảo vệ bởi một meta-lock. Khi alert đến, orchestrator gọi `acquire(blocking=False)` — nếu service đang có runbook chạy thì log `SERVICE_LOCK_BUSY` và bỏ qua alert duplicate thay vì xếp hàng chờ. Hai service khác nhau luôn có lock khác nhau nên chạy song song không bị block.

Lý do dùng `blocking=False` thay vì queue: trong closed-loop production, một runbook đang chạy trên service A là sự kiện đang tiến hành — alert mới trên cùng service A trong vòng 30s là duplicate của cùng sự cố, không phải sự cố mới. Xếp hàng chờ sẽ gây re-execute runbook ngay sau khi lock release, tức là thực hiện action hai lần trên cùng service liên tiếp — nguy hiểm hơn là bỏ qua.

## 6. Rollback chain ordering (Stress 1 — multi-step transactional deploy)

**Thiết kế**: `run_transactional_steps` thực thi steps A→B→C và tích lũy danh sách `completed` theo thứ tự thực hiện. Khi step C fail, orchestrator lấy `rollback_steps[:len(completed)]` rồi duyệt `reversed()` — tức rollback-B trước rollback-A. Không rollback bước chưa bao giờ được thực thi.

Lý do reverse-order là đúng về mặt kỹ thuật: step A (drain traffic) tạo ra state mà step B (apply config) phụ thuộc vào. Nếu rollback A trước B, service có thể nhận traffic trong khi config đang ở trạng thái không nhất quán. Reverse order đảm bảo teardown đi ngược với setup — cùng nguyên lý LIFO stack như transaction rollback trong database.

## 7. Lý do chọn metrics cho observability

Năm metric được chọn theo nguyên tắc debug-driven: mỗi metric trả lời một câu hỏi cụ thể khi incident xảy ra. `closed_loop_actions_total{outcome}` cho biết ngay orchestrator đã act hay rollback — không cần đọc log. `closed_loop_circuit_breaker_state` hiện thị khi automation bị halt; nếu gauge = 1 mà không có alert nào được xử lý, kỹ sư biết ngay cần restart orchestrator thủ công. `closed_loop_blast_radius_remaining` cảnh báo sớm trước khi rate limit bị chạm — gauge về 0 nghĩa là orchestrator đang im lặng không phải vì không có alert mà vì đã dùng hết quota. `closed_loop_mutex_locked` giúp debug race condition: nếu một service liên tục LOCKED trong nhiều phút, runbook có thể bị treo. `closed_loop_verify_status` với giá trị in-progress (2) cho thấy orchestrator đang chờ Prometheus confirm — nếu trạng thái này kéo dài quá `verify_timeout_seconds`, verify đã timeout. Không có metric "vanity" như số lần poll hay số alert skipped — những con số đó không giúp tìm nguyên nhân gốc rễ nhanh hơn.

## 8. Decision validation policy (Stress 3 — LLM hallucination defense)

**Thiết kế**: trước khi gọi dry-run, `validate_runbook` kiểm tra tên runbook trả về từ decide engine có nằm trong `runbook_registry` (danh sách path được khai báo tường minh trong config) hay không. Nếu không có → log `DECISION_VALIDATION_FAILED` với đầy đủ `bad_runbook`, `alertname`, `raw_decision`, `action=escalate_no_auto_action`, rồi return ngay — không spawn subprocess, không thực thi gì.

Lý do cần whitelist tường minh: LLM có thể trả về tên runbook hợp lý về mặt ngôn ngữ nhưng không tồn tại trong hệ thống (`scale_down_database.sh`, `reboot_kernel.sh`). Nếu orchestrator tin tưởng tên đó và chạy `subprocess` với path không tồn tại, bash sẽ exit non-zero và action fail — nhưng failure đó sẽ increment circuit breaker counter, có thể mở circuit sau 3 lần hallucinate liên tiếp. Validation trước dry-run ngắt vòng lặp đó và giữ audit trail rõ ràng để human review.

## 2. Design Alternatives & Decision Matrix (So sánh & Các giải pháp thay thế)

Trong quá trình thiết kế hệ thống, tôi đã cân nhắc nhiều kiến trúc khác nhau và đưa ra quyết định dựa trên tính ổn định (Reliability) và độ trễ (Latency).

### 2.1. Kiến trúc nhận Cảnh báo: Push-based (Webhook) vs Pull-based (Polling)
- **Alternative (Push-based):** Sử dụng FastAPI/Flask để mở một Webhook Server, Alertmanager sẽ `POST` thẳng cảnh báo vào đó.
  - *Điểm mạnh:* Nhận cảnh báo theo thời gian thực (Real-time).
  - *Điểm yếu:* Dễ bị quá tải (DDoS) nếu có hàng ngàn cảnh báo cùng lúc (Thundering Herd). Nếu Orchestrator sập trong lúc Alertmanager đẩy cảnh báo, dữ liệu sẽ bị mất (Message loss).
- **Quyết định (Pull-based Polling):** Sử dụng vòng lặp `15s` gọi API lấy danh sách từ Alertmanager.
  - *Lý do:* Orchestrator làm chủ nhịp độ (Pacing). Nếu hệ thống sập và khởi động lại, nó vẫn kéo được toàn bộ trạng thái hiện tại từ Alertmanager, đảm bảo **không bao giờ mất tin nhắn**.

### 2.2. Cơ chế ra quyết định (Decide): AI/LLM vs Rule-based
- **Alternative (Rule-based):** Dùng Dictionary ánh xạ thẳng `HighLatency -> restart_service.sh`.
  - *Điểm mạnh:* Tính tất định 100%, độ trễ cực thấp.
  - *Điểm yếu:* Kém linh hoạt khi đối mặt với các lỗi không nằm trong dự tính (Unknown unknowns).
- **Quyết định (AI/LLM-based với Fallback):** Sử dụng AI (DeepSeek-V4-Pro) để suy luận kịch bản xử lý dựa trên Context của cảnh báo.
  - *Lý do:* Mang lại khả năng AIOps (Trí tuệ nhân tạo trong Vận hành hệ thống). AI có thể đọc metadata phong phú của Prometheus để xử lý. Các rủi ro (độ trễ, ảo giác lệnh `rm -rf`) đã được chặn lại hoàn toàn bằng 3 chốt an toàn: (1) Cung cấp danh sách Runbook cố định để chọn, (2) Temperature = 0.0, và (3) Cơ chế Rule-based Fallback khi độ tự tin (Confidence) < 0.6.

### 2.3. Khóa đồng bộ (Concurrency Control)
- **Alternative (Global Lock):** Khoá toàn bộ hệ thống mỗi khi chạy 1 kịch bản. 
  - *Điểm yếu:* Hiệu năng kém, nếu Frontend lỗi và Backend lỗi cùng lúc thì Backend phải chờ Frontend sửa xong mới tới lượt.
- **Quyết định (Per-Service Mutex Lock):** Khóa riêng biệt theo từng tên `service`.
  - *Lý do:* Hai cảnh báo trên cùng 1 service sẽ phải chờ nhau (tránh dậm chân), nhưng cảnh báo ở 2 service khác nhau sẽ được xử lý song song (Parallel execution).

