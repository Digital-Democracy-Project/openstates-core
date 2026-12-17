"""OPEN-1742: Indiana's running page footers ("HB 1231—LS 6858/DI 153") are debris in the STORED text (rule C6), and the
pre-diff cleaner's Digest cut and page furniture still work when they are gone.

The lines are real shapes from the Mac replica (1,775 Indiana PDF documents, 2026-12-17) with the bill text made generic;
the two-part documents below are built from the real page layout (footer last on its page, the page break and the page
number at the start of the next line).
"""
import importlib

import pytest

from openstates.ddp_states import _stored_text
from openstates.ddp_states._stored_text import (
    StoredTextShape,
    clean_stored_text,
    guarded_clean,
    noise_shapes,
)

IN = importlib.import_module("openstates.ddp_states.in")
PDF = "application/pdf"

# Two Digest pages ("Digest Continued"), then two bill pages, the second with its page number; footers on every page.
TWO_PART = (
    "                                                   *HB1231.2*\n"
    "\n"
    "                                                                   January 22, 2026\n"
    "\n"
    "               HOUSE BILL No. 1231\n"
    "                     _____\n"
    "  DIGEST OF HB 1231 (Updated January 21, 2026 3:34 pm - DI 153)\n"
    "\n"
    "Citations Affected: IC 8-1; IC 13-11.\n"
    "Synopsis: A generic summary of the bill.\n"
    "\n"
    "\n"
    "HB 1231—LS 6858/DI 153\n"
    "\fDigest Continued\n"
    "more of the generic summary\n"
    "\n"
    "     HB 1231—LS 6858/DI 153\n"
    "\f                                                                                 January 22, 2026\n"
    "\n"
    "                Second Regular Session of the 124th General Assembly (2026)\n"
    "\n"
    "SECTION 1. IC 8-1-1 IS AMENDED TO READ AS FOLLOWS.\n"
    "     HB 1231—LS 6858/DI 153\n"
    "\f                                       2\n"
    "\n"
    "Sec. 2. A generic sentence.\n"
    "                                  HB 1231—LS 6858/DI 153\n"
)
ENROLLED = (
    "                    First Regular Session of the 124th General Assembly\n"
    "\n"
    "   Sec. 9. A generic sentence.\n"
    "2026      IN 1110—LS 6535/DI 150\n"
    "\f                                 3\n"
    "   Sec. 10. A bare sentence.\n"
    "HEA 1110 — Concur\n"
)


@pytest.mark.parametrize(
    "footer",
    [
        "HB 1231—LS 6858/DI 153",
        "SB 277—LS 6849/DI 150",
        "EH 1192—LS 6703/DI 148",
        "ES 270—LS 7084/DI 87",
        "SB 3—LS 7038/DI 106",
        "HB 1429—LS 7002/DI 87",
        "     ES 270—LS 7084/DI 87",  # padded on the left, as on the page's bottom
        "2026                                                  IN 1011—LS 6005/DI 104",  # Introduced: ONE line
        "2026                                                    IN 63—LS 6204/DI 153",
        "HR 1526/DI 140                                                                   2026",
        "HC 1—HC 1003/DI 92",
        "SJ 7—SJ 9604/DI 92",
        "2026                                                          HC 1015/DI 140",
    ],
)
def test_a_footer_line_is_removed_from_the_stored_text(footer):
    assert (
        clean_stored_text("before\n%s\nafter\n" % footer, "in", PDF)
        == "before\nafter\n"
    )


@pytest.mark.parametrize(
    "line",
    [
        "see HB 1231—LS 6858/DI 153 above",  # a sentence that carries one
        "HB 1231—LS 6858",  # no /DI part
        "HB 1231—LS 6858/DI",
        "HB 1231—LS 6858/DI 1534",  # four digits
        "HB 1231-LS 6858/DI 153",  # a hyphen: the stored text prints the em dash
        "hb 1231—ls 6858/di 153",
        "XX 1231—LS 6858/DI 153",  # not a bill code
        "2026 IN 1011—LS 6005/DI 104 and more",
        "RR 3508/DI JR",  # a resolution footer ending in initials: not listed
        "HEA 1110 — Concur",  # the Enrolled act's own footer: not listed
        "SEA 56",
        "SB 76 is amended by this act.",
        "Sec. 12. DI 150 LS 6535",
        "40 CFR 146.91 to the department within the time frames described",
    ],
)
def test_a_line_that_only_looks_like_a_footer_is_kept(line):
    text = "before\n%s\nafter\n" % line
    assert clean_stored_text(text, "in", PDF) == text


def test_a_footer_with_a_form_feed_or_carriage_return_is_kept():
    # a page break glued to a footer line is never matched (the page break stays)
    text = "a\n\fHB 1231—LS 6858/DI 153\nb\r\nHB 1231—LS 6858/DI 153\r\nc\n"
    assert clean_stored_text(text, "in", PDF) == text


def test_other_media_types_and_states_are_untouched():
    footer = "a\nHB 1231—LS 6858/DI 153\nb\n"
    assert clean_stored_text(footer, "in", "text/html") == footer
    assert clean_stored_text(footer, "mi", PDF) == footer


def test_the_stored_text_keeps_page_breaks_and_page_numbers():
    out = clean_stored_text(TWO_PART, "in", PDF)
    assert "LS 6858" not in out
    assert out.count("\f") == TWO_PART.count("\f") == 3
    assert (
        "\f                                       2\n" in out
        and "\fDigest Continued\n" in out
    )


def test_the_digest_cut_and_the_comparison_are_the_same_with_and_without_the_footers():
    stored = clean_stored_text(TWO_PART, "in", PDF)
    assert stored != TWO_PART
    before = TWO_PART.split("\n")
    after = stored.split("\n")
    # the Digest is found on both, and what it leaves out is the same lines (the footers aside)
    assert (
        IN._in_digest_bounds(before) is not None
        and IN._in_digest_bounds(after) is not None
    )

    def cut(lines, b):
        return [
            x
            for x in lines[: b[0]] + lines[b[1] + 1 :]
            if x.strip() and "LS 6858" not in x
        ]

    assert cut(before, IN._in_digest_bounds(before)) == cut(
        after, IN._in_digest_bounds(after)
    )
    cleaned = IN._clean_in_text(stored)
    assert cleaned == IN._clean_in_text(TWO_PART)
    assert cleaned == (
        "HOUSE BILL No. 1231\n_____\nSecond Regular Session of the 124th General Assembly (2026)\n"
        "SECTION 1. IC 8-1-1 IS AMENDED TO READ AS FOLLOWS.\nSec. 2. A generic sentence."
    )


def test_page_numbers_are_still_dropped_when_the_footer_before_them_is_gone():
    stored = clean_stored_text(ENROLLED, "in", PDF)
    assert "IN 1110" not in stored
    # the Enrolled act's own footer ("HEA 1110 — Concur") is not stored debris: it stays, and the cleaner drops it
    assert "HEA 1110 — Concur" in stored
    assert IN._clean_in_text(stored) == IN._clean_in_text(ENROLLED)
    assert IN._clean_in_text(stored) == (
        "First Regular Session of the 124th General Assembly\nSec. 9. A generic sentence.\nSec. 10. A bare sentence."
    )


def test_the_clean_step_is_idempotent_and_loses_no_word():
    for text in (TWO_PART, ENROLLED):
        once = clean_stored_text(text, "in", PDF)
        assert clean_stored_text(once, "in", PDF) == once
        out, removed, reason = guarded_clean(text, noise_shapes("in", PDF))
        assert reason is None and sum(removed.values()) > 0
        assert _stored_text._words(text) - _stored_text._words(
            out
        ) == _stored_text._words(
            "\n".join(line for line in text.split("\n") if line not in out.split("\n"))
        )


def test_the_guard_keeps_the_original_when_a_word_would_be_lost(monkeypatch):
    # a footer shape that forgets one of its own words ("ls") must be refused, the original text stored
    forgetful = {
        PDF: (
            StoredTextShape(
                "ls_di_footer", IN.STORED_TEXT_NOISE[PDF][0].pattern, ("hb", "di")
            ),
        )
    }
    monkeypatch.setattr(IN, "STORED_TEXT_NOISE", forgetful)
    _stored_text.STATS.clear()
    text = "a\nHB 1231—LS 6858/DI 153\nb\n"
    assert clean_stored_text(text, "in", PDF) == text
    assert _stored_text.STATS["clean_refused"] == 1


def test_a_document_of_footers_only_is_left_alone():
    text = "HB 1231—LS 6858/DI 153\nHB 1231—LS 6858/DI 153"
    out, removed, reason = guarded_clean(text, noise_shapes("in", PDF))
    assert reason == "would_empty_document" and out == text


def test_a_digest_on_the_last_page_with_no_page_break_after_it_is_not_cut():
    # pm-review question: with no later page break the end is not found, so nothing is cut (as the old rule when no footer
    # was found). The saved texts have none: presence of a Digest was identical on all 1,775 documents, before and after.
    lines = ["DIGEST OF HB 1", "Synopsis: a summary", "HB 1—LS 1/DI 1"]
    assert IN._in_digest_bounds(lines) is None
    assert IN._in_digest_bounds([x for x in lines if "LS 1" not in x]) is None


def test_blank_lines_between_the_footer_and_the_page_break_change_nothing():
    base = [
        "DIGEST OF HB 1",
        "Synopsis: a summary",
        "HB 1—LS 1/DI 1",
        "\fSecond Regular Session",
        "bill text",
    ]
    spaced = base[:3] + ["", "   "] + base[3:]
    stored = [x for x in spaced if "LS 1" not in x]
    texts = ["\n".join(x) for x in (base, spaced, stored)]
    assert len({IN._clean_in_text(t) for t in texts}) == 1
    assert IN._clean_in_text(texts[0]) == "Second Regular Session\nbill text"
