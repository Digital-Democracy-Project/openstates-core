"""
Indiana's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── Version names (OPEN-1514) ─────────────────────────────────────────────────────────────────────────────────────────

# Indiana's scraper stores the legislature's own stage name for each printing (scrapers/in/bills.py, `stageVerbose`):
# "Introduced <type>", "Engrossed <type>" and "Enrolled <type>" say their stage, and core reads those already. A
# committee's reported text is stored under the plain "<House|Senate> <Bill|Resolution> (<H|S>)", with no stage word:
# 405 of Indiana's 1,654 versions (24.5%, over the Stage 3 ceiling of 5.5%) had no stage (Mac replica, 2026-12-10):
# Senate Bill (S) 103, House Bill (S) 103, House Bill (H) 92, Senate Bill (H) 84, House Resolution (H) 6, House
# Resolution (S) 6, Senate Resolution (S) 6, Senate Resolution (H) 5. The link of each is the committee-report print
# (HB 1001: "House Bill (H)" is HB1001.02.COMH.pdf, between 01.INTR and the engrossed print; "House Bill (S)" is
# 04.COMS.pdf; SB 1: "Senate Bill (H)" is 03.COMH.pdf), the bill as a committee reported it with its amendments: an
# amendment-stage text, as Alaska's committee substitutes. All 405 are on bills that also have an "Introduced" version.
# Core reads them as that stage for Indiana only (`version_ordering.version_stage`, as for Tennessee's CURRENT_TEXT_NOTES),
# by the exact stored name.
AMENDMENT_STAGE_NOTES = frozenset(
    {
        "House Bill (H)",
        "House Bill (S)",
        "Senate Bill (H)",
        "Senate Bill (S)",
        "House Resolution (H)",
        "House Resolution (S)",
        "Senate Resolution (H)",
        "Senate Resolution (S)",
    }
)
