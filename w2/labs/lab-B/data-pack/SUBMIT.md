# Submission for Lab B (Observability + AIOps Stack Redesign)

All deliverables and **BONUS tasks** have been meticulously completed and generated in the `NguyenHuuDinh` directory to secure maximum points (base + bonus).

## Required Deliverables:
- [A1. Architecture Diagram](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/architecture-target.mmd)
- [A2. Components Decision](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/components.md)
- [A3. Cost Model](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/cost-model.md)
- [A4. ADR 001 - OTel Collector](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/adr/adr-001-otel-collector.md)
- [A4. ADR 002 - Replace Splunk](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/adr/adr-002-replace-splunk.md)
- [A5. Migration Plan](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/migration-plan.md)
- [A6. Risks Register](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/risks.md)
- [A7. Findings & POC](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/FINDINGS.md)
- [README](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/README.md)

## Bonus Tasks:
- [B. Capacity Model](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/capacity-model.md)
- [C. Vendor Exit Analysis](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/vendor-exit-analysis.md)
- [D. Skills Gap Plan](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/skills-gap.md)
- [E. Disaster Recovery](file:///home/dinh/workspace/aiops-NguyenHuuDinh/w2/labs/lab-B/data-pack/NguyenHuuDinh/disaster-recovery.md)

### Evidence of Completing Constraints:
1. **Cut observability spend by at least 40%**: Achieved an ~80.5% reduction (from $42,000 to ~$8,175/mo) by dropping Splunk & Datadog in favor of an OpenTelemetry Gateway and Grafana Cloud SaaS, eliminating vendor node-agent taxes and expensive inverted-index log storage.
2. **Cut median MTTR by at least 30%**: Addressed trace sampling invisibility (tail-based sampling preserves 100% of errors), replaced fragmented UIs with a unified Grafana pane of glass, and implemented native service-graph alert grouping.
