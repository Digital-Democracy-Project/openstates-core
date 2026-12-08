"""
Tennessee's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── The bill's one current text (OPEN-1407) ──────────────────────────────────────────────────────────────────────────

# Tennessee's scraper stores the bill's text as ONE version named "Current Version" (scrapers/tn/bills.py: the bill page's
# text link, which always points at the latest text and carries no stage word; amendments are separate versions named
# "Amendment <label>"). Read on the Mac replica after the first scrape (2026-12-08, session 115): all 53 stored versions
# were "Current Version", and the saved bill pages show no stage next to the link (OPEN-1407). The text is not one stage
# (prefiled now, amended or enrolled later), so no fixed introduced / enrolled rank would be true. Ramon's decision
# (2026-12-08, option B): `version_ordering.version_stage` reads these notes, for Tennessee only, as the explicit
# "current text" kind (`STAGE_CURRENT_TEXT`): it counts as having a stage (the Stage 3 gate), sorts after every other
# version, and stays out of the diff lineage exactly as it was (it is neither the first text nor a step between two).
# `note_stage()` is unchanged for every note, so any other state's "Current Version" is still "no stage".
CURRENT_TEXT_NOTES = frozenset({"Current Version"})
