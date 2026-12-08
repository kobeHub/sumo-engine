"""Hits of the open data searches saved in fetched/ (searches for site data in Berlin, Bavaria, Luxembourg).

Run from the sources folder:  python3 -I scripts/count_search_hits.py
The address of each search is in sources.tsv. A control search per portal shows that the search works.
"""
import csv
import json
import os

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
addr = {r["saved_file"]: r["address"] for r in csv.DictReader(open(os.path.join(here, "sources.tsv"), encoding="utf-8"), delimiter="\t")}
lines = []
for f in sorted(os.listdir(os.path.join(here, "fetched"))):
    if not (f.endswith(".json") and "search" in f):
        continue
    d = json.load(open(os.path.join(here, "fetched", f), encoding="utf-8"))
    if "total" in d:                                   # data.public.lu
        n, titles = d["total"], [x.get("title") for x in d.get("data", [])]
    else:                                              # CKAN (Berlin) and the Bavarian hub
        r = d.get("result", {})
        n = r.get("count")
        titles = [(x.get("title", {}).get("de") if isinstance(x.get("title"), dict) else x.get("title")) for x in r.get("results", [])]
    lines.append(f"{f} | hits {n} | {addr.get('fetched/' + f, 'address missing in sources.tsv')}")
    if n and n <= 5:
        for t in titles:
            lines.append(f"     {t}")
with open(os.path.join(here, "count_search_hits-output.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
