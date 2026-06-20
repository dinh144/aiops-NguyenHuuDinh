import json

with open("assignment.ipynb", "r") as f:
    nb = json.load(f)

for cell in nb["cells"]:
    if cell["cell_type"] == "code":
        source = cell["source"]
        for i, line in enumerate(source):
            if "for c in clusters:\n" in line:
                source.pop(i)
                source.pop(i) # the inner loop
                source.pop(i-1) # the alert_by_id assignment
                break
        
        # Now add it AFTER clusters = cluster_data['clusters']
        for i, line in enumerate(source):
            if "clusters = cluster_data['clusters']" in line:
                source.insert(i+1, "\nalert_by_id = {a['id']: a for a in alerts}\n")
                source.insert(i+2, "for c in clusters:\n")
                source.insert(i+3, "    c['alerts'] = [alert_by_id[aid] for aid in c['alert_ids'] if aid in alert_by_id]\n")
                break

with open("assignment.ipynb", "w") as f:
    json.dump(nb, f, indent=1)

