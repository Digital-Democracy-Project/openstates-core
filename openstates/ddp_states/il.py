"""
Illinois's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import typing

# ── Reader choice (OPEN-1139; Illinois's own `text/html` reader, replacing upstream's `<code>`-tag reader) ───────────


def readers():
    """Illinois's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.il import handle_illinois_html

    # OPEN-1139: the file repository's .htm printings, read without page furniture, with new law marked ** and deleted
    # law marked ~~ (see fulltext/il.py). Upstream's reader joined every <code> piece and kept struck words unmarked.
    return {"text/html": handle_illinois_html}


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
