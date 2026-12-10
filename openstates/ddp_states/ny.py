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
# Exact shapes only: "S" or "A" (the two bill prefixes seen), digits, at most one capital letter. Anything else
# (resolutions "J123"/"K123"/"R123", a second letter, lowercase, spaces) stays unstaged, never guessed: none was in the
# sample, so their stage is not known. `version_ordering.version_stage` reads this for New York only
# (`version_note_stage`).
_BILL_NOTE = re.compile(r"[AS][1-9][0-9]*([A-Z]?)")


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """New York's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_INTRODUCED

    match = _BILL_NOTE.fullmatch(note)
    if match is None:
        return None
    letter = match.group(1)
    if not letter:
        return (STAGE_INTRODUCED, 0.0)
    return (STAGE_AMENDMENT, float(ord(letter) - ord("A") + 1))
