#!/usr/bin/env python
"""Offline proof for OPEN-1742 (Indiana running footers): the pre-diff cleaner gives the same comparison text, and cuts
the same Digest, whether or not the stored text still holds the "LS/DI" footers. Reads a CSV file (state, id, media type,
raw text; no header; see scripts/stored_text_noise_proof.py for the SELECT) and never opens a database.

    PYTHONPATH=. python scripts/stored_text_in_digest_proof.py rows.csv

Per Indiana PDF document: the footers are removed with the real write-time guard, then `in._in_digest_bounds` and
`in._clean_in_text` run on the original and on the stored (footer-free) text. Reported: documents, documents with a Digest
on each side, Digest found on one side only (must be 0), Digest size or body size (non-blank lines other than footers)
different (must be 0), comparison text different (must be 0). Exit status 1 on any difference.
"""
import csv
import importlib
import sys

from openstates.ddp_states._stored_text import guarded_clean, noise_shapes

csv.field_size_limit(sys.maxsize)
IN = importlib.import_module("openstates.ddp_states.in")


def real_lines(lines):
    return sum(
        1 for x in lines if x.strip() and not IN._IN_FOOTER.match(x.lstrip("\f"))
    )


def main(path):
    shapes = noise_shapes("in", "application/pdf")
    n = dict(
        docs=0,
        with_digest_original=0,
        with_digest_stored=0,
        presence_differs=0,
        split_differs=0,
        comparison_differs=0,
    )
    with open(path, newline="", encoding="utf-8") as f:
        for state, doc_id, media_type, text in csv.reader(f):
            if state.lower() != "in" or media_type != "application/pdf":
                continue
            stored, _removed, _reason = guarded_clean(text, shapes)
            before, after = text.split("\n"), stored.split("\n")
            bo, bs = IN._in_digest_bounds(before), IN._in_digest_bounds(after)
            n["docs"] += 1
            n["with_digest_original"] += bo is not None
            n["with_digest_stored"] += bs is not None
            if (bo is None) != (bs is None):
                n["presence_differs"] += 1
            elif bo is not None:
                body = lambda ls, b: real_lines(
                    ls[: b[0]] + ls[b[1] + 1 :]
                )  # noqa: E731
                digest = lambda ls, b: real_lines(ls[b[0] : b[1] + 1])  # noqa: E731
                if body(before, bo) != body(after, bs) or digest(before, bo) != digest(
                    after, bs
                ):
                    n["split_differs"] += 1
            if IN._clean_in_text(text) != IN._clean_in_text(stored):
                n["comparison_differs"] += 1
    for k, v in n.items():
        print(f"{k}: {v}")
    return (
        1
        if n["presence_differs"] or n["split_differs"] or n["comparison_differs"]
        else 0
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
