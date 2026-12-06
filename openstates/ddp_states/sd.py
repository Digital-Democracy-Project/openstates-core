"""
South Dakota's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""
import re
import typing

from openstates.ddp_states._text import HYPHEN_WRAP_SPACE

# ── Not-a-version papers (OPEN-1261) ──────────────────────────────────────────────────────────────────────────────────
# The scraper stores each ADOPTED AMENDMENT's PDF as a bill version named by the amendment's own file name
# (scrapers/sd/bills.py, "Motion to amend": add_version_link with the amendment's Filename): a number and one letter for a
# bill ("218A", "133B", "1259B", "10A"), the measure's prefix first for a resolution ("HCR6011A", "HJR5001E", "SR701C").
# They are amendment papers, not versions of the bill, and `note_stage` cannot place them: 332 of the 1,554 Mac-replica
# South Dakota versions (21.4%; the Stage 3 gate's ceiling is 5.5%), 317 of the first shape and 15 of the second, read on
# 2026-12-03. The real versions are all placed by their own names and never look like this: "Introduced", "Enrolled" and
# "<committee> Engrossed" (all 1,222 others). Whole-name match only; nothing wider.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A(?:(?:hcr|hjr|hr|scr|sjr|sr))?\d+[a-z]\Z", re.IGNORECASE
)

# ── Reader choice (OPEN-988; adds South Dakota's `application/pdf` entry, which upstream does not have) ───────────────


def readers():
    """South Dakota's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.sd import handle_south_dakota_pdf

    # The PDF is the text (see fulltext/sd.py). The `text/html` link on a bill's first version is the legislature's
    # script-driven viewer page: read on 2026-11-29 it holds no bill text and none of the "fullContent" element
    # upstream's entry looks for, so it is not downloaded rather than failing the archive step on every first version.
    return {"application/pdf": handle_south_dakota_pdf, "text/html": DoNotDownload}


# ── Pre-diff text cleaning (OPEN-1321) ────────────────────────────────────────────────────────────────────────────────
# South Dakota's ENROLLED papers are printed without the margin line numbers, so the reader (`extract_sometimes_numbered_pdf`)
# keeps the page as laid out and the paper reaches the comparison different from the version before it. Read on the Mac
# replica on 2026-12-05 (session 2026, 555 stored comparisons, 314 of them Enrolled against the version before):
#   * blank lines: 18,585 of the changed lines of the Enrolled comparisons (the other comparisons' texts have none), and
#     indented lines whose text is the same as the line before it.
#   * the cover: "Senate Bill 50" / "ENROLLED" / "AN ACT" / "ENTITLED An Act to ..." (a resolution: "House Concurrent
#     Resolution" / "6001" / "ENROLLED"; a commemoration: "Senate Commemoration 816" / "Introduced by: ..." sponsors). The
#     version before has none of these, only the title ("An Act to ...") as its first lines, wrapped at another word.
#   * the title again, after the last line of the text.
#   * the Governor's certification block, 242 of 242 bills, always the last 23 non-blank lines, from "Received at this
#     Executive Office" (an Executive Office stamp, the Secretary of State's filing stamp, the signature lines of both
#     chambers). A resolution ends with "Adopted by the ..." / "Concurred in by the ..." and the two signature pairs.
# Only an enrolled print is cleaned, and the version before it is cleaned the same way (a comparison is of two texts that
# are cleaned alike); a comparison whose newer text is not an enrolled print is not touched, so Introduced to Engrossed and
# the rest are exactly what they were. An enrolled print is told by its own text: an "ENROLLED" line in its first lines, a
# commemoration's cover number followed by its "Introduced by:" line, or the certification stamp near its end (a cover
# number alone is not enough): all 314 Enrolled documents are, none of the other 1,240 is (checked on the same replica).
_SD_COVER_NUMBER_RE = re.compile(
    r"(?:House|Senate) (?:Bill|Commemoration|Concurrent Resolution|Joint Resolution|Resolution) \d+"
)
_SD_COMMEMORATION_COVER_RE = re.compile(r"(?:House|Senate) Commemoration \d+")
# a concurrent resolution's cover has its number on a line of its own: "House Concurrent Resolution" / "6001" / "ENROLLED"
_SD_RESOLUTION_WORDS_RE = re.compile(r"(?:House|Senate) (?:Concurrent |Joint )?Resolution")
_SD_STAMP_RE = re.compile(r"Received at this Executive Office")
_SD_ADOPTED_RE = re.compile(r"Adopted by the (?:House of Representatives|Senate),.*")
# what follows "Adopted by ...": the other chamber's "Concurred in by ..." line, or the signature rule
_SD_AFTER_ADOPTED_RE = re.compile(r"(?:Concurred in by the .*|_{10,}.*)")
_SD_COVER_REGION = 8
# All 242 certification blocks are 23 non-blank lines from the stamp to the end; a resolution's block is 14.
_SD_STAMP_MAX_TAIL_LINES = 30
_SD_ADOPTED_MAX_TAIL_LINES = 20
_SD_ENACTING_RE = re.compile(r"BE IT ENACTED BY THE LEGISLATURE OF THE STATE OF SOUTH DAKOTA:")
_SD_TITLE_START = "An Act "


def _sd_lines(text: str) -> list:
    """Each line with its spaces collapsed, blank lines gone."""
    return [line for line in (" ".join(raw.split()) for raw in text.split("\n")) if line]


def _is_sd_enrolled_print(lines: list) -> bool:
    return bool(
        "ENROLLED" in lines[:6]
        or (
            len(lines) > 1
            and _SD_COMMEMORATION_COVER_RE.fullmatch(lines[0])
            and lines[1].startswith("Introduced by:")
        )
        or any(_SD_STAMP_RE.fullmatch(line) for line in lines[-_SD_STAMP_MAX_TAIL_LINES:])
    )


def _drop_cover(lines: list) -> list:
    """The cover of an enrolled print: its number line, "ENROLLED", "AN ACT" (a resolution's number can be a line of
    its own), and a commemoration's "Introduced by:" sponsors (up to the commemoration's own first line)."""
    head = lines[:_SD_COVER_REGION]
    kept = []
    # sponsors are dropped only when the commemoration's own first line is in the cover region to end them
    sponsors = False
    has_end = any(line.startswith("A LEGISLATIVE COMMEMORATION") for line in head)
    for i, line in enumerate(head):
        if _SD_COVER_NUMBER_RE.fullmatch(line) or line in ("ENROLLED", "AN ACT"):
            sponsors = has_end and "Commemoration" in line
            continue
        if _SD_RESOLUTION_WORDS_RE.fullmatch(line) and i + 1 < len(head) and head[i + 1].isdigit():
            continue
        if line.isdigit() and i > 0 and _SD_RESOLUTION_WORDS_RE.fullmatch(head[i - 1]):
            continue
        if sponsors:
            if line.startswith("A LEGISLATIVE COMMEMORATION"):
                sponsors = False
            else:
                continue
        kept.append(line)
    return kept + lines[_SD_COVER_REGION:]


def _drop_certification(lines: list) -> typing.Tuple[list, bool]:
    """The lines without the certification block (or a resolution's adoption block), and whether one was cut."""
    for i, line in enumerate(lines):
        if _SD_STAMP_RE.fullmatch(line) and len(lines) - i <= _SD_STAMP_MAX_TAIL_LINES:
            return lines[:i], True
        if (
            _SD_ADOPTED_RE.fullmatch(line)
            and len(lines) - i <= _SD_ADOPTED_MAX_TAIL_LINES
            and i + 1 < len(lines)
            and _SD_AFTER_ADOPTED_RE.fullmatch(lines[i + 1])
        ):
            return lines[:i], True
    return lines, False


def _join_title(lines: list, *, entitled: bool, drop_repeat: bool = False) -> list:
    """The title (the lines before "BE IT ENACTED ...", "An Act to ...", wrapped at a different word in each print) as
    one line; an enrolled print's "ENTITLED " is not part of it, and its repeat after the last line of the text is
    dropped when it is the same words and stood right before a certification block (`drop_repeat`)."""
    for e, line in enumerate(lines[:_SD_COVER_REGION]):
        if _SD_ENACTING_RE.fullmatch(line):
            break
    else:
        return lines
    title = " ".join(lines[:e])
    # a wrap right after a hyphen reads "drug- related" in one print and "drug-related" in the other (OPEN-497's rule)
    title = HYPHEN_WRAP_SPACE.sub(lambda m: m.group(1) or m.group(0), title)
    if entitled and title.startswith("ENTITLED "):
        title = title[len("ENTITLED "):]
    if not title.startswith(_SD_TITLE_START):
        return lines
    body = lines[e:]
    for k in range(max(len(body) - 4, 1) if drop_repeat else len(body), len(body)):
        if HYPHEN_WRAP_SPACE.sub(lambda m: m.group(1) or m.group(0), " ".join(body[k:])) == title:
            body = body[:k]
            break
    return [title] + body


def _clean_sd_enrolled(lines: list, *, enrolled: bool) -> str:
    cut = False
    if enrolled:
        lines, cut = _drop_certification(lines)
        lines = _drop_cover(lines)
    return "\n".join(_join_title(lines, entitled=enrolled, drop_repeat=cut))


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """South Dakota's pre-diff cleaning (`text_extract.apply_prediff_cleaning`): see the block comment above. Nothing
    changes unless `raw_text`, the newer text, is an enrolled print."""
    cur = _sd_lines(raw_text)
    if not _is_sd_enrolled_print(cur):
        return prior_text, raw_text
    return _clean_sd_enrolled(_sd_lines(prior_text), enrolled=False), _clean_sd_enrolled(cur, enrolled=True)
