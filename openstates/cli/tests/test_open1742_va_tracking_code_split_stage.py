"""OPEN-1742: the Virginia comparison cleaner also drops a line that is ONLY a bill tracking code ("HB1152HC2") and a stage
word broken by one stray space ("ENGROSS ED"). The header lines the new PDF reader restores differ between two versions
of a bill, so each showed up as a changed line. Comparison only: the stored text keeps both.

Every line below is a real line (padding as printed) from the 11,947 Virginia PDFs re-read with the new reader
(2026-12-19): 17,685 tracking-code-only lines (suffixes ER, ER2, H1-H5, S1-S5, HC1-HC5, E, E2, EH1, ES1, SC2 and none) and
"ENGROSS ED" 646, "REENROL LED" 272, "INTRODU CED" 6.
"""
import pytest

from openstates.ddp_states import va
from openstates.ddp_states._stored_text import clean_stored_text

PDF = "application/pdf"

CODES = [
    "HB315",
    "HB854ER",
    "HB1165ER2",
    "HB1276H1",
    "HB934S2",
    "HB854S1",
    "HB1276HC1",
    "HB854HC2",
    "HB283E",
    "SB305E2",
    "HB374EH1",
    "SB26ES1",
    "SB118SC2",
    "SJ58ER",
    "HR2002ER",
]
SPLIT_STAGES = [
    "ENGROSS ED",
    "REENROL LED",
    "                                                                                                                   ENROLLE D",
    "                                                                                                                                   INTRODU CED",
]


def _tidy(*lines):
    return va._tidy_virginia_lines("\n".join(lines)).split("\n")


def _doc(*middle):
    body = ["Chapter text line %d of the generic bill, long enough to count as real text." % i for i in range(12)]
    return "\n".join(body[:6] + list(middle) + body[6:]) + "\n"


def _compare_clean(text):
    return va.clean_text(text, text, is_bill=True, prior_media_type=PDF, cur_media_type=PDF)[1]


@pytest.mark.parametrize("code", CODES)
def test_a_line_that_is_only_a_tracking_code_is_dropped(code):
    assert _tidy("Real sentence one.", code, "Real sentence two.") == ["Real sentence one.", "Real sentence two."]
    assert _tidy("Real sentence one.", "      " + code + "   ") == ["Real sentence one."]


@pytest.mark.parametrize("code", CODES)
def test_tracking_code_line_is_dropped_end_to_end_through_the_comparison_cleaner(code):
    assert _compare_clean(_doc(code)) == _compare_clean(_doc())


@pytest.mark.parametrize(
    "line",
    [
        "Amend HB1152HC2 to add a section.",
        "HB1152HC2 as amended",
        "see SB230ER2",
        "SB230ER2, SB231",
        "SENATE SUBSTIT UTE   SB543S2",
        "HB1152HC2.",
        "HB1152HC2X7",
        "HB1152 HC2",
    ],
)
def test_a_real_line_that_only_contains_a_code_stays(line):
    kept = " ".join(line.split())
    assert _tidy("a", line, "b") == ["a", kept, "b"]


def test_code_with_leading_hash_or_lowercase_other_shapes_are_kept():
    # none of these exists as a whole line in the 11,947 PDFs; the rule does not widen to them
    assert _tidy("#HB1152HC2", "HB1152XX", "HB12345678HC") == ["#HB1152HC2", "HB1152XX", "HB12345678HC"]


@pytest.mark.parametrize("line", SPLIT_STAGES)
def test_a_stage_word_split_by_a_stray_space_is_dropped(line):
    assert _tidy("Real sentence one.", line, "Real sentence two.") == ["Real sentence one.", "Real sentence two."]
    assert _compare_clean(_doc(line)) == _compare_clean(_doc())


@pytest.mark.parametrize("line", ["SUBSTIT UTE", "CHAPTER ED", "RE ENROLLED"])
def test_other_split_stage_words_are_dropped_by_the_same_shape(line):
    assert _tidy("a", line, "b") == ["a", "b"]


@pytest.mark.parametrize(
    "line",
    [
        "INTRODUCED",
        "AMENDMENT IN THE NATURE OF A SUBSTITUTE",
        "SUBSTITUTE",
        "CHAPTERED",
        "HOUSE SUBSTIT UTE",
        "ENGROSS ED BY THE HOUSE",
        "The bill was ENGROSS ED today",
        "ENGROSS ED.",
        "ENGR OSS ED",
        "IN TRODUCED NOW",
        "ENGROSS ED ENROLLE D",
        "intro duced",
        "Intro duced",
        "substi tute",
        "Engross ed",
    ],
)
def test_a_stage_word_spelled_whole_or_inside_real_text_stays(line):
    assert _tidy("a", line, "b") == ["a", line, "b"]


def test_a_stage_word_is_judged_by_its_whole_line():
    assert _tidy("An ENGROSS ED bill") == ["An ENGROSS ED bill"]


def test_stored_text_keeps_the_tracking_code_and_split_stage_word():
    text = "before\nHB854HC2\nENGROSS ED\nREENROL LED\nSB230ER2\nafter\n"
    assert clean_stored_text(text, "va", PDF) == text


def test_a_changed_header_no_longer_shows_in_a_comparison():
    old = _doc("HB854HC1", "ENGROSS ED")
    new = _doc("HB854HC2", "REENROL LED", "SB230ER2")
    assert _compare_clean(old) == _compare_clean(new)
