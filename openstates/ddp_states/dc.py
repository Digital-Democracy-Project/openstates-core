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
