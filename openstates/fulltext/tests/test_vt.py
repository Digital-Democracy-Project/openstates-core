"""OPEN-1072: Vermont's `text/html` document links are decided (not downloaded); the PDF is upstream's.

`testdata/vt_probe_links.json` is the versions and documents (note, classification, links) of the 10 bills of the
2026-10-31 probe sample, nothing else kept: 34 version links (all `application/pdf`) and 20 document links, all
`text/html` ("Witness List" and "Committee Meetings", 10 each). "Conference Committee Members" links appear on bills
with conferees, none on the sample, so the test adds one of the same media type.
"""

import json
from pathlib import Path

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload, get_extract_func
from openstates.fulltext.common import extract_sometimes_numbered_pdf

SAMPLE = json.loads((Path(__file__).parent / "testdata" / "vt_probe_links.json").read_text())
VT = "ocd-jurisdiction/country:us/state:vt/government"
CONFERENCE = {
    "note": "Conference Committee Members",
    "classification": [],
    "links": [{"url": "https://legislature.vermont.gov/bill/print/2026/H.1/conference", "media_type": "text/html"}],
}


# These two are verify-jurisdiction's gate C helpers, copied as they are (that script is in ddp-open-states).
def extract_media_types(bill_json):
    media_types = set()
    for version in bill_json.get("versions", []) or []:
        for link in version.get("links", []) or []:
            if link.get("media_type"):
                media_types.add(link["media_type"])
    for document in bill_json.get("documents", []) or []:
        for link in document.get("links", []) or []:
            if link.get("media_type"):
                media_types.add(link["media_type"])
    return media_types


def missing_extractor_coverage(media_types_present, conversion_functions_for_state):
    covered = set((conversion_functions_for_state or {}).keys())
    return media_types_present - covered


def test_the_sample_is_what_the_ticket_measured():
    versions = [link for bill in SAMPLE for v in bill["versions"] for link in v["links"]]
    html = [(d["note"], link) for bill in SAMPLE for d in bill["documents"] for link in d["links"]]
    assert len(SAMPLE) == 10
    assert len(versions) == 34 and {link["media_type"] for link in versions} == {"application/pdf"}
    assert len(html) == 20 and {link["media_type"] for _, link in html} == {"text/html"}
    assert {note for note, _ in html} == {"Witness List", "Committee Meetings"}


def test_gate_c_finds_no_media_type_without_an_entry_on_the_sample():
    present = set().union(*(extract_media_types(bill) for bill in SAMPLE))
    assert present == {"application/pdf", "text/html"}
    assert missing_extractor_coverage(present, CONVERSION_FUNCTIONS["vt"]) == set()
    with_conference = extract_media_types({"documents": [CONFERENCE]})
    assert missing_extractor_coverage(with_conference, CONVERSION_FUNCTIONS["vt"]) == set()


def test_every_html_link_is_not_downloaded_and_every_version_link_reads_as_a_pdf():
    for bill in SAMPLE:
        for document in bill["documents"] + [CONFERENCE]:
            for link in document["links"]:
                meta = {"jurisdiction_id": VT, "media_type": link["media_type"]}
                assert get_extract_func(meta) is DoNotDownload
        for version in bill["versions"]:
            for link in version["links"]:
                meta = {"jurisdiction_id": VT, "media_type": link["media_type"]}
                assert get_extract_func(meta) is extract_sometimes_numbered_pdf
    assert set(CONVERSION_FUNCTIONS["vt"]) == {"application/pdf", "text/html"}


def test_other_states_text_html_entries_are_spot_checked():
    # a spot check only: the change touches no file but vt.py, and the full-suite failure list is diffed against main
    assert CONVERSION_FUNCTIONS["sd"]["text/html"] is DoNotDownload
    assert CONVERSION_FUNCTIONS["co"]["text/html"] is DoNotDownload
    assert CONVERSION_FUNCTIONS["ak"]["text/html"] is not DoNotDownload
