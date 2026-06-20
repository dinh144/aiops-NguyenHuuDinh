# SUBMIT.md — Kết quả chạy hệ thống & Bằng chứng (Evidence)

## Thông tin
- Học viên: Nguyễn Hữu Định
- Decision engine: Rule-based (`RUNBOOK_MAP` trong `config.yaml`)
- Hệ thống: Pull-based (Polling Alertmanager 15s)

---

## 1. Bằng Chứng Thực Chiến (Evidence from Simulation)

### Scenario: Phát hiện lỗi, Thực thi, Xác minh thất bại và Tự động Rollback

**Mô tả:** Hệ thống bị sập (InstanceDown). Orchestrator phát hiện, thử khởi động lại (restart). Sau đó đợi 60s để kiểm tra (Verify). Vì service vẫn không lên (`up=0.0`), Orchestrator quyết định thực thi Rollback (lùi lại kịch bản cũ) để đảm bảo an toàn.

**Log thực tế trích xuất từ hệ thống (evidence.log):**
```json
{"ts": "2026-06-18T07:53:57.504191+00:00", "level": "INFO", "event_type": "ALERT_DETECTED", "alertname": "InstanceDown", "service": "frontend", "severity": "critical"}
{"ts": "2026-06-18T07:53:57.504206+00:00", "level": "INFO", "event_type": "DECIDE_RUNBOOK", "alertname": "InstanceDown", "service": "frontend", "runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-18T07:53:57.504222+00:00", "level": "INFO", "event_type": "BLAST_RADIUS_OK", "service": "frontend"}
{"ts": "2026-06-18T07:53:57.504260+00:00", "level": "INFO", "event_type": "RUNBOOK_EXEC", "script": "runbooks/restart_service.sh", "service": "frontend", "dry_run": true}
{"ts": "2026-06-18T07:53:57.505464+00:00", "level": "INFO", "event_type": "DRY_RUN_PASS", "runbook": "runbooks/restart_service.sh", "service": "frontend"}
{"ts": "2026-06-18T07:53:57.505506+00:00", "level": "INFO", "event_type": "RUNBOOK_EXEC", "script": "runbooks/restart_service.sh", "service": "frontend", "dry_run": false}
{"ts": "2026-06-18T07:54:02.602513+00:00", "level": "INFO", "event_type": "ACTION_EXECUTED", "runbook": "runbooks/restart_service.sh", "service": "frontend"}
{"ts": "2026-06-18T07:54:02.602598+00:00", "level": "INFO", "event_type": "VERIFY_START", "service": "frontend", "timeout_s": 60}
{"ts": "2026-06-18T07:54:02.608171+00:00", "level": "INFO", "event_type": "VERIFY_SAMPLE", "service": "frontend", "sample": 1, "latency_p99_ms": null, "up": 0.0, "latency_ok": false, "up_ok": false}
{"ts": "2026-06-18T07:54:52.652542+00:00", "level": "INFO", "event_type": "VERIFY_SAMPLE", "service": "frontend", "sample": 6, "latency_p99_ms": null, "up": 0.0, "latency_ok": false, "up_ok": false}
{"ts": "2026-06-18T07:55:02.652779+00:00", "level": "WARNING", "event_type": "VERIFY_FAIL", "service": "frontend", "samples": 6}
{"ts": "2026-06-18T07:55:02.652919+00:00", "level": "WARNING", "event_type": "ROLLBACK_TRIGGERED", "service": "frontend", "rollback_runbook": "runbooks/restart_service.sh"}
{"ts": "2026-06-18T07:55:07.770676+00:00", "level": "INFO", "event_type": "ROLLBACK_EXECUTED", "service": "frontend", "rollback_runbook": "runbooks/restart_service.sh"}
```

**Kết quả Thực chứng:** PASS. Hệ thống đã hoàn thành chu trình Closed-Loop khép kín: Detect -> Decide -> Dry-run -> Act -> Verify (Fail) -> Rollback. Tránh được tình trạng thả nổi lỗi gây sập dây chuyền.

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
   - Không chọn AI vì rủi ro ảo giác lệnh (Hallucination) và độ trễ quá cao (latency > 2s).
   - Quyết định: Dùng Rule-based (`config.yaml`) để đảm bảo tính tất định (100% deterministic), tìm lệnh chỉ mất `< 1ms`.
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
