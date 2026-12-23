"""
OPEN-1814: a New Hampshire amendment paper whose stored text is the "A PDF is not on file" notice is not a bill version
(`ddp_states/nh.py` `AMENDMENT_TEXT_OPENING`, read by `version_ordering.is_bill_version`), so it never counts when the
latest version is picked and a paper filed later with real text does.

`fixtures/open1814_nh_versions.json.gz` is every New Hampshire bill on the Mac replica (2026-12-23: 1,574 bills, 3,173
versions; notes only). `row` = the database's physical row order within the bill, `not_a_version` = a stored document of
the version is already flagged `is_bill_version=false` (api-v3 leaves it out), `stub` = a stored document of the version
holds the notice text (243 versions, all flagged a version today), `length` = the longest stored text.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import nh
from openstates.utils.tests._open1803_rule_states import RULE_STATES
from openstates.utils.version_ordering import (
    STAGE_UNKNOWN,
    is_bill_version,
    origin_chamber,
    version_sort_key,
    version_stage,
)

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")


def _load(name):
    with gzip.open(os.path.join(_HERE, name), "rt") as f:
        return json.load(f)


BILLS = _load("open1814_nh_versions.json.gz")
OTHER = _load("open1806_other_state_keys.json.gz")
NH = "New Hampshire"
# the stored text of every one of the 243 papers, as the archive read it before OPEN-1790 (the page's notice only)
STUB = (
    "\r\n            New Bill Status Search\r\n        \n\r\n                A PDF is not on file for this bill — the text "
    "is shown below instead.\r\n            \n"
)
REAL = "AN ACT relative to the amendment of a thing.\n\nBe it Enacted by the Senate and House of Representatives."


def _candidates(b, drop_stub):
    """The versions api-v3 would consider for "latest": a known stage and no stored document flagged not a version."""
    return [
        v
        for v in b["versions"]
        if version_stage(NH, v["note"], None)[0] != STAGE_UNKNOWN
        and not v["not_a_version"]
        and not (drop_stub and v["stub"])
    ]


def _tied_top(b, drop_stub):
    keys = [version_sort_key(v["note"], "", [], origin_chamber(b["bill"]), NH) for v in _candidates(b, drop_stub)]
    return bool(keys) and keys.count(max(keys)) > 1


def _latest(b, versions, drop_stub):
    ordered = sorted(
        [v for v in versions if v in _candidates(b, drop_stub)],
        key=lambda v: version_sort_key(v["note"], "", [], origin_chamber(b["bill"]), NH),
    )
    return ordered[-1]["note"], ordered[-1]["length"]


def test_the_notice_text_is_not_a_bill_version_in_new_hampshire_only():
    assert nh.AMENDMENT_TEXT_OPENING.match(STUB)
    assert is_bill_version(NH, "Amendment: # 2025-0366s", "A title", STUB) is False
    assert is_bill_version(NH, "Amendment: # 2025-0366s", None, "  \n" + STUB.lstrip()) is False
    assert is_bill_version(NH, "Amendment: # 2025-0366s", None, STUB.replace("\r\n", "\n")) is False


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        REAL,
        "AMENDMENT 2025-0366s\nAmend RSA 1:1 by replacing it with the following:\n",
        "Amendment text.\nNew Bill Status Search\nA PDF is not on file for this bill",  # the words are not the opening
        "New Bill Status Search\nSearch results",  # the page header alone
        "A PDF is not on file for this bill",  # no page header
        STUB + "\nAMENDMENT 2025-0366s\nAmend RSA 1:1 by replacing it with the following:\n1 Section.\n",  # notice, then a paper
        STUB.replace("instead.", "instead.\nAmend RSA 1:1 by striking it."),
        STUB.replace("the text is shown below instead.", ""),  # not the whole notice
    ],
)
def test_only_the_notice_opening_is_excluded(text):
    assert is_bill_version(NH, "Amendment: # 2025-0366s", None, text) is True


def test_no_text_and_every_other_note_keep_the_old_answer():
    assert is_bill_version(NH, "Introduced", "A title", STUB) is False  # the text decides, whatever the note
    assert is_bill_version(NH, "Introduced", "A title", None) is True
    assert is_bill_version(NH, "Introduced", "A title") is True


def test_no_other_jurisdiction_reads_the_notice_as_not_a_version():
    names = {o[0] for o in OTHER} | set(RULE_STATES)
    names.discard(NH)
    assert len(names) >= 45
    for name in sorted(names):
        assert is_bill_version(name, "Introduced", None, STUB) is True, name


def test_other_states_keep_the_whole_sort_key():
    others = [o for o in OTHER if o[0] not in RULE_STATES]
    assert len(others) > 1000
    changed = [(state, note) for state, note, origin, key in others if list(version_sort_key(note, "", [], origin, state)) != key]
    assert changed == []


def test_the_fixture_has_243_notice_papers_all_flagged_a_version_today():
    stubs = [v for b in BILLS for v in b["versions"] if v["stub"]]
    assert len(stubs) == 243
    assert not any(v["not_a_version"] for v in stubs)
    assert all(v["note"].startswith("Amendment: # ") and v["length"] == 149 for v in stubs)


def test_the_top_of_45_bills_was_tied_and_now_only_6_are():
    before = [b for b in BILLS if _tied_top(b, drop_stub=False)]
    after_bills = [b for b in BILLS if _tied_top(b, drop_stub=True)]
    assert len(before) == 45
    assert len(after_bills) == 6
    # three are the shape the names cannot decide (OPEN-1806, left tied on purpose); three are bills whose notice papers
    # hid a tie between two real committee-report papers ("Ought to Pass with Amendment" and "... Amendments")
    assert sorted(b["bill"] for b in after_bills) == ["HB 1130", "HB 1542", "HB 155", "HB 1571", "HB 266", "HB 639"]
    # a bill that was not tied does not become tied
    assert all(_tied_top(b, drop_stub=False) for b in after_bills)


def test_122_bills_change_their_latest_to_a_real_paper_in_every_row_order():
    changed = 0
    for b in BILLS:
        if not any(v["stub"] for v in b["versions"]):
            continue
        rows = sorted(b["versions"], key=lambda v: v["row"])
        for order in (rows, rows[::-1]):
            note, length = _latest(b, order, drop_stub=True)
            assert length > 149 or length == 0, b["bill"]
            assert not (note.startswith("Amendment: # ") and length == 149)
        changed += _latest(b, rows, drop_stub=False)[1] == 149
    assert changed == 122


def test_a_bill_with_no_notice_paper_is_decided_exactly_as_before():
    for b in BILLS:
        if any(v["stub"] for v in b["versions"]):
            continue
        assert _candidates(b, drop_stub=False) == _candidates(b, drop_stub=True)


def _doc_flag(note, text, siblings=()):
    return is_bill_version(NH, note, None, text, siblings)


def test_the_same_bill_with_a_notice_paper_and_then_a_real_paper_ends_on_the_real_one():
    """Introduced, then an amendment paper that is only the notice, then the House's real "As Amended" text."""
    bill = "HB 100"
    papers = [
        {"note": "Introduced", "text": REAL},
        {"note": "Amendment: # 2026-0100h", "text": STUB},
        {"note": "As Amended by the House", "text": REAL},
    ]

    def latest(rows):
        kept = [p for p in rows if _doc_flag(p["note"], p["text"])]
        return sorted(kept, key=lambda p: version_sort_key(p["note"], "", [], origin_chamber(bill), NH))[-1]["note"]

    for rows in (papers, papers[::-1]):
        assert latest(rows) == "As Amended by the House"
    # with the notice paper counted (before this change) it outranked the real "As Amended" paper
    assert version_sort_key("Amendment: # 2026-0100h", "", [], "house", NH) > version_sort_key(
        "As Amended by the House", "", [], "house", NH
    )
    # the amendment paper itself, read again with its real text, counts as a version again
    papers[1]["text"] = REAL
    for rows in (papers, papers[::-1]):
        assert latest(rows) == "Amendment: # 2026-0100h"


def test_a_bill_holding_only_notice_papers_and_its_introduced_text_ends_on_the_introduced_text():
    kept = [p for p in ({"note": "Introduced", "text": REAL}, {"note": "Amendment: # 2026-0100h", "text": STUB}) if _doc_flag(p["note"], p["text"])]
    assert [p["note"] for p in kept] == ["Introduced"]


def test_random_row_orders_give_the_same_latest():
    rng = random.Random(1814)
    for b in BILLS:
        if not any(v["stub"] for v in b["versions"]) or _tied_top(b, drop_stub=True):
            continue
        rows = b["versions"]
        want = _latest(b, rows, drop_stub=True)
        for _ in range(4):
            assert _latest(b, rng.sample(rows, len(rows)), drop_stub=True) == want, b["bill"]
