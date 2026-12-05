#!/usr/bin/env python
"""OPEN-1245: replay every stored Oklahoma comparison without and with the pre-diff cleaner (`ddp_states/ok.py`).
Read-only: it reads a file and prints a report; it touches no database.

    python scripts/open1245_compare_ok_spacing.py PAIRS.jsonl

PAIRS.jsonl has one JSON object per stored comparison (read on the Mac replica, read only, from
ddp_bill_version_document joined to its diff_baseline_id): "bill", "session", "note", "media", "prior_media",
"stored" (the stored comparison), "prior" (the baseline's raw_text) and "raw" (the document's raw_text).

Noise is counted independently of the cleaner: a hunk whose removed lines and added lines are the same characters once
all white space is ignored (re-spaced, re-wrapped or blank-line-only changes) is noise, and a hunk with only blank
lines on one side is noise too. Prints, before and after: changed lines, noise lines, comparisons 95% or more noise,
and how many comparisons became empty, shrank, stayed the same or grew. Checks that the "before" replay equals the
stored comparison, that the cleaner changes no character but white space, and that no comparison that was empty
became non-empty. Exit status 1 when any check fails.
"""

import collections
import difflib
import json
import sys

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states.ok import clean_text


def hunks(diff: str):
    cur = None
    for line in diff.split("\n"):
        if line.startswith("@@"):
            if cur is not None:
                yield cur
            cur = ([], [])
        elif cur is not None:
            if line.startswith("-"):
                cur[0].append(line[1:])
            elif line.startswith("+"):
                cur[1].append(line[1:])
    if cur is not None:
        yield cur


def squeeze(lines: list) -> str:
    return "".join("".join(lines).split())


def pair_noise(diff: str) -> int:
    """OPEN-1229's measure: changed lines in a removed/added pair that differ as printed but are the same once runs of
    white space are collapsed (counted on both sides). Lines moved unchanged are not counted."""
    minus, plus = [], []
    for line in diff.split("\n"):
        if line.startswith(("---", "+++", "@@")):
            continue
        if line.startswith("-"):
            minus.append(line[1:])
        elif line.startswith("+"):
            plus.append(line[1:])
    added = collections.defaultdict(list)
    for line in plus:
        added[" ".join(line.split())].append(line)
    n = 0
    for line in minus:
        pool = added[" ".join(line.split())]
        if line in pool:
            pool.remove(line)
        elif pool:
            pool.pop()
            n += 2
    return n


def count(diff: str) -> tuple:
    """(changed lines, noise lines) of a unified comparison."""
    total = noise = 0
    for minus, plus in hunks(diff):
        n = len(minus) + len(plus)
        total += n
        if squeeze(minus) == squeeze(plus):
            noise += n
    return total, noise


def main(path: str) -> int:
    before = collections.Counter()
    after = collections.Counter()
    moves = collections.Counter()
    bad = []
    for raw_line in open(path):
        row = json.loads(raw_line)
        who = f"{row['bill']} ({row['session']}, {row['note']})"
        old = "\n".join(difflib.unified_diff(row["prior"].splitlines(), row["raw"].splitlines(), lineterm=""))
        if old != row["stored"]:
            bad.append(f"{who}: the before replay differs from the stored comparison")
        new = _compare_texts(
            row["prior"],
            row["raw"],
            jurisdiction_name="Oklahoma",
            is_bill=True,
            prior_media_type=row["prior_media"],
            cur_media_type=row["media"],
        )
        for text, cleaned in zip(
            (row["prior"], row["raw"]),
            clean_text(row["prior"], row["raw"], is_bill=True, prior_media_type=None, cur_media_type=""),
        ):
            if "".join(text.split()) != "".join(cleaned.split()):
                bad.append(f"{who}: the cleaner changed a character other than white space")
        (tb, nb), (ta, na) = count(old), count(new)
        for counter, total, noise, diff in ((before, tb, nb, old), (after, ta, na, new)):
            counter["comparisons"] += 1
            counter["changed lines"] += total
            counter["noise lines"] += noise
            counter["real changed lines"] += total - noise
            counter["re-spaced line pairs (OPEN-1229 measure)"] += pair_noise(diff)
            if total:
                counter["comparisons not empty"] += 1
            if total and noise / total >= 0.95:
                counter["comparisons 95%+ noise"] += 1
        if tb == 0 and ta:
            bad.append(f"{who}: was empty, now has {ta} changed lines")
        key = (
            "empty"
            if tb == 0 and ta == 0
            else "became empty"
            if ta == 0
            else "shrank"
            if ta < tb
            else "same"
            if ta == tb
            else "grew"
        )
        moves[key] += 1
        if key == "grew":
            print(f"grew: {who}: {tb} -> {ta}")
    for key in before:
        print(f"{key}: before {before[key]}, after {after[key]}")
    print(
        f"noise share of changed lines: before {before['noise lines'] / before['changed lines']:.1%}, "
        f"after {after['noise lines'] / after['changed lines']:.1%}"
    )
    print("comparisons by change in changed lines:", dict(moves))
    for line in bad[:50]:
        print("BAD", line)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
