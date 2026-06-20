# Optional Task E: Multi-Region & Disaster Recovery

Today, the stack is single-region. Observability must survive an application region outage to accurately report the failure.

**Target DR Posture:**

1. **OTel DaemonSets (Edge/Node level)**
   * **RTO:** 0 mins (active/active).
   * **RPO:** < 1 min.
   * **Mechanism:** Buffers telemetry locally in memory/disk. If the gateway tier goes down, the daemonset retries up to its buffer limit.

2. **OTel Gateway Tier (Cluster level)**
   * **RTO:** < 2 mins.
   * **Mechanism:** Deployed across 3 Availability Zones (AZs). If one AZ drops, Kubernetes HPA scales up remaining instances.

3. **Grafana Cloud Backend (SaaS level)**
   * **RPO:** 0 mins.
   * **Mechanism:** Grafana Mimir and Loki natively replicate data across 3 AZs before acknowledging writes. Grafana Cloud manages regional failovers automatically. If AWS US-East-1 fails completely, Grafana Cloud runs in a geographically isolated control plane.

4. **PagerDuty / Grafana OnCall**
   * **RTO:** 0 mins.
   * **Mechanism:** OnCall is hosted decoupled from our application cluster. Paging relies on cellular networks (SMS/Push), bypassing our regional infra entirely.
