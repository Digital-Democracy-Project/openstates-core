"""OPEN-1673: Indiana's versions are ordered by the legislature's own print number (openstates/ddp_states/in.py,
utils/version_ordering.py `document_number` and `version_sort_key`).

The names and links are stored Indiana versions of the 124th General Assembly (2026) from the Mac replica, read
2026-12-13 for the five bills Research Questions named (OPEN-1085 comment 32986). The expected order is the print number
in each file name (the legislature's own order of publication), not code under test. Before the fix every one of these
bills had two versions with the same sort key, and the second house's committee report ranked before the first house's
engrossed print.
"""
import itertools

import pytest  # type: ignore
from openstates.utils.version_ordering import document_number, version_sort_key

BASE = "https://iga.in.gov/pdf-documents/124/2026/"


def _house(bill, *names):
    return [BASE + "house/bills/%s/%s.%s.pdf" % (bill, bill, n) for n in names]


def _senate(bill, *names):
    return [BASE + "senate/bills/%s/%s.%s.pdf" % (bill, bill, n) for n in names]


# bill -> [(stored note, its links)] in the TRUE order (print numbers 01, 02, ...)
BILLS = {
    "HB 1348": [
        ("Introduced House Bill (H)", _house("HB1348", "01.INTR")),
        ("House Bill (H)", _house("HB1348", "02.COMH")),
        ("Engrossed House Bill (S)", _house("HB1348", "03.ENGH")),  # print 3: the House's engrossed print
        ("House Bill (S)", _house("HB1348", "04.COMS", "05.COMS")),  # prints 4 and 5: the Senate committee's
        ("Engrossed House Bill (H)", _house("HB1348", "06.ENGS")),
        ("Enrolled House Bill (H)", _house("HB1348", "07.ENRS")),
    ],
    "HB 1200": [
        ("Introduced House Bill (H)", _house("HB1200", "01.INTR")),
        ("House Bill (H)", _house("HB1200", "02.COMH")),
        ("Engrossed House Bill (S)", _house("HB1200", "03.ENGH")),
        ("House Bill (S)", _house("HB1200", "04.COMS")),
        ("Engrossed House Bill (H)", _house("HB1200", "05.ENGS")),
        ("Enrolled House Bill (H)", _house("HB1200", "06.ENRS")),
    ],
    "HB 1377": [
        ("Introduced House Bill (H)", _house("HB1377", "01.INTR")),
        ("House Bill (H)", _house("HB1377", "02.COMH")),
        ("Engrossed House Bill (S)", _house("HB1377", "03.ENGH")),
        ("House Bill (S)", _house("HB1377", "04.COMS")),
        ("Engrossed House Bill (H)", _house("HB1377", "05.ENGS")),
        ("Enrolled House Bill (H)", _house("HB1377", "06.ENRS")),
    ],
    "SB 277": [
        ("Introduced Senate Bill (S)", _senate("SB0277", "01.INTR")),
        ("Senate Bill (S)", _senate("SB0277", "02.COMS", "03.COMS")),
        ("Engrossed Senate Bill (H)", _senate("SB0277", "04.ENGS")),
        ("Senate Bill (H)", _senate("SB0277", "05.COMH")),
        ("Engrossed Senate Bill (S)", _senate("SB0277", "06.ENGH")),
        ("Enrolled Senate Bill (S)", _senate("SB0277", "07.ENRH")),
    ],
    # one version holds two prints (04.ENGS and 07.ENGH): the last file stands for it, so it follows 06.COMH
    "SB 76": [
        ("Introduced Senate Bill (S)", _senate("SB0076", "01.INTR")),
        ("Senate Bill (S)", _senate("SB0076", "02.COMS", "03.COMS")),
        ("Engrossed Senate Bill (H)", _senate("SB0076", "05.ENGS")),
        ("Senate Bill (H)", _senate("SB0076", "06.COMH")),
        ("Engrossed Senate Bill (S)", _senate("SB0076", "04.ENGS", "07.ENGH")),
        ("Enrolled Senate Bill (S)", _senate("SB0076", "08.ENRH")),
    ],
    "HCR 1": [
        ("Introduced House Resolution (H)", [BASE + "house/resolutions/HC0001/HC0001.01.INTR.pdf"]),
        ("House Resolution (S)", [BASE + "house/resolutions/HC0001/HC0001.02.COMH.pdf"]),
        ("House Resolution (H)", [BASE + "house/resolutions/HC0001/HC0001.03.COMS.pdf"]),
    ],
}


def _order(versions):
    """The notes of `versions` as the sort puts them."""
    return [n for n, u in sorted(versions, key=lambda v: version_sort_key(v[0], None, v[1], None, "Indiana"))]


@pytest.mark.parametrize("bill", BILLS)
def test_versions_come_out_in_print_order_whatever_order_the_rows_arrive_in(bill):
    true_order = [n for n, _ in BILLS[bill]]
    for arrival in itertools.permutations(BILLS[bill]):
        assert _order(list(arrival)) == true_order


@pytest.mark.parametrize("bill", BILLS)
def test_no_two_versions_of_a_bill_share_a_sort_key(bill):
    keys = [version_sort_key(n, None, u, None, "Indiana") for n, u in BILLS[bill]]
    assert len(set(keys)) == len(keys)


def test_the_second_house_committee_report_follows_the_first_house_engrossed_print():
    engrossed = version_sort_key("Engrossed House Bill (S)", None, BILLS["HB 1348"][2][1], None, "Indiana")
    committee = version_sort_key("House Bill (S)", None, BILLS["HB 1348"][3][1], None, "Indiana")
    assert engrossed < committee


def test_same_note_two_houses_tie_no_more():
    # "Engrossed Senate Bill (H)" (04.ENGS) and "(S)" (06.ENGH) share a stage; the print number splits them
    a = version_sort_key("Engrossed Senate Bill (H)", None, BILLS["SB 277"][2][1], None, "Indiana")
    b = version_sort_key("Engrossed Senate Bill (S)", None, BILLS["SB 277"][4][1], None, "Indiana")
    assert a < b


def test_print_number_from_a_link():
    assert document_number(_house("HB1348", "04.COMS")) == 4
    assert document_number(_house("HB1348", "04.COMS", "05.COMS")) == 5  # the last print stands for the version
    assert document_number(_senate("SB0076", "07.ENGH", "04.ENGS")) == 7  # whatever the order of the links
    assert document_number([BASE + "house/resolutions/HC0001/HC0001.03.COMS.pdf"]) == 3


@pytest.mark.parametrize(
    "url",
    [
        "https://iga.in.gov/legislative/2026/bills/house/1348/details",  # the site's page, not a print
        "https://example.com/pdf-documents/124/2026/house/bills/HB1348/HB1348.04.COMS.pdf",  # another host
        BASE + "house/bills/HB1348/HB1348.COMS.pdf",  # no print number
        None,
    ],
)
def test_a_link_that_is_not_an_indiana_print_gives_no_number(url):
    assert document_number([url]) == 0


def test_another_jurisdiction_keeps_its_own_order_with_the_same_names():
    # the print number leads for Indiana only: for Wisconsin the stage still leads
    note, urls = BILLS["HB 1348"][3]  # "House Bill (S)", an unstaged name outside Indiana
    assert version_sort_key(note, None, urls, None, "Wisconsin")[0] != document_number(urls)
    assert version_sort_key(note, None, urls, None, "Indiana")[0] == 5
