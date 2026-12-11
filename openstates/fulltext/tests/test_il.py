"""OPEN-1139: Illinois's bill text (the legacy .htm printings in the file repository), read with the legislature's marks.

The fixtures are real, byte-exact copies of public ftp.ilga.gov files (fetched by the probe, committed by the prod agent
to ddp-open-states branch notes/ops-handoff, commit 294f126, notes/fixtures-illinois-repository/); their sha256 is pinned
below so they cannot drift:

* Legislation/104/HB/10400HB0001.htm: HB 1 as introduced, a new Act (nothing is marked), 407 printed rows.
* Legislation/104/HB/10400HB5838.htm: HB 5838 as introduced, an amendatory bill: 61 `<u>` and 9 `<strike>` elements.
* Legislation/104/HB/10400HB0004ham001.htm: House Amendment 001 to HB 4 (7,268 bytes, committed by the prod agent in
  notes/fixtures-illinois-repository/, f355a3b): a whole-bill replacement amendment, 16 printed rows over two pages, one
  new-law paragraph.

No saved engrossed/enrolled page exists yet, so none is tested here.
"""

import hashlib
import html as htmllib
import re
from collections import Counter
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.il import DELETED_MARK, NEW_MARK, handle_illinois_html, without_change_marks

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:il/government"}
SHA256 = {
    "il_hb0001_introduced.htm": "c584e32ddcaa9705eb0fcb4b70ef729e08132ab4a98a5ee3417aa5d64e1bfec6",
    "il_hb5838_introduced.htm": "9608e70ab1d0192fe749ec57ff8709fc616f4c3bcdd583d19c38a7c09eb1ecc0",
    "il_hb0004_house_amendment_001.htm": "cbab482c28258f1f456d7f5a86ee4178442f9177155095ae717e0853ee55ef8d",
}
HB1, HB5838 = "il_hb0001_introduced.htm", "il_hb5838_introduced.htm"
HB4_AMENDMENT = "il_hb0004_house_amendment_001.htm"
# printed rows, words and lines before the first printed row, measured from the raw files (independent of the reader)
MEASURED = {HB1: (407, 3423, 4), HB5838: (280, 2511, 6), HB4_AMENDMENT: (16, 130, 2)}


def _raw(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _read(name: str) -> str:
    return handle_illinois_html(_raw(name), META)


def _unmarked(text: str) -> str:
    return text.replace(NEW_MARK, "").replace(DELETED_MARK, "")


# ── the independent extraction: regular expressions on the raw bytes, no HTML parser ────────────────────────────────


def _strip(fragment: str) -> str:
    return htmllib.unescape(re.sub(r"<[^>]+>", "", fragment)).replace("\xa0", " ")


def _rows(name: str) -> list:
    """The printed rows' words, one string per margin-numbered row (the last row's `</td></tr>` is missing in the page)."""
    raw = _raw(name).decode("latin-1")
    pattern = r'<td class="number">\d+</td><td class="junk"></td><td class="xsl" ?>(.*?)(?:</td></tr>|</pre>)'
    return [_strip(m).strip() for m in re.findall(pattern, raw, re.S)]


def _all_words(name: str) -> list:
    """Every word of the page except the style sheet, margin numbers, the title block and the page furniture."""
    raw = _raw(name).decode("latin-1")
    raw = re.sub(r"<style.*?</style>|<title>.*?</title>", "", raw, flags=re.S)
    raw = re.sub(r'<table class="xsl" width="100%"><colgroup width="5%"></colgroup>.*?</table>', "", raw, flags=re.S)
    raw = re.sub(r"<center><b><pre>.*?</pre></b></center>|<center><b>A BILL FOR</b></center>", "", raw, flags=re.S)
    raw = re.sub(r'<td class="number">\d*</td>', "", raw)
    return _strip(re.sub(r"<br>|</td>|</tr>|<p>|</p>", " ", raw)).split()


def _tag_texts(name: str, tag: str) -> str:
    raw = _raw(name).decode("latin-1")
    return "".join(_strip(m) for m in re.findall(rf"<{tag}>(.*?)</{tag}>", raw, re.S)).replace(" ", "")


def _spans(text: str, mark: str) -> str:
    return "".join(re.findall(re.escape(mark) + r"(.+?)" + re.escape(mark), text)).replace(" ", "")


def test_fixtures_are_the_real_files_byte_for_byte():
    for name, digest in SHA256.items():
        assert hashlib.sha256(_raw(name)).hexdigest() == digest


def test_reader_is_registered_for_html():
    assert CONVERSION_FUNCTIONS["il"] == {"text/html": handle_illinois_html}


# ── acceptance 4: no markup noise, no lost body lines (numbers from the three real files) ─────────────────────────────


@pytest.mark.parametrize("name", [HB1, HB5838, HB4_AMENDMENT])
def test_no_markup_or_furniture_lines(name):
    noise = re.compile(r"[<>]|&\w+;|&#|LRB\d|GENERAL ASSEMBLY|^\s*State of Illinois\s*$|A BILL FOR|^\s*- \d+ -\s*$|^\s*HB\d+\s*$|class=")
    assert [line for line in _read(name).split("\n") if noise.search(line)] == []


@pytest.mark.parametrize("name", [HB1, HB5838, HB4_AMENDMENT])
def test_every_printed_row_is_one_line_and_none_is_lost(name):
    rows_expected, _, header = MEASURED[name]
    rows = _rows(name)
    assert len(rows) == rows_expected
    lines = [line.strip() for line in _unmarked(_read(name)).split("\n")]
    assert lines[header:] == rows
    assert len(lines) == header + rows_expected


@pytest.mark.parametrize("name", [HB1, HB5838, HB4_AMENDMENT])
def test_the_reader_keeps_exactly_the_words_of_the_page(name):
    # same words as the independent dump of the page without its furniture: 0 missing, 0 extra
    words = Counter(_unmarked(_read(name)).split())
    expected = Counter(_all_words(name))
    assert sum(expected.values()) == MEASURED[name][1]
    assert not (expected - words) and not (words - expected)


def test_the_header_keeps_sponsor_line_synopsis_and_statute_cites():
    lines = _read(HB5838).split("\n")
    assert lines[:5] == [
        "Introduced 11/17/2026, by Rep. Curtis J. Tarver, II",
        "SYNOPSIS AS INTRODUCED:",
        "35 ILCS 17/10-10",
        "35 ILCS 17/10-20",
        "35 ILCS 17/10-45",
    ]
    assert lines[5].startswith("    Amends the Live Theater Production Tax Credit Act.")
    assert lines[6] == "    AN ACT concerning revenue."


# ── acceptance 1 and 2: marks kept, and deleted law never read as new law ───────────────────────────────────────────


def test_new_law_and_deleted_law_are_each_wrapped_and_match_the_pages_elements():
    text = _read(HB5838)
    assert _spans(text, NEW_MARK) == _tag_texts(HB5838, "u")
    assert _spans(text, DELETED_MARK) == _tag_texts(HB5838, "strike")
    assert len(_tag_texts(HB5838, "u")) > 0 and len(_tag_texts(HB5838, "strike")) > 0


def test_a_real_line_with_both_deleted_and_new_words():
    # printed: "... facility <u>and has</u> <strike>with the goal of </strike> / <strike>having</strike> a presentation"
    lines = _read(HB5838).split("\n")
    i = lines.index("a qualified production facility **and has** ~~with the goal of~~")
    assert lines[i + 1] == "~~having~~ a presentation scheduled for Broadway's Theater"


def test_deleted_words_are_never_inside_a_new_law_pair():
    lines = [line for line in _read(HB5838).split("\n") if NEW_MARK in line or DELETED_MARK in line]
    assert any(DELETED_MARK in line for line in lines) and any(NEW_MARK in line for line in lines)
    for line in lines:
        assert line.count(NEW_MARK) % 2 == 0 and line.count(DELETED_MARK) % 2 == 0
        assert not re.search(r"\*\*[^*]*~~[^*]*\*\*", line)  # a deleted pair inside a new pair
        assert not re.search(r"~~[^~]*\*\*[^~]*~~", line)  # a new pair inside a deleted pair


def test_cleaned_text_has_the_new_words_and_not_the_deleted_ones():
    text = _read(HB5838)
    clean = without_change_marks(text)
    assert "with the goal of" in text and "with the goal of" not in clean
    assert "a qualified production facility and has" in clean
    assert "no later than 24 months" in clean
    assert NEW_MARK not in clean and DELETED_MARK not in clean
    # a line that held only deleted words is gone, a line with both keeps its new words
    assert "having a presentation scheduled for Broadway's Theater" in clean
    assert len(clean.split("\n")) < len(text.split("\n"))


def test_cleaning_is_idempotent_and_keeps_an_unmarked_page_as_it_is():
    text = _read(HB1)
    assert NEW_MARK not in text and DELETED_MARK not in text
    assert without_change_marks(text) == text
    once = without_change_marks(_read(HB5838))
    assert without_change_marks(once) == once


def test_a_re_run_gives_the_same_text():
    assert _read(HB5838) == _read(HB5838)
    assert _read(HB1) == _read(HB1)


# ── synthetic pages for the rules the two real files cannot show ────────────────────────────────────────────────────


def _page(rows: str) -> bytes:
    return f'<html><body><table class="xsl">{rows}</table></body></html>'.encode()


def _row(n: int, cell: str) -> str:
    return f'<tr><td class="number">{n}</td><td class="junk"></td><td class="xsl" >{cell}</td></tr>'


def test_marker_pairs_hug_the_words_and_the_spaces_stay_outside():
    page = _page(_row(1, "<code>keep </code><u><code> new words </code></u><code>and </code><strike><code>old </code></strike>"))
    assert handle_illinois_html(page, META) == "keep  **new words** and ~~old~~"


def test_a_literal_marker_raises_on_every_page_marked_or_not():
    for cell in (
        "<u><code>new</code></u><code> ** </code>",
        "<strike><code>old</code></strike><code> ~~ </code>",
        "<code>a ** b</code>",
        "<code>a ~~ b ~~ c</code>",
    ):
        with pytest.raises(ValueError):
            handle_illinois_html(_page(_row(1, cell)), META)


def test_an_unknown_layout_raises_instead_of_storing_furniture():
    with pytest.raises(ValueError):
        handle_illinois_html(b"<html><body><p>Page not found</p></body></html>", META)


def test_a_strike_wins_over_a_u_inside_it():
    page = _page(_row(1, "<strike><u><code>both</code></u></strike>"))
    assert handle_illinois_html(page, META) == "~~both~~"


def test_the_diff_cleaner_compares_versions_on_their_law():
    from openstates.cli.text_extract import apply_prediff_cleaning

    marked = _read(HB5838)
    prior, current = apply_prediff_cleaning(
        marked, marked, jurisdiction_name="Illinois", is_bill=True, prior_media_type="text/html", cur_media_type="text/html"
    )
    law = without_change_marks(marked)
    # OPEN-1614: the Introduced paper's printed header (sponsor line to synopsis) is not part of the law either
    assert prior == current == law[law.index("    AN ACT concerning") :]


# ── acceptance 3: amendment papers are not bill versions (OPEN-1139; the rule is ddp_states/il.py AMENDMENT_TEXT_OPENING) ──

BILLS = [HB1, HB5838]


def test_the_real_amendment_paper_is_not_a_bill_version():
    from openstates.utils.version_ordering import is_amendment_text, is_bill_version

    text = _read(HB4_AMENDMENT)
    assert text.splitlines()[2] == "AMENDMENT TO HOUSE BILL 4"  # after the sponsor and "Filed:" lines
    assert is_amendment_text("Illinois", text) is True
    for note in ("", "Amendment 001", "Introduced"):  # the note cannot tell: the text decides
        assert is_bill_version("Illinois", note, raw_text=text) is False


@pytest.mark.parametrize("name", BILLS)
def test_the_real_bills_stay_bill_versions(name):
    from openstates.utils.version_ordering import is_amendment_text, is_bill_version

    text = _read(name)
    assert "Be it enacted" in text
    assert is_amendment_text("Illinois", text) is False
    assert is_bill_version("Illinois", "Introduced", raw_text=text) is True


def test_a_page_with_no_text_is_never_excluded():
    from openstates.utils.version_ordering import is_bill_version

    assert is_bill_version("Illinois", "Amendment 001", raw_text=None) is True
    assert is_bill_version("Illinois", "Amendment 001", raw_text="") is True


def test_the_senate_form_and_a_missing_sponsor_line_are_read_the_same_way():
    # NOT seen on a real page (only the House Bill form is saved): the repository's own `sam001` naming, built from the shape
    from openstates.utils.version_ordering import is_amendment_text

    assert is_amendment_text("Illinois", "Sen. Jane Doe\nFiled: 3/5/2025\nAMENDMENT TO SENATE BILL 12\n    AMENDMENT NO. ____.")
    assert is_amendment_text("Illinois", "AMENDMENT TO HOUSE BILL 4\n    AMENDMENT NO. ____.")


def test_a_bill_that_mentions_an_amendment_further_down_is_not_one():
    from openstates.utils.version_ordering import is_amendment_text

    body = "Introduced 1/9/2025, by Rep. X\nSYNOPSIS AS INTRODUCED:\nNew Act\n    Creates a Act.\n    AMENDMENT TO HOUSE BILL 1 is mentioned here."
    assert is_amendment_text("Illinois", body) is False


def test_an_amendment_that_prints_the_enacting_clause_is_left_alone():
    # core's own guard (is_amendment_text): a document holding "Be it enacted" is a bill text, never flagged
    from openstates.utils.version_ordering import is_amendment_text

    text = "AMENDMENT TO HOUSE BILL 4\n    Be it enacted by the People of the State of Illinois, represented in the General Assembly:"
    assert is_amendment_text("Illinois", text) is False


def test_only_the_bill_form_is_read_an_amendment_to_a_rule_or_a_resolution_is_left_alone():
    # the one real form is "AMENDMENT TO HOUSE BILL n"; nothing else is claimed (pm-review)
    from openstates.utils.version_ordering import is_amendment_text

    for heading in ("AMENDMENT TO HOUSE", "AMENDMENT TO HOUSE RULE 5", "AMENDMENT TO HOUSE JOINT RESOLUTION 3"):
        assert is_amendment_text("Illinois", heading + "\n    AMENDMENT NO. ____.") is False
