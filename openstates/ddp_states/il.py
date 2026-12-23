"""
Illinois's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing


# ── Re-Enrolled after Enrolled (OPEN-1807) ───────────────────────────────────────────────────────────────────────────
# HB 2568 (104th) holds "Enrolled" and "Re-Enrolled" (the enrolled bill printed again with corrected wording), both
# (FINAL_PASSAGE, 0.0) with no date, so they tied and "latest" followed row order (Mac replica, 2026-12-23: 1 of 879
# Enrolled papers). The re-enrolled paper is the later one.
def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Illinois's (stage, ordinal) for `version_ordering.version_sort_key` for "Re-Enrolled", or None to keep
    `note_stage`'s. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_FINAL_PASSAGE

    if note.strip().lower() == "re-enrolled":
        return (STAGE_FINAL_PASSAGE, 1.0)
    return None


# ── Reader choice (OPEN-1139; Illinois's own `text/html` reader, replacing upstream's `<code>`-tag reader) ───────────


def readers():
    """Illinois's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.il import handle_illinois_html

    # OPEN-1139: the file repository's .htm printings, read without page furniture, with new law marked ** and deleted
    # law marked ~~ (see fulltext/il.py). Upstream's reader joined every <code> piece and kept struck words unmarked.
    return {"text/html": handle_illinois_html}


# ── Amendment papers are not bill versions (OPEN-1139 acceptance 3) ───────────────────────────────────────────────────
#
# The file repository holds each amendment as its own .htm next to the bill (`10400HB0004ham001.htm`, a House floor or
# committee amendment), and the bill's versions are told apart only by their text: a version's note names no paper kind
# the rule below could read. An amendment paper prints, after at most a sponsor line and a "Filed:" line (the reader drops
# the title block), the heading "AMENDMENT TO HOUSE BILL n" / "AMENDMENT TO SENATE BILL n" and then "AMENDMENT NO. ____.
# Amend House Bill n ...". A bill, introduced or engrossed, opens "Introduced ..., by Rep. ..." / "SYNOPSIS AS INTRODUCED:"
# and holds "Be it enacted" (which `is_amendment_text` also never flags). Only the House Bill form is seen on a real page
# (10400HB0004ham001, saved by the probe 2026-12-01); the Senate Bill form is the repository's own naming (`sam001`),
# not yet seen on a saved page. An amendment to a resolution ("AMENDMENT TO HOUSE JOINT RESOLUTION n") is not covered: no
# such page is saved, so it stays a version until one is.
AMENDMENT_TEXT_OPENING = re.compile(r"\A(?:[^\n]*\n){0,3}?[ \t]*AMENDMENT[ \t]+TO[ \t]+(?:HOUSE|SENATE)[ \t]+BILL\b")


# ── Pre-diff text cleaning (OPEN-1139) ───────────────────────────────────────────────────────────────────────────────


# OPEN-1614: the Introduced paper prints a header the Engrossed and Enrolled papers do not, and a comparison read it as a
# removed change (1,241 of the 1,558 stored comparisons on the 104th open with it). Measured over all 17,502 stored Illinois texts of the
# 104th (replica, 2026-12-11): 10,134 start "Introduced <date>, by Rep./Sen. <name>" (the date is sometimes blank or
# padded with underscores and the sponsor can wrap to the next line), then "SYNOPSIS AS INTRODUCED:" within the first
# three lines, then statute-citation lines (none, one or many; indent varies), then the synopsis (one to five lines,
# appropriations ones carry amounts), then sometimes "STATE MANDATES ACT MAY REQUIRE REIMBURSEMENT" / "MAY APPLY", and the
# body begins at "    AN ACT concerning ..." (10,095) or, for a joint resolution, the title line "HOUSE JOINT
# RESOLUTION" / "SENATE JOINT RESOLUTION" (39). Indent cannot tell a citation from the synopsis, so the header ends where
# the body begins. Nothing else prints it: Engrossed, Enrolled, amendment papers ("Rep. <name>" / "Filed:" / "AMENDMENT TO
# ... BILL n") and the resolutions do not start with "Introduced". A text that does not match is left untouched.
_IL_INTRODUCED_OPENING = re.compile(r"Introduced\b")
_IL_SYNOPSIS_LINE = "SYNOPSIS AS INTRODUCED:"
_IL_BODY_START = re.compile(r"[ \t]+AN ACT\b|(?:HOUSE|SENATE) JOINT RESOLUTION[ \t]*$")


def _without_introduced_header(text: str) -> str:
    """The text with the Introduced paper's printed header (see the block comment above) out: every line before the
    body's first line. Untouched unless the text opens "Introduced", names "SYNOPSIS AS INTRODUCED:" within its first
    three lines and a body-start line follows before any "Be it enacted"."""
    if not _IL_INTRODUCED_OPENING.match(text):
        return text
    lines = text.split("\n")
    if _IL_SYNOPSIS_LINE not in lines[:3]:
        return text
    for i, line in enumerate(lines):
        if _IL_BODY_START.match(line):
            return "\n".join(lines[i:])
        if "Be it enacted" in line:
            break
    return text


def _clean_il_text(text: str) -> str:
    """One side's pre-diff cleaning: the text as it reads once the bill is law (deleted words and the change marks
    out) and without the Introduced paper's printed header, so two versions compare on their law and not on how each
    marked it or on what only one of them prints."""
    from openstates.fulltext.il import without_change_marks

    return _without_introduced_header(without_change_marks(text))


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Illinois's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`). Exactly one underscored
    cleaner is called (the manifest's `quality.diff_cleaner: clean_il_text`, read by ddp-open-states'
    check-jurisdiction-drift.py)."""
    return _clean_il_text(prior_text), _clean_il_text(raw_text)
