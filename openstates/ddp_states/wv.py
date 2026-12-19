"""
West Virginia's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""
import re
import typing

# ── Not-a-version papers (OPEN-1348) ─────────────────────────────────────────────────────────────────────────────────
# The scraper (scrapers/wv/bills.py) stores two kinds of paper that are not bill texts as versions of the bill, and
# 531 of the 4,543 Mac-replica West Virginia versions (11.7%; the Stage 3 gate's ceiling is 5.5%) are these, read on
# 2026-12-07 (the saved text of both is empty on the replica; the papers themselves were read live, 3 GETs):
#   * the adopted amendment pages from `scrape_amendments`, named after the page's own file ("hb4004 s fin am _1 3-12
#     adopted.htm", "sb644 sfa rucker _amendment 1 2-26 adopted.htm", one "... adopted - copy.htm"; 507 stored, all from
#     /legisdocs/chamber/2026/RS/floor_amends/ or com_amends/). Each is one motion, "The Committee on Finance moved to amend
#     the bill on page 3, section 3, line 10, after the word "than" by striking out ... and inserting ...", or
#     "Delegate Phillips moved to amend the bill by striking out the title and substituting ...": a line edit, not the bill.
#   * the roll-call records of floor votes, "<what was moved> adopted (Roll No. 244)" (24 stored, 21 House and 3 Senate,
#     /legisdocs/2026/RS/votes/): the House's "RCS# 244" tally sheet, no bill text at all.
# The 4,012 others are the real versions and never end like this: "Introduced Version", "Committee Substitute",
# "Engrossed/Enrolled Committee Substitute", "... for the Committee Substitute", "Engrossed Version", "Enrolled Version",
# "Originating in Committee", and the resolutions' own "<type><n> sub<n>" (12). Whole-note shapes only.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A(?:.+adopted(?: - copy)?\.htm|.+\(Roll No\. \d+\))\Z", re.IGNORECASE
)

# ── Two committee substitutes (OPEN-1470) ────────────────────────────────────────────────────────────────────────────
# West Virginia versions carry no dates (4,012 of 4,012 empty, Mac replica 2026-12-09), so version order reads the note
# alone. note_stage gives "Committee Substitute" (the `<bill> sub1.htm` file, 404 of 404 stored) and "Committee
# Substitute for the Committee Substitute" (`<bill> sub2.htm`, 26 of 26) the same (stage, ordinal), (AMENDMENT, 0.0),
# and "Engrossed Committee Substitute" and its "... for the Committee Substitute" form (13) the same (AMENDMENT, 0.5),
# so each pair tied and kept storage order, which on all 26 bills with a second substitute has sub2 before sub1. The
# second substitute is the later text (the legislature's own file names), so it ranks after the first and after the
# first's engrossed form: sub1 0.0, Engrossed sub1 0.5, sub2 0.75, Engrossed sub2 1.0. The Enrolled forms stay with
# note_stage (FINAL_PASSAGE, after every amendment-stage text already). Every other note returns None. The resolutions'
# "<type><n> sub1" / "sub2" already carry their own ordinal.
_SECOND_COMMITTEE_SUBSTITUTE_ORDINAL = {
    "committee substitute for the committee substitute": 0.75,
    "engrossed committee substitute for the committee substitute": 1.0,
}


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """West Virginia's (stage, ordinal) for `version_ordering.version_sort_key` for the second committee substitute and
    its Engrossed form, or None to keep `note_stage`'s. See the block comment above. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT

    ordinal = _SECOND_COMMITTEE_SUBSTITUTE_ORDINAL.get(" ".join(note.lower().split()))
    if ordinal is None:
        return None
    return (STAGE_AMENDMENT, ordinal)


# ── Reader choice (OPEN-991; adds West Virginia's `application/pdf` and Word entries, which upstream does not have) ───


_AMENDMENT_PAGE = re.compile(r"/(?:floor|com)_amends/")


def _read_text_container(data: bytes, metadata: typing.Mapping[str, typing.Any]) -> str:
    """The `textcontainer` element's text without the `<style>` and `<script>` elements inside it (OPEN-1729).

    Upstream's reader (`extractor_for_element_by_xpath('.//*[@class="textcontainer"]')`) took the container's whole
    `text_content()`, and West Virginia's pages put the generated style block (".cs709C557D{text-align:center;...}", one
    rule per line) as the first thing inside it, so 4,012 of the 4,543 stored 2026 texts opened with those rules (OPEN-1451
    describes them). Here every `<style>` and `<script>` element in the container is dropped (its tail text, the page's
    own whitespace and text after it, is kept) and nothing else changes: the same one-match check, the same lxml
    `text_content()` and the same `fulltext.utils.clean`, so line breaks stay as they were."""
    from lxml import html  # type: ignore

    from openstates.fulltext.utils import clean, text_content_with_block_breaks

    tree = html.fromstring(data)
    matching = tree.xpath('.//*[@class="textcontainer"]')
    if not matching and _AMENDMENT_PAGE.search(str(metadata.get("url", ""))):
        # OPEN-1752: a floor- or committee-amendment page (".../floor_amends/hb5398 sfa rose 3-12 adopted.htm") is a bare
        # `<body>` of paragraphs with no `textcontainer` (507 stored 2026 pages read as errors with empty text); the page
        # itself is the text. Any other page without exactly one container still fails loudly, as before.
        matching = [tree]
    assert len(matching) == 1, f"{len(matching)} matches for textcontainer"
    container = matching[0]
    for element in container.xpath(".//style | .//script"):
        element.drop_tree()  # keeps the element's tail text
    return clean(text_content_with_block_breaks(container))


def readers():
    """West Virginia's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload

    # The probe's gate C found two media types upstream's table does not list for `wv`: `application/pdf` and the Word
    # type (a .docx). scrapers/wv/bills.py (_scrape_versions_normally) lists a version's HTML, PDF and DOCX links as
    # separate links with the same version name, and the saved v126 probe documents (SB 1, v1 to v3) have all three
    # for every version. So the HTML page is the stored text (upstream's xpath; see OPEN-1729 above) and the PDF and
    # Word copies are not downloaded, as Texas's and Alaska's second copies are. NOT measured: whether any West
    # Virginia version has only a PDF or only a Word link (a larger saved sample is needed), and whether the HTML
    # reader keeps struck words or page furniture (OPEN-991 still lists that measurement).
    # OPEN-1729: the reader is `_read_text_container` (upstream's xpath, minus the style/script elements inside it).
    return {
        "text/html": _read_text_container,
        "application/pdf": DoNotDownload,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DoNotDownload,
    }


# ── Pre-diff text cleaning (OPEN-1451) ───────────────────────────────────────────────────────────────────────────────

# OPEN-1451: the reader (`readers()` above, xpath `.//*[@class="textcontainer"]`) brings the page's style block along, so
# every stored West Virginia text opens with one rule per line, ".csC1E9DC0{text-align:center;text-indent:0pt;margin:0pt
# 0pt 12pt 0pt;line-height:2}", then the bill. The class names are generated per page, so a new version shows a different
# set of them. Read on the Mac replica (2026-12-09), all 4,012 stored texts that have any: the rules are one unbroken
# block at the top, nothing but blank lines before it, never a rule printed as part of the body, and no style text on
# the same line as anything else. On the 1,034 stored comparisons 963 had style lines and 9,364 of 21,226 changed lines
# were style rules (44%). Only whole lines of that one shape are dropped, from the top block only; every other line
# (blank ones too) is kept byte for byte, and the stored `raw_text` is not changed.
_WV_STYLE_RULE_RE = re.compile(r"\s*\.cs[0-9A-Fa-f]+\{[^{}]*\}\s*")


def _clean_wv_text(text: str) -> str:
    """West Virginia-only cleaner, see the block comment above: the style rules at the top of the page are dropped;
    every other line is kept as it is."""
    lines = text.split("\n")
    i = 0
    kept: typing.List[str] = []
    while i < len(lines) and (not lines[i].strip() or _WV_STYLE_RULE_RE.fullmatch(lines[i])):
        if not _WV_STYLE_RULE_RE.fullmatch(lines[i]):
            kept.append(lines[i])
        i += 1
    return "\n".join(kept + lines[i:])


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """West Virginia's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`)."""
    return _clean_wv_text(prior_text), _clean_wv_text(raw_text)
