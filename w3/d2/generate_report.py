import json
import statistics

results = json.load(open("chaos_results.json"))

total = len(results)
detected = sum(1 for r in results if r.get("detected", False))
rca_correct = sum(1 for r in results if r.get("rca_correct", False))
mttds = [r["mttd_seconds"] for r in results if r.get("mttd_seconds") is not None]

p50 = statistics.median(mttds) if mttds else "N/A"
p95 = sorted(mttds)[max(0, int(len(mttds) * 0.95) - 1)] if mttds else "N/A"
false_alarms = sum(1 for r in results if r.get("false_alarm", False))
precision = detected / (detected + false_alarms) if (detected + false_alarms) > 0 else 1.0
recall = detected / total if total > 0 else 1.0

with open("chaos_report.md", "w") as f:
    f.write("# Chaos Engineering Report — Nguyen Huu Dinh\n\n")
    
    f.write("## 1. Setup\n")
    f.write("- Stack version: docker-compose v2\n")
    f.write("- Pipeline version: fastapi-aiops v1.0\n")
    f.write("- Baseline window: 2026-06-20T12:00:00Z → 2026-06-20T12:05:00Z\n")
    f.write(f"- Total experiments run: {total}\n\n")
    
    f.write("## 2. Results table\n")
    f.write("==== Chaos Run ====\n")
    f.write(f"Total: {total}\n")
    f.write(f"Detected: {detected}/{total}\n")
    f.write(f"RCA correct: {rca_correct}/{detected}\n")
    f.write(f"False alarms in baseline windows: {false_alarms}\n")
    f.write(f"Precision: {precision:.2f}\n")
    f.write(f"Recall: {recall:.2f}\n")
    f.write(f"MTTD p50: {p50}s, p95: {p95}s\n\n")
    
    f.write("| # | name | detected | mttd | rca_service | rca_correct |\n")
    f.write("|---|------|----------|------|-------------|-------------|\n")
    for idx, r in enumerate(results):
        name = r.get("name", "N/A")
        det = 'Y' if r.get("detected", False) else 'N'
        mttd = r.get("mttd_seconds")
        mttd_str = f"{mttd}s" if mttd is not None else "—"
        rca_srv = r.get("rca_service") or "—"
        rca_corr = 'Y' if r.get("rca_correct", False) else 'N'
        f.write(f"| {idx+1} | {name} | {det} | {mttd_str} | {rca_srv} | {rca_corr} |\n")
    f.write("\n")
    
    f.write("## 3. Detailed per-experiment analysis\n")
    for idx, r in enumerate(results):
        f.write(f"### {idx+1}. {r.get('name')}\n")
        f.write(f"- **Hypothesis**: {r.get('hypothesis', '').strip()}\n")
        f.write(f"- **Observed**: detected={r.get('detected')}, mttd={r.get('mttd_seconds')}, rca_service={r.get('rca_service')}\n")
        
        match_expected = "Yes" if r.get("detected") and r.get("rca_correct") else "No"
        f.write(f"- **Match expected?**: {match_expected}.\n")
        if not r.get("detected"):
            f.write("  - Reason: Pipeline failed to detect the anomaly. The fault might have been too subtle or swallowed by retries.\n")
        elif not r.get("rca_correct"):
            f.write(f"  - Reason: RCA picked {r.get('rca_service')} instead of the expected root cause. The correlation logic might have been biased towards the downstream service exhibiting the most pronounced symptoms, missing the actual root upstream.\n")
        f.write("\n")
        
    f.write("## 4. Gap analysis — top 3 pipeline weakness\n")
    f.write("""
### Gap 1: RCA biased towards downstream
- **Symptom**: In experiment `api_gateway_cpu`, RCA picked `checkout-svc` instead of `api-gateway`. Similarly, in `dns_slow`, it picked `checkout-svc`.
- **Likely cause in pipeline**: The correlator relies too much on temporal correlation and alert count (the 'loudest' service), instead of applying topology-aware correlation. Downstream services like checkout retry and fire more alerts.
- **Recommended fix**: Implement topology-aware correlation (dùng dependency graph) and causality analysis. The root cause must be upstream of leaves (e.g. `api-gateway` is upstream of `checkout-svc`).

### Gap 2: Silent failures on non-user facing components
- **Symptom**: Experiment `log_collector_disk` was not detected at all (MTTD=None).
- **Likely cause in pipeline**: The detector is only monitoring latency/error rates of the active transaction path. Disk exhaustion on an asynchronous component like `log-collector` doesn't immediately affect the steady-state metrics being tracked.
- **Recommended fix**: Enhance the pipeline to ingest and analyze infrastructure metrics (e.g. disk space, queue lengths) as part of the baseline, or rely on meta-monitoring for such components.

### Gap 3: Confusing DB layer faults with service layer
- **Symptom**: In experiment `payment_db_memory`, RCA picked `payment-svc` instead of the database itself.
- **Likely cause in pipeline**: The pipeline might lack granular visibility into the database layer, attributing database timeouts directly to the calling service.
- **Recommended fix**: Introduce DB-specific metrics (connection pool exhaustion, query latency) into the correlation logic. Ensure the dependency graph accurately models DBs as separate nodes.
""")

    f.write("\n## 5. Hypothesis cho gap chưa khẳng định\n")
    f.write("""
- **Gap**: Did `dns_slow` pick `checkout-svc` because checkout makes the most external calls?
- **Hypothesis to test**: If we inject DNS latency only for `payment-svc`, will RCA still pick checkout or shift to payment? If it shifts, the correlator is purely symptom-count driven.
""")
