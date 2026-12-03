"""OPEN-1261: South Dakota's adopted-amendment PDFs are not versions of the bill (openstates/ddp_states/sd.py).

The names are every distinct South Dakota version note on the Mac replica (1,554 versions, 360 distinct notes, 2026-12-03):
the real versions are "Introduced", "Enrolled" and "<committee> Engrossed" (1,222); the amendment papers are the scraper's
amendment file names, 317 of the shape "218A" and 15 of the shape "HCR6011A".
"""
import re

import pytest  # type: ignore
from openstates.utils.version_ordering import STAGE_UNKNOWN, is_bill_version, note_stage

SD_VERSION_NOTES = [
    "Introduced",
    "Enrolled",
    "Senate Engrossed",
    "House Engrossed",
    "House State Affairs Engrossed",
    "House Health and Human Services Engrossed",
    "Joint Appropriations Engrossed",
    "Conference Committee Engrossed",
    "Senate Military and Veterans Affairs Engrossed",
]

SD_PAPER_NOTES = [
    "218A",
    "133B",
    "1259B",
    "10A",  # the bill shape (317 stored)
    "HCR6001A",
    "HCR6015B",
    "HJR5001E",
    "HR7001D",
    "SCR604A",
    "SJR507A",
    "SR701A",
    "SR701C",  # the resolution shape (15 stored)
]


@pytest.mark.parametrize("note", SD_VERSION_NOTES)
def test_south_dakota_real_versions_stay_versions_with_a_stage(note):
    assert is_bill_version("South Dakota", note) is True
    assert note_stage(note)[0] != STAGE_UNKNOWN


@pytest.mark.parametrize("note", SD_PAPER_NOTES)
def test_south_dakota_amendment_papers_are_not_versions(note):
    assert is_bill_version("South Dakota", note) is False


@pytest.mark.parametrize(
    "note",
    [
        # Close shapes are not South Dakota's papers: the rule is its own file-name shape, nothing wider.
        "218",
        "A218",
        "218AB",
        "218A (2)",
        "Amendment",
        "House Engrossed A",
        "HB218A",
        "XYZ6011A",
    ],
)
def test_south_dakota_paper_rule_does_not_widen(note):
    assert is_bill_version("South Dakota", note) is True


def test_the_rule_does_not_touch_another_state():
    assert is_bill_version("Idaho", "218A") is True
