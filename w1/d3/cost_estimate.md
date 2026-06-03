# W1-D3 Cost Estimate

| Tier | Services | Logs/day | Metrics/sec | Build total | Datadog total | Recommendation |
|---|---:|---:|---:|---:|---:|---|
| Small | 10 | 50 GB | 100,000 | $1,038 | $1,510 | Buy: Datadog gets value faster and avoids platform ops burden. |
| Medium | 100 | 500 GB | 1,000,000 | $9,582 | $15,100 | Hybrid: start SaaS, migrate high-volume logs to Loki/S3. |
| Large | 1000 | 5000 GB | 10,000,000 | $95,816 | $151,000 | Hybrid: start SaaS, migrate high-volume logs to Loki/S3. |

## Build Cost Breakdown

| Tier | Hot logs | Warm logs | Cold archive | Metrics | Kafka | Processing | UI | Network |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Small | $63 | $63 | $35 | $477 | $150 | $120 | $100 | $30 |
| Medium | $630 | $632 | $350 | $4,769 | $1,200 | $900 | $800 | $300 |
| Large | $6,300 | $6,325 | $3,498 | $47,693 | $12,000 | $9,000 | $8,000 | $3,000 |
