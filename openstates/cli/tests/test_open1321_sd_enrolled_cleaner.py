"""OPEN-1321: South Dakota's pre-diff cleaner, so an Enrolled paper's blank lines, cover heading, repeated title and
Governor's certification block are not changes against the version before it.

Every text is real, from the Mac replica (read 2026-12-05, session 2026; fixtures/open1321_sd_texts.json): SB 50 and
HB 1197 (a bill's Introduced and Enrolled), HB 1183 (a title that wraps after a hyphen), HC 8010 (a commemoration), HCR 6005
(a concurrent resolution) and SB 177 (Introduced and Senate State Affairs Engrossed, not an enrolled print), each with the
comparison stored for it.
"""

import json
import pathlib

import pytest

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import state_rule_for_name
from openstates.ddp_states.sd import _clean_sd_enrolled, _is_sd_enrolled_print, _sd_lines, clean_text

FIXTURES = json.loads((pathlib.Path(__file__).parent / "fixtures" / "open1321_sd_texts.json").read_text())


def pair(key):
    f = FIXTURES[key]
    return f["prior"]["text"], f["current"]["text"]


def compare(prior, raw):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name="South Dakota",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def changed(diff):
    return [line for line in diff.split("\n") if line and line[0] in "+-" and line[:3] not in ("---", "+++")]


def cleaned(key):
    return clean_text(*pair(key), is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")


CERTIFICATION_MARKERS = (
    "Received at this Executive Office",
    "STATE OF SOUTH DAKOTA,",
    "Office of the Secretary of State",
    "File No.",
    "Chapter No.",
    "The attached Act is hereby",
    "Attest:",
    "Asst. Secretary of State",
)


def test_the_stored_comparison_was_mostly_noise():
    # what was stored before this change: blank lines, the cover, the certification block
    stored = changed(FIXTURES["sb50"]["current"]["stored_comparison"])
    assert len(stored) == 76
    assert sum(1 for line in stored if not line[1:].strip()) == 38
    assert any("Received at this Executive Office" in line for line in stored)


def test_an_enrolled_bill_with_no_amendment_has_no_comparison():
    # SB 50: the same body in both prints (a gap where a struck word was, a different wrap, the title wrapped elsewhere)
    assert compare(*pair("sb50")) == ""


def test_the_certification_block_is_not_in_the_text():
    for key in ("sb50", "hb1197", "hb1183"):
        _, current = cleaned(key)
        for marker in CERTIFICATION_MARKERS:
            assert marker not in current, (key, marker)
    # the text ends with its own last line (SB 50: the amended section's last line), not with the repeated title
    assert cleaned("sb50")[1].endswith("means the United States Internal Revenue Code (January 1, 2026).")


def test_the_cover_and_blank_lines_are_not_in_the_text():
    _, current = cleaned("sb50")
    assert "ENROLLED" not in current
    assert "AN ACT" not in current
    assert "Senate Bill 50" not in current
    assert "ENTITLED" not in current
    assert "" not in current.split("\n")
    assert current.split("\n")[0].startswith("An Act to update the reference to the Internal Revenue Code")


def test_spacing_inside_a_line_is_no_change():
    prior, current = cleaned("sb50")
    assert "January 1, 2026" in prior
    assert "January 1, 2026" in current


def test_a_real_change_is_still_a_change_and_only_the_wrap_remains():
    # HB 1197: the section number sits on its own line in the Introduced print and with its text in the Enrolled print
    diff = changed(compare(*pair("hb1197")))
    assert diff == [
        "-25-6-7.",
        "-A petition for adoption may be filed in the circuit court for any of the",
        "+25-6-7. A petition for adoption may be filed in the circuit court for any of the",
    ]


def test_no_body_line_is_lost():
    for key in ("sb50", "hb1197", "hb1183"):
        prior, current = pair(key)
        lines = _sd_lines(current)
        start = next(i for i, line in enumerate(lines) if line.startswith("BE IT ENACTED"))
        stamp = lines.index("Received at this Executive Office")
        out = cleaned(key)[1].split("\n")
        body = [line for line in lines[start:stamp]]
        # the repeated title is the only body-region text the cleaner removes, so every other line is still there
        missing = [line for line in body if line not in out]
        title = " ".join(out[0].split())
        assert all(line.split()[0] in title for line in missing), (key, missing)
        assert len(missing) <= 2


def test_a_title_that_wraps_after_a_hyphen_is_the_same_title():
    prior, current = cleaned("hb1183")
    assert prior.split("\n")[0] == current.split("\n")[0]
    assert "drug-related" in current.split("\n")[0]
    assert changed(compare(*pair("hb1183")))  # the bill itself has changes
    assert not [line for line in changed(compare(*pair("hb1183"))) if line[1:].startswith("An Act to")]


def test_a_commemoration_loses_its_cover_and_sponsors():
    prior, current = cleaned("hc8010")
    assert "Commemoration" not in current.split("\n")[0]
    assert "Introduced by" not in current
    assert current.split("\n")[0].startswith("A LEGISLATIVE COMMEMORATION")
    assert compare(*pair("hc8010")) == ""


def test_a_resolution_loses_its_adoption_and_signature_block():
    _, current = cleaned("hcr6005")
    assert "Adopted by" not in current
    assert "Concurred in by" not in current
    assert "____" not in current
    assert "Speaker of the House" not in current
    assert current.split("\n")[-1] == _sd_lines(pair("hcr6005")[1])[_sd_lines(pair("hcr6005")[1]).index(next(l for l in _sd_lines(pair("hcr6005")[1]) if l.startswith("Adopted by"))) - 1]
    assert not [line for line in changed(compare(*pair("hcr6005"))) if "Adopted" in line or "____" in line]


def test_a_comparison_of_papers_that_are_not_enrolled_is_exactly_what_it_was():
    prior, current = pair("engrossed")
    assert not _is_sd_enrolled_print(_sd_lines(current))
    assert clean_text(prior, current, is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf") == (
        prior,
        current,
    )
    assert compare(prior, current) == FIXTURES["engrossed"]["current"]["stored_comparison"]


def test_a_word_in_the_body_does_not_make_a_paper_an_enrolled_print():
    text = "An Act to do a thing.\nBE IT ENACTED BY THE LEGISLATURE OF THE STATE OF SOUTH DAKOTA:\n\n\nThe bill is ENROLLED\nAN ACT\n"
    assert not _is_sd_enrolled_print(_sd_lines(text))
    assert clean_text("x", text, is_bill=True, prior_media_type=None, cur_media_type="application/pdf") == ("x", text)


def test_only_an_enrolled_print_is_cleaned_not_the_whole_state_pair():
    # the newer text is enrolled, so the older one is cleaned the same way (blank lines and spacing inside lines)
    prior, current = clean_text(
        "An Act  to x.\n\nBE IT ENACTED BY THE LEGISLATURE OF THE STATE OF SOUTH DAKOTA:\nSection 1.   Body.",
        "Senate Bill 9\nENROLLED\nAN ACT\nENTITLED An Act to x.\nBE IT ENACTED BY THE LEGISLATURE OF THE STATE OF SOUTH DAKOTA:\nSection 1. Body.\n",
        is_bill=True,
        prior_media_type=None,
        cur_media_type="application/pdf",
    )
    assert prior == current


def test_the_cleaner_runs_through_the_state_file_and_no_other_state_gets_it():
    assert state_rule_for_name("South Dakota", "clean_text") is clean_text
    prior, raw = pair("sb50")
    kwargs = dict(is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")
    assert apply_prediff_cleaning(prior, raw, jurisdiction_name="South Dakota", **kwargs) == cleaned("sb50")
    # a state with no cleaner of its own is handed its text unchanged
    assert apply_prediff_cleaning(prior, raw, jurisdiction_name="Florida", **kwargs) == (prior, raw)


def test_the_enrolled_clean_is_the_same_for_the_two_helpers():
    lines = _sd_lines(pair("sb50")[1])
    assert _clean_sd_enrolled(lines, enrolled=True) == cleaned("sb50")[1]


@pytest.mark.parametrize("key", ["sb50", "hb1197", "hb1183", "hc8010", "hcr6005"])
def test_the_enrolled_papers_are_told_from_their_own_text(key):
    assert _is_sd_enrolled_print(_sd_lines(pair(key)[1]))
    assert not _is_sd_enrolled_print(_sd_lines(pair(key)[0]))


# ── what the cleaner must leave alone (pm-review) ────────────────────────────────────────────────────────────────────
KW = dict(is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")
ENACTING = "BE IT ENACTED BY THE LEGISLATURE OF THE STATE OF SOUTH DAKOTA:"


@pytest.mark.parametrize("cover", ["House Bill 12", "Senate Bill 7", "Senate Resolution 701", "House Commemoration 8010"])
def test_a_cover_number_alone_does_not_make_a_paper_an_enrolled_print(cover):
    text = f"{cover}\nAn Act to do a thing.\n\n{ENACTING}\nSection 1.   Body.\n"
    assert not _is_sd_enrolled_print(_sd_lines(text))
    assert clean_text("x", text, **KW) == ("x", text)


def test_a_title_repeated_at_the_end_is_kept_when_no_certification_block_follows_it():
    # a body that ends on the title's own words, with no stamp after it: nothing is dropped from it
    title = "An Act to do a thing."
    text = f"ENROLLED\nAN ACT\nENTITLED {title}\n{ENACTING}\nSection 1. Body.\n{title}\n"
    _, current = clean_text("x", text, **KW)
    assert current.split("\n") == [title, ENACTING, "Section 1. Body.", title]


def test_a_title_repeated_before_the_stamp_is_dropped():
    title = "An Act to do a thing."
    text = f"ENROLLED\nAN ACT\nENTITLED {title}\n{ENACTING}\nSection 1. Body.\n{title}\nReceived at this Executive Office\nBy\n"
    _, current = clean_text("x", text, **KW)
    assert current.split("\n") == [title, ENACTING, "Section 1. Body."]


def test_resolution_text_that_says_adopted_by_is_kept_unless_a_signature_follows():
    body = "ENROLLED\nAN ACT\nA RESOLUTION to thank.\nWHEREAS, x;\nAdopted by the Senate, the plan is good.\nBE IT RESOLVED, y.\n"
    assert clean_text("x", body, **KW)[1].endswith("BE IT RESOLVED, y.")
    assert "Adopted by the Senate, the plan is good." in clean_text("x", body, **KW)[1]
    signed = "ENROLLED\nAN ACT\nA RESOLUTION to thank.\nWHEREAS, x;\nAdopted by the Senate, January 15, 2026\n" + "_" * 21 + "\nA B\n"
    assert clean_text("x", signed, **KW)[1].endswith("WHEREAS, x;")


def test_a_commemoration_cover_without_its_own_first_line_is_left_whole():
    text = "Senate Commemoration 9\nIntroduced by: Senators A and B\nWHEREAS, x;\nNOW, THEREFORE, y.\n"
    assert _is_sd_enrolled_print(_sd_lines(text))
    assert clean_text("x", text, **KW)[1].split("\n") == ["Introduced by: Senators A and B", "WHEREAS, x;", "NOW, THEREFORE, y."]
