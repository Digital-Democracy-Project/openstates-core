"""OPEN-1519: the archive step (`archive_bill_versions`) takes a version's stage from `version_stage`, the function
`recompute-diff-order` uses, so a state's own version names count as staged at archive time too.

The notes are stored version notes from the Mac replica (read 2026-12-10): Connecticut "Raised Bill" (752 versions) and
"JUD Joint Favorable" (52), Indiana "Introduced House Bill (H)" (452) and "House Bill (H)" (92), Tennessee "Current
Version" (62). A version with no stage, or Tennessee's current text, is outside the diff lineage: it gets no diff and
is nobody's baseline.
"""
from unittest import mock

import pytest  # type: ignore

from openstates.cli.text_extract import archive_bill_versions
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.data.models import BillVersionDocument

FIRST = "Section 1. Original text."
SECOND = "Section 1. Original text. Section 2. New text."


def _archive(state_name, abbr, first_note, second_note):
    """Archive a bill whose two versions have the given notes; returns {note: document}."""
    bill = _make_bill(
        jid=f"ocd-jurisdiction/country:us/state:{abbr}/government",
        jurisdiction_name=state_name,
    )
    texts = {}
    for note, text in ((first_note, FIRST), (second_note, SECOND)):
        url = f"https://example.test/{note.replace(' ', '-')}.pdf"
        bill.versions.create(note=note, date="").links.create(
            url=url, media_type="application/pdf"
        )
        texts[url] = text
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
        archive_bill_versions(bill)
    return {d.version_note: d for d in BillVersionDocument.objects.filter(bill=bill)}


@pytest.mark.django_db
class TestArchiveUsesTheStatesStage:
    def test_connecticut_committee_report_is_diffed_against_the_raised_bill(self):
        docs = _archive("Connecticut", "ct", "Raised Bill", "JUD Joint Favorable")
        assert (
            docs["Raised Bill"].diff_from_previous_version is None
        )  # first in the lineage
        assert docs[
            "JUD Joint Favorable"
        ].diff_from_previous_version  # had no stage before OPEN-1517/1519

    def test_indiana_committee_report_text_is_diffed_against_the_introduced_bill(self):
        docs = _archive("Indiana", "in", "Introduced House Bill (H)", "House Bill (H)")
        assert docs["Introduced House Bill (H)"].diff_from_previous_version is None
        assert docs["House Bill (H)"].diff_from_previous_version

    def test_tennessee_current_version_stays_outside_the_lineage(self):
        docs = _archive("Tennessee", "tn", "Introduced", "Current Version")
        assert docs["Current Version"].diff_from_previous_version is None

    def test_a_state_without_a_rule_keeps_an_unstaged_version_out_of_the_lineage(self):
        docs = _archive(
            "Alaska", "ak", "Introduced", "Raised Bill"
        )  # "Raised Bill" is a Connecticut name only
        assert docs["Raised Bill"].diff_from_previous_version is None
