# Optional Task C: Vendor Exit-Clause Analysis

To prevent future lock-in (Pain Point 10), new SaaS contracts and renewals must contain specific legal exit clauses.

**1. Splunk Cloud (Logs)**
* **Exit Window:** Customer retains the right to a 60-day "Transition Period" post-termination.
* **Data Export Rights:** During the Transition Period, Customer may bulk-export historical indexed data to an AWS S3 bucket owned by Customer, with no daily throttling limit (overriding the standard 100GB/day cap).
* **Source Data Ownership:** Explicitly state that all parsed logs and metadata remain the intellectual property of the Customer.

**2. Datadog (Metrics & APM)**
* **Contract Length:** Revert to month-to-month billing. If annual is negotiated for a discount, include a "Convenience Exit" clause allowing termination with 30 days notice subject to a max 1-month penalty.
* **API Rate Limits:** Upon notice of non-renewal, Datadog must lift standard API rate limits for dashboard and monitor JSON definitions to allow automated Terraform-based extraction of configurations.

**3. PagerDuty (Incident Routing)**
* **Integration History:** Vendor must provide a one-time structured database dump (JSON/CSV) of incident history, user schedules, and routing rules within 7 days of request, without requiring a prolonged support ticket escalation.
