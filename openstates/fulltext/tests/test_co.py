"""OPEN-1020: Colorado's committee-report `text/html` links are decided (not downloaded); the PDF is upstream's.

`testdata/co_probe_links.json` is the versions and documents (note, classification, links) of the 10 bills of the
2026-10-31 probe sample, nothing else kept: 69 version links (all `application/pdf`) and 270 document links, 36 of them
`text/html` committee reports.
"""

import json
from pathlib import Path

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload, get_extract_func
from openstates.fulltext.common import extract_sometimes_numbered_pdf

SAMPLE = json.loads((Path(__file__).parent / "testdata" / "co_probe_links.json").read_text())
CO = "ocd-jurisdiction/country:us/state:co/government"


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
    html = [
        (d["classification"], link["url"])
        for bill in SAMPLE
        for d in bill["documents"]
        for link in d["links"]
        if link["media_type"] == "text/html"
    ]
    assert len(SAMPLE) == 10
    assert len(versions) == 69 and {link["media_type"] for link in versions} == {"application/pdf"}
    assert len(html) == 36 and {c for c, _ in html} == {"committee-report"}


def test_gate_c_finds_no_media_type_without_an_entry_on_the_sample():
    present = set().union(*(extract_media_types(bill) for bill in SAMPLE))
    assert present == {"application/pdf", "text/html"}
    assert missing_extractor_coverage(present, CONVERSION_FUNCTIONS["co"]) == set()


def test_committee_report_pages_are_not_downloaded_and_the_pdf_is_upstreams():
    assert CONVERSION_FUNCTIONS["co"]["text/html"] is DoNotDownload
    assert get_extract_func({"jurisdiction_id": CO, "media_type": "text/html"}) is DoNotDownload
    # OPEN-1043: the PDF reader is upstream's, wrapped to drop struck-out law (test_co_struck.py)
    assert CONVERSION_FUNCTIONS["co"]["application/pdf"].__wrapped__ is extract_sometimes_numbered_pdf
    assert set(CONVERSION_FUNCTIONS["co"]) == {"application/pdf", "text/html"}


def test_other_states_text_html_entries_are_spot_checked():
    # a spot check only: the change touches no file but co.py, and the full-suite failure list is diffed against main
    assert CONVERSION_FUNCTIONS["sd"]["text/html"] is DoNotDownload
    assert CONVERSION_FUNCTIONS["ak"]["text/html"] is not DoNotDownload
    assert CONVERSION_FUNCTIONS["ks"]["text/html"] is not DoNotDownload
