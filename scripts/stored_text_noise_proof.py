#!/usr/bin/env python
"""Offline proof for the stored-text cleaner (openstates/ddp_states/_stored_text.py; rule C6).

Reads stored texts from a file, runs each state's `STORED_TEXT_NOISE` cleaner on them and checks, independently of the
write-time guard, that only exact debris lines went and no real word was lost. It never opens a database: the rows come
from a CSV file (columns: state code, document id, media type, raw text; no header) or an NDJSON file (one object with
the keys state, id, media_type, raw_text per line). SELECT only, for example on a replica:

    psql -q -d REPLICA -c "COPY (select upper(substring(s.jurisdiction_id from 'state:([a-z]{2})')), d.id, d.media_type, d.raw_text
        from ddp_bill_version_document d join opencivicdata_bill b on b.id = d.bill_id
        join opencivicdata_legislativesession s on s.id = b.legislative_session_id
        where not d.is_error and d.raw_text <> '' and s.jurisdiction_id ~ 'state:(vt|va|ma)/') TO STDOUT WITH CSV" > rows.csv
    PYTHONPATH=. python scripts/stored_text_noise_proof.py rows.csv [--json OUT.json]

Per state and media type it reports: documents examined; documents changed; lines removed per shape; documents the
guard REFUSED (original kept) and why (a document made only of footers is refused as `would_empty_document`, expected); words lost (words of 2+ letters outside the shapes' own noise words; must be 0);
noise words removed (the shapes' own words, counted); second-pass changes (must be 0); documents that lost over 5% of
their characters (listed, for a human to read); runtime. The exit status is 1 when any refusal, lost word, second-pass
change or independent-check failure is found.
"""
import argparse
import collections
import csv
import json
import sys
import time

from openstates.ddp_states._stored_text import _WORD, guarded_clean, noise_shapes

csv.field_size_limit(sys.maxsize)


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        if path.endswith((".ndjson", ".jsonl")):
            for line in f:
                o = json.loads(line)
                yield o["state"], str(o["id"]), o["media_type"], o["raw_text"]
        else:
            for state, doc_id, media_type, text in csv.reader(f):
                yield state, doc_id, media_type, text


def words(text):
    return collections.Counter(w.lower() for w in _WORD.findall(text))


def subsequence(kept, original):
    it = iter(original)
    return all(any(k == o for o in it) for k in kept)


def new_report(has_noise_list):
    return {
        "has_noise_list": has_noise_list,
        "examined": 0,
        "changed": 0,
        "lines_removed": collections.Counter(),
        "refused": collections.Counter(),
        "words_lost": collections.Counter(),
        "noise_words_removed": collections.Counter(),
        "second_pass_changes": 0,
        "independent_check_failures": 0,
        "chars_before": 0,
        "chars_removed": 0,
        "over_5_percent": [],
        "refused_ids": [],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("path", help="CSV or NDJSON file of stored texts")
    ap.add_argument("--json", help="also write the report as JSON to this path")
    args = ap.parse_args(argv)

    report = {}
    started = time.time()
    for state, doc_id, media_type, text in rows(args.path):
        shapes = noise_shapes(state.lower(), media_type)
        r = report.setdefault((state, media_type), new_report(bool(shapes)))
        r["examined"] += 1
        r["chars_before"] += len(text)
        if not shapes:
            continue
        cleaned, removed, reason = guarded_clean(text, shapes)
        if reason:
            r["refused"][reason] += 1
            r["refused_ids"].append(doc_id)
            continue
        if cleaned == text:
            continue
        r["changed"] += 1
        r["lines_removed"].update(removed)
        r["chars_removed"] += len(text) - len(cleaned)
        if len(text) - len(cleaned) > 0.05 * len(text):
            r["over_5_percent"].append((doc_id, len(text), len(cleaned)))
        # the checks again, written separately from the guard
        original, kept = text.split("\n"), cleaned.split("\n")
        if not subsequence(kept, original) or sum(removed.values()) != len(original) - len(kept):
            r["independent_check_failures"] += 1
        noise = {w for s in shapes for w in s.words}
        lost = words(text) - words(cleaned)
        for w, n in lost.items():
            (r["noise_words_removed"] if w in noise else r["words_lost"])[w] += n
        again, _, why = guarded_clean(cleaned, shapes)
        if again != cleaned or why:
            r["second_pass_changes"] += 1
    runtime = time.time() - started

    failed = False
    out = {}
    for (state, media_type), r in sorted(report.items()):
        key = f"{state} {media_type}"
        print(f"== {key} (noise list: {'yes' if r['has_noise_list'] else 'no, text untouched'})")
        print(f"   documents examined: {r['examined']}")
        if not r["has_noise_list"]:
            out[key] = {"examined": r["examined"]}
            continue
        pct = 100 * r["chars_removed"] / max(1, r["chars_before"])
        print(f"   documents changed: {r['changed']}")
        print(f"   lines removed per shape: {dict(r['lines_removed'])}")
        print(f"   characters removed: {r['chars_removed']} of {r['chars_before']} ({pct:.3f}%)")
        print(f"   documents the guard refused (original kept): {sum(r['refused'].values())} {dict(r['refused'])}")
        print(f"   words lost (outside the shapes' noise words; must be 0): {sum(r['words_lost'].values())} {dict(r['words_lost'])}")
        print(f"   noise words removed (the shapes' own words): {dict(r['noise_words_removed'])}")
        print(f"   second-pass changes (must be 0): {r['second_pass_changes']}")
        print(f"   independent subsequence/line-count check failures (must be 0): {r['independent_check_failures']}")
        print(f"   documents that lost over 5% of their characters: {len(r['over_5_percent'])}")
        for doc_id, before, after in sorted(r["over_5_percent"], key=lambda x: x[2] / x[1])[:10]:
            print(f"      id {doc_id}: {before} -> {after} characters")
        # a document that is footers only ("would_empty_document") is expected and listed, not a failure
        if set(r["refused"]) - {"would_empty_document"} or r["words_lost"] or r["second_pass_changes"] or r["independent_check_failures"]:
            failed = True
        out[key] = {
            k: (dict(v) if isinstance(v, collections.Counter) else v)
            for k, v in r.items()
            if k not in ("over_5_percent", "refused_ids")
        }
        out[key]["over_5_percent_count"] = len(r["over_5_percent"])
        out[key]["refused_ids"] = r["refused_ids"][:50]
    print(f"runtime: {runtime:.1f} s")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
