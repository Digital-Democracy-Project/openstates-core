"""OPEN-1203: no-loss proof and bold measure over a folder of Missouri bill PDFs (read only).

    python scripts/open1203_check_mo_bold.py <mo-legislation dir with the PDFs> [--json out.json]

For every PDF: today's text (`extract_mo_pdf`, the reader without markers) against the new reader's text with the
markers stripped (must be identical), the markers added, the bold body words the text could not take, and the
runs / words marked.
"""
import json
import multiprocessing
import sys
from pathlib import Path

from openstates.ddp_states.mo import extract_mo_pdf
from openstates.fulltext.missouri import MARK, bold_marked, new_law_runs, strip_bold_markers

META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:mo/government"}


def one(path: str) -> dict:
    data = Path(path).read_bytes()
    try:
        old = extract_mo_pdf(data, META)
        found, runs, unplaced = new_law_runs(old, data)
        new = bold_marked(old, data)
    except Exception as e:  # a PDF PyMuPDF cannot open
        return {"path": path, "error": repr(e)}
    return {
        "path": path,
        "lossless": strip_bold_markers(new) == old,
        "literal_marker": MARK in old,
        "runs": len(runs),
        "words": sum(l - f + 1 for f, l in runs),
        "unplaced": unplaced,
        "old_words": len(found),
        "markers": new.count(MARK),
        "empty": not old.strip(),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1])
    paths = sorted(str(p) for p in root.rglob("*.pdf"))
    with multiprocessing.Pool() as pool:
        rows = pool.map(one, paths, chunksize=4)
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(rows))
    ok = [r for r in rows if "error" not in r]
    print("pdfs", len(rows), "errors", len(rows) - len(ok))
    print("zero diff after strip", sum(r["lossless"] for r in ok))
    print("differ", [r["path"] for r in ok if not r["lossless"]][:20])
    print("already hold a literal **", sum(r["literal_marker"] for r in ok))
    print("with markers", sum(r["markers"] > 0 for r in ok))
    print("bold words placed", sum(r["words"] for r in ok), "unplaced", sum(r["unplaced"] for r in ok))
