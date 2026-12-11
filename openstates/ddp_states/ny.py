"""
New York's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Version names (OPEN-1529) ─────────────────────────────────────────────────────────────────────────────────────────

# New York's scraper names each version after the bill number it was printed under. All 121
# versions of the Fargate probe sample (2025-2026 session, read 2026-12-10) had no stage. Read there, link by link:
#   a plain number ("S77", "A21"; 100 of the 121): the link is the printed bill as introduced (assembly.state.ny.us
#     printbill, bn=S77), so the introduced text;
#   a number with one trailing capital letter ("S88A", "S28C"; 21 of the 121: 15 A, 4 B, 2 C): the link is the Senate's PDF of that
#     amendment (legislation.nysenate.gov/pdf/bills/2025/S88A). The letter counts the amendments (A the first, B the
#     second, C the third: S28 has S28A, S28B and S28C), so it is the amendment stage with ordinal 1.0, 2.0, 3.0.
# Exact shapes only: "S" or "A" (the two bill prefixes), digits, at most one capital letter.
#
# Resolutions (OPEN-1586): the same scraper names a resolution after its number under one prefix letter. Read from the
# 2025-2026 session's stored data (4,002 versions, every one the only version of its bill, each with the two links a
# bill has: assembly.state.ny.us printbill and legislation.nysenate.gov/pdf/bills/<year>/<name>):
#   J (2,321) Senate resolution, K (1,601) Assembly resolution: the commending and memorializing resolutions;
#   R (50) Senate and E (19) Assembly procedural resolutions: house rules, officer elections, budget resolutions,
#     itemized-grantee plans (the Senate PDF for R1 is headed "Senate Resolution No. 1");
#   B (5) Senate and C (6) Assembly concurrent resolutions (bill classification "concurrent resolution": the
#     adjournment, Regents and Executive Order ones), a B and a C often substituted for each other.
# The printed text of every one is its introduced text (the Senate PDF for J10 is "Senate Resolution No. 10",
# "BY: Senator ORTT"). None has a trailing letter in the stored data and the Senate site answers 404 for J10A and K10A,
# so a resolution has no amendment letters that we know of: a resolution name with a letter stays unstaged, not guessed.
# E and C names reached a stage by `note_stage` already, but a wrong one (engrossed, committee substitute); the rule
# below gives them introduced too. `version_ordering.version_stage` reads this for New York only (`version_note_stage`).
_BILL_NOTE = re.compile(r"[AS][1-9][0-9]*([A-Z]?)")
_RESOLUTION_NOTE = re.compile(r"[BCEJKR][1-9][0-9]*")


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """New York's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_INTRODUCED

    if _RESOLUTION_NOTE.fullmatch(note):
        return (STAGE_INTRODUCED, 0.0)
    match = _BILL_NOTE.fullmatch(note)
    if match is None:
        return None
    letter = match.group(1)
    if not letter:
        return (STAGE_INTRODUCED, 0.0)
    return (STAGE_AMENDMENT, float(ord(letter) - ord("A") + 1))
