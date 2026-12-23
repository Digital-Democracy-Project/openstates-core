"""
New Hampshire's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import typing

# ── Reader choice (OPEN-1790; replaces upstream's entry in openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS) ──────

# The legislature's page for a paper it holds no PDF of (every amendment: "billText.aspx?...&txtFormat=amend&id=
# 2025-0366s") is `<p class="doc-note">A PDF is not on file for this bill ... the text is shown below instead.</p>` and
# then `<main id="text"><pre>` with the paper's text. Upstream's HTML reader takes every `<p>` of the page, so it
# stored only the notice: all 243 amendment documents the archive created on 2026-12-23 are the same 149 characters
# ("New Bill Status Search / A PDF is not on file ..."), none the amendment. The ordinary text page (`txtFormat=ht`, no
# notice) holds the bill in `<p>` elements under the same `<main id="text">` and is read exactly as before.


def readers():
    """New Hampshire's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from lxml import html

    from openstates.fulltext.common import extract_from_p_tags_html, extract_sometimes_numbered_pdf

    def extract_nh_html(data: bytes, metadata: typing.Any) -> str:
        root = html.fromstring(data)
        if not root.xpath('.//p[@class="doc-note"]'):
            return extract_from_p_tags_html(data, metadata)  # an ordinary text page: unchanged
        # the "no PDF on file" page: the paper is the body of <main id="text">; a page with no body is no text (a gap),
        # never the notice itself
        body = "\n".join(main.text_content() for main in root.xpath('.//main[@id="text"]'))
        return body.replace("\r\n", "\n").strip()

    return {"application/pdf": extract_sometimes_numbered_pdf, "text/html": extract_nh_html}

# ── Version names (OPEN-1573) ─────────────────────────────────────────────────────────────────────────────────────────

# The New Hampshire scraper names each version after the General Court's own label. On the Mac replica (2026-12-11) the
# 2,343 stored versions were: Introduced 1,155, CHAPTERED FINAL VERSION 300, As Amended by the House 284, As Amended by
# the Senate 260, "(2nd)" variants of the last two 14 and 10 (core's own rules stage all of these), and "Version adopted
# by both bodies" 320 (no stage: 13.7% against the 5.5% gate). Versions have no dates, but each link is
# `pdf.aspx?id=<N>&q=billVersion` and N rises with time; on every bill that has one, "Version adopted by both bodies"
# comes after the Introduced version (320 of 320), after every As Amended by the House / Senate text (181 + 169 + 7 + 6
# pairs, none the other way) and before the CHAPTERED FINAL VERSION (300 of 300). It is the text both chambers have
# adopted, after the last amendment and before the act is chaptered: final passage, as Colorado's "Final Act" and
# Vermont's "As Adopted" are; the enacted stage stays with the chaptered version. Exact name only; anything else stays
# as `note_stage` gives it.


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """New Hampshire's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_FINAL_PASSAGE

    return (STAGE_FINAL_PASSAGE, 0.0) if note == "Version adopted by both bodies" else None


# ── Floor votes (OPEN-1603) ───────────────────────────────────────────────────────────────────────────────────────────

# The New Hampshire scraper's action rules give a floor vote such as "Ought to Pass: MA, VV; OT3rdg; ..." (Senate) or
# "Ought to Pass with Amendment 2025-3007h: MA VV ..." (House) both `passage` (`^Ought to Pass`) and
# `committee-passage-favorable` (`.*Ought to Pass`). On the Mac replica (2026-12-11, session 2026) all 1,274 `passage`
# actions, on 702 of the 1,386 bills, carried both; none had `passage` alone. The broker reads `committee-passage-favorable`
# first (In committee), so no New Hampshire bill ever reached Passed one chamber. A committee report ("Committee Report:
# Ought to Pass ...", 1,514 actions) carries only the committee label, and that is right. A floor vote is the chamber's
# passage, not a committee's recommendation: drop the committee label where `passage` is present, every other label as
# given.


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: no `committee-passage-favorable` on an action that also has `passage`, every other label as
    given."""
    if "passage" in classification:
        return [c for c in classification if c != "committee-passage-favorable"]
    return list(classification)
