#!/usr/bin/env python
"""OPEN-970: replay every stored Nevada comparison without and with the cleaner (`ddp_states/nv.py`).
Read-only: it reads a file and prints a report; it touches no database.

    python scripts/open970_compare_nv_text.py PAIRS.jsonl

PAIRS.jsonl has one JSON object per stored comparison (read on the Mac replica, read only): "bill", "session", "note",
"prior_note", "stored" (the stored comparison), "prior" (the baseline's raw_text), "raw" (the document's raw_text),
"prior_media" and "media". Prints, before and after: comparisons not empty, changed lines, and the comparisons that
become empty or lose 95% or more of their changed lines ("95%+ noise": that share of the old changed lines was the
front matter, a footer or indentation, since the cleaner removes nothing else). Audits every text: each line the
cleaner removes (whitespace aside) is a footer shape, or sits in the front matter before the first line it keeps, and
no numbered section line ("Sec. 4.", "Section 1.") is among the lines it removes; the words it keeps are the raw
text's words in order, minus the removed lines'. Checks that the "before" replay equals the stored comparison.
Exit status 1 when any check fails.
"""

import collections
import difflib
import json
import sys

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states import nv


def changed(diff: str) -> list:
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def audit(text: str) -> list:
    """Problems with one text's cleaning: [] when every removed line is a footer shape or front matter."""
    raw_lines = [" ".join(line.split()) for line in text.split("\n") if line.strip()]
    kept = nv._clean_nv_text(text).split("\n") if nv._clean_nv_text(text) else []
    problems, i, removed_front, seen_kept = [], 0, [], False
    for line in raw_lines:
        if i < len(kept) and line == kept[i]:
            i, seen_kept = i + 1, True
            continue
        if any(f.fullmatch(line) for f in nv._NV_FOOTER_RES):
            continue
        if seen_kept:
            problems.append(f"removed a line after the body began: {line[:60]!r}")
        else:
            removed_front.append(line)
    if i != len(kept):
        problems.append("the kept lines are not the raw lines in order")
    for line in removed_front:
        if nv._NV_NUMBERED_SECTION_RE.match(line):
            problems.append(f"front matter removed a numbered section line: {line[:60]!r}")
    return problems


def main(path: str) -> int:
    before, after = collections.Counter(), collections.Counter()
    became_empty, mostly_noise, bad, per_row = [], [], [], []
    for raw_line in open(path):
        row = json.loads(raw_line)
        who = f"{row['bill']} ({row['session']}, {row['prior_note']} -> {row['note']})"
        old = "\n".join(difflib.unified_diff(row["prior"].splitlines(), row["raw"].splitlines(), lineterm=""))
        if old != row["stored"]:
            bad.append(f"{who}: the before replay differs from the stored comparison")
        new = _compare_texts(
            row["prior"],
            row["raw"],
            jurisdiction_name="Nevada",
            is_bill=True,
            prior_media_type=row["prior_media"],
            cur_media_type=row["media"],
        )
        for label, text in (("prior", row["prior"]), ("raw", row["raw"])):
            bad.extend(f"{who} ({label}): {p}" for p in audit(text))
        n_old, n_new = len(changed(old)), len(changed(new))
        for counter, n in ((before, n_old), (after, n_new)):
            if n:
                counter["comparisons not empty"] += 1
            counter["changed lines"] += n
        if n_old and n_new <= 0.05 * n_old:
            mostly_noise.append(who)
        if n_old and not n_new:
            became_empty.append(who)
        per_row.append((who, n_old, n_new))
    for key in sorted(before):
        print(f"{key}: before {before[key]}, after {after[key]}")
    print(f"comparisons that lose 95% or more of their changed lines: {len(mostly_noise)}")
    print(f"comparisons that become empty: {len(became_empty)}")
    for who in became_empty:
        print("  empty:", who)
    print("per comparison (changed lines before -> after):")
    for who, n_old, n_new in per_row:
        print(f"  {who}: {n_old} -> {n_new}")
    for line in bad:
        print("BAD", line)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
