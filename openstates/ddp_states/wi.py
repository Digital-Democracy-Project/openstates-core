"""
Wisconsin's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re

# ── Amendment papers are not bill versions (OPEN-1450) ────────────────────────────────────────────────────────────────
#
# Wisconsin's plain "Senate Amendment N" / "Assembly Amendment N" papers are not bill texts: each is a short list of
# line edits that opens, after the one header line ("- 2026 LEGISLATURE   LRBa0821/1"), "At the locations indicated,
# amend the bill as follows:" (also "amend the resolution", "amend the amendment", "amend the substitute
# amendment"), 630 to 740 characters at the median. Measured 2026-12-09 on the Mac replica
# (openstates_rds_repl_20260911), over all 3,366 stored Wisconsin documents: 310 open this way (172 Senate, 138
# Assembly) and every one was stored as a bill version and compared with the previous version, so 310 of the state's
# 557 comparisons were an edit list against a whole bill. The papers are told by their text, as for Georgia's SFA
# papers (OPEN-959) and Illinois's (OPEN-1139). The target is "the bill" (279 of the 310, a few wrapped as "the
# bill, as shown by Assembly Substitute Amendment 1"), "the substitute amendment" (24) or "the amendment" (7); "the
# resolution" is not on the replica's text (the ticket names it) and is kept for the same papers on a resolution.
# The 3,056 other documents stay versions: "Bill Text", "Text as Enrolled", resolutions, and the Assembly / Senate
# Substitute Amendments (about 150), which are full replacement texts opening with the bill's own "AN ACT ..." /
# "Relating to: ..." lines. Core's `is_amendment_text` (OPEN-564) also never flags a text holding "be it enacted" /
# "be it resolved".
AMENDMENT_TEXT_OPENING = re.compile(
    r"\A(?:[^\n]*\n){0,2}?[ \t]*At\s+the\s+locations\s+indicated,\s+amend\s+the\s+"
    r"(?:bill|resolution|amendment|substitute\s+amendment)\b",
    re.IGNORECASE,
)
