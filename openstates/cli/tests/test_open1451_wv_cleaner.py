"""OPEN-1451: West Virginia's pre-diff cleaner drops the page's style rules (".csC1E9DC0{...}") from the top of a text;
every other line is kept as it is.

The fixtures in fixtures/open1451_wv are two real stored texts from the Mac replica (West Virginia 2026 regular session,
one small bill): its Introduced version and its Committee Substitute, whole.
"""

import difflib
import pathlib
import re

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import state_rule, wv

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1451_wv"
_STYLE_LINE = re.compile(r"\s*\.cs[0-9A-Fa-f]+\{[^{}]*\}\s*")


def _read(name):
    return (FIXTURES / name).read_text()


def _changed(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def _compare(prior, raw):
    return _compare_texts(
        prior, raw, jurisdiction_name="West Virginia", is_bill=True, prior_media_type="text/html", cur_media_type="text/html"
    )


def test_the_cleaner_is_registered_for_west_virginia_only():
    assert state_rule("wv", "clean_text") is wv.clean_text
    assert apply_prediff_cleaning(
        " a ", "b  b", jurisdiction_name="Ohio", is_bill=True, prior_media_type=None, cur_media_type="text/html"
    ) == (" a ", "b  b")


def test_the_real_texts_lose_exactly_their_style_lines_and_keep_every_other_line():
    for name in ("bill_introduced.txt", "bill_committee_substitute.txt"):
        text = _read(name)
        assert any(_STYLE_LINE.fullmatch(line) for line in text.split("\n"))  # the fixture has the problem
        cleaned = wv._clean_wv_text(text)
        assert cleaned.split("\n") == [line for line in text.split("\n") if not _STYLE_LINE.fullmatch(line)]
        assert ".cs" not in cleaned


def test_the_comparison_of_the_real_texts_has_no_style_line_and_keeps_the_body_changes():
    prior, raw = _read("bill_introduced.txt"), _read("bill_committee_substitute.txt")
    plain = "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))
    before = [line for line in _changed(plain) if line[1:].strip()]
    after = [line for line in _changed(_compare(prior, raw)) if line[1:].strip()]
    style = [line for line in before if _STYLE_LINE.fullmatch(line[1:])]
    assert style  # the old comparison carried style lines
    assert not [line for line in after if ".cs" in line]
    assert sorted(after) == sorted(line for line in before if line not in style)


def test_two_pages_with_different_generated_class_names_compare_as_the_same_body():
    body = "\n WEST VIRGINIA LEGISLATURE\n  Sec. 1. Body line one.\n  Sec. 2. Body line two."
    a = "\n \n  .cs11111111{text-align:center;line-height:2}\n  .cs22222222{color:#000000;font-size:12pt;}" + body
    b = "\n \n  .csAAAAAAAA{text-align:left;margin:0pt}\n  .csBBBBBBBB{color:#000000;font-size:11pt;}\n  .csCCCCCCCC{x:y}" + body
    assert _changed(_compare(a, b)) == []


def test_only_the_whole_style_lines_at_the_top_are_cut():
    clean = wv._clean_wv_text
    assert clean("") == ""
    assert clean("no style here\n body") == "no style here\n body"
    # blank lines are kept, the rules between them go
    assert clean("\n \n  .cs1A{a:b}\n\n  .cs2B{c:d;e:f}\nbody") == "\n \n\nbody"
    # a rule-shaped line after the first body line is body, not wrapper
    assert clean(".cs1A{a:b}\nbody\n.cs2B{c:d}") == "body\n.cs2B{c:d}"
    # a line that only starts like a rule, or carries more text, is body
    assert clean(".cs1A{a:b} and more\nbody") == ".cs1A{a:b} and more\nbody"
    assert clean(".cs1A{a:b}tail\nbody") == ".cs1A{a:b}tail\nbody"
    assert clean(".csZZ{a:b}\nbody") == ".csZZ{a:b}\nbody"
    assert clean("body\r\n") == "body\r\n"
