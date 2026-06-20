# Lab B — Observability + AIOps Stack Redesign

**Author:** NguyenHuuDinh
**Target:** 40% Cost Reduction & 30% MTTR Reduction.

### How to Read This Submission

1. **`architecture-target.mmd`**: Start here to see the high-level OTel Gateway + Grafana Cloud target state. You can render this using any standard Mermaid viewer.
2. **`cost-model.md`**: Shows how we crush the 40% reduction goal (achieving an ~80.5% reduction) by dropping Splunk and utilizing OTel tail-based sampling.
3. **`adr/`**: Read the two ADRs outlining our pivot to OpenTelemetry and Grafana Loki.
4. **`components.md` & `migration-plan.md`**: Shows component defenses and the 8-week safe cut-over strategy.
5. **`risks.md` & `FINDINGS.md`**: Outlines the operational risks and required reflections (including the POC plan).

### Bonus Content Included:
* `capacity-model.md` (Task B)
* `vendor-exit-analysis.md` (Task C)
* `skills-gap.md` (Task D)
* `disaster-recovery.md` (Task E)
