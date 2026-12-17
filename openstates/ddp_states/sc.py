"""
South Carolina's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing


# ── Action labels (OPEN-1429) ────────────────────────────────────────────────────────────────────────────────────────

# A concurrent or joint resolution is introduced and adopted by its own chamber in one step, stored as ONE action tagged
# `introduction, passage`: "Introduced, adopted, sent to Senate" (98 lines) or "... sent to House" (50), by the origin
# chamber. DDP's stage reader (ddp-broker-py `bill_stage._TYPE_STAGE`) checks `introduction` before `passage`, so the
# line reads as Introduced and the bill never reaches "Passed one chamber"; 28 of them go on to pass both chambers
# without it (validate_bill_stages passed_both_without_passed_one 37 of 4,046). Without `introduction` the same line
# reads as the origin chamber's passage. Read on the Mac replica (2026-12-08, session 2025-2026, 4,046 bills, 18,548
# actions) with that reader's rule replayed on every bill: 148 lines on 147 bills change, passed_both_without_passed_one
# 37 -> 9, and every bill whose stage moves holds one of the 148 lines (113 Introduced -> Passed one chamber, 6 In
# committee -> Passed one chamber, the rest keep their final stage).
# Left as stored, on purpose: "Introduced and adopted" (1,400 lines, the same labels): a single-chamber adoption, which
# is not "sent" anywhere and has no second chamber to pass it; and "Introduced, adopted, returned with concurrence"
# (121 lines): the other chamber's step, which the ticket did not ask to change (OPEN-1429).
_ADOPTED_SENT = re.compile(r"^\s*Introduced, adopted, sent to (?:Senate|House)\s*$", re.IGNORECASE)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: `introduction` dropped from "Introduced, adopted, sent to Senate/House" (it stays
    `passage`), every other label as given."""
    labels = list(classification)
    if _ADOPTED_SENT.match(description or "") and "passage" in labels:
        labels = [c for c in labels if c != "introduction"]
    return labels


# ── Version rules (OPEN-1361) ────────────────────────────────────────────────────────────────────────────────────────


# OPEN-1361: the scraper lists every printing of a bill from the legislature's "prever" page as a version whose note is
# only the printing's date ("04/16/2026"; "12/10/2025-A" for a second printing the same day), so the note cannot place
# it. The page's own text can: it opens with the printing's heading ("Committee Report", "Amended", "Committee
# Amendment Adopted", "As Passed By The Senate", ...), then the date, the bill number ("H. 5107") and "Introduced by".
# Read on the Mac replica (2026-12-07), all 6,456 dated papers of the 2025-2026 session (the 2,132 resolutions among them
# are single texts):
#   no heading, the text opens with the printed title "A bill TO AMEND ..." / "A house RESOLUTION ...": 4,308 (2,331
#     bills, 1,977 resolutions; the page has lost its header block). It is the earliest printing of 3,993 of the 4,034
#     bills and a later one of 315 (a reprint of the same text on a later date);
#   a heading before the date and bill number, behind the "Indicates Matter Stricken Indicates New Matter" banner that
#     1,431 papers print: Committee Report 1,000, Amended 411, Recalled 170, Introduced 160, Committee Amendment Adopted
#     122 (and Amended 62), As Passed By The Senate 58, Amended - Not Printed Bill for the House 58, and about 50 rarer
#     ones (conference reports, "House Amendments Amended", "Polled Out Of Committee Majority Favorable", "Introduced
#     and Adopted", ...);
#   a cover sheet instead of a text (44: "DRAFT PREPARED BY LEGISLATIVE COUNCIL", "House: <name> Attorney: ...").
# A heading is only read from the opening: "amended" is printed inside every amending bill's own text ("is amended by
# adding"), so a search anywhere in the first 1,500 characters finds it on 3,607 papers and means nothing.
# The three stages used are the ones core already has. Which heading belongs to which is the judgement the PR lists.
_BANNER = re.compile(r"\A\s*indicates\s+matter\s+stricken\s+indicates\s+new\s+matter\s*", re.IGNORECASE)
_TITLE = re.compile(r"\A\s*a\s+(?:bill|(?:house|senate|concurrent|joint)\s+resolution)\b", re.IGNORECASE)
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_HEADING = re.compile(
    r"\A(?P<heading>[^\n]{1,120}?)\s+(?:" + _MONTH + r"\s+\d{1,2},\s+\d{4}\s+)?(?:[hs]\.\s*\d+\b|amt\.)",
    re.IGNORECASE,
)
_DATED_NOTE = re.compile(r"\A(\d{1,2})/(\d{1,2})/(\d{4})(?:-([A-Za-z]))?\Z")
_OPENING = 1500  # characters read; every heading found sits within the first 200


# OPEN-1361 (Ramon, 2026-12-07): the stored "Filed" version is the bill's latest text (equal to the last dated page for
# 3,756 of 4,034 bills), so it sorts after every dated page and its comparison is against the last one.
_FILED_SORTS_LAST = "9999-12-31"

# OPEN-1477 (Ramon, 2026-12-17: "Rename it 'Current'"): the scraper renames that same stored page "Filed" -> "Current", as
# Tennessee names its one current text. Core reads "Current" exactly as Tennessee reads "Current Version"
# (`version_ordering.version_stage`, `STAGE_CURRENT_TEXT`): it has a stage, stays out of the diff lineage (no comparison to or
# from it) and sorts after every dated printing (`note_date`, the same date "Filed" has). "Filed" keeps its old reading
# (stored rows keep that note until the re-scrape replaces them), so both words work. A bill holding both during the
# transition sorts "Filed" then "Current": the same date, and the current-text stage ranks after "Filed"'s introduced stage,
# so "Current" is the latest text.
CURRENT_TEXT_NOTES = frozenset({"Current"})


def note_date(note: str) -> typing.Optional[str]:
    """The ISO date ("2026-04-16") of a dated printing's note ("04/16/2026", "12/10/2025-A"; 14 stored notes have a
    one-digit month or day, "3/5/2026"). "Filed" and "Current" have no date of their own: they get a date after every
    printing, so the date-first order puts them last. None for any other note."""
    if note == "Filed" or note in CURRENT_TEXT_NOTES:
        return _FILED_SORTS_LAST
    m = _DATED_NOTE.match(note)
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def _heading_stage(text: str) -> typing.Optional[int]:
    """The core stage the printed heading of a dated paper stands for, None when there is no heading this rule reads."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_CHAMBER_PASSAGE, STAGE_INTRODUCED

    opening = " ".join(text[:_OPENING].split())
    opening = _BANNER.sub("", opening)
    if _TITLE.match(opening):
        return STAGE_INTRODUCED  # the printed title and nothing before it
    m = _HEADING.match(opening)
    if not m:
        return None
    heading = m.group("heading").lower()
    if heading.startswith("introduced"):  # "Introduced", "Introduced and Adopted"
        return STAGE_INTRODUCED
    if re.search(r"as (?:passed|adopted) by|conference report|receded|\Aadopted\Z", heading):
        return STAGE_CHAMBER_PASSAGE  # before "amend": "House RECEDED FROM ITS Amendment" is the Senate's passed text
    if re.search(r"amend|committee report|polled out of committee|recalled|scrivener", heading):
        return STAGE_AMENDMENT
    return None


def document_rank(note: str, text: str) -> typing.Optional[typing.Tuple[int, float]]:
    """South Carolina's (stage, ordinal) for `version_ordering.version_stage` / `version_sort_key`, given a version's
    note and the text of its page, or None to keep `note_stage`'s (every note that is not a dated printing, and a
    dated printing whose page has no heading this rule reads). The ordinal is the second printing's letter ("-A" is 1)."""
    m = _DATED_NOTE.match(note)
    if not m:
        return None
    stage = _heading_stage(text)
    if stage is None:
        return None
    return (stage, float(ord(m.group(4).upper()) - ord("A") + 1) if m.group(4) else 0.0)


VERSION_ORDER = "date"  # version_ordering.version_sort_key: the printing's date (`note_date`) leads, then the stage
