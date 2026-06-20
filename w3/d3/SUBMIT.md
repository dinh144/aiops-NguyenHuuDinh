# W3-D3 Submission — Nguyễn Hữu Dinh

## Outage chosen
- ID: 3
- Name: Cloudflare 2019 WAF Regex CPU Outage
- Why this one: I am fascinated by how a single line of misconfigured regex can cause a catastrophic global outage by instantly pinning CPUs to 100%. It perfectly highlights the limitations of reactive threshold-based alerting when a system degrades too quickly.
- Failure mode: regex

## 3 thứ tôi học từ outage này
1. **Pre-deployment guardrails are as important as runtime monitoring.** No matter how fast an AIOps pipeline is (e.g., detecting anomalies in 5 seconds), it cannot prevent a ReDoS attack from bringing down a service. We need static analysis (like `recheck` or `safe-regex`) in the CI/CD pipeline to block catastrophic backtracking patterns.
2. **Middleware ordering and blast radius.** Placing the WAF regex evaluation before business logic meant that even health check endpoints and metrics were blocked when the CPU was exhausted. A single bad rule immediately affected 100% of the traffic.
3. **The need for trace-to-metric correlation.** While our pipeline correctly identified a CPU spike and latency anomaly, correlating the CPU saturation to the exact middleware function requires proper distributed tracing spans. Otherwise, operators still have to manually profile to find the offending code.

## 1 thứ pipeline của tôi sẽ vẫn miss nếu outage này xảy ra real
- Pattern: Application-level CPU saturation without infrastructure-level exhaustion (e.g., specific threads deadlocked/spinning while overall CPU looks okay).
- Why miss: The pipeline relies heavily on aggregate CPU utilization and overall latency. If the regex issue only blocks a subset of threads while others serve traffic normally, the anomaly might blend into the background noise, evading the 3σ and IF detectors until it escalates to a full outage.
- Mitigation idea: Integrate continuous profiling (e.g., using Pyroscope) with the AIOps platform to automatically extract real-time flame graphs and attach them to the alert, showing exactly which functions are burning CPU at the thread level.

## 1 quyết định trong ADR mà tôi không hoàn toàn chắc
I am not completely confident about relying on the **Majority-vote ensemble (2 out of 3 detectors)**. While it reduces false positives, there's a risk of missing true but subtle anomalies if the LSTM autoencoder and IF models have drifted, leaving only the 3σ detector to catch them. If the voting threshold is too strict, we might increase our MTTD or false negative rate during critical degradation periods.

## Cost model verdict cho stack của tôi
- ROI: 3.60
- Payback: 1.2 tháng
- Verdict: worth_it
