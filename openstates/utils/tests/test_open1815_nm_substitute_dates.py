"""
OPEN-1815: New Mexico, two committee substitutes of one bill with the site's dates (nmlegis.gov bill page, the date printed beside
each link, OPEN-1817 will store it as the version date) and the "SFC Amendment for HB2" scan.

Ordering: NO new code. `version_sort_key` already ranks a version as (stage, date-or-empty, ordinal, document number): the stored
date is a same-stage tiebreaker for every state whose `version_rank` does not say otherwise, and `version_rank(note, origin)` cannot
see the date anyway. So once the scraper stores the page date the five bills order by it, and until then (date empty, as on the
Mac replica today) they tie exactly as before. These tests pin both halves for the five bills, so a later change to the key (or a
New Mexico `version_rank` that overrides a stored date) fails here.

The fixture `fixtures/open1815_nm_five_bills.json` was read on the Mac replica (2026-12-23, select only): every version of the 2026
bills SB 261, SB 151, HB 153, SB 20 and HB 2 (note, addresses; `stored_date` is empty on all 21). The dates are SIMULATED here, not
stored, from `notes-for-ramon/nm-tie-breaker-info-20261223.md` (what nmlegis.gov prints beside each link, read once by a person).
"""
import json
import os
import random

import pytest

from openstates.utils.tests._open1803_rule_states import RULE_STATES
from openstates.utils.version_ordering import is_bill_version, origin_chamber, version_sort_key

with open(os.path.join(os.path.dirname(__file__), "fixtures", "open1815_nm_five_bills.json")) as _f:
    BILLS = json.load(_f)

# The date nmlegis.gov prints beside each paper (year 2026). Notes not listed have no date here (introduced, Final Version,
# Amendments in Context).
SITE_DATES = {
    "SB 261": {"PP substitute": "2026-02-07", "RU substitute": "2026-02-11", "JU substitute": "2026-02-14"},
    "SB 151": {"CT substitute": "2026-02-09", "FC substitute": "2026-02-14"},
    "HB 153": {"EN substitute": "2026-02-03", "AF substitute": "2026-02-14"},
    "SB 20": {"PA substitute": "2026-02-07", "CT substitute": "2026-02-11"},
}
# The committee substitutes, oldest first by the site's dates, and the one the site shows last.
SUBSTITUTE_ORDER = {
    "SB 261": ["PP substitute", "RU substitute", "JU substitute"],
    "SB 151": ["CT substitute", "FC substitute"],
    "HB 153": ["EN substitute", "AF substitute"],
    "SB 20": ["PA substitute", "CT substitute"],
}


def _key(ident, v, dates):
    date = dates.get(ident, {}).get(v["note"], v["stored_date"])
    return version_sort_key(v["note"], date, v["urls"], origin_chamber(ident), "New Mexico")


def _substitutes(ident, versions, dates):
    """The committee substitutes of a bill in key order, whatever order `versions` came in (stable sort, as production)."""
    ordered = sorted(versions, key=lambda v: _key(ident, v, dates))
    return [v["note"] for v in ordered if v["note"].endswith(" substitute")]


def _read_orders(versions):
    yield "forward", list(versions)
    yield "reversed", list(reversed(versions))
    for seed in (1, 2, 3, 4, 5):
        shuffled = list(versions)
        random.Random(seed).shuffle(shuffled)
        yield f"shuffled{seed}", shuffled


def test_fixture_is_the_real_undated_data():
    assert set(BILLS) == {"SB 261", "SB 151", "HB 153", "SB 20", "HB 2"}
    assert all(v["stored_date"] == "" for vs in BILLS.values() for v in vs)
    assert sum(len(vs) for vs in BILLS.values()) == 21


@pytest.mark.parametrize("ident", sorted(SUBSTITUTE_ORDER))
def test_with_the_stored_date_the_later_substitute_wins_in_every_read_order(ident):
    for name, versions in _read_orders(BILLS[ident]):
        assert _substitutes(ident, versions, SITE_DATES) == SUBSTITUTE_ORDER[ident], (ident, name)


@pytest.mark.parametrize("ident", sorted(SUBSTITUTE_ORDER))
def test_stage_and_the_other_papers_keep_their_place(ident):
    for name, versions in _read_orders(BILLS[ident]):
        notes = [v["note"] for v in sorted(versions, key=lambda v: _key(ident, v, SITE_DATES))]
        known = [n for n in notes if n != "Amendments in Context"]  # stage unknown: outside the lineage, ordered by main's rule
        assert known[0] == "introduced version", (ident, name, notes)
        if "Final Version" in known:  # SB 261 has no final text yet
            assert known[-1] == "Final Version", (ident, name, notes)
        assert known[-2 if "Final Version" in known else -1] == SUBSTITUTE_ORDER[ident][-1], (ident, name, notes)


def test_dates_move_only_the_tied_substitutes():
    """Every pair of one bill's papers that main already ordered (different stage, or different ordinal) keeps its order."""
    for ident, versions in BILLS.items():
        for x in versions:
            for y in versions:
                kx, ky = _key(ident, x, {}), _key(ident, y, {})
                if kx < ky:
                    assert _key(ident, x, SITE_DATES) < _key(ident, y, SITE_DATES), (ident, x["note"], y["note"])


@pytest.mark.parametrize("ident", sorted(SUBSTITUTE_ORDER))
def test_no_stored_date_is_main_behaviour_a_tie_at_the_top_that_read_order_decides(ident):
    """Until OPEN-1817 is live and New Mexico is rescraped the date is empty: the last two substitutes tie on the whole key, so the one
    the bill shows last follows the read order (the PP draft of SB 261 already sits below both since OPEN-1813)."""
    versions = BILLS[ident]
    keys = {v["note"]: _key(ident, v, {}) for v in versions}
    first, second = SUBSTITUTE_ORDER[ident][-2:]
    assert keys[first] == keys[second]
    forward = _substitutes(ident, versions, {})
    backward = _substitutes(ident, list(reversed(versions)), {})
    assert forward[-1] != backward[-1]


def test_a_substitute_with_no_date_sorts_before_a_dated_one_nothing_is_guessed():
    """One substitute dated and the other not (a partial rescrape): the dated one sorts later."""
    dates = {"SB 151": {"CT substitute": "2026-02-09"}}
    for name, versions in _read_orders(BILLS["SB 151"]):
        assert _substitutes("SB 151", versions, dates) == ["FC substitute", "CT substitute"], name


@pytest.mark.parametrize("bad", ["2/14", "02/14/2026", "February 14, 2026", "2026-2-14", "x"])
def test_a_date_that_is_not_iso_is_ignored_not_guessed(bad):
    dates = {"SB 151": {"CT substitute": "2026-02-09", "FC substitute": bad}}
    fc = next(v for v in BILLS["SB 151"] if v["note"] == "FC substitute")
    assert _key("SB 151", fc, dates)[1] == ""


def test_the_date_is_used_for_new_mexico_the_way_it_is_for_every_state():
    """The pair order comes from the shared key, not a New Mexico rule: Michigan's identical notes order the same way."""
    a = version_sort_key("JU substitute", "2026-02-14", [], None, "Michigan")
    b = version_sort_key("JU substitute", "2026-02-11", [], None, "Michigan")
    assert a > b
    assert "New Mexico" in RULE_STATES


# ── HB 2: "SFC Amendment for HB2" (HB0002FCS.pdf), a scan with no text ─────────────────────────────────────────────────

BLANK_SCAN = "\x0c" * 285  # what the archive stored: one form feed per page, 285 pages
REAL_SHORT = (  # the first lines of SB 35's FC substitute (868 characters in all): short, but a real bill text
    "SENATE BILL 35\n57TH LEGISLATURE - STATE OF NEW MEXICO - SECOND SESSION, 2026\nAN ACT\nRELATING TO COURTS; "
    "CREATING ADDITIONAL JUDGESHIPS IN THE FIRST\nAND SECOND JUDICIAL DISTRICTS; DECLARING AN EMERGENCY."
)


def test_a_new_mexico_paper_whose_text_is_whitespace_only_is_not_a_version():
    assert is_bill_version("New Mexico", "FC substitute", None, BLANK_SCAN) is False
    assert is_bill_version("New Mexico", "FC substitute", None, "  \n \t ") is False


def test_papers_with_text_or_no_stored_text_stay_versions():
    assert is_bill_version("New Mexico", "FC substitute", None, REAL_SHORT) is True
    assert is_bill_version("New Mexico", "introduced version", None, "x") is True
    assert is_bill_version("New Mexico", "FC substitute", None, None) is True
    assert is_bill_version("New Mexico", "FC substitute", None, "") is True
    assert is_bill_version("New Mexico", "FC substitute") is True


def test_amendments_in_context_is_still_not_a_version_by_its_note():
    assert is_bill_version("New Mexico", "Amendments in Context", None, REAL_SHORT) is False


@pytest.mark.parametrize("state", ["Michigan", "Ohio", "Texas", "Florida", "Virginia"])
def test_other_states_keep_a_blank_paper_as_a_version(state):
    assert is_bill_version(state, "FC substitute", None, BLANK_SCAN) is True


def test_hb2_has_one_substitute_once_the_scan_is_out():
    hb2 = BILLS["HB 2"]
    versions = [v["note"] for v in hb2 if is_bill_version("New Mexico", v["note"], None, BLANK_SCAN if v["note"] == "FC substitute" else REAL_SHORT)]
    assert sorted(versions) == ["AF substitute", "Final Version", "introduced version"]


def test_the_scan_rule_touches_no_sort_key():
    """The whole undated New Mexico key, as core main gives it: introduced (0), a substitute (1, 0.0), the PP draft (1, -0.5), final (3)."""
    for ident, versions in BILLS.items():
        for v in versions:
            note = v["note"]
            if note == "Amendments in Context":
                continue
            ordinal = -0.5 if note == "PP substitute" else 0.0
            stage = {"introduced version": 0, "Final Version": 3}.get(note, 1)
            assert version_sort_key(note, "", v["urls"], origin_chamber(ident), "New Mexico") == (stage, "", ordinal, 0), (ident, note)
