"""OPEN-1045: the comparison of every consecutive pair of an Oregon bill's real versions (Introduced,
A/B/C-Engrossed, Enrolled) is identical with and without the ** markers, through `apply_prediff_cleaning`.

    python scripts/open1045_check_or_pairs.py <...sessions/2026R1/bills dir> [--no-enrolled]
"""
import difflib
import multiprocessing
import sys
from pathlib import Path

import openstates.fulltext.oregon as oregon
from openstates.cli.text_extract import apply_prediff_cleaning
from openstates.fulltext.common import extract_sometimes_numbered_pdf
from openstates.fulltext.oregon import bold_marked, without_bracketed_text

oregon.MARK_ENROLLED = "--no-enrolled" not in sys.argv
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:or/government"}
ORDER = ["Introduced", "A_Engrossed", "B_Engrossed", "C_Engrossed", "Enrolled"]
READ_OLD = without_bracketed_text(extract_sometimes_numbered_pdf)


def diff(a: str, b: str) -> list:
    return list(difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0))


def clean(prior: str, cur: str) -> tuple:
    return apply_prediff_cleaning(
        prior, cur, jurisdiction_name="Oregon", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )


def one(bill_dir: str) -> list:
    files = Path(bill_dir) / "files"
    texts = {}
    for v in ORDER:
        pdf = files / f"bill_content_{v}.pdf"
        if pdf.exists():
            data = pdf.read_bytes()
            old = READ_OLD(data, META)
            texts[v] = (old, bold_marked(old, data))
    names = [v for v in ORDER if v in texts]
    rows = []
    for prior, cur in zip(names, names[1:]):
        (po, pm), (co, cm) = texts[prior], texts[cur]
        plain = diff(*clean(po, co))
        marked = diff(*clean(pm, cm))
        raw_marked = diff(pm, cm)  # what the diff would be without the strip
        rows.append((bill_dir, f"{prior}->{cur}", plain == marked, len(plain), len(raw_marked), pm != po or cm != co))
    return rows


if __name__ == "__main__":
    dirs = sorted(str(p) for p in Path(sys.argv[1]).iterdir() if p.is_dir())
    with multiprocessing.Pool() as pool:
        rows = [r for rs in pool.map(one, dirs, chunksize=4) for r in rs]
    eng = [r for r in rows if r[1].endswith("->Enrolled")]
    print("pairs", len(rows), "identical with and without markers", sum(r[2] for r in rows))
    print("Engrossed->Enrolled pairs", len(eng), "identical", sum(r[2] for r in eng))
    print("pairs where a marker is present", sum(r[5] for r in rows))
    print("changed diff lines: with the strip", sum(r[3] for r in rows), "without it", sum(r[4] for r in rows))
    print("same, Engrossed->Enrolled only:", sum(r[3] for r in eng), sum(r[4] for r in eng))
    print("differ", [r[:2] for r in rows if not r[2]][:10])
