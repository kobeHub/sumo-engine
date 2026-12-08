"""Every sentence copied into the report must stand in the saved copy of its source.

Run from the sources folder:  python3 -I scripts/check_quotes.py
White space is collapsed, soft hyphens and HTML tags are dropped, and a hyphen at a line end of a PDF
text is joined, before the comparison. Nothing else is changed.
"""
import csv
import html
import os
import re
import sys

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def norm(s, is_pdf_text=False):
    s = s.replace("­", "")
    if is_pdf_text:
        s = re.sub(r"-\n\s*", "", s)
    return re.sub(r"\s+", " ", s).strip()


bad = 0
lines = []
with open(os.path.join(here, "quotes.tsv"), encoding="utf-8") as f:
    for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
        p = os.path.join(here, row["saved_text"])
        raw = open(p, encoding="utf-8", errors="replace").read()
        if p.endswith(".html"):
            raw = html.unescape(re.sub(r"<[^>]*>", " ", raw))
        if p.endswith(".json"):
            raw = raw.encode().decode("unicode_escape", errors="replace") if "\\u" in raw else raw
        ok = norm(row["sentence"]) in norm(raw) or norm(row["sentence"]) in norm(raw, True)
        bad += not ok
        lines.append(("found  " if ok else "MISSING") + " | " + row["saved_text"] + " | " + row["sentence"][:110])
lines.append(f"sentences checked: {len(lines)}, missing: {bad}")
with open(os.path.join(here, "check_quotes-output.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if bad else 0)
