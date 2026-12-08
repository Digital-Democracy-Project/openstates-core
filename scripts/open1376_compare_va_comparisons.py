#!/usr/bin/env python
"""OPEN-1376: replay every stored Virginia comparison on the Mac replica with Virginia's cleaner before and after the
change, and count how much of each is noise. Read only; the connection comes from the Mac's postgres container
(`docker exec ddp-openstates-postgres-1 printenv`), and the URL is never printed.

    python scripts/open1376_compare_va_comparisons.py CORE_ROOT OUT.json BEFORE_VA_PY

CORE_ROOT is the checkout with the new `openstates/ddp_states/va.py`; BEFORE_VA_PY is the old file
(`git show <base>:openstates/ddp_states/va.py > before_va.py`). Needs psycopg2.

The classification of a changed line (blank, whitespace-only re-spacing, case-only, signature, bare header, dated
history, html junk, other) is the ticket's measuring script's, heuristic and per changed line, so counts are
approximate; it counts the same 5,002 comparisons of 13,808 as noise before the change. `stored_equal_before` must be
every comparison (else the replica's rule differs from the code's). `comparisons_with_a_lost_real_line` must be 0: no
line of a changed comparison that is not noise was dropped without the same words being shown on the other side.
"""
import collections
import difflib
import importlib.util
import json
import re
import subprocess
import sys

import psycopg2

sys.path.insert(0, sys.argv[1])
from openstates.ddp_states import va as new  # noqa: E402

spec = importlib.util.spec_from_file_location("va_old", sys.argv[3])
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)

MON = r"(January|February|March|April|May|June|July|August|September|October|November|December)"
SIG = re.compile(
    r"^(Approved|Agreed to by|Passed (by|the)|Speaker of the|Clerk of the (House|Senate)\b(?!.*(prepare|transmit))"
    r"|President of the Senate|Governor\b|Lieutenant Governor|ENROLLE ?D|ENGROSSED|REENROLLED|RE-?ENGROSSED"
    r"|CHAPTER \d+|Date:|Vetoed|Acts of Assembly)",
    re.I,
)
HDR = re.compile(
    r"^((H|S)[BJR]\s?\d+(ER|H\d|S\d)?|(2\d{3}\s+)?(SPECIAL SESSION [IV]+|RECONVENED SESSION|SESSION)"
    r"|\d{4}\s+(SESSION|SPECIAL SESSION [IV]+|RECONVENED SESSION)|\d+\s+of\s+\d+|Page \d+( of \d+)?|\d+"
    r"|[HS][BJR]\d+[A-Z]*ER)$",
    re.I,
)
DATED = re.compile(
    r"(^[^0-9§].{0,60}\b" + MON + r" \d{1,2}, \d{4}$|^Referred to Committee|Amendments in \[ \]"
    r"|^(House|Senate) (Amendments|agreed)|^(Read|Passed|Reported)\b)",
    re.I,
)
JUNK = re.compile(r"(msoCommentShow|styleSheets|dynCom|<!--|-->|mso-|</?(style|script)\b|@page|\.msocomtxt|font-family)", re.I)


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def kind(n):
    n = norm(n)
    if not n:
        return "blank"
    if JUNK.search(n):
        return "html_script_style_junk"
    if SIG.search(n):
        return "signature"
    if HDR.match(n):
        return "bare_header"
    if DATED.search(n):
        return "dated_history"
    return "other"


def container_env(name):
    cmd = ["docker", "exec", "ddp-openstates-postgres-1", "printenv", name]
    return subprocess.check_output(cmd).decode().strip()


def changed(a, b):
    return [
        line
        for line in difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="")
        if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")
    ]


def classify(lines):
    """The ticket's per-comparison count: a line that is the same after spacing, or after case, as a line on the other
    side is re-spacing or case-only; every other line is classified on its own."""
    plus = [line[1:] for line in lines if line[0] == "+"]
    minus = [line[1:] for line in lines if line[0] == "-"]
    pm = collections.Counter(norm(x) for x in plus if x.strip())
    mm = collections.Counter(norm(x) for x in minus if x.strip())
    common = pm & mm
    pl = collections.Counter(k.lower() for k in (pm - common).elements())
    ml = collections.Counter(k.lower() for k in (mm - common).elements())
    case_common = pl & ml
    cnt = collections.Counter()
    for side in (plus, minus):
        ws, cs = common.copy(), case_common.copy()
        for x in side:
            n = norm(x)
            if not n:
                cnt["blank"] += 1
            elif ws[n] > 0:
                ws[n] -= 1
                cnt["ws_only"] += 1
            elif cs[n.lower()] > 0:
                cs[n.lower()] -= 1
                cnt["case_only"] += 1
            else:
                cnt[kind(n)] += 1
    return cnt


QUERY = """select d.id, b.identifier, d.version_note, d.media_type, d.diff_from_previous_version, p.raw_text, d.raw_text,
 p.media_type from ddp_bill_version_document d join ddp_bill_version_document p on p.id = d.diff_baseline_id
 join opencivicdata_bill b on b.id = d.bill_id join opencivicdata_legislativesession s on s.id = b.legislative_session_id
 join opencivicdata_jurisdiction j on j.id = s.jurisdiction_id where j.name = 'Virginia'
 and d.diff_from_previous_version is not null and d.diff_from_previous_version <> '' order by d.id"""

conn = psycopg2.connect(
    host="localhost",
    port=5433,
    dbname="openstates_rds_repl_20260911",
    user=container_env("POSTGRES_USER"),
    password=container_env("POSTGRES_PASSWORD"),
)
conn.set_session(readonly=True)
cur = conn.cursor("cur")
cur.itersize = 50
cur.execute(QUERY)

res = collections.OrderedDict(
    n=0, stored_equal_before=0, changed_lines_before=0, changed_lines_after=0, noise95_before=0, noise95_after=0,
    noise95_enrolled_chaptered_before=0, noise95_enrolled_chaptered_after=0, empty_after=0,
    comparisons_with_more_lines_after=0, comparisons_with_a_lost_real_line=0,
)
pat = {"before": collections.Counter(), "after": collections.Counter()}
detail = []
for (doc_id, ident, note, mt, stored, ptext, rtext, pmt) in cur:
    res["n"] += 1
    kw = dict(is_bill=True, prior_media_type=pmt, cur_media_type=mt)
    po, ro = old.clean_text(ptext, rtext, **kw)
    pn, rn = new.clean_text(ptext, rtext, **kw)
    lb, la = changed(po, ro), changed(pn, rn)
    if "\n".join(difflib.unified_diff(po.splitlines(), ro.splitlines(), lineterm="")) == stored:
        res["stored_equal_before"] += 1
    res["changed_lines_before"] += len(lb)
    res["changed_lines_after"] += len(la)
    res["comparisons_with_more_lines_after"] += int(len(la) > len(lb))
    res["empty_after"] += int(not la)
    ec = note in ("Enrolled", "Chaptered")
    for key, lines in (("before", lb), ("after", la)):
        c = classify(lines)
        pat[key].update(c)
        t = sum(c.values())
        if t and (t - c["other"]) / t >= 0.95:
            res["noise95_" + key] += 1
            res["noise95_enrolled_chaptered_" + key] += int(ec)
    # a real changed line that is no longer shown must be shown on the other side with the same words (a re-indented line)
    nw = lambda line: (line[0], norm(line[1:]))  # noqa: E731
    gone = collections.Counter(nw(x) for x in lb if kind(x[1:]) == "other") - collections.Counter(nw(x) for x in la)
    gm = collections.Counter(t for (s, t), n in gone.items() if s == "-" for _ in range(n))
    gp = collections.Counter(t for (s, t), n in gone.items() if s == "+" for _ in range(n))
    lost = gm != gp
    res["comparisons_with_a_lost_real_line"] += int(lost)
    detail.append((doc_id, ident, note, len(lb), len(la), int(lost)))
print(json.dumps(res, indent=1))
for key in pat:
    print(key, json.dumps(dict(pat[key])))
with open(sys.argv[2], "w") as out:
    json.dump(detail, out)
