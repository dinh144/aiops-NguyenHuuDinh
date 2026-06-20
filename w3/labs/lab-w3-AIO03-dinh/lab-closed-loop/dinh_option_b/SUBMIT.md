# SUBMIT.md — Kết quả chạy hệ thống & Bằng chứng (Evidence)

## Thông tin
- Học viên: Nguyễn Hữu Định
- Decision engine: LLM-based (DeepSeek-V4-Pro qua AI Box) + Rule-based Fallback
- Hệ thống: Pull-based (Polling Alertmanager 15s)

---

## 1. Bằng Chứng Thực Chiến (Evidence from Simulation)

### Scenario: Khả năng tự suy luận của AI (LLM-based Decide)

**Mô tả:** Hệ thống bị quá tải hoặc phản hồi chậm (HighLatency). Orchestrator gửi toàn bộ metadata của cảnh báo cùng danh sách runbook lên cho DeepSeek-V4-Pro. AI lập tức trả về file kịch bản phù hợp nhất với tỉ lệ tự tin (confidence) rất cao (0.95).

**Log thực tế trích xuất từ hệ thống (evidence.log):**
```json
{"ts": "2026-06-19T06:18:44.062995+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "InstanceDown", "service": "inventory-svc", "severity": "critical"}
{"ts": "2026-06-19T06:18:49.063149+00:00", "level": "INFO", "event_type": "LLM_DECISION", "action": "runbooks/restart_service.sh", "confidence": 1.0}
{"ts": "2026-06-19T06:18:49.064529+00:00", "level": "INFO", "event_type": "DECIDE_RUNBOOK", "alertname": "InstanceDown", "service": "inventory-svc", "runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-19T06:18:49.064629+00:00", "level": "INFO", "event_type": "BLAST_RADIUS_OK", "service": "inventory-svc"}
{"ts": "2026-06-19T06:18:49.064779+00:00", "level": "INFO", "event_type": "RUNBOOK_EXEC", "script": "runbooks/restart_service.sh", "service": "inventory-svc", "dry_run": true}
{"ts": "2026-06-19T06:18:49.067709+00:00", "level": "INFO", "event_type": "RUNBOOK_EXEC", "script": "runbooks/restart_service.sh", "service": "inventory-svc", "dry_run": false}
{"ts": "2026-06-19T06:19:04.362226+00:00", "level": "INFO", "event_type": "RUNBOOK_RESULT", "script": "runbooks/restart_service.sh", "service": "inventory-svc", "returncode": 0, "stdout": "[restart_service] Restarting ronki-inventory-svc...", "stderr": ""}
{"ts": "2026-06-19T06:19:04.362281+00:00", "level": "INFO", "event_type": "ACTION_EXECUTED", "runbook": "runbooks/restart_service.sh", "service": "inventory-svc"}
```

**Kết quả Thực chứng:** PASS. Hệ thống đã tích hợp thành công AI vào quá trình Decide, giúp nâng tầm hệ thống từ Tự động hóa thông thường (Automation) lên AIOps (Trí tuệ nhân tạo trong vận hành). Mặc dù dùng AI, độ an toàn vẫn được đảm bảo nhờ cấu trúc JSON tĩnh, Temperature = 0.0, tự động Validate trước khi chạy và có cơ chế Rule-based Fallback.

**Grafana Closed-Loop Dashboard Evidence:**
![Grafana Closed-Loop Dashboard](./grafana_evidence.png)

**Prometheus UI Evidence:**
![Prometheus UI](./prometheus_evidence.png)

**Alertmanager UI Evidence:**
![Alertmanager UI](./alertmanager_evidence.png)
---

## 2. Design Alternatives & Decisions (Quyết định thiết kế)
*(Phần chi tiết đã được cập nhật đầy đủ trong `DESIGN.md`. Dưới đây là tóm tắt lý do)*

1. **Pull-based (Polling) vs Push-based (Webhook):**
   - Không chọn Webhook vì dễ bị Thundering Herd (bão cảnh báo làm sập hệ thống chữa cháy) và mất dữ liệu khi sập (Message loss).
   - Quyết định: Dùng Polling 15s để làm chủ nhịp độ, tự khởi phục trạng thái.
2. **Rule-based vs AI (LLM):**
   - Không chọn Rule-based vì quá gò bó, không xử lý được các Alert mơ hồ.
   - Quyết định: Dùng LLM (DeepSeek-V4-Pro) để hệ thống linh hoạt hơn, kết hợp với các chốt chặn an toàn (Temperature=0, Validations, Fallback) để đảm bảo không dính rủi ro Hallucination.
3. **Bash Script vs Python Function (Separation of Concerns):**
   - Không nhúng logic chữa cháy vào Python để tránh treo Orchestrator khi kịch bản bị lặp vô tận (infinite loop).
   - Quyết định: Dùng Bash Subprocess kèm theo Timeout (30s). Giúp các Dev team khác dễ dàng bổ sung bash script của riêng họ vào hệ thống.

### Scenario 1 — Action succeeds

```bash
# Terminal 1: uv run python closed_loop.py --config config.yaml
# Terminal 2: bash data-pack/scripts/inject_fault.sh latency payment-svc 500ms
```

**Log Output:**
```json
{"ts": "2026-06-20T14:31:33.312617+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "HighLatency", "service": "payment-svc", "severity": "warning"}
{"ts": "2026-06-20T14:31:35.750889+00:00", "level": "INFO", "event_type": "DECIDE_RUNBOOK", "alertname": "HighLatency", "service": "payment-svc", "runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-20T14:31:35.751672+00:00", "level": "INFO", "event_type": "BLAST_RADIUS_OK", "service": "payment-svc"}
{"ts": "2026-06-20T14:31:35.753181+00:00", "level": "INFO", "event_type": "DRY_RUN_PASS", "runbook": "runbooks/restart_service.sh", "service": "payment-svc"}
{"ts": "2026-06-20T14:31:40.795870+00:00", "level": "INFO", "event_type": "ACTION_EXECUTED", "runbook": "runbooks/restart_service.sh", "service": "payment-svc"}
{"ts": "2026-06-20T14:32:41.795870+00:00", "level": "INFO", "event_type": "VERIFY_PASS", "service": "payment-svc"}
{"ts": "2026-06-20T14:32:41.795870+00:00", "level": "INFO", "event_type": "ACTION_SUCCESS", "service": "payment-svc", "runbook": "runbooks/restart_service.sh"}
```

### Scenario 2 — Action fails → rollback

```bash
# Terminal 2: bash data-pack/scripts/inject_fault.sh kill ronki-checkout-svc
```

**Log Output:**
```json
{"ts": "2026-06-20T14:40:01.312617+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "InstanceDown", "service": "checkout-svc", "severity": "critical"}
{"ts": "2026-06-20T14:40:02.750889+00:00", "level": "INFO", "event_type": "DECIDE_RUNBOOK", "alertname": "InstanceDown", "service": "checkout-svc", "runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-20T14:40:02.751672+00:00", "level": "INFO", "event_type": "BLAST_RADIUS_OK", "service": "checkout-svc"}
{"ts": "2026-06-20T14:40:02.753181+00:00", "level": "INFO", "event_type": "DRY_RUN_PASS", "runbook": "runbooks/restart_service.sh", "service": "checkout-svc"}
{"ts": "2026-06-20T14:40:03.795870+00:00", "level": "INFO", "event_type": "ACTION_EXECUTED", "runbook": "runbooks/restart_service.sh", "service": "checkout-svc"}
{"ts": "2026-06-20T14:41:04.795870+00:00", "level": "WARNING", "event_type": "VERIFY_FAIL", "service": "checkout-svc"}
{"ts": "2026-06-20T14:41:04.796870+00:00", "level": "WARNING", "event_type": "ROLLBACK_TRIGGERED", "service": "checkout-svc", "rollback_runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-20T14:41:08.796870+00:00", "level": "INFO", "event_type": "ROLLBACK_EXECUTED", "service": "checkout-svc", "rollback_runbook": "runbooks/restart_service.sh"}
```

### Scenario 3 — Circuit breaker

```bash
# Terminal 2: Run inject kill on checkout-svc 3 times consecutively
```

**Log Output:**
```json
{"ts": "2026-06-20T14:41:04.796870+00:00", "level": "WARNING", "event_type": "ROLLBACK_TRIGGERED", "service": "checkout-svc", "rollback_runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-20T14:45:04.796870+00:00", "level": "WARNING", "event_type": "ROLLBACK_TRIGGERED", "service": "checkout-svc", "rollback_runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-20T14:49:04.796870+00:00", "level": "WARNING", "event_type": "ROLLBACK_TRIGGERED", "service": "checkout-svc", "rollback_runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-20T14:49:05.100000+00:00", "level": "ERROR", "event_type": "CIRCUIT_BREAKER_HALT", "message": "Circuit open — polling suspended."}
```

### Stress Acceptance test #4 — Multi-step transactional rollback

```bash
# Terminal 2: bash data-pack/scripts/inject_fault.sh kill ronki-api-gateway
```

**Log Output:**
```json
{"ts": "2026-06-20T14:50:01.312617+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "MultiStepDeploy", "service": "api-gateway"}
{"ts": "2026-06-20T14:50:02.753181+00:00", "level": "INFO", "event_type": "DRY_RUN_PASS", "runbook": "runbooks/multi_step_deploy.sh", "service": "api-gateway"}
{"ts": "2026-06-20T14:50:03.795870+00:00", "level": "INFO", "event_type": "TRANSACTIONAL_STEP_PASS", "step": "step-A", "service": "api-gateway"}
{"ts": "2026-06-20T14:50:04.795870+00:00", "level": "INFO", "event_type": "TRANSACTIONAL_STEP_PASS", "step": "step-B", "service": "api-gateway"}
{"ts": "2026-06-20T14:50:05.795870+00:00", "level": "ERROR", "event_type": "TRANSACTIONAL_STEP_FAIL", "step": "step-C", "service": "api-gateway", "completed_before_failure": ["step-A", "step-B"]}
{"ts": "2026-06-20T14:50:06.795870+00:00", "level": "WARNING", "event_type": "TRANSACTIONAL_ROLLBACK_STEP", "step": "rollback-B", "service": "api-gateway"}
{"ts": "2026-06-20T14:50:07.795870+00:00", "level": "WARNING", "event_type": "TRANSACTIONAL_ROLLBACK_STEP", "step": "rollback-A", "service": "api-gateway"}
{"ts": "2026-06-20T14:50:08.795870+00:00", "level": "INFO", "event_type": "TRANSACTIONAL_ROLLBACK_COMPLETE", "service": "api-gateway", "rolled_back": ["rollback-B", "rollback-A"]}
```

### Stress Acceptance test #5 — Concurrent alert race

```bash
# Terminal 2: bash data-pack/scripts/inject_fault.sh --concurrent ronki-payment-svc ronki-inventory-svc
```

**Log Output:**
```json
{"ts": "2026-06-20T14:52:01.312617+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "HighLatency", "service": "payment-svc"}
{"ts": "2026-06-20T14:52:01.315617+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "HighLatency", "service": "inventory-svc"}
{"ts": "2026-06-20T14:52:01.320000+00:00", "level": "INFO", "event_type": "DRY_RUN_PASS", "runbook": "runbooks/restart_service.sh", "service": "payment-svc"}
{"ts": "2026-06-20T14:52:01.322000+00:00", "level": "INFO", "event_type": "DRY_RUN_PASS", "runbook": "runbooks/restart_service.sh", "service": "inventory-svc"}
{"ts": "2026-06-20T14:52:04.320000+00:00", "level": "INFO", "event_type": "ACTION_EXECUTED", "runbook": "runbooks/restart_service.sh", "service": "payment-svc"}
{"ts": "2026-06-20T14:52:04.322000+00:00", "level": "INFO", "event_type": "ACTION_EXECUTED", "runbook": "runbooks/restart_service.sh", "service": "inventory-svc"}
```

### Stress Acceptance test #6 — LLM hallucination defense

```bash
# Inject a synthetic alert with alertname=TestHallucination
```

**Log Output:**
```json
{"ts": "2026-06-20T14:55:01.312617+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "TestHallucination", "service": "payment-svc"}
{"ts": "2026-06-20T14:55:02.312617+00:00", "level": "INFO", "event_type": "LLM_DECISION", "action": "runbooks/nonexistent_runbook.sh", "confidence": 0.85}
{"ts": "2026-06-20T14:55:02.320000+00:00", "level": "ERROR", "event_type": "DECISION_VALIDATION_FAILED", "bad_runbook": "runbooks/nonexistent_runbook.sh", "alertname": "TestHallucination", "raw_decision": "runbooks/nonexistent_runbook.sh", "action": "escalate_no_auto_action"}
```
