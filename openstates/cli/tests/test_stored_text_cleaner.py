"""Stored-text cleaner (rule C6): whole lines of exact per-state debris only, behind a write-time guard.

The lines are real shapes from the Mac replica (Vermont, Virginia and Massachusetts PDFs, 2026-12-17) with the bill
text made generic: no member name appears here.
"""
import collections
import re

from openstates.cli import text_extract
from openstates.ddp_states import vt
from openstates.ddp_states import _stored_text
from openstates.ddp_states._stored_text import StoredTextShape, clean_stored_text, guarded_clean

VT_JID = "ocd-jurisdiction/country:us/state:vt/government"
VA_JID = "ocd-jurisdiction/country:us/state:va/government"
WA_JID = "ocd-jurisdiction/country:us/state:wa/government"
PDF = "application/pdf"

VT_TEXT = "H.1\nPage 1 of 25\nAn act relating to a thing\nIt is hereby enacted:\nPage 2 of 25\nSec. 1. 1 V.S.A. § 1 is amended\n"
VA_TEXT = (
    "SESSION\nHOUSE BILL NO. 641\n+\n+\nA BILL to amend the Code of Virginia.\n"
    "Be it enacted by the General Assembly of Virginia:\n1. That § 2.2-100 is amended.\nof 12\n  +  \n"
)
MA_TEXT = "Page 1 of 3\nSECTION 1. Section 2 of chapter 3 of the General Laws is hereby amended.\nof 2\nof 3\nthe sentence ends here.\n"


def test_vermont_page_footer_removed():
    out = clean_stored_text(VT_TEXT, "vt", PDF)
    assert out == "H.1\nAn act relating to a thing\nIt is hereby enacted:\nSec. 1. 1 V.S.A. § 1 is amended\n"


def test_virginia_shapes_removed_year_and_header_stay():
    out = clean_stored_text(VA_TEXT, "va", PDF)
    assert out == (
        "HOUSE BILL NO. 641\nA BILL to amend the Code of Virginia.\n"
        "Be it enacted by the General Assembly of Virginia:\n1. That § 2.2-100 is amended.\n"
    )
    # "2026 SESSION" is a real printed header: not the bare shape, stays
    assert clean_stored_text("2026 SESSION\nINTRODUCED\n", "va", PDF) == "2026 SESSION\nINTRODUCED\n"


def test_massachusetts_footers_removed():
    out = clean_stored_text(MA_TEXT, "ma", PDF)
    assert out == "SECTION 1. Section 2 of chapter 3 of the General Laws is hereby amended.\nthe sentence ends here.\n"


def test_only_exact_whole_lines_go():
    keep = (
        "see page 3 of 12 of the act\n"  # a sentence that mentions a page
        "Page 3 of 12 and more words\n"
        "of 12 days\n"
        "of 1234\n"  # four digits: not the footer shape
        "+ 5\n"
        "SESSION LAWS\n"
        "of\n"
    )
    for state in ("va", "ma", "vt"):
        assert clean_stored_text(keep, state, PDF) == keep, state


def test_form_feed_line_is_never_a_shape():
    text = "line one\n\fof 3\nline two\n"
    assert clean_stored_text(text, "ma", PDF) == text


def test_state_without_noise_list_and_other_media_type_are_byte_identical():
    text = "SESSION\n+\nof 12\nPage 1 of 2\n"
    assert clean_stored_text(text, "wa", PDF) is text  # no noise list at all
    assert clean_stored_text(text, "va", "text/html") is text  # a list for PDFs only
    assert clean_stored_text(text, None, PDF) is text
    assert clean_stored_text(text, "zz", PDF) is text


def test_nothing_to_remove_returns_same_string():
    text = "An act relating to a thing\n"
    assert clean_stored_text(text, "vt", PDF) is text


def test_cleaned_lines_are_a_subsequence_and_idempotent():
    for state, text in (("vt", VT_TEXT), ("va", VA_TEXT), ("ma", MA_TEXT)):
        once = clean_stored_text(text, state, PDF)
        it = iter(text.split("\n"))
        assert all(any(k == o for o in it) for k in once.split("\n"))
        assert clean_stored_text(once, state, PDF) == once


def test_every_removed_word_is_a_noise_word():
    shapes = text_extract_shapes("va")
    cleaned, removed, reason = guarded_clean(VA_TEXT, shapes)
    assert reason is None
    lost = _stored_text._words(VA_TEXT) - _stored_text._words(cleaned)
    assert set(lost) <= {"session", "of"}
    assert removed == collections.Counter({"lone_plus": 3, "bare_session": 1, "page_footer_tail": 1})


def text_extract_shapes(state):
    return _stored_text.noise_shapes(state, PDF)


def test_guard_refuses_a_pattern_that_would_drop_real_words():
    # A deliberately broken list: the second shape also matches a real heading line, which has no letter or digit
    # left after the shape is taken out, so only the word check (c) can see it.
    broken = (
        StoredTextShape("page_footer_tail", re.compile(r"of \d{1,3}"), ("of",)),
        StoredTextShape("broken", re.compile(r"SECTION \d+\."), ("of",)),
    )
    text = "SECTION 1.\nreal words here\nof 2\n"
    out, removed, reason = guarded_clean(text, broken)
    assert reason == "word_lost"
    assert out == text and not removed


def test_guard_refuses_a_removed_line_that_is_not_on_the_list():
    # check (b): a line missing from the kept lines must match the list. Here the cleaner "removed" a real line.
    shapes = text_extract_shapes("ma")
    original = ["of 3", "tax of 5 percent"]
    assert _stored_text._refusal(original, ["of 3"], ["tax of 5 percent"], shapes) == "removed_line_not_in_noise_list"


def test_guard_refuses_a_non_subsequence():
    shapes = text_extract_shapes("vt")
    assert _stored_text._refusal(["a", "b"], ["b", "a"], [], shapes) == "not_subsequence"


def test_guard_refuses_a_non_idempotent_list(monkeypatch):
    # "of 1" is removed, which leaves a second "of 1" line next to a pattern that only matches after a join: emulate by a
    # list whose first pass exposes a new match
    shape = StoredTextShape("pair", re.compile(r"of \d"), ("of",))
    calls = {"n": 0}
    real = _stored_text.clean_lines

    def flaky(text, shapes):
        calls["n"] += 1
        if calls["n"] == 2:  # the idempotence pass finds one more line to remove
            return "changed", collections.Counter()
        return real(text, shapes)

    monkeypatch.setattr(_stored_text, "clean_lines", flaky)
    text = "keep\nof 1\n"
    out, removed, reason = guarded_clean(text, (shape,))
    assert reason == "not_idempotent" and out == text


def test_document_of_footers_only_is_left_alone():
    text = "of 4\nof 4\nof 4"
    out, removed, reason = guarded_clean(text, text_extract_shapes("ma"))
    assert reason == "would_empty_document" and out == text


def test_refusal_is_counted_and_logged_and_original_kept(monkeypatch, caplog):
    broken = {PDF: (StoredTextShape("broken", re.compile(r"SECTION \d+\."), ()),)}
    monkeypatch.setattr(vt, "STORED_TEXT_NOISE", broken)
    _stored_text.STATS.clear()
    text = "SECTION 1.\nwords\n"
    with caplog.at_level("WARNING"):
        assert clean_stored_text(text, "vt", PDF, "http://example.test/x.pdf") == text
    assert _stored_text.STATS["clean_refused"] == 1
    assert "word_lost" in caplog.text and "example.test" in caplog.text


def test_applied_counters():
    _stored_text.STATS.clear()
    clean_stored_text(VT_TEXT, "vt", PDF)
    assert _stored_text.STATS["clean_applied"] == 1
    assert _stored_text.STATS["removed:page_footer"] == 2


def _meta(jid, media=PDF):
    return {"url": "http://example.test/doc", "media_type": media, "title": "t", "jurisdiction_id": jid}


def test_extract_text_cleans_for_vermont_and_not_for_other_states():
    func = lambda data, meta: VT_TEXT + "\0"  # noqa: E731
    text, ocr = text_extract._extract_text(func, b"%PDF-1.4", _meta(VT_JID))
    assert text == clean_stored_text(VT_TEXT, "vt", PDF) and ocr is None
    # Washington has no noise list: the reader's text (nulls stripped, as before) is stored as it is
    text, _ = text_extract._extract_text(func, b"%PDF-1.4", _meta(WA_JID))
    assert text == VT_TEXT
    # Vermont HTML: no list for the media type
    text, _ = text_extract._extract_text(func, b"<html>", _meta(VT_JID, "text/html"))
    assert text == VT_TEXT


def test_extract_text_unknown_jurisdiction_is_unchanged():
    func = lambda data, meta: "of 12\nx"  # noqa: E731
    text, _ = text_extract._extract_text(func, b"x", _meta("ocd-jurisdiction/country:us/state:zz/government"))
    assert text == "of 12\nx"


def test_a_shape_may_only_lose_its_own_words():
    # the second shape is broken (it also matches "SESSION"), and "session" is allowed only by the first shape:
    # a union of allowed words would let it through; the matched shape's own words refuse it
    shapes = (
        StoredTextShape("bare_session", re.compile(r"SESSION \d+"), ("session",)),
        StoredTextShape("broken_tail", re.compile(r"SESSION"), ("of",)),
    )
    out, removed, reason = guarded_clean("SESSION\nreal words\nSESSION 5\n", shapes)
    assert reason == "word_lost" and out == "SESSION\nreal words\nSESSION 5\n"


def test_line_separators_are_kept_exactly():
    # only the matched line (and its own newline) goes: start, middle and end of a document, CRLF lines untouched
    assert clean_stored_text("of 2\nA\nof 3\nB\nof 4", "ma", PDF) == "A\nB"
    assert clean_stored_text("A\n\nof 3\n\nB\n", "ma", PDF) == "A\n\n\nB\n"
    assert clean_stored_text("A\r\nof 3\r\nB\r\n", "ma", PDF) == "A\r\nof 3\r\nB\r\n"  # a CR line is not the shape
    assert clean_stored_text("A\nof 3\n", "ma", PDF) == "A\n"


def test_extract_text_needs_no_url_for_an_unconfigured_state():
    func = lambda data, meta: "x\nof 3"  # noqa: E731
    meta = {"media_type": PDF, "title": "t", "jurisdiction_id": WA_JID}
    assert text_extract._extract_text(func, b"%PDF-1.4", meta)[0] == "x\nof 3"
