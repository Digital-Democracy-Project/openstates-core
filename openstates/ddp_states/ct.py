"""
Connecticut's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Version names (OPEN-1517) ─────────────────────────────────────────────────────────────────────────────────────────

# Connecticut's scraper names each version after the text of its link on the bill page (scrapers/ct/bills.py: links under
# /TOB/ "text of bill", /FC/ "file copy" and /ACT/), and the link's file name says which revision it is
# (2026HB-05001-R00-HB.PDF: R00 the first text, R01 and up the committee's later texts). 2,565 of CT's 3,099 versions
# (82.8%, over the Stage 3 ceiling of 5.5%) had no stage (Mac replica, 2026-12-10, the 2026 session). Read there, link
# by link:
#   introduced (the R00 text; every one of these names is only ever R00): "Raised Bill" (752), "Proposed Bill" (324),
#     "Governor's Bill" (28), "New Bill" (3), and the resolutions and nominations, "<House|Senate> [Joint|Constitutional]
#     Resolution", "<House|Senate> [Joint] Nomination", "Joint Convention Resolution" (209 together).
#     "Governor's Bill" had a stage already, the wrong one (core's "governor" rule: final passage), so this is the one
#     name here that CHANGES a stage.
#   amendment (a committee's report; R01 and up): "<committee code> Joint Favorable" (and "... Joint Favorable
#     Change of Reference", "... Joint Favorable Resolution", "... <House|Senate> Favorable Resolution"), the same texts
#     as the "... Joint Favorable Substitute" names core already reads as amendment-stage; "Committee Bill" (13, all R01
#     on a bill whose R00 is its "Proposed Bill": the committee's rewrite of it, not a first text); "File No. <n>" (761,
#     the /FC/ file copy, printed after the committee's favorable report: 695 of the 697 bills that have one have a
#     "Joint Favorable" too), ranked just after it.
#   enacted: "Special Act No. <yy>-<n>" (34), as "Public Act No. <yy>-<n>" already is.
# Exact shapes only: any other name (including a committee code that is not two to four capital letters) stays
# unstaged, never guessed. `version_ordering.version_stage` reads this for Connecticut only (`version_note_stage`).
_COMMITTEE = r"[A-Z]{2,4}"
_INTRODUCED = re.compile(
    r"Raised Bill|Proposed Bill|Governor's Bill|New Bill"
    r"|(?:House|Senate) (?:Joint |Constitutional )?Resolution"
    r"|(?:House|Senate) (?:Joint )?Nomination"
    r"|Joint Convention Resolution"
)
_COMMITTEE_REPORT = re.compile(
    rf"{_COMMITTEE} Joint Favorable(?: Change of Reference| Resolution)?"
    rf"|{_COMMITTEE} (?:House|Senate) Favorable Resolution"
    r"|Committee Bill"
)
_FILE_COPY = re.compile(r"File No\. \d+")
_SPECIAL_ACT = re.compile(r"Special Act No\. \d{2}-\d+")


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """Connecticut's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_ENACTED, STAGE_INTRODUCED

    if _INTRODUCED.fullmatch(note):
        return (STAGE_INTRODUCED, 0.0)
    if _COMMITTEE_REPORT.fullmatch(note):
        return (STAGE_AMENDMENT, 0.0)
    if _FILE_COPY.fullmatch(note):
        return (STAGE_AMENDMENT, 0.5)
    if _SPECIAL_ACT.fullmatch(note):
        return (STAGE_ENACTED, 0.0)
    return None
