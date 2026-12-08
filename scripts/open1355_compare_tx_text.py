#!/usr/bin/env python
"""OPEN-1355: replay every stored Texas comparison without and with the cleaner (`ddp_states/tx.py`).
Read-only: it reads a file and prints a report; it touches no database.

    python scripts/open1355_compare_tx_text.py PAIRS.jsonl

PAIRS.jsonl has one JSON object per stored comparison (read on the Mac replica, read only): "bill", "session", "note",
"prior_note", "stored" (the stored comparison), "prior" (the baseline's raw_text), "raw" (the document's raw_text),
"prior_media" and "media". Prints, before and after: comparisons not empty, changed lines, and the comparisons that
become empty or lose 95% or more of their changed lines ("95%+ noise"). Classifies the changed lines of the stored
comparisons (blank, wrapper, re-spacing: the same words on the other side, real). Audits every distinct text: the lines
the cleaner removes (whitespace aside) are all wrapper lines in the first 14 lines of the text (title, style, filing
code, author block and its wrapped tail), every other non-blank line is kept, in order, with its words. Checks that the
"before" replay equals the stored comparison. Exit status 1 when any check fails.
"""

import collections
import difflib
import json
import sys

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states import tx


def changed(diff: str) -> list:
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def norm(text: str) -> list:
    return [" ".join(line.split()) for line in text.split("\n") if line.strip()]


def wrapper_shape(line: str) -> bool:
    return bool(
        tx._TX_TITLE_RE.fullmatch(line)
        or tx._TX_STYLE_RE.fullmatch(line)
        or tx._TX_FILING_CODE_RE.fullmatch(line)
        or tx._TX_AUTHOR_RE.fullmatch(line)
    )


def audit(text: str) -> list:
    """Problems with one text's cleaning: [] when only wrapper lines in the first 14 were removed."""
    raw_lines = norm(text)
    kept = tx._clean_tx_text(text)
    kept = kept.split("\n") if kept else []
    problems, i, removed_authors = [], 0, False
    for position, line in enumerate(raw_lines):
        if i < len(kept) and line == kept[i]:
            i += 1
            continue
        if position >= 14:
            problems.append(f"removed a line at position {position}: {line[:60]!r}")
        elif wrapper_shape(line):
            removed_authors = removed_authors or tx._TX_AUTHOR_RE.fullmatch(line) is not None
        elif not removed_authors:
            problems.append(f"removed a line that is no wrapper shape: {line[:60]!r}")
    if i != len(kept):
        problems.append("the kept lines are not the raw lines in order")
    if len(raw_lines) - len(kept) > 14:
        problems.append("removed more than 14 lines")
    return problems


def classify(diff: str) -> collections.Counter:
    lines = changed(diff)
    minus = collections.Counter(" ".join(line[1:].split()) for line in lines if line[0] == "-")
    plus = collections.Counter(" ".join(line[1:].split()) for line in lines if line[0] == "+")
    out = collections.Counter()
    for sign, own, other in (("-", minus, plus), ("+", plus, minus)):
        for text, n in own.items():
            if not text:
                out["blank"] += n
            elif wrapper_shape(text):
                out["wrapper"] += n
            elif other[text]:
                paired = min(n, other[text])
                out["respacing"] += paired
                out["real"] += n - paired
            else:
                out["real"] += n
    return out


def main(path: str) -> int:
    before, after, kinds = collections.Counter(), collections.Counter(), collections.Counter()
    became_empty, mostly_noise, bad, per_row, audited = [], [], [], [], set()
    noisy_before, noisy_after, kinds_after = [], [], collections.Counter()
    for raw_line in open(path):
        row = json.loads(raw_line)
        who = f"{row['bill']} ({row['session'][:8]}, {row['prior_note']} -> {row['note']})"
        old = "\n".join(difflib.unified_diff(row["prior"].splitlines(), row["raw"].splitlines(), lineterm=""))
        if old != row["stored"]:
            bad.append(f"{who}: the before replay differs from the stored comparison")
        new = _compare_texts(
            row["prior"],
            row["raw"],
            jurisdiction_name="Texas",
            is_bill=True,
            prior_media_type=row["prior_media"],
            cur_media_type=row["media"],
        )
        for label, text in (("prior", row["prior"]), ("raw", row["raw"])):
            if text not in audited:
                audited.add(text)
                bad.extend(f"{who} ({label}): {p}" for p in audit(text))
        n_old, n_new = len(changed(old)), len(changed(new))
        kind_old, kind_new = classify(old), classify(new)
        kinds.update(kind_old)
        kinds_after.update(kind_new)
        for noisy, kind in ((noisy_before, kind_old), (noisy_after, kind_new)):
            if sum(kind.values()) and kind["real"] <= 0.05 * sum(kind.values()):
                noisy.append(who)
        for counter, n in ((before, n_old), (after, n_new)):
            if n:
                counter["comparisons not empty"] += 1
            counter["changed lines"] += n
        if n_old and n_new <= 0.05 * n_old:
            mostly_noise.append(who)
        if n_old and not n_new:
            became_empty.append(who)
        per_row.append((who, n_old, n_new))
    print(f"comparisons: {len(per_row)}, distinct texts audited: {len(audited)}")
    for key in sorted(before):
        print(f"{key}: before {before[key]}, after {after[key]}")
    total = sum(kinds.values())
    print(
        "changed lines of the stored comparisons by kind:",
        {k: f"{v} ({100 * v / total:.1f}%)" for k, v in kinds.items()},
    )
    total_after = sum(kinds_after.values())
    print(
        "changed lines after cleaning by kind:",
        {k: f"{v} ({100 * v / total_after:.1f}%)" for k, v in kinds_after.items()},
    )
    print(
        "comparisons whose changed lines are 95% or more noise (not real): "
        f"before {len(noisy_before)}, after {len(noisy_after)}"
    )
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
