"""
Illinois's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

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


def _clean_il_text(text: str) -> str:
    """One side's pre-diff cleaning: the text as it reads once the bill is law (deleted words and the change marks
    out), so two versions compare on their law and not on how each marked it."""
    from openstates.fulltext.il import without_change_marks

    return without_change_marks(text)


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
