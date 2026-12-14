"""OPEN-1690: an Indiana file is compared with the file of the closest earlier print, in both diff paths.

A version holding two prints is placed by the larger one (OPEN-1673), and every file of it used to be compared with the
previous version's last file, so its lower print was compared with a LATER print and read backwards (40 stored
comparisons on 36 bills, Mac replica 2026-12-14). The bills below are real shapes from that replica: the stored note of
each version and the print numbers in its file names; the expected baseline of each file is written out by hand from
those print numbers (the legislature's own order of publication), not computed by the code under test.

    HB 1002  "House Bill (H)" holds 02.COMH and 05.COMS; it follows "House Bill (S)" 04.COMS
    HB 1042  "House Bill (H)" holds 02.COMH and 04.COMS; it follows "Engrossed House Bill (S)" 03.ENGH
    SB 76    "Engrossed Senate Bill (S)" holds 04.ENGS and 07.ENGH; it follows "Senate Bill (H)" 06.COMH
"""
from types import SimpleNamespace
from unittest import mock

import pytest  # type: ignore

from openstates.cli.text_extract import (
    _print_baseline,
    archive_bill_versions,
    recomputed_diffs_for_documents,
)
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.data.models import BillVersionDocument
from openstates.utils.version_ordering import file_print_number

BASE = "https://iga.in.gov/pdf-documents/124/2026/"


def _url(bill, name):
    chamber = "house" if bill.startswith("HB") else "senate"
    return f"{BASE}{chamber}/bills/{bill}/{bill}.{name}.pdf"


# bill -> ([(stored note, [print names])], {file: the print it must be compared with, None for no comparison})
SHAPES = {
    "HB1002": (
        [
            ("Introduced House Bill (H)", ["01.INTR"]),
            ("House Bill (H)", ["02.COMH", "05.COMS"]),
            ("Engrossed House Bill (S)", ["03.ENGH"]),
            ("House Bill (S)", ["04.COMS"]),
            ("Enrolled House Bill (H)", ["06.ENRS"]),
        ],
        {
            "01.INTR": None,
            "02.COMH": "01.INTR",  # was 04.COMS
            "03.ENGH": "01.INTR",  # 02.COMH sits in a version walked after this one
            "04.COMS": "03.ENGH",
            "05.COMS": "04.COMS",
            "06.ENRS": "05.COMS",
        },
    ),
    "HB1042": (
        [
            ("Introduced House Bill (H)", ["01.INTR"]),
            ("House Bill (H)", ["02.COMH", "04.COMS"]),
            ("Engrossed House Bill (S)", ["03.ENGH"]),
            ("Enrolled House Bill (H)", ["05.ENRS"]),
        ],
        {
            "01.INTR": None,
            "02.COMH": "01.INTR",  # was 03.ENGH
            "03.ENGH": "01.INTR",
            "04.COMS": "03.ENGH",
            "05.ENRS": "04.COMS",
        },
    ),
    "SB0076": (
        [
            ("Introduced Senate Bill (S)", ["01.INTR"]),
            ("Senate Bill (S)", ["02.COMS", "03.COMS"]),
            ("Engrossed Senate Bill (H)", ["05.ENGS"]),
            ("Senate Bill (H)", ["06.COMH"]),
            ("Engrossed Senate Bill (S)", ["04.ENGS", "07.ENGH"]),
            ("Enrolled Senate Bill (S)", ["08.ENRH"]),
        ],
        {
            "01.INTR": None,
            "02.COMS": "01.INTR",
            "03.COMS": "01.INTR",  # both files of a version take earlier versions' files, as before
            "05.ENGS": "03.COMS",
            "06.COMH": "05.ENGS",
            "04.ENGS": "03.COMS",  # was 06.COMH
            "07.ENGH": "06.COMH",
            "08.ENRH": "07.ENGH",
        },
    ),
}


def _text(bill, name):
    return f"{bill} print {name}\n"  # distinct per print, so every comparison is a real change


def _key(url):
    """".../HB1002.02.COMH.pdf" -> "02.COMH" """
    return url.rsplit("/", 1)[-1].split(".", 1)[1].rsplit(".", 1)[0]


def _identifier(bill):
    return bill[:2] + " " + bill[2:].lstrip("0")


def _docs(bill):
    docs = []
    for note, names in SHAPES[bill][0]:
        for name in names:
            docs.append(
                SimpleNamespace(
                    id=len(docs) + 1,
                    version_note=note,
                    version_date="",
                    source_url=_url(bill, name),
                    media_type="application/pdf",
                    raw_text=_text(bill, name),
                    is_error=False,
                    ocr_applied=False,
                    diff_from_previous_version=None,
                )
            )
    return docs


def _recompute(bill):
    result = recomputed_diffs_for_documents(
        _docs(bill), jurisdiction_name="Indiana", is_bill=True, bill_identifier=_identifier(bill)
    )
    return {_key(d.source_url): (_key(b.source_url) if b else None) for d, b in result["baselines"]}


@pytest.mark.parametrize("bill", sorted(SHAPES))
def test_recompute_takes_the_closest_earlier_print(bill):
    assert _recompute(bill) == SHAPES[bill][1]


def _archive(bill, runs=1):
    row = _make_bill(
        jid="ocd-jurisdiction/country:us/state:in/government", jurisdiction_name="Indiana"
    )
    row.identifier = _identifier(bill)
    row.save()
    texts = {}
    for note, names in SHAPES[bill][0]:
        version = row.versions.create(note=note, date="")
        for name in names:
            version.links.create(url=_url(bill, name), media_type="application/pdf")
            texts[_url(bill, name)] = _text(bill, name)
    with mock.patch(
        "openstates.cli.text_extract._fetch_bytes",
        side_effect=lambda url: texts[url].encode("utf-8"),
    ), mock.patch(
        "openstates.cli.text_extract.get_extract_func",
        side_effect=lambda metadata: (lambda data, meta: data.decode("utf-8")),
    ), mock.patch(
        "openstates.cli.text_extract._upload_and_verify", return_value=None
    ), mock.patch(
        "openstates.cli.text_extract._block_page_reason", return_value=None
    ), mock.patch(
        "os.makedirs"
    ), mock.patch(
        "builtins.open", mock.mock_open()
    ):
        for _ in range(runs):  # a re-run retries every row that was never uploaded, and must pair the same way
            archive_bill_versions(row)
    docs = list(BillVersionDocument.objects.filter(bill=row))
    by_id = {d.id: d for d in docs}
    return {
        _key(d.source_url): (_key(by_id[d.diff_baseline_id].source_url) if d.diff_baseline_id else None)
        for d in docs
    }


@pytest.mark.django_db
@pytest.mark.parametrize("bill", sorted(SHAPES))
def test_archive_takes_the_closest_earlier_print(bill):
    assert _archive(bill) == SHAPES[bill][1]


@pytest.mark.django_db
def test_archive_pairs_the_same_on_a_second_run():
    assert _archive("HB1002", runs=2) == SHAPES["HB1002"][1]


def test_only_indiana_pairs_by_print():
    url = _url("HB1002", "02.COMH")
    assert file_print_number("Indiana", url) == 2
    assert file_print_number("Alaska", url) is None
    assert _print_baseline("Alaska", url, "application/pdf", {}) == (False, None)


def test_a_link_with_no_print_number_keeps_the_old_pairing():
    assert file_print_number("Indiana", "https://example.test/not-a-print.pdf") is None
    assert _print_baseline("Indiana", "https://example.test/x.pdf", "application/pdf", {}) == (False, None)


def test_the_first_print_has_no_comparison_and_a_gap_takes_the_largest_lower_print():
    files = {("application/pdf", 1): ("one", 10), ("application/pdf", 4): ("four", 40)}
    assert _print_baseline("Indiana", _url("HB1002", "01.INTR"), "application/pdf", files) == (True, None)
    assert _print_baseline("Indiana", _url("HB1002", "03.ENGH"), "application/pdf", files) == (True, ("one", 10))
    assert _print_baseline("Indiana", _url("HB1002", "07.ENGH"), "application/pdf", files) == (True, ("four", 40))


@pytest.mark.django_db
def test_a_file_recovered_from_a_lost_race_is_a_print_baseline_too():
    """The archive's concurrent-write branch feeds the row the other run wrote (OPEN-107): the first print here is that
    row, and the later version's lower print must be compared with it, by its id."""
    from openstates.cli.tests.test_archive_concurrent_writes import (
        _blind_only_the_skip_check,
    )

    row = _make_bill(
        jid="ocd-jurisdiction/country:us/state:in/government", jurisdiction_name="Indiana"
    )
    row.identifier = "HB 1042"
    row.save()
    texts = {}
    for note, names in SHAPES["HB1042"][0]:
        version = row.versions.create(note=note, date="")
        for name in names:
            version.links.create(url=_url("HB1042", name), media_type="application/pdf")
            texts[_url("HB1042", name)] = _text("HB1042", name)
    winner = BillVersionDocument.objects.create(
        bill=row,
        version_note="Introduced House Bill (H)",
        version_date="",
        source_url=_url("HB1042", "01.INTR"),
        media_type="application/pdf",
        raw_text=_text("HB1042", "01.INTR"),
        is_error=False,
    )
    with mock.patch(
        "openstates.cli.text_extract._fetch_bytes",
        side_effect=lambda url: texts[url].encode("utf-8"),
    ), mock.patch(
        "openstates.cli.text_extract.get_extract_func",
        side_effect=lambda metadata: (lambda data, meta: data.decode("utf-8")),
    ), mock.patch(
        "openstates.cli.text_extract._upload_and_verify", return_value=None
    ), mock.patch(
        "openstates.cli.text_extract._block_page_reason", return_value=None
    ), mock.patch(
        "os.makedirs"
    ), mock.patch(
        "builtins.open", mock.mock_open()
    ), _blind_only_the_skip_check():
        counters = archive_bill_versions(row)
    assert counters["concurrent_writes"] == 1
    second = BillVersionDocument.objects.get(bill=row, source_url=_url("HB1042", "02.COMH"))
    assert second.diff_baseline_id == winner.id
    assert second.diff_from_previous_version
