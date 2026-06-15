import json
from pathlib import Path
from collections import defaultdict

counts = defaultdict(lambda: {"total": 0, "4xx": 0})
for line in Path("data/access_log.jsonl").open():
    ev = json.loads(line)
    path = ev["path"]
    status = ev["status"]
    counts[path]["total"] += 1
    if 400 <= status < 500 and status != 429:
        counts[path]["4xx"] += 1

for path, data in counts.items():
    rate = data["4xx"] / data["total"]
    if rate > 0.05:
        print(f"{path}: {rate*100:.2f}% (4xx: {data['4xx']}, total: {data['total']})")
