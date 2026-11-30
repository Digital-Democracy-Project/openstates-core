"""OPEN-1094: Arizona's amendment PDFs print every change inside "[ ]" brackets (and whole sections inside "<< >>"),
and the two header lines "Be it enacted ..." / "The bill as proposed to be amended is reprinted as follows:" swap
between a bill's text and an amendment's. The reader takes out the struck characters (Alabama's rule), the cleaner
the empty shells, the bracket and caret characters and the two headers.

The PDFs in fixtures/open1094_az are real Arizona 2026 (57th legislature, 2nd regular session) documents from the
local govbot archive; baseline_texts.json holds the stored text of the version each is compared with (production
replica, the comparison's own baseline), and real_headers.json real stored beginnings of documents:

* SB 1473 committee amendment (replica document 121665, baseline 121656 Introduced): "[APPLICABLE]" struck, "[ADOPT,]"
  and "[OR MAINTAIN]" underlined, and a struck two-item list.
* HB 2010 conference committee (126072, baseline 126078): "[ALTERNATIVE ACCESS OPTION...]" struck, "[AND DOES NOT
  PROVIDE ALTERNATIVE ACCESS TO SUBSTANTIALLY SIMILAR CONTENT, SHALL]" underlined.
* HB 2013 Senate floor amendment (125021, baseline 125017): "[THAT IS LARGER THAN TWENTY-FIVE THOUSAND ACRES]" added.
* HB 2086 Senate committee amendment: whole sections in carets, printed as "<<" and ">>" lines.
* HB 2444 House committee amendment, page 1, a scan with no text layer (rendered at 40 dpi to keep the file small).
"""

import ast
import collections
import difflib
import inspect
import json
import pathlib
import re

import pytest

import openstates.ddp_states.az as az
from openstates.cli.text_extract import apply_prediff_cleaning
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1094_az"
READ = CONVERSION_FUNCTIONS["az"]["application/pdf"]
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:az/government"}
BASELINES = json.loads((FIXTURES / "baseline_texts.json").read_text())
HEADERS = json.loads((FIXTURES / "real_headers.json").read_text())
HEADER_FRAGMENTS = ("Be it enacted", "as proposed to be amended")


def _pdf(name):
    return (FIXTURES / name).read_bytes()


def _changed(prior, raw):
    prior, raw = apply_prediff_cleaning(
        prior,
        raw,
        jurisdiction_name="Arizona",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    return [
        line
        for line in difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm="")
        if line[:1] in "+-" and line[:3] not in ("+++", "---")
    ]


def _words(text):
    return re.sub(r"\[|\]|<<|>>", " ", text).split()


# ── the reader (Alabama's strike rule) ──────────────────────────────────────────────────────────────────────────────


def test_the_reader_takes_out_struck_words_and_keeps_underlined_ones():
    data = _pdf("az_sb1473_committee.pdf")
    before = extract_sometimes_numbered_pdf(data, META)
    after = READ(data, META)
    assert "[APPLICABLE]" in before and "APPLICABLE" not in after
    assert "THAT ARE RELATED TO AN ASSISTED LIVING HOME OR ASSISTED LIVING FACILITY" in " ".join(after.split())
    assert "[ADOPT,]" in after and "[OR MAINTAIN]" in after  # underlined: kept, still in their brackets
    assert "APPLIED UNIFORMLY" in before and "APPLIED UNIFORMLY" not in after  # a struck list item
    assert re.search(r"\[\s+\]", after)  # a struck span leaves an empty shell for the cleaner


def test_a_conference_committee_strike_and_addition():
    data = _pdf("az_hb2010_conference.pdf")
    before = extract_sometimes_numbered_pdf(data, META)
    after = READ(data, META)
    assert "OR ALTERNATIVE ACCESS OPTION" in before and "OR ALTERNATIVE ACCESS OPTION" not in after
    assert "AND DOES NOT PROVIDE ALTERNATIVE ACCESS TO SUBSTANTIALLY SIMILAR CONTENT" in after


def test_a_floor_amendment_keeps_its_added_words():
    after = READ(_pdf("az_hb2013_floor_p1_2.pdf"), META)
    assert "[THAT IS LARGER THAN TWENTY-FIVE THOUSAND ACRES]" in after


def test_the_legend_is_not_part_of_the_read_text():
    data = _pdf("az_sb1473_committee.pdf")
    assert "GREEN" in "".join(p.get_text() for p in __import__("fitz").open(stream=data, filetype="pdf"))
    assert "GREEN UNDERLINING" not in READ(data, META).upper()


def test_a_scan_with_no_drawn_lines_reads_as_before_and_does_not_crash():
    data = _pdf("az_hb2444_scan_p1.pdf")
    assert READ(data, META) == extract_sometimes_numbered_pdf(data, META)
    assert READ(data, META).strip() == ""
    assert az._clean_az_text(READ(data, META)) == ""


# ── the cleaner, on real texts ──────────────────────────────────────────────────────────────────────────────────────


def test_committee_amendment_against_the_introduced_text_shows_the_real_change_only():
    changed = _changed(BASELINES["121656"]["text"], READ(_pdf("az_sb1473_committee.pdf"), META))
    joined = "\n".join(changed)
    assert not re.search(r"[\[\]]", joined)
    assert not any(fragment in joined for fragment in HEADER_FRAGMENTS)
    # the changed line reads as the committee's text: two additions, one deletion, no brackets
    assert "+B. A MUNICIPALITY MAY ADOPT, ENFORCE OR MAINTAIN BUILDING, FIRE, SAFETY AND HEALTH CODES" in joined
    assert "-B. A MUNICIPALITY MAY ENFORCE APPLICABLE BUILDING, FIRE, SAFETY AND HEALTH CODES" in joined
    # struck words are not in the new side, the new words are not in the old
    assert not any(line.startswith("+") and "APPLICABLE" in line for line in changed)
    assert not any(line.startswith("-") and "ADOPT," in line for line in changed)


def test_conference_committee_against_the_floor_amendment():
    changed = _changed(BASELINES["126078"]["text"], READ(_pdf("az_hb2010_conference.pdf"), META))
    joined = "\n".join(changed)
    assert not re.search(r"[\[\]]", joined)
    assert not any(fragment in joined for fragment in HEADER_FRAGMENTS)


def test_floor_amendment_against_the_engrossed_text():
    changed = _changed(BASELINES["125017"]["text"], READ(_pdf("az_hb2013_floor_p1_2.pdf"), META))
    joined = "\n".join(changed)
    assert not re.search(r"[\[\]]", joined)
    assert not any(fragment in joined for fragment in HEADER_FRAGMENTS)


def test_carets_come_out_with_their_empty_shells():
    after = READ(_pdf("az_hb2086_carets.pdf"), META)
    assert "<<\n>>" in after
    cleaned = az._clean_az_text(after)
    assert "<<" not in cleaned and ">>" not in cleaned
    assert "Sec.\n2. Section 36-685" in cleaned or "Sec. 2. Section 36-685" in cleaned


def test_carets_in_the_other_encoding_come_out_and_the_section_stays():
    opened = az._clean_az_text(HEADERS["caret_open_131531"])
    assert "≤" not in opened and opened.startswith("Section 1. Section 8-201, Arizona Revised Statutes")
    closed = az._clean_az_text(HEADERS["caret_close_131531"])
    assert "≥" not in closed and "<<" not in closed and "adult invites." in closed


@pytest.mark.parametrize(
    "key, body",
    [
        ("21290", "Section 1. Section 41-5702"),
        ("20460", "Section 1. Section 34-321"),
        ("20753", "Whereas, the Arizona Constitution"),
        ("123401", "To the Chairperson"),
        ("126597", "Section 1. Title 37"),
    ],
)
def test_the_header_forms_are_dropped_wherever_the_line_wraps(key, body):
    cleaned = az._clean_az_text(HEADERS[key])
    assert not any(fragment.lower() in cleaned.lower() for fragment in HEADER_FRAGMENTS)
    assert cleaned.lstrip().startswith(body)


ENROLLED_HEADERS = [
    "Be it enacted by the Legislature of the State of Arizona, with an amendment:",
    "Be it\nenacted by the Legislature of the State of\nArizona, with an amendment:",
    "Be it enacted by the Legislature of the State of Arizona, with amendments:",
    "12 Be it enacted by the Legislature of the State of Arizona, with an amendment:",
]


@pytest.mark.parametrize("header", ENROLLED_HEADERS)
def test_the_enrolled_header_form_is_dropped_like_the_plain_one(header):
    # OPEN-1094 round 2: no stored Arizona document prints this form (0 of 9,186), but it is the same boilerplate line
    cleaned = az._clean_az_text(header + "\nSection 1. Title 9, chapter 4 is amended.")
    assert cleaned == "Section 1. Title 9, chapter 4 is amended."


def test_the_plain_and_enrolled_headers_swap_is_not_a_change():
    body = "\nSection 1. Title 9, chapter 4 is amended."
    assert (
        _changed("Be it enacted by the Legislature of the State of Arizona:" + body, ENROLLED_HEADERS[0] + body) == []
    )


def test_a_body_line_with_an_amendment_wording_is_kept():
    text = (
        "Section 1. Be it enacted by the Legislature of the State of Arizona, with an amendment: see the report.\nText."
    )
    assert "with an amendment: see the report" in az._clean_az_text(text)


def test_the_header_swap_is_not_a_change():
    prior, raw = az.clean_text(
        HEADERS["21290"], HEADERS["126597"], is_bill=True, prior_media_type=None, cur_media_type="application/pdf"
    )
    assert prior.lstrip().startswith("Section 1.") and raw.lstrip().startswith("Section 1.")


def test_a_body_line_that_mentions_the_header_words_is_kept():
    text = "Section 1. The bill as proposed to be amended is reprinted as follows: in the report.\nSection 2. Text."
    assert "reprinted as follows: in the report" in az._clean_az_text(text)
    text = "The bill as proposed to be amended is reprinted as follows: in the report.\nSection 2. Text."
    assert "reprinted as follows: in the report" in az._clean_az_text(text)


def test_empty_shell_leaves_no_space_before_punctuation():
    assert az._clean_az_text("OFFER A REFUND [       ].\nNEXT") == "OFFER A REFUND.\nNEXT"


def test_no_added_word_is_lost_and_the_struck_words_are_gone():
    """The old reading (struck words still in) against the cleaned new one, SB 1473: nothing is gained, and what is lost
    is exactly the words struck in the PDF (the whole of subsection B's struck two-item list, "APPLICABLE" and "OR
    ZONING", in the section for municipalities and again in the one for counties); every added word
    stays."""
    data = _pdf("az_sb1473_committee.pdf")
    old = collections.Counter(_words(az._AZ_HEADER_LINES.sub("", extract_sometimes_numbered_pdf(data, META))))
    new = collections.Counter(_words(az._clean_az_text(READ(data, META))))
    struck = "APPLICABLE ARE BOTH OF THE FOLLOWING: 1. APPLIED UNIFORMLY TO ALL SIMILAR RESIDENTIAL DWELLINGS. 2."
    assert new - old == collections.Counter()
    # "OR ZONING" is struck twice in each section (subsections B and D)
    expected = collections.Counter(struck.split()) + collections.Counter(struck.split())
    expected.update({"OR": 4, "ZONING": 4})
    assert old - new == expected
    assert new["ADOPT,"] == old["ADOPT,"] and new["MAINTAIN"] == old["MAINTAIN"]  # added words, every one kept


# ── the drift rule ──────────────────────────────────────────────────────────────────────────────────────────────────


def test_clean_text_calls_exactly_one_underscored_function():
    """ddp-open-states' check-jurisdiction-drift.py (ddp_states_cleaner_table) reads quality.diff_cleaner as the name of
    that one call without its underscore."""
    tree = ast.parse(inspect.getsource(az.clean_text).lstrip())
    called = [node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
    assert [name for name in called if name.startswith("_")] == ["_clean_az_text", "_clean_az_text"]
    assert set(called) == {"_clean_az_text"}


# ── the ** marker for added words (OPEN-1094, Ramon 2026-11-30): off by default ─────────────────────────────────────


def test_the_marker_is_off_by_default_and_the_stored_text_has_no_asterisks():
    assert az.MARK_ADDED_WORDS is False
    data = _pdf("az_sb1473_committee.pdf")
    assert "**" not in READ(data, META)
    assert "**" not in az._clean_az_text(READ(data, META))


def test_switched_on_it_wraps_the_added_words_and_only_them(monkeypatch):
    data = _pdf("az_sb1473_committee.pdf")
    off = READ(data, META)
    monkeypatch.setattr(az, "MARK_ADDED_WORDS", True)
    on = READ(data, META)
    spans = re.findall(r"\*\*(.+?)\*\*", on)
    assert "ADOPT," in spans and "OR MAINTAIN" in spans
    assert not any("APPLICABLE" in s for s in spans)  # struck: not there at all
    # the wrapped words are exactly the words the brackets held (shells excluded), line by line
    held = [part.strip() for m in re.findall(r"\[([^\[\]]*)\]", off) for part in m.split("\n") if part.strip()]
    assert spans == held
    # nothing else changed: without the markers and the brackets the two texts are the same words
    assert _words(on.replace("**", "")) == _words(off)
    # the markers come out before two versions are compared, so on and off compare alike
    assert az._clean_az_text(on) == az._clean_az_text(off)
    assert "**" not in az._clean_az_text(on)


def test_switched_on_a_text_that_already_holds_asterisks_is_left_as_it_is(monkeypatch):
    monkeypatch.setattr(az, "MARK_ADDED_WORDS", True)
    text = "A [WORD] and **bold**"
    assert az._marked_added_words(text) == text


def test_switched_on_the_scan_and_the_html_are_unchanged(monkeypatch):
    monkeypatch.setattr(az, "MARK_ADDED_WORDS", True)
    assert READ(_pdf("az_hb2444_scan_p1.pdf"), META).strip() == ""
    assert az._marked_added_words(HEADERS["21290"]) == HEADERS["21290"]


@pytest.mark.parametrize(
    "name", ["az_sb1473_committee.pdf", "az_hb2010_conference.pdf", "az_hb2013_floor_p1_2.pdf", "az_hb2086_carets.pdf"]
)
def test_switched_on_every_fixture_cleans_to_the_same_text_as_switched_off(name, monkeypatch):
    data = _pdf(name)
    off = READ(data, META)
    monkeypatch.setattr(az, "MARK_ADDED_WORDS", True)
    on = READ(data, META)
    assert "**" in on or "[" not in off
    assert az._clean_az_text(on) == az._clean_az_text(off)


def test_the_cleaner_takes_every_double_asterisk_out_as_oregons_does():
    """None of the 9,186 stored Arizona documents holds a literal "**" (read 2026-11-30), so the strip needs no guard;
    it runs whether or not the marker is on, so a stored text marked earlier still compares with an unmarked one."""
    prior, raw = az.clean_text(
        "A **WORD** here", "A WORD here", is_bill=True, prior_media_type=None, cur_media_type="application/pdf"
    )
    assert prior == raw == "A WORD here"
