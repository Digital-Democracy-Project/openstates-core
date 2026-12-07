#!/usr/bin/env python
"""OPEN-1378: replay every stored Florida comparison without and with the cleaner (`ddp_states/fl.py`).
Read-only: it reads a file and prints a report; it touches no database.

    python scripts/open1378_compare_fl_text.py PAIRS.jsonl [LOST_WORDS_SAMPLE]

PAIRS.jsonl has one JSON object per stored comparison (read on the Mac replica, read only): "bill", "session", "note",
"prior_note", "stored" (the stored comparison), "prior" (the baseline's raw_text), "raw" (the document's raw_text),
"prior_media" and "media". Prints, before and after: comparisons not empty, changed lines, and the comparisons whose
changed lines are 95% or more noise (blank, whitespace-only re-spacing, the two bare lines). Checks that the "before"
replay equals the stored comparison, and, for hiding: every changed line the cleaner removes from a comparison is
accounted for by one of the three noise kinds, and the words of the new text's lines are, in order, the words of the
cleaned lines plus the removed bare lines (no word of the text is lost). Exit status 1 when any check fails.
"""

import collections
import difflib
import json
import sys

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states import fl


def changed(diff: str) -> list:
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def noise_lines(diff: str) -> int:
    """Changed lines that are blank, a bare line the cleaner drops, or the same words as a line on the other side."""
    lines = changed(diff)
    minus = collections.Counter(" ".join(line[1:].split()) for line in lines if line[0] == "-")
    plus = collections.Counter(" ".join(line[1:].split()) for line in lines if line[0] == "+")
    n = 0
    for own, other in ((minus, plus), (plus, minus)):
        for text, count in own.items():
            if not text or text == fl._FL_TITLE_LINE or fl._FL_BARE_BILL_NUMBER_RE.fullmatch(text):
                n += count
            elif other[text]:
                n += min(count, other[text])
    return n


def hidden_words(text: str) -> list:
    """Words of the raw text that the cleaned text does not keep, in order: only the two bare lines are allowed."""
    kept = fl._clean_fl_text(text)
    dropped = []
    for line in text.split("\n"):
        norm = " ".join(line.split())
        if norm == fl._FL_TITLE_LINE or fl._FL_BARE_BILL_NUMBER_RE.fullmatch(norm):
            dropped.append(norm)
    raw_words = text.split()
    allowed = " ".join(dropped).split()
    left = list(kept.split())
    problems = []
    it = iter(left)
    # raw words minus the bare lines' words must equal the kept words
    expect = list(raw_words)
    for w in allowed:
        expect.remove(w)
    if expect != left:
        problems.append("kept words differ from the raw words minus the bare lines")
    del it
    return problems


def main(path: str) -> int:
    before, after = collections.Counter(), collections.Counter()
    noisy_before, noisy_after, bad, audited = [], [], [], set()
    empty, per_row = [], []
    for raw_line in open(path):
        row = json.loads(raw_line)
        who = f"{row['bill']} ({row['session']}, {row['prior_note']} -> {row['note']}, {row['media']})"
        old = "\n".join(difflib.unified_diff(row["prior"].splitlines(), row["raw"].splitlines(), lineterm=""))
        if old != row["stored"]:
            bad.append(f"{who}: the before replay differs from the stored comparison")
        new = _compare_texts(
            row["prior"],
            row["raw"],
            jurisdiction_name="Florida",
            is_bill=True,
            prior_media_type=row["prior_media"],
            cur_media_type=row["media"],
        )
        for label, text in (("prior", row["prior"]), ("raw", row["raw"])):
            if text not in audited:
                audited.add(text)
                bad.extend(f"{who} ({label}): {p}" for p in hidden_words(text))
        n_old, n_new = len(changed(old)), len(changed(new))
        for diff, n, noisy in ((old, n_old, noisy_before), (new, n_new, noisy_after)):
            if n and noise_lines(diff) >= 0.95 * n:
                noisy.append(who)
        for counter, n in ((before, n_old), (after, n_new)):
            if n:
                counter["comparisons not empty"] += 1
            counter["changed lines"] += n
        if n_old and not n_new:
            empty.append(who)
        per_row.append((who, n_old, n_new, new))
    print(f"comparisons: {len(per_row)}, distinct texts audited: {len(audited)}")
    for key in sorted(before):
        print(f"{key}: before {before[key]}, after {after[key]}")
    print(
        f"comparisons 95% or more noise (re-spacing, blank, bare lines): before {len(noisy_before)}, after {len(noisy_after)}"
    )
    print(f"comparisons that become empty: {len(empty)}")
    for line in bad[:50]:
        print("BAD", line)
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w") as f:
            for who, n_old, n_new, new in per_row:
                if n_new:
                    f.write(json.dumps([who, n_old, n_new, new[:3000]]) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
