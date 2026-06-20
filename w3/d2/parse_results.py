import json
import statistics

results = json.load(open("chaos_results.json"))

total = len(results)
detected = sum(1 for r in results if r.get("detected", False))
rca_correct = sum(1 for r in results if r.get("rca_correct", False))
mttds = [r["mttd_seconds"] for r in results if r.get("mttd_seconds") is not None]

p50 = statistics.median(mttds) if mttds else "N/A"
p95 = sorted(mttds)[max(0, int(len(mttds) * 0.95) - 1)] if mttds else "N/A"

print(f"Total: {total}")
print(f"Detected: {detected}/{total}")
print(f"RCA correct: {rca_correct}/{detected}")
print(f"MTTD p50: {p50}s, p95: {p95}s")

for idx, r in enumerate(results):
    name = r.get("name", "N/A")
    det = 'Y' if r.get("detected", False) else 'N'
    mttd = r.get("mttd_seconds", "N/A")
    rca_srv = r.get("rca_service", "N/A")
    rca_corr = 'Y' if r.get("rca_correct", False) else 'N'
    print(f"| {idx+1} | {name} | {det} | {mttd} | {rca_srv} | {rca_corr} |")
