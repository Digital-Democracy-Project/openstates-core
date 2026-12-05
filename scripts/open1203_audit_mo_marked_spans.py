"""OPEN-1203: audit the marked spans of a random sample of Missouri PDFs (read only).

    python scripts/open1203_audit_mo_marked_spans.py <mo-legislation dir> [sample size, default 400]

Prints how many marked spans (a) contain a bracket, (b) are all capitals (a heading), (c) sit inside a bracketed
deletion, and a few examples of each. A span is the text between a pair of ** markers.
"""
import multiprocessing
import random
import re
import sys
from pathlib import Path

from openstates.ddp_states.mo import extract_mo_pdf
from openstates.fulltext.missouri import bold_marked

META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:mo/government"}


def one(path: str) -> dict:
    data = Path(path).read_bytes()
    text = bold_marked(extract_mo_pdf(data, META), data)
    spans = [(m.start(), m.group(1)) for m in re.finditer(r"\*\*(.+?)\*\*", text, flags=re.S)]
    out = {"spans": len(spans), "bracket": [], "caps": [], "inside": []}
    for start, span in spans:
        if "[" in span or "]" in span:
            out["bracket"].append(span[:80])
        letters = [c for c in span if c.isalpha()]
        if len(letters) >= 4 and all(c.isupper() for c in letters):
            out["caps"].append(span[:80])
        before = text[:start].replace("**", "")
        if before.rfind("[") > before.rfind("]"):  # an unclosed "[" before the span: inside a deletion
            out["inside"].append(span[:80])
    return out


if __name__ == "__main__":
    paths = sorted(str(p) for p in Path(sys.argv[1]).rglob("*.pdf"))
    random.seed(7)
    sample = random.sample(paths, int(sys.argv[2]) if len(sys.argv) > 2 else 400)
    with multiprocessing.Pool() as pool:
        rows = pool.map(one, sample, chunksize=4)
    print("pdfs", len(rows), "marked spans", sum(r["spans"] for r in rows))
    for key in ("bracket", "caps", "inside"):
        items = [x for r in rows for x in r[key]]
        print(key, len(items), items[:40])
