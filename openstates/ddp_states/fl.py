"""
Florida's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Pre-diff text cleaning (OPEN-1378) ───────────────────────────────────────────────────────────────────────────────
# Read on every stored Florida comparison on the Mac replica (8,265 not empty, 1,553,311 changed lines, 2026-12-07):
# 7.2% of the changed lines were noise, and 505 comparisons (6.1%) were 95% or more noise, 503 of them PDF.
#   * spacing: 107,356 lines (96,267 in PDFs) were the same words on the other side with other spaces. The PDF reader
#     keeps the page's layout, so "Section 1.       Section 775.21" has a different run of spaces from one print
#     to the next (and an em space between a section number and its text).
#   * "A bill to be entitled": 1,618 comparisons. The Enrolled PDF has no such line; every earlier print does.
#   * a bare bill number line ("HB 5001E", the appropriations bill's page heading): 500 lines, all in one special
#     session's budget bill.
#   * blank lines: 1,942.
# Every line is cut to its words joined by one space (any run of spaces, tabs or em spaces), blank lines go, and the
# two bare lines go. Nothing is re-wrapped and no other line is touched, so a changed word still shows. Both sides are
# cleaned alike, whatever the media type.
_FL_TITLE_LINE = "A bill to be entitled"
_FL_BARE_BILL_NUMBER_RE = re.compile(r"(?:HB|SB|HJR|SJR|HCR|SCR|HR|SR|HM|SM) \d+[A-Z]?")


def _clean_fl_text(text: str) -> str:
    lines = (" ".join(line.split()) for line in text.split("\n"))
    return "\n".join(
        line for line in lines if line and line != _FL_TITLE_LINE and not _FL_BARE_BILL_NUMBER_RE.fullmatch(line)
    )


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Florida's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`)."""
    return _clean_fl_text(prior_text), _clean_fl_text(raw_text)
