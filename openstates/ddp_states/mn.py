"""
Minnesota's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""


def readers():
    """Minnesota's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.mn import handle_minnesota_html

    # OPEN-1646: the Senate resolution layout as well as the bill layout, see fulltext/mn.py.
    return {"text/html": handle_minnesota_html}
