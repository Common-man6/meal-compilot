#!/usr/bin/env python3
"""One-time script to add optional distance fields to restaurants.json."""
import json
import random

random.seed(42)

path = "e:/LangchainProject/langvenv/meituan/meal-decision-copilot/data/restaurants.json"
data = json.load(open(path, "r", encoding="utf-8"))
rs = data["restaurants"]

for r in rs:
    dm = r["distanceMinutes"]
    r["distanceKm"] = round(dm * random.uniform(0.08, 0.12), 1)
    r["walkMinutes"] = int(dm * random.uniform(2.5, 3.5))
    r["taxiMinutes"] = max(3, int(dm * random.uniform(0.5, 0.8) + random.uniform(2, 5)))
    r["transitMinutes"] = max(5, int(dm * random.uniform(1.0, 1.5) + random.uniform(3, 8)))
    r["distanceLabel"] = "约{}km · 到店约{}分钟".format(r["distanceKm"], dm)

json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

r0 = rs[0]
print("Done:", len(rs), "restaurants updated")
print("Sample:", r0.get("id"), r0.get("distanceMinutes"), r0.get("distanceKm"),
      r0.get("walkMinutes"), r0.get("taxiMinutes"), r0.get("transitMinutes"),
      r0.get("distanceLabel"))
