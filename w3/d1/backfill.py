import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime

buckets = defaultdict(lambda: {"total": 0, "fail": 0})
for line in Path("data/access_log.jsonl").open():
    ev = json.loads(line)
    ts = datetime.fromisoformat(ev["ts"])
    m = ts.replace(second=0, microsecond=0)
    buckets[m]["total"] += 1
    if ev["status"] >= 500 or ev["status"] == 429:
        buckets[m]["fail"] += 1

out = Path("prometheus_textfile/access_metrics_timeseries.prom")
with out.open("w") as f:
    f.write("# HELP http_requests_total Total requests\n")
    f.write("# TYPE http_requests_total counter\n")
    cumulative_total = 0
    cumulative_fail = 0
    for m in sorted(buckets):
        b = buckets[m]
        cumulative_total += b["total"]
        cumulative_fail += b["fail"]
        # convert datetime to seconds since epoch
        ts_sec = m.timestamp()
        f.write(f'http_requests_total{{service="api",status="all"}} {cumulative_total} {int(ts_sec)}\n')
        f.write(f'http_requests_total{{service="api",status="fail"}} {cumulative_fail} {int(ts_sec)}\n')
    # EOF must exist
    f.write("# EOF\n")
print(f"Wrote {out}")
