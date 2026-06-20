import json
results = json.load(open("chaos_results.json"))
false_alarms = sum(1 for r in results if r.get("false_alarm", False))
print(f"False alarms: {false_alarms}")
