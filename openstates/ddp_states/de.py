"""
Delaware's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""
import re

# ── Not-a-version papers (OPEN-1351) ─────────────────────────────────────────────────────────────────────────────────
# The scraper stores each floor amendment paper on a Delaware bill's page as a version of the bill, named after the
# amendment and the paper it amends: "HA 1 to HB 114", "SA 2 to SS 1 for SB 5", "HA 1 to HA 1 to HS 1 for HB 233" (an
# amendment to an amendment to a House substitute). 295 of the 1,594 Mac-replica Delaware versions (18.5%; the Stage 3
# gate's ceiling is 5.5%) are these, read on 2026-12-07 (all 296 distinct notes). Each is a line edit to the bill, not
# the bill. They are told apart from the 1,299 real versions, all noted "Bill Text", by their links alone: an amendment
# paper's link is a legis.delaware.gov Generate{Html,Pdf}Document URL with no `legislationName=`, a bill text's link
# names the bill (or is a GetPdfDocument attachment); the two groups do not overlap. The substitutes ("HS 1 for HB 1",
# "SS 1 for SB 1") are stored as "Bill Text" like any bill and stay versions. Whole-note shapes only.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A[HS]A \d+ to (?:[HS]A \d+ to )*(?:[HS]S \d+ for )?[HS](?:B|CR|JR|R) \d+\Z",
    re.IGNORECASE,
)
