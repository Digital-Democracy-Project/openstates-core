#!/usr/bin/env python
"""OPEN-1674: replay Indiana's stored comparisons on the govbot text copy, the old way and the new way. Read-only: it opens
PDFs and prints a report; it never touches a database, S3 or the files.

    python scripts/open1674_compare_in_text.py [--bills HB1348 SB76 ...] [--jobs N]
        [--root ~/.govbot-data/in-legislation/country:us/state:in/sessions/2026/bills]

Each saved print is read twice: BEFORE with upstream's `extract_sometimes_numbered_pdf` (what main reads), AFTER with
Indiana's reader (`CONVERSION_FUNCTIONS["in"]`: one mode, margin numbers off, struck words out). Each print is then
compared with the previous saved print of its bill (a print the copy lacks is skipped, as Research Questions' 333 pairs
were built, OPEN-1085 comment 32986): BEFORE with no cleaner, AFTER through `_compare_texts` for Indiana (the cleaner of
`ddp_states/in.py`). It reports mixed-mode pairs (a numbered-mode text against a plain-mode one, BEFORE), changed lines
(added plus removed) and median share, the footer and page-number lines among them, the pairs that are nearly all
footers, and how many AFTER texts still hold their Digest (the stored text keeps it).
"""

import argparse
import glob
import json
import os
import re
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

from openstates.cli.text_extract import _compare_texts
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf
from openstates.fulltext.utils import pdfdata_to_text

DEFAULT_ROOT = "~/.govbot-data/in-legislation/country:us/state:in/sessions/2026/bills"
META = {
    "url": "",
    "media_type": "application/pdf",
    "title": "",
    "jurisdiction_id": "ocd-jurisdiction/country:us/state:in/government",
}
FOOTER = re.compile(
    r"^\f?\s*(?:\d{4}\s+)?(?:IN\s+)?[A-Z]{1,4}\s*\d+(?:[—-](?:LS\s*|[A-Z]{1,4}\s*)\d+)?/DI\s*\S+|^\f?\s*\d{1,3}\s*$"
)


def _print_number(url: str) -> int:
    return int(re.search(r"\.(\d+)\.[A-Z]+\.pdf$", url).group(1))


def _saved_prints(root: str, bill: str) -> list:
    """The bill's versions in print order, each with the PDF of its last saved print (None when the copy lacks it)."""
    versions = json.load(open(f"{root}/{bill}/metadata.json"))["versions"]
    files = {
        os.path.basename(f).split("_")[0]: f
        for f in glob.glob(f"{root}/{bill}/files/*.pdf")
    }
    out = []
    for version in versions:
        stems = sorted(
            (_print_number(link["url"]), os.path.basename(link["url"])[:-4])
            for link in version["links"]
        )
        have = [files[stem] for _, stem in stems if stem in files]
        out.append((stems[-1][0], have[-1] if have else None))
    return [pdf for _, pdf in sorted(out) if pdf]


def _read(pdf: str) -> dict:
    data = open(pdf, "rb").read()
    text = pdfdata_to_text(data)
    numbered = (
        len(re.findall(r"^\s*\d+\s+(.*)", text, flags=re.M)) / len(text.split("\n"))
        > 0.10
    )
    return {
        "mode": "numbered" if numbered else "plain",
        "before": extract_sometimes_numbered_pdf(data, META),
        "after": CONVERSION_FUNCTIONS["in"]["application/pdf"](data, META),
    }


def _changed(diff: str) -> list:
    return [
        line
        for line in diff.split("\n")
        if line and line[0] in "+-" and line[:3] not in ("+++", "---")
    ]


def _pair(args: tuple) -> dict:
    bill, prior_pdf, pdf = args
    a, b = _read(prior_pdf), _read(pdf)
    kw = dict(
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    before = _compare_texts(
        a["before"], b["before"], jurisdiction_name="No such state", **kw
    )
    after = _compare_texts(a["after"], b["after"], jurisdiction_name="Indiana", **kw)
    out = {
        "bill": bill,
        "mixed": a["mode"] != b["mode"],
        "digest": "DIGEST OF " in b["after"],
    }
    for name, diff, texts in (
        ("before", before, (a["before"], b["before"])),
        ("after", after, (a["after"], b["after"])),
    ):
        changed = _changed(diff)
        out[name] = {
            "n": len(changed),
            "share": len(changed)
            / max(1, sum(1 for t in texts for line in t.splitlines() if line.strip())),
            "furniture": sum(1 for line in changed if FOOTER.match(line[1:])),
        }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", default=DEFAULT_ROOT)
    parser.add_argument("--bills", nargs="*")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = parser.parse_args()
    root = os.path.expanduser(args.root)
    jobs = []
    for bill in sorted(args.bills or os.listdir(root)):
        if os.path.exists(f"{root}/{bill}/metadata.json"):
            prints = _saved_prints(root, bill)
            jobs += [(bill, prints[i], prints[i + 1]) for i in range(len(prints) - 1)]
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(_pair, jobs, chunksize=2))
    mixed = [r for r in rows if r["mixed"]]

    def median(values):
        return 100 * statistics.median(values) if values else 0.0

    print(
        f"{len(rows)} pairs; mixed-mode pairs before: {len(mixed)}; after: 0 (one reader)"
    )
    for name in ("before", "after"):
        print(
            f"{name:6} changed lines {sum(r[name]['n'] for r in rows):>8}  median share {median([r[name]['share'] for r in rows]):5.1f}%"
            f"  mixed pairs {median([r[name]['share'] for r in mixed]):5.1f}%  footer or page-number lines {sum(r[name]['furniture'] for r in rows)}"
            f"  pairs 95%+ furniture {sum(1 for r in rows if r[name]['n'] and r[name]['furniture'] / r[name]['n'] >= 0.95)}"
            f"  empty {sum(1 for r in rows if not r[name]['n'])}"
        )
    print(
        f"pairs with a higher changed-line count after than before: {sum(1 for r in rows if r['after']['n'] > r['before']['n'])}"
    )
    print(
        f"later prints whose stored (after) text still holds its Digest: {sum(1 for r in rows if r['digest'])} of {len(rows)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
