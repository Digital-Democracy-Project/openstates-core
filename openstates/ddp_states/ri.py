"""
Rhode Island's action-label rule (OPEN-822, PLAN-state-specific-handling §5.4, epic OPEN-146).

The scraper's categorizer (openstates-scrapers `scrapers/ri/actions.py`) tags "Committee recommended measure be held
for further study" `committee-failure`. In Rhode Island that is the committee's usual holding step, not a defeat: the
bill stays in committee and often comes back. On the Mac replica (2026-11-24, session 2026, 14,325 actions on 3,011
bills) it is the only line carrying `committee-failure`: 2,222 lines, every one with the site's date prefix
("04/28/2026 Committee recommended ..."), and 602 of the bills held later passed a chamber.

So a "held for further study" line loses `committee-failure` and the bill reads as still in committee. No label is put
in its place: OpenStates has none that means "held" (a judgement call, put to Ramon on the pull request). Every other
label and line is left as given; "Committee recommended Substitute A be held for further study" (6 lines) carries only
`substitution` and keeps it.
"""

import re
import typing

from openstates.ddp_states._stored_text import StoredTextShape

# Searched, not anchored: the stored text starts with the date the site prints ("04/28/2026 ").
_HELD_FOR_FURTHER_STUDY = re.compile(r"\bheld for further study\b", re.I)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: no `committee-failure` on a "held for further study" line, every other label as given."""
    if "committee-failure" in classification and _HELD_FOR_FURTHER_STUDY.search(description or ""):
        return [c for c in classification if c != "committee-failure"]
    return list(classification)


# ── Reader choice (replaces upstream's entry in openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS) ─────────────


def readers():
    """Rhode Island's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.al import read_without_struck_text
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    # OPEN-1173: struck-out words removed by Alabama's reader, see fulltext/al.py.
    return {"application/pdf": read_without_struck_text(extract_sometimes_numbered_pdf)}


# ── Stored-text noise (rule C6; OPEN-1757) ────────────────────────────────────────────────────────────────────────────
# Every Rhode Island bill PDF opens with the page header "2026 -- H 8588" (the year, "--", the bill number, then " SUBSTITUTE A"
# and/or " AS AMENDED" on a later print), over the "LC006514" drafting-file code. Rhode Island's PDFs are numbered, and the
# numbered reader keeps only a line that starts with a number: the year was taken for a margin number, so what is stored
# is its tail, "-- H 8588", as the FIRST line of the text and nowhere else (Mac replica, 2026-12-19: all 3,383 stored Rhode
# Island documents start with it, 3,016 as "-- H 8588" / "-- S 2001" and 367 with a SUBSTITUTE/AS AMENDED suffix; none has
# it past the first line; none is an OCR text). The tail is not the page's words (the page prints "2026 -- H 8588") and not
# the bill's text, so it is dropped from the stored text. Only the whole line is dropped, by the write-time guard's rules.
STORED_TEXT_NOISE = {
    "application/pdf": (
        StoredTextShape(
            "header_tail",
            re.compile(r"-- [HS] \d{1,5}(?: SUBSTITUTE [A-Z])?(?: AS AMENDED)?"),
            ("substitute", "as", "amended"),
        ),
    ),
}
