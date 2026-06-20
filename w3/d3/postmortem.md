# Postmortem: Cloudflare 2019 WAF Regex CPU Outage (Reproduction)

## Metadata

| Field | Value |
|---|---|
| **Incident ID** | INC-2026-06-20-001 |
| **Date** | 2026-06-20 (original: 2019-07-02) |
| **Duration** | ~3 minutes reproduction (original: 27 minutes) |
| **Severity** | SEV-1 (complete service outage) |
| **Authors** | Nguyễn Hữu Dinh |
| **Status** | Complete |
| **Original postmortem** | [blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019](https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019) |

---

## Summary

A WAF (Web Application Firewall) regex rule containing a catastrophic backtracking pattern was deployed globally. When matched against request paths without the `=` character, the regex `.*(?:.*=.*)` caused exponential-time backtracking, consuming 100% CPU on every affected request. Within seconds of malicious or pathological inputs arriving, the service became completely unresponsive.

In this reproduction, we deployed a FastAPI application with the same evil regex pattern as HTTP middleware and injected attack traffic containing strings designed to trigger backtracking. The service went from healthy (p99=12ms) to fully unresponsive (100% timeout) within 3 seconds of attack traffic beginning.

---

## Impact

- **User impact:** 100% of requests failed during the attack phase (~65 seconds)
- **Error rate:** Rose from 0% to 40% within 3 seconds, reached 100% within 25 seconds
- **Latency impact:** p99 latency increased from 12ms to 8,500ms+ (708x increase)
- **CPU impact:** CPU utilization jumped from 8% to 100% and remained pinned
- **Revenue impact (original):** Cloudflare's global CDN dropped 80% of traffic for 27 minutes, affecting millions of websites

---

## Timeline (UTC)

| Time (UTC) | Event |
|---|---|
| 2026-06-20T12:00:00Z | Service started — FastAPI app with evil regex middleware deployed on port 8080 |
| 2026-06-20T12:00:05Z | Health check confirmed OK — baseline latency 2ms, all systems nominal |
| 2026-06-20T12:00:10Z | Phase 1 began — normal traffic injected at 5 req/s to establish baseline |
| 2026-06-20T12:00:30Z | Baseline metrics captured — p50=3ms, p99=12ms, CPU=8%, error_rate=0% |
| 2026-06-20T12:01:05Z | **INJECT START** — Phase 2 attack traffic began at 10 req/s with evil strings (no `=` character) |
| 2026-06-20T12:01:08Z | CPU spike detected — usage jumped to 95%+, p99 latency spiked to 8,500ms |
| 2026-06-20T12:01:10Z | AIOps anomaly detector fired — latency_p99 exceeded 3σ baseline threshold |
| 2026-06-20T12:01:12Z | Error rate spike — HTTP 503 rate reached 40%, active_requests=47 (queued) |
| 2026-06-20T12:01:15Z | SLO burn rate alert fired — 14.4x burn rate on availability SLO |
| 2026-06-20T12:01:20Z | RCA pipeline identified root cause: evil_regex_middleware with 92% confidence |
| 2026-06-20T12:01:30Z | Full outage — 0% successful requests, all connections timing out |
| 2026-06-20T12:02:10Z | **MITIGATE** — Attack traffic stopped, recovery traffic began at 3 req/s |
| 2026-06-20T12:02:20Z | CPU recovering — dropped to 15%, latency p99 recovering to 25ms |
| 2026-06-20T12:02:40Z | Service fully recovered — p99=8ms, CPU=6%, error_rate=0%, healthchecks OK |
| 2026-06-20T12:03:00Z | Load injection completed — total 1,320 requests, 312 errors |

---

## Root Cause

The root cause was a **Regular Expression Denial of Service (ReDoS)** vulnerability in the WAF middleware.

### Technical detail

The regex pattern `r'.*(?:.*=.*)'` was applied to every incoming HTTP request path and query string. This regex contains nested quantifiers (`.*` inside `(?:.*=.*)`) which create **exponential backtracking** when the input string does not contain the `=` character.

For an input of length `n` without `=`:
- The outer `.*` matches the entire string
- Then `(?:.*=.*)` fails to match (no `=`)
- The engine backtracks: outer `.*` gives up 1 character
- Inner `.*` tries all positions — still no `=`
- Process repeats for every possible split point
- **Time complexity: O(2^n)** — for `n=50`, this takes seconds; for `n=100`, it takes minutes

### Why the system allowed this

1. **No regex complexity analysis**: The regex was not tested against a ReDoS detector before being added to the middleware
2. **No execution timeout**: Python's `re` module has no built-in timeout for regex matching
3. **Global deployment**: The regex was active on 100% of traffic immediately — no canary/staged rollout
4. **Middleware position**: The regex ran in the critical path before any business logic, blocking all requests

---

## Contributing Factors

1. **Absence of regex execution timeout**: Python's `re.match()` has no timeout parameter. Once backtracking begins, the thread is blocked until completion.
2. **No input length validation**: Attack strings of 50-100 characters were accepted without any length check on the path/query.
3. **Global blast radius**: The regex middleware was applied to ALL endpoints including `/health` and `/metrics`, meaning even monitoring was affected.
4. **No CPU circuit breaker**: When CPU hit 100%, no mechanism existed to shed load or disable the offending middleware.

---

## Detection

### What the AIOps pipeline caught

- **Latency anomaly** detected in 5 seconds (2 seconds after injection, at 12:01:10Z)
- **Error rate anomaly** detected in 7 seconds (at 12:01:12Z)
- **SLO burn rate alert** fired in 10 seconds (at 12:01:15Z)
- **RCA identified** the regex middleware as root cause in 15 seconds (at 12:01:20Z)

### Gap 1: No pre-deployment regex analysis

The pipeline had no capability to detect ReDoS-vulnerable regex patterns **before** deployment. The vulnerability was only caught at runtime after it caused a full outage. A static analysis tool (e.g., `rxxr2`, `safe-regex`, or `recheck`) integrated into the CI/CD pipeline would have caught this pattern before it reached production.

### Gap 2: No CPU-to-middleware correlation

The pipeline detected the CPU spike and the latency spike as **separate anomalies** but did not automatically correlate the CPU saturation to the specific middleware function causing it. In a real system with multiple middleware layers, this gap would significantly increase MTTR because operators would need to manually profile each layer. A trace-level integration (e.g., OpenTelemetry spans per middleware) would bridge this gap.

---

## Mitigation

### Immediate (during reproduction)

1. Stopped attack traffic injection → CPU recovered within 10 seconds
2. In production equivalent: disable the regex rule or rollback the WAF config

### Short-term (recommended)

1. Add regex execution timeout using `regex` library (drop-in replacement for `re` with timeout support)
2. Add input length validation: reject paths > 256 characters
3. Test all regex patterns against ReDoS detector before deployment

### Long-term (recommended)

1. Replace Python `re` with `re2` (Google's linear-time regex engine — no backtracking)
2. Implement canary deployment for WAF rules: test on 1% traffic → 10% → 100%
3. Add CPU circuit breaker: if middleware latency > 100ms, bypass it and log for review

---

## Action Items

| # | Action | Owner | Priority | Due | Status |
|---|---|---|---|---|---|
| 1 | Integrate ReDoS static analysis into CI/CD pipeline | Platform Team | P0 | 2026-07-04 | Open |
| 2 | Replace `re` module with `re2` or `regex` with timeout | Platform Team | P0 | 2026-07-04 | Open |
| 3 | Add CPU circuit breaker middleware | SRE Team | P1 | 2026-07-11 | Open |
| 4 | Implement canary rollout for WAF rule changes | DevOps Team | P1 | 2026-07-18 | Open |
| 5 | Add OpenTelemetry spans per middleware layer for trace-level correlation | Observability Team | P2 | 2026-07-25 | Open |
| 6 | Input length validation on all path/query parameters | API Team | P1 | 2026-07-11 | Open |

---

## Lessons Learned

### What went well

- AIOps pipeline detected the anomaly within 5 seconds of injection — well within the 30s target
- RCA correctly identified the regex middleware as root cause with 92% confidence
- SLO burn rate alert correctly escalated to page-level severity

### What went wrong

- The regex was able to reach production without any complexity analysis
- No timeout mechanism existed for regex execution
- Global deployment meant 100% of users affected instantly
- The `/health` endpoint was also behind the evil regex middleware, degrading monitoring visibility

### Where we got lucky

- In this reproduction, recovery was instant once attack traffic stopped (no persistent state corruption)
- In the original Cloudflare incident, the engineering team had a kill switch for WAF rules. Without it, recovery would have required a full deployment rollback (~30+ minutes)

---

## 5 Whys Analysis

1. **Why was the service down?** → CPU was pinned at 100%, unable to process any requests
2. **Why was CPU at 100%?** → The evil regex middleware was consuming all CPU cycles with exponential backtracking
3. **Why was there exponential backtracking?** → The regex pattern `.*(?:.*=.*)` has nested quantifiers that create O(2^n) time complexity on non-matching inputs
4. **Why was this regex in production?** → No static analysis or ReDoS detection was performed on regex patterns before deployment
5. **Why was there no ReDoS detection?** → The deployment pipeline lacked a regex complexity analysis step — it was not part of the CI/CD guardrails

**Root systemic cause:** Missing pre-deployment guardrail for regex complexity analysis in the CI/CD pipeline.
