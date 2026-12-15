"""OPEN-1355: Texas's pre-diff cleaner drops the web page wrapper (title, style line, filing code, author block) from
the top of a text, and indentation and blank lines everywhere; every other line is kept with its words.

The fixtures in fixtures/open1355_tx are real stored texts from the Mac replica (Texas, 89th Legislature 2nd Called
Session): HCR 16 Introduced and Enrolled whole; HB 3 Engrossed (an author list wrapped around the bill number line) and
HB 238 House Committee Report (a committee substitute with its own author line) as their first 30 lines; the two
redistricting committee reports whose page carries its style rules on the title line.
"""

import difflib
import pathlib

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import state_rule, tx

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1355_tx"


def _read(name):
    return (FIXTURES / name).read_text()


def _changed_lines(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def _plain(prior, raw):
    return "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))


def _compare(prior, raw):
    return _compare_texts(
        prior, raw, jurisdiction_name="Texas", is_bill=True, prior_media_type="text/html", cur_media_type="text/html"
    )


def _words(lines):
    return [word for line in lines for word in line.split()]


def test_the_cleaner_is_registered_for_texas_only():
    assert state_rule("tx", "clean_text") is tx.clean_text
    assert apply_prediff_cleaning(
        " a ", "b  b", jurisdiction_name="Ohio", is_bill=True, prior_media_type=None, cur_media_type="text/html"
    ) == (" a ", "b  b")


def test_hcr16_loses_exactly_the_wrapper_and_keeps_every_body_line():
    for name, wrapper in (
        (
            "hcr16_introduced.txt",
            [
                "89(2) HCR 16 - Introduced version - Bill Text",
                "td { font-family: Courier, Arial, sans-serif; font-size: 10pt; } table { empty-cells:show; }",
                "89S20776 BPG-D",
                "By: Craddick",
            ],
        ),
        (
            "hcr16_enrolled.txt",
            [
                "89(2) HCR 16 - Enrolled version - Bill Text",
                "td { font-family: Courier, Arial, sans-serif; font-size: 10pt; } table { empty-cells:show; }",
            ],
        ),
    ):
        text = _read(name)
        raw_lines = [" ".join(line.split()) for line in text.split("\n") if line.strip()]
        cleaned = tx._clean_tx_text(text).split("\n")
        assert raw_lines[: len(wrapper)] == wrapper
        assert cleaned == raw_lines[len(wrapper) :]  # noqa: E203
        assert cleaned[0].endswith("No. 16")


def test_hcr16_comparison_is_only_the_real_changes():
    prior, raw = _read("hcr16_introduced.txt"), _read("hcr16_enrolled.txt")
    plain = _changed_lines(_plain(prior, raw))
    cleaned = _changed_lines(_compare(prior, raw))
    # Without the cleaner the page wrapper and the indentation are changed lines; with it only words that differ are.
    assert any("Bill Text" in line for line in plain)
    assert any("By: Craddick" in line for line in plain)
    assert len(cleaned) == 19 and len(plain) == 149
    assert not any("Bill Text" in line or "By:" in line or "font-family" in line for line in cleaned)
    # the heading and the signature block of the enrolled text are real changes and stay
    assert "+HOUSE CONCURRENT RESOLUTION" in cleaned and "-CONCURRENT RESOLUTION" in cleaned
    assert "+Governor" in cleaned


def test_an_author_list_wrapped_around_the_bill_number_line_goes_but_the_number_line_stays():
    lines = tx._clean_tx_text(_read("hb3_engrossed_head.txt")).split("\n")
    assert lines[:3] == ["H.B. No. 3", "A BILL TO BE ENTITLED", "AN ACT"]
    assert not any("By:" in line or "Martinez" in line or "McQueeney" in line for line in lines)


def test_a_committee_substitute_keeps_its_two_number_lines_and_loses_the_second_author_line():
    lines = tx._clean_tx_text(_read("hb238_committee_report_head.txt")).split("\n")
    assert lines[:4] == [
        "H.B. No. 238",
        "Substitute the following for H.B. No. 238:",
        "C.S.H.B. No. 238",
        "A BILL TO BE ENTITLED",
    ]
    assert not any(line.startswith("By:") for line in lines)


def test_the_redistricting_committee_reports_lose_their_style_lines_and_keep_the_report_line():
    for name, first in (
        ("sb4_senate_committee_report.txt", "S.B. 4 as reported by committee Redistricting PLANC2308"),
        ("hb4_senate_committee_report.txt", "H.B. 4 as reported by committee Redistricting PLANC2333"),
    ):
        lines = tx._clean_tx_text(_read(name)).split("\n")
        assert len(lines) == 1 and lines[0].startswith(first)


def test_wrapper_shapes_are_cut_only_from_the_top_and_body_lines_are_never_dropped():
    text = "\n".join(
        ["H.B. No. 1", "By: Someone", "89S20042 JCG-D", "   Sec. 1.   indented   body", "", "By: Body", ""]
    )
    assert tx._clean_tx_text(text) == "H.B. No. 1\nSec. 1. indented body\nBy: Body"
    # a text that has no wrapper only loses whitespace
    assert tx._clean_tx_text("  one \n\n   two  two\n") == "one\ntwo two"
    assert tx._clean_tx_text("") == ""


def test_the_filing_code_shapes_seen_on_the_replica():
    for code in ("89S20776 BPG-D", "2025S0471-1 08/11/25", "89S21287 TYPED", "90R2483 KRM-F", "90R128 DNC-D", "90R613 LRM-F", "90R24 MLH-D", "89S20004 MAW-DPLANC2308", "PLANC2333"):
        assert tx._clean_tx_text(f"{code}\nH.B. No. 5\nbody") == "H.B. No. 5\nbody", code
    # a title that is not the page title is body
    assert tx._clean_tx_text("A BILL TO BE ENTITLED\nbody") == "A BILL TO BE ENTITLED\nbody"


def test_a_trailing_comma_in_the_author_line_cannot_swallow_the_body():
    # no bill number line after it: the layout of a wrapped list is not there, nothing but the author line goes
    assert tx._clean_tx_text("By: A,\nB,\nH.C. 5") == "B,\nH.C. 5"
    assert tx._clean_tx_text("By: A,\nA BILL TO BE ENTITLED\nAN ACT") == "A BILL TO BE ENTITLED\nAN ACT"
    # number line present but the tail is a heading or a sentence, not names: it is body and stays
    for body in ("AN ACT", "A BILL TO BE ENTITLED", "relating to taxes; and fees"):
        assert tx._clean_tx_text(f"By: A,\nH.B. No. 1\n{body}\nmore") == f"H.B. No. 1\n{body}\nmore"
    # the observed tails: one line, or two when the first ends in a comma
    assert tx._clean_tx_text("By: A,\nH.B. No. 1\nB, C,\nD, et al.\nAN ACT") == "H.B. No. 1\nAN ACT"
    assert tx._clean_tx_text("By: A,\nH.B. No. 1\net al.\nAN ACT") == "H.B. No. 1\nAN ACT"


def test_the_title_is_cut_for_a_regular_session_and_a_called_session_alike():
    # OPEN-1730: "90(R)" (regular session) as well as "89(2)" (second called session)
    for title in (
        "90(R) SB 93 - Introduced version - Bill Text",
        "89(2) HB 20 - Engrossed version - Bill Text",
        "89(R) HB 1 - Enrolled version - Bill Text",
        "90(1) SB 4 - Introduced version - Bill Text",
    ):
        text = f"{title}\ntd {{ font-family: Courier; }} table {{ empty-cells:show; }}\n90R2483 KRM-F\nBy: Zaffirini\nS.B. No. 93\nbody"
        assert tx._clean_tx_text(text) == "S.B. No. 93\nbody", title
    # a title-shaped line after the first body line is body and stays (the wrapper is cut from the top only)
    assert tx._clean_tx_text("AN ACT\n90(R) SB 93 - Introduced version - Bill Text") == (
        "AN ACT\n90(R) SB 93 - Introduced version - Bill Text"
    )


def test_a_filing_code_look_alike_without_the_space_and_suffix_is_body():
    # OPEN-1730 pm-review: the short-digit filing code needs the space and suffix after the digits
    for body in ("90R1. Definitions", "90R24: the board shall", "90R24"):
        assert tx._clean_tx_text(f"{body}\nmore") == f"{body}\nmore", body
