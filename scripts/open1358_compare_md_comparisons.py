#!/usr/bin/env python
"""OPEN-1358: replay every stored Maryland comparison on the Mac replica with Maryland's cleaner before and after the
change, and prove no added or removed word is lost. Read only; the connection comes from the Mac's postgres container
(`docker exec ddp-openstates-postgres-1 printenv`), and the URL is never printed.

    python scripts/open1358_compare_md_comparisons.py CORE_ROOT OUT.json BEFORE_MD_PY

CORE_ROOT is the checkout with the new `openstates/ddp_states/md.py`; BEFORE_MD_PY is the old file
(`git show <base>:openstates/ddp_states/md.py > before_md.py`). Needs psycopg2.

Per comparison: the stored comparison must equal the recomputed "before" one (`stored_equal_before`, else the replica's
rule differs from the code's and the numbers do not mean what they say). Proof 1: per side, the letters (spaces and
paragraph labels out) and the paragraph labels of the cleaned text are what they were, and the new text is untouched
(`side_text_changed`, `labels_changed`: both must be 0). Proof 2: the changed lines the comparison no longer shows hold,
on its removed side and on its added side, the same letters and the same labels (`comparisons_with_a_lost_word` must be
0), and the new comparison shows no changed line the old one did not (`changed_lines_new_but_not_old` must be 0).
"""
import collections
import difflib
import importlib.util
import json
import subprocess
import sys

import psycopg2

sys.path.insert(0, sys.argv[1])
from openstates.ddp_states import md as new  # noqa: E402

spec = importlib.util.spec_from_file_location("md_old", sys.argv[3])
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)

LABEL = new._MD_PARAGRAPH_LABEL
KW = dict(
    is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf"
)


def container_env(name):
    cmd = ["docker", "exec", "ddp-openstates-postgres-1", "printenv", name]
    return subprocess.check_output(cmd).decode().strip()


def canon(text):
    return "".join(LABEL.sub("", text).split())


def labels(text):
    return ["".join(label.split()) for label in LABEL.findall(text)]


def diff(a, b):
    return list(difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm=""))


def changed(lines):
    return [
        line
        for line in lines
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ]


QUERY = """select d.id, d.bill_id, d.version_note, d.diff_from_previous_version, p.raw_text, d.raw_text
 from ddp_bill_version_document d join ddp_bill_version_document p on p.id = d.diff_baseline_id
 join opencivicdata_bill b on b.id = d.bill_id join opencivicdata_legislativesession s on s.id = b.legislative_session_id
 join opencivicdata_jurisdiction j on j.id = s.jurisdiction_id where j.name = 'Maryland' order by d.id"""

conn = psycopg2.connect(
    host="localhost",
    port=5433,
    dbname="openstates_rds_repl_20260911",
    user=container_env("POSTGRES_USER"),
    password=container_env("POSTGRES_PASSWORD"),
)
cur = conn.cursor("cur")
cur.itersize = 20
cur.execute(QUERY)

res = collections.OrderedDict(
    n=0,
    stored_equal_before=0,
    touched=0,
    lines_before=0,
    lines_after=0,
    touched_to_empty=0,
    side_text_changed=0,
    labels_changed=0,
    comparisons_with_a_lost_word=0,
    changed_lines_new_but_not_old=0,
)
detail = []
for (doc_id, bill, note, stored, ptext, rtext) in cur:
    res["n"] += 1
    po, ro = old.clean_text(ptext, rtext, **KW)
    pn, rn = new.clean_text(ptext, rtext, **KW)
    d_old, d_new = diff(po, ro), diff(pn, rn)
    if "\n".join(d_old) == (stored or ""):
        res["stored_equal_before"] += 1
    # proof 1: per side, the letters (spaces and labels out) and the labels are exactly what they were; the raw side
    # is untouched
    if canon(pn) != canon(po) or canon(rn) != canon(ro) or rn != ro:
        res["side_text_changed"] += 1
    if labels(pn) != labels(po):
        res["labels_changed"] += 1
    lines_old, lines_new = changed(d_old), changed(d_new)
    res["lines_before"] += len(lines_old)
    res["lines_after"] += len(lines_new)
    if d_old != d_new:
        res["touched"] += 1
        if lines_old and not lines_new:
            res["touched_to_empty"] += 1
    # proof 2: the changed lines the new comparison no longer shows (old minus new, as a multiset) hold, on the removed
    # side and on the added side, exactly the same letters (spaces and paragraph labels out, character counts) and the
    # same labels; and the new comparison shows no changed line the old one did not. So no added or removed word went
    # with them.
    drop = collections.Counter(lines_old) - collections.Counter(lines_new)
    extra = collections.Counter(lines_new) - collections.Counter(lines_old)
    removed = " ".join(
        line[1:] for line, times in drop.items() if line[0] == "-" for _ in range(times)
    )
    added = " ".join(
        line[1:] for line, times in drop.items() if line[0] == "+" for _ in range(times)
    )
    lost = collections.Counter(canon(removed)) != collections.Counter(
        canon(added)
    ) or labels(removed) != labels(added)
    res["changed_lines_new_but_not_old"] += sum(extra.values())
    if lost:
        res["comparisons_with_a_lost_word"] += 1
    detail.append(
        (
            doc_id,
            str(bill),
            note,
            len(lines_old),
            len(lines_new),
            int(lost),
            sum(extra.values()),
            len(drop),
        )
    )
print(json.dumps(res, indent=1))
with open(sys.argv[2], "w") as out:
    json.dump(detail, out)
