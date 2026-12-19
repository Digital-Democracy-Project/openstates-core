"""
The District of Columbia's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Action labels (OPEN-1590) ─────────────────────────────────────────────────────────────────────────────────────────

# The Council passes a measure on its "Final Reading" (or "Final Reading, CC"): one chamber, one vote. The scraper
# labels both only `reading-3`, so DDP's stage reader (ddp-broker-py `bill_stage`, which enters a one-house legislature's
# passage only from an action tagged `passage`, as for Nebraska) never reads a D.C. bill as passed: on the Mac replica
# (2026-12-12, session 26, 2,054 bills) 0 bills reached "Passed one chamber" or "Passed both chambers" while 1,354 such
# actions (421 "Final Reading", 933 "Final Reading, CC") sit on 1,351 bills, and every one of the 1,309 enacted bills has
# one (all stored D.C. sessions: 1,354 exact lines, none with other spacing). Exact description only; "First Reading", retained, transmitted, signed and approved lines keep their labels.
_FINAL_READING = frozenset({"Final Reading", "Final Reading, CC"})

# An emergency declaration is a separate vote on whether a bill is taken up as an emergency measure. When it fails the
# bill is not considered that day and stays with the Council. Read on the Mac replica (2026-12-18, all 14,066 stored
# D.C. actions, 2,080 bills): 4 lines carry `failure`, and every one says an emergency declaration failed ("Not
# Considered; Emergency Declaration Failed", "Agendized; not considered at the request of CM ... EME Declaration
# Failed."); each of their 4 bills has "Retained by the Council" and no other failure line, so DDP's stage reader
# (ddp-broker-py `bill_stage`, core `utils.bill_stage`) read them as Failed. No other stored line says "failed".
# The fix is the line's shape: it reports a failed declaration, so it is not a failure of the bill.
_FAILED_DECLARATION_RE = re.compile(r"\b(?:Emergency|EME)\s+Declaration\s+Failed\b", re.IGNORECASE)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: `passage` added to "Final Reading" and "Final Reading, CC" (`reading-3` stays); `failure`
    dropped from a line that reports a failed emergency declaration; every other label as given."""
    labels = list(classification)
    if description in _FINAL_READING and "passage" not in labels:
        labels.append("passage")
    if _FAILED_DECLARATION_RE.search(description or ""):
        labels = [c for c in labels if c != "failure"]
    return labels


# ── Version names (OPEN-1562) ─────────────────────────────────────────────────────────────────────────────────────────

# The D.C. scraper names each version after the Council's own document type. On the Mac replica (2026-12-10) the 4,116
# stored versions were: Introduction 2,054, Enrollment 1,288, Signed Act 495 and Engrossment 279. Core's own rules stage
# all but "Signed Act" (495 versions, 12.0% unstaged against the 5.5% gate). Versions have no dates, but each link is
# `.../<Introduction|Meeting<N>/Engrossment|Meeting<N>/Enrollment|Signed_Act>/....pdf?Id=<n>` and n rises with time; over
# every pair of names on one bill the order is Introduction, Engrossment, Enrollment, Signed Act (Introduction before
# Engrossment 279 of 279, Engrossment before Enrollment 250 of 255, Enrollment before Signed Act 490 of 494, Engrossment
# before Signed Act 233 of 235, Introduction before Signed Act 489 of 495). A Signed Act is the act the Mayor signed:
# the enacted stage, after the Enrollment. Exact name only; anything else stays as `note_stage` gives it.


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """The District of Columbia's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a
    name this does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_ENACTED

    return (STAGE_ENACTED, 0.0) if note == "Signed Act" else None


# ── PDF reader: keep the tables of a line-numbered print (OPEN-1761) ──────────────────────────────────────────────────
# An Introduction or Engrossment prints a margin number on each line of the bill's own text, and upstream's
# `text_after_line_numbers` keeps only the lines that start with a number. The tables a budget bill prints between its
# numbered lines (fund and capital-project lists with a code, a name and an amount) carry no margin number, so they were
# thrown away: B 26-0663's Engrossment stored 1,720 words of the 4,157 its PDF prints (the legislature's own file, read
# with `pdftotext -layout`, 2026-12-19; the stored copy had 1,907 against 5,501 on the site, OPEN-1761). The Mayor's
# transmittal letter and the memos bound into an Introduction are not tables, and stay out as before (Ramon accepted that
# on 2026-12-19). Here an unnumbered block of lines (consecutive lines, none blank, none a stamp or a page number) that
# has a column gap on any line (a run of three or more spaces between two words) is a table and is kept whole, so a
# project name wrapped onto a second line stays with its row. A margin number is one to three digits: a table row that
# starts with a code ("1010191 Audit Engagement Fund") is a row, not a numbered line.
_DC_MARGIN_NUMBERED_LINE = re.compile(r"\s*\d{1,3}\s+(\S.*)")
_DC_PAGE_FURNITURE = re.compile(r"\d+|(?:INTRODUCED|ENGROSSED|ENROLLED)(?: ORIGINAL)?")
_DC_COLUMN_GAP = re.compile(r"\S {3,}\S")


def _text_after_line_numbers_keeping_tables(pdf_text: str) -> str:
    out: typing.List[str] = []
    block: typing.List[str] = []

    def end_block() -> None:
        if any(_DC_COLUMN_GAP.search(line) for line in block):
            out.extend(line.strip() for line in block)
        block.clear()

    for line in pdf_text.splitlines():
        text = line.strip()
        if not text or _DC_PAGE_FURNITURE.fullmatch(text):
            end_block()
            continue
        match = _DC_MARGIN_NUMBERED_LINE.match(line)
        if match:
            end_block()
            out.append(match.group(1))
        else:
            block.append(line)
    end_block()
    return "\n".join(out)


def read_dc_pdf(data: bytes, metadata: typing.Any) -> str:
    """Upstream's `extract_sometimes_numbered_pdf`, reading a numbered print with its tables kept."""
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    return extract_sometimes_numbered_pdf(
        data, metadata, numbered_reader=_text_after_line_numbers_keeping_tables
    )


def readers():
    """The District of Columbia's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    return {"application/pdf": read_dc_pdf}
