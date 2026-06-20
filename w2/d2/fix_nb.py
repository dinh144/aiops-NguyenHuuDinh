import json
import re

with open("assignment.ipynb", "r") as f:
    text = f.read()

# Fix the invalid JSON from original notebook
text = text.replace('"            \\n    "            if diffs:\\n",', '"            \\n",\n    "            if diffs:\\n",')

nb = json.loads(text)

# Add alert_by_id logic to cell 1
for cell in nb["cells"]:
    if cell["cell_type"] == "code":
        source = cell["source"]
        for i, line in enumerate(source):
            if "print(f'Loaded {len(alerts)} raw alerts')" in line:
                source.insert(i, "alert_by_id = {a['id']: a for a in alerts}\n")
                source.insert(i+1, "for c in clusters:\n")
                source.insert(i+2, "    c['alerts'] = [alert_by_id[aid] for aid in c['alert_ids'] if aid in alert_by_id]\n")
                break

with open("assignment.ipynb", "w") as f:
    json.dump(nb, f, indent=1)

