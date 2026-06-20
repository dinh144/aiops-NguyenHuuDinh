# Optional Task D: Skills-Gap & Transition Plan

Transitioning from vendor UIs (Datadog/Splunk) to an OSS-based stack requires active upskilling to prevent MTTR spikes during incidents (Pain Point 8).

| Role | Current Skill | Target Skill | Upskilling Strategy | Cost / Timeline |
|---|---|---|---|---|
| **Platform Engineer** | Datadog Agent Config | OpenTelemetry Collector (YAML, Processors, Tail-sampling) | 2-day OTel workshop. Pair-programming during Week 1-3 rollout. | ~20 hrs/engineer. Done by Week 3. |
| **On-Call SWE** | Splunk SPL | Grafana LogQL | Provide a "Splunk SPL to LogQL" cheat sheet. Enforce using LogQL in staging. | ~4 hrs/engineer. Ongoing. |
| **On-Call SWE** | Datadog Query | PromQL | "Intro to PromQL" 1-hour session. Migrate 5 favorite personal dashboards as homework. | ~4 hrs/engineer. Done by Week 4. |
| **SRE / Lead** | PagerDuty UI | Grafana Alerting & OnCall | Map current PD schedules. Shadow alerts in Slack to build familiarity. | ~10 hrs/engineer. Done by Week 5. |

**Expected Outcome:** 
By standardizing on a single query environment (Grafana UI) with PromQL/LogQL, the onboarding time for new engineers drops from 2-3 weeks (shadowing 4 different tools) to under 1 week.
