"""OPEN-1045: no-loss proof and bold measure over a folder of Oregon bill PDFs (read only).

    python scripts/open1045_check_or_bold.py <govbot or-legislation sessions/2026R1/bills dir> [--json out.json]

For every PDF: today's text (the reader without markers) against the new reader's text with the markers
stripped (must be identical), the markers added, the bold body words the text could not take, and for
every first version the bold word / run counts.
"""
import json
import multiprocessing
import re
import sys
from pathlib import Path

from openstates.fulltext.common import extract_sometimes_numbered_pdf
from openstates.fulltext.oregon import (
    MARK, bold_marked, new_law_runs, strip_bold_markers, without_bracketed_text,
)

import openstates.fulltext.oregon as _oregon

_oregon.MARK_ENROLLED = "--no-enrolled" not in sys.argv  # --no-enrolled: leave the Enrolled papers unmarked
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:or/government"}
READ_OLD = without_bracketed_text(extract_sometimes_numbered_pdf)


def one(path: str) -> dict:
    data = Path(path).read_bytes()
    old = READ_OLD(data, META)
    found, runs, unplaced = new_law_runs(old, data)
    new = bold_marked(old, data)
    words = sum(l - f + 1 for f, l in runs)
    return {
        "path": path,
        "lossless": strip_bold_markers(new) == old,
        "literal_marker": MARK in old,
        "runs": len(runs),
        "words": words,
        "unplaced": unplaced,
        "old_words": len(found),
        "markers": new.count(MARK),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1])
    paths = sorted(str(p) for p in root.rglob("*.pdf"))
    with multiprocessing.Pool() as pool:
        rows = pool.map(one, paths, chunksize=4)
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(rows))
    print("pdfs", len(rows))
    print("zero diff after strip", sum(r["lossless"] for r in rows))
    print("differ", [r["path"] for r in rows if not r["lossless"]][:20])
    print("already hold a literal **", sum(r["literal_marker"] for r in rows))
    print("with markers", sum(r["markers"] > 0 for r in rows))
    print("bold words placed", sum(r["words"] for r in rows), "unplaced", sum(r["unplaced"] for r in rows))
