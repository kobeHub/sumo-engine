"""Turn every fetched HTML page into plain text (one file per page) so that copied sentences
can be searched again. Run: python3 -I scripts/html_to_text.py   (in the sources folder)"""
import glob, html, os, re
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for fn in sorted(glob.glob(os.path.join(here, "fetched", "*.htm*"))):
    t = open(fn, encoding="utf-8", errors="replace").read()
    t = re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", html.unescape(t)).strip()
    out = os.path.join(here, "text", os.path.basename(fn).rsplit(".", 1)[0] + ".txt")
    open(out, "w", encoding="utf-8").write(t + "\n")
