"""
OPEN-1802: Ohio's versions that tie on stage and ordinal are ordered by the legislature's own version number in the address
(`.../legislation/sb120/03_RH/pdf/` -> 3), so a bill's latest version never depends on database row order.

The fixture `fixtures/open1802_oh_versions.json.gz` is every Ohio version on the Mac replica (2026-12-22: 2,738 bills,
5,254 versions; notes and addresses only, `row` = the database's physical row order, which the old key left standing).
`fixtures/open1802_other_state_addresses.json.gz` is up to two addresses of every address shape of every other state
(4,252 addresses of 48 jurisdictions) with `document_number`'s answer on main before this change.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import oh
from openstates.utils import version_ordering
from openstates.utils.version_ordering import (
    STAGE_UNKNOWN,
    document_number,
    note_stage,
    origin_chamber,
    version_sort_key,
)

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
_BASE = "https://search-prod.lis.state.oh.us/api/v1/general_assembly_136/legislation"


def _load(name):
    with gzip.open(os.path.join(_HERE, name), "rt") as f:
        return json.load(f)


OHIO = _load("open1802_oh_versions.json.gz")
OTHER = _load("open1802_other_state_addresses.json.gz")


def _links(bill, number, code):
    return [f"{_BASE}/{bill}/{number:02d}_{code}/pdf/", f"{_BASE}/{bill}/{number:02d}_{code}/html/"]


def _key(bill, v):
    return version_sort_key(v["note"], "", v["urls"], origin_chamber(bill.split(" #")[0]), "Ohio")


def _number(v):
    # the legislature's number as the address spells it; the largest when one stored version holds two issues
    return max(int(u.split("/")[-3][:2]) for u in v["urls"])


def test_document_number_reads_the_version_segment_of_the_address():
    assert document_number(_links("sb120", 0, "IN")) == 0
    assert document_number([f"{_BASE}/sb120/03_RH/pdf/"]) == 3
    assert document_number([f"{_BASE}/sb120/06_PH/html/"]) == 6
    assert document_number(_links("hcr7", 12, "RCH")) == 12


def test_pdf_and_html_links_of_a_version_give_the_same_number():
    for n, code in [(1, "RS"), (3, "RH"), (6, "PH")]:
        pdf, html = _links("sb120", n, code)
        assert document_number([pdf]) == document_number([html]) == document_number([pdf, html]) == n


def test_a_reissued_note_holding_two_numbers_takes_the_larger():
    # SB 306 "As Reported by the House Insurance Committee" holds 03_RH and 05_RH
    assert document_number(_links("sb306", 3, "RH") + _links("sb306", 5, "RH")) == 5


@pytest.mark.parametrize(
    "url",
    [
        "",
        None,
        f"{_BASE}/sb120/pdf/",
        f"{_BASE}/sb120/3_RH/pdf/",  # one digit
        f"{_BASE}/sb120/003_RH/pdf/",
        f"{_BASE}/sb120/03_rh/pdf/",  # code is upper case in every stored address
        f"{_BASE}/sb120/03_RH/docx/",
        f"{_BASE}/sb120/03_RH/pdf",  # no trailing slash
        f"{_BASE}/sb120/03_RH/pdf/extra",
        "http://search-prod.lis.state.oh.us/api/v1/general_assembly_136/legislation/sb120/03_RH/pdf/",
        "https://evil.search-prod.lis.state.oh.us/api/v1/general_assembly_136/legislation/sb120/03_RH/pdf/",
        "https://example.com/search-prod.lis.state.oh.us/api/v1/general_assembly_136/legislation/sb120/03_RH/pdf/",
        "https://search-prod.lis.state.oh.us.example.com/api/v1/general_assembly_136/legislation/sb120/03_RH/pdf/",
        "https://legislature.ohio.gov/legislation/136/sb120/03_RH/pdf/",
        "https://lis.blob.core.windows.net/files/03_RH.pdf",
    ],
)
def test_an_address_that_is_not_the_ohio_shape_gives_zero(url):
    assert document_number([url]) == 0


def test_the_address_does_not_depend_on_the_jurisdiction_argument():
    # selected by address, as Arizona's, Georgia's and Virginia's are: a Michigan version never has such an address
    links = _links("sb120", 3, "RH")
    assert version_sort_key("As Passed by the Senate", "", links, None, "Michigan")[3] == 3


def test_every_ohio_version_is_in_the_fixture_with_an_address():
    assert len(OHIO) == 2738
    assert sum(len(b["versions"]) for b in OHIO) == 5254
    assert all(v["urls"] for b in OHIO for v in b["versions"])
    assert all(note_stage(v["note"])[0] != STAGE_UNKNOWN for b in OHIO for v in b["versions"])
    assert all(document_number(v["urls"]) == _number(v) > -1 for b in OHIO for v in b["versions"])


def test_every_ohio_bill_sorts_the_same_in_every_row_order_and_the_top_is_never_a_tie():
    rng = random.Random(1802)
    for b in OHIO:
        versions = b["versions"]
        expected = None
        orders = [versions, versions[::-1]] + [rng.sample(versions, len(versions)) for _ in range(4)]
        for rows in orders:
            ordered = sorted(rows, key=lambda v: _key(b["bill"], v))
            ids = [v["row"] for v in ordered]
            expected = expected or ids
            assert ids == expected, b["bill"]
        keys = [_key(b["bill"], v) for v in versions]
        assert len(set(keys)) == len(keys), b["bill"]  # every version has its own place


def test_the_order_is_the_legislatures_code_order_except_where_stage_and_ordinal_decide():
    """2,717 of 2,738 bills come out in the legislature's order 00, 01, 02 ... The other 21 are decided by the stage and
    ordinal part of the key, which this change leaves alone: 10 have "As Concurred by the <chamber>" (a stage after "As
    Enrolled", though the legislature numbers it before) and 11 resolutions have both chambers' adoptions after both
    committee reports (OPEN-1452's rule: an adoption ranks 0.3, after every 0.25)."""
    off = []
    for b in OHIO:
        ordered = sorted(b["versions"], key=lambda v: _key(b["bill"], v))
        numbers = [_number(v) for v in ordered]
        if numbers != sorted(numbers):
            off.append(b)
    assert len(off) == 21
    for b in off:
        notes = " ".join(v["note"] for v in b["versions"])
        assert "As Concurred by" in notes or "As Adopted by" in notes, b["bill"]
    assert sum("As Concurred by" in " ".join(v["note"] for v in b["versions"]) for b in off) == 10


def test_the_latest_version_of_205_tied_bills_no_longer_depends_on_row_order():
    """Without the number (key[:3], the old key's own first three elements) the top of 205 of the 2,738 bills is a tie
    between two or more versions; with it, no bill's top is a tie, and the latest is the highest legislature number."""
    tied_before = 0
    for b in OHIO:
        old = [_key(b["bill"], v)[:3] for v in b["versions"]]
        if old.count(max(old)) > 1:
            tied_before += 1
    assert tied_before == 205
    changed_in_row_order = changed_with_reversed_rows = 0
    for b in OHIO:
        fwd = sorted(b["versions"], key=lambda v: _key(b["bill"], v)[:3])[-1]
        rev = sorted(b["versions"][::-1], key=lambda v: _key(b["bill"], v)[:3])[-1]
        new = sorted(b["versions"], key=lambda v: _key(b["bill"], v))[-1]
        changed_in_row_order += fwd["row"] != new["row"]
        changed_with_reversed_rows += rev["row"] != new["row"]
    # the replica's own row order happened to be the legislature's for all but two bills (HB 392 and HB 687, whose
    # "As Reported" holds a re-issue 03_RH after its 02_RCH); read backwards, 203 of the 205 would have a different latest
    assert changed_in_row_order == 2
    assert changed_with_reversed_rows == 203


def test_sb120_latest_is_the_house_passed_version():
    sb120 = [b for b in OHIO if b["bill"].startswith("SB 120 #")]
    assert sb120
    for b in sb120:
        if len(b["versions"]) == 7:
            ordered = sorted(b["versions"][::-1], key=lambda v: _key(b["bill"], v))
            assert ordered[-1]["note"] == "As Passed by the House"
            assert [_number(v) for v in ordered] == [0, 1, 2, 3, 4, 5, 6]


def test_adoption_still_ranks_after_the_committee_reports_whatever_their_numbers():
    """OPEN-1452: the stage and ordinal part is untouched, so an adoption numbered 02 still follows a report numbered 03."""
    assert oh.version_rank("As Adopted by the House", "house") == (2, 0.3)
    report = version_sort_key("As Reported by the Senate Education Committee", "", _links("hcr7", 3, "RS"), "house", "Ohio")
    adopted = version_sort_key("As Adopted by the House", "", _links("hcr7", 2, "AH"), "house", "Ohio")
    assert report[:3] == (2, "", 0.25) and adopted[:3] == (2, "", 0.3)
    assert adopted > report
    # and with equal ordinals the number decides
    a = version_sort_key("As Passed by the Senate", "", _links("hb1", 2, "PS"), "house", "Ohio")
    b = version_sort_key("As Reported by the House Rules Committee", "", _links("hb1", 5, "RH"), "house", "Ohio")
    assert a[:3] == b[:3] and a < b


def test_no_other_state_changes():
    assert len(OTHER) == 4252
    assert len({row[0] for row in OTHER}) >= 45
    for jurisdiction, url, before in OTHER:
        assert "lis.state.oh.us" not in url and "legislature.ohio.gov" not in url
        assert document_number([url]) == before, (jurisdiction, url)


def test_the_ohio_pattern_matches_no_other_states_address():
    for jurisdiction, url, _ in OTHER:
        assert not version_ordering._OH_VERSION_NUMBER_RE.match(url), (jurisdiction, url)
