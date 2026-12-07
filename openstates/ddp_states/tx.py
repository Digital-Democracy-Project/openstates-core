"""
Texas's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing


# ── Reader choice (OPEN-1128; adds Texas's `application/pdf` entry, which upstream does not have) ────────────────────


def readers():
    """Texas's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extractor_for_element_by_xpath

    # The probe's gate C found an `application/pdf` link that upstream's table does not list. scrapers/tx/bills.py adds an
    # HTML AND a PDF link for every bill version from the same version element (WebHTMLURL, WebPDFURL), and prod's read
    # of HB 1, HB 10 and HB 12 (8 versions) found every one with both and none PDF-only. So the HTML is the stored text
    # (upstream's `text/html` reader, unchanged: "aggressive, but the Washington & Texas HTML are both basically bare")
    # and the PDF second copy is not downloaded, as Alaska's and Connecticut's are.
    return {
        "text/html": extractor_for_element_by_xpath("//html"),
        "application/pdf": DoNotDownload,
    }


# ── Pre-diff text cleaning (OPEN-1355) ──────────────────────────────────────────────────────────────────────────────


# OPEN-1355: every stored Texas text is the capitol website's page, so it opens with the page's own wrapper and is
# printed with a lot of blank and indented lines. Read on every stored Texas comparison on the Mac replica (session 892,
# 388 comparisons, 699 distinct texts): 84% of the changed lines of the stored comparisons were whitespace only, 32
# comparisons were 95% or more such lines, and the wrapper itself added more (the title line of every text and a
# different filing code and "By:" block from one version to the next). Four wrapper shapes, all of them before the first
# line of the bill (the bill number line, "H.B. No. 20", or for a resolution its heading):
#   the title line: "89(2) HB 20 - Engrossed version - Bill Text" (a redistricting committee report carries it with
#   the page's style rules on the same line);
#   the style lines: the page's CSS ("td { font-family: Courier, ... } table { ... }", "p { color: black; ... }");
#   the filing code: "89S20776 BPG-D", "2025S0471-1 08/11/25", "89S21287 TYPED", "PLANC2333";
#   the author block: "By: Craddick"; a long list is printed in two columns and wraps around the bill number line.
# Whitespace: every line is cut to its words joined by one space, and blank lines go. Nothing is re-wrapped. Every line
# after the wrapper is kept with its words; the wrapper is only ever cut from the top of a text (a line of one of
# these shapes later in the text is body and stays).
_TX_TITLE_RE = re.compile(r"\d+\(\d+\) \S+ \d+ - .+? version(?: - Bill Text| \* \{[^{}]*\})")
_TX_STYLE_RE = re.compile(r"(?:[\w.#*-]+(?: [\w.#*-]+)? ?\{[^{}]*\} ?)+")
_TX_FILING_CODE_RE = re.compile(r"(?:\d{2}[A-Z]\d{4,5}\b.*|\d{4}S\d{4}-\d+ \d\d/\d\d/\d\d|PLANC\d+)")
_TX_AUTHOR_RE = re.compile(r"By:\s.*")
# a wrapped author tail: names, never a heading in capitals ("AN ACT") or a sentence ("relating to ...;")
_TX_AUTHOR_TAIL_RE = re.compile(r"(?![^;:]*[A-Z]{3})[^;:]{1,80}")
_TX_BILL_NUMBER_RE = re.compile(r"[A-Z](?:\.[A-Z])*\. No\. [1-9]\d*")
# A committee substitute repeats the pattern under its own sponsor: "H.B. No. 238" / "Substitute the following for
# H.B. No. 238:" / "By: Kitzman" / "C.S.H.B. No. 238". Those two lines are kept, the second author block goes.
_TX_SUBSTITUTE_RE = re.compile(r"Substitute the following for [A-Z](?:\.[A-Z])*\. No\. [1-9]\d*:")


def _drop_tx_wrapper(lines: typing.List[str]) -> typing.List[str]:
    """The (already whitespace-normalised, non-blank) lines without the wrapper at the top."""
    i = 0
    kept: typing.List[str] = []
    while i < len(lines):
        line = lines[i]
        if _TX_AUTHOR_RE.fullmatch(line):
            # A long author list is printed in two columns, so it wraps around the bill number line:
            # "By: A, B, C," / "H.B. No. 20" / "D, et al." The tail is only taken when that layout is there (the
            # author line ends in a comma and the very next line is the bill number line) and only while it looks
            # like names (_TX_AUTHOR_TAIL_RE); a tail line ending in a comma is continued by one more.
            i += 1
            if line.endswith(",") and i + 1 < len(lines) and _TX_BILL_NUMBER_RE.fullmatch(lines[i]):
                kept.append(lines[i])
                i += 1
                while i < len(lines) and _TX_AUTHOR_TAIL_RE.fullmatch(lines[i]):
                    i += 1
                    if not lines[i - 1].endswith(","):
                        break
        elif _TX_BILL_NUMBER_RE.fullmatch(line) or _TX_SUBSTITUTE_RE.fullmatch(line):
            kept.append(line)
            i += 1
        elif _TX_TITLE_RE.fullmatch(line) or _TX_STYLE_RE.fullmatch(line) or _TX_FILING_CODE_RE.fullmatch(line):
            i += 1
        else:
            break
    return kept + lines[i:]


def _clean_tx_text(text: str) -> str:
    """Texas-only cleaner, see the block comment above: the page wrapper at the top, indentation and blank lines
    are dropped; every other line is kept with its words."""
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return "\n".join(_drop_tx_wrapper([line for line in lines if line]))


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Texas's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`)."""
    return _clean_tx_text(prior_text), _clean_tx_text(raw_text)
