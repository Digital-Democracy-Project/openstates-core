"""
The District of Columbia's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import typing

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
