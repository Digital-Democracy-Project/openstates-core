#!/usr/bin/env python
"""How many stored comparisons (`diff_from_previous_version`) would change if the stored-text cleaner ran first.

Offline and read only, like scripts/stored_text_noise_proof.py: two CSV files, no database access. `rows.csv` is the
proof script's file (state, id, media type, raw text). `diffs.csv` has one row per document, no header:
state, id, media type, diff_baseline_id, is_bill (t/f), stored diff (SELECT of the same replica, for example

    COPY (select upper(substring(s.jurisdiction_id from 'state:([a-z]{2})')), d.id, d.media_type, d.diff_baseline_id,
          (b.classification = ARRAY['bill']::text[]), d.diff_from_previous_version
          from ddp_bill_version_document d join opencivicdata_bill b on b.id = d.bill_id
          join opencivicdata_legislativesession s on s.id = b.legislative_session_id
          where not d.is_error and d.raw_text <> '' and s.jurisdiction_id ~ 'state:(vt|va|ma)/') TO STDOUT WITH CSV

    PYTHONPATH=. python scripts/stored_text_noise_diff_impact.py rows.csv diffs.csv

For every document that has a baseline it recomputes the comparison with the SAME function the archiver and
`refresh-extraction` use (`text_extract._compare_texts`: the state's pre-diff cleaner, then `difflib.unified_diff`), on
the stored texts as they are and on the texts after the cleaner (the baseline cleaned too: a refresh cleans both rows),
and reports: comparisons examined; recomputed-as-stored (the check that the simulation matches what is stored);
comparisons that would change; and the change per state and media type.
"""
import csv
import sys
import collections

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states._stored_text import clean_stored_text

csv.field_size_limit(sys.maxsize)
NAMES = {"VT": "Vermont", "VA": "Virginia", "MA": "Massachusetts"}


def main(rows_path, diffs_path):
    texts = {}
    with open(rows_path, newline="", encoding="utf-8") as f:
        for state, doc_id, media_type, text in csv.reader(f):
            texts[doc_id] = (state, media_type, text)
    counts = collections.defaultdict(collections.Counter)
    for state, doc_id, media_type, baseline_id, is_bill, stored in csv.reader(open(diffs_path, newline="", encoding="utf-8")):
        if not baseline_id or baseline_id not in texts or doc_id not in texts:
            continue
        key = f"{state} {media_type}"
        c = counts[key]
        c["examined"] += 1
        _, _, text = texts[doc_id]
        _, prior_media, prior = texts[baseline_id]
        kwargs = dict(
            jurisdiction_name=NAMES[state], is_bill=(is_bill == "t"), prior_media_type=prior_media, cur_media_type=media_type
        )
        as_stored = _compare_texts(prior, text, **kwargs)
        if as_stored == (stored or ""):
            c["simulation_equals_stored"] += 1
        url = ""
        cleaned = _compare_texts(
            clean_stored_text(prior, state.lower(), prior_media, url),
            clean_stored_text(text, state.lower(), media_type, url),
            **kwargs,
        )
        if cleaned != as_stored:
            c["would_change"] += 1
            before_lines = set(as_stored.splitlines())
            after_lines = set(cleaned.splitlines())
            c["lines_only_in_before"] += len(before_lines - after_lines)
            c["lines_only_in_after"] += len(after_lines - before_lines)
            if not cleaned:
                c["would_become_empty"] += 1
            if not as_stored:
                c["would_become_non_empty"] += 1
    for key, c in sorted(counts.items()):
        print(f"{key}: {dict(c)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
