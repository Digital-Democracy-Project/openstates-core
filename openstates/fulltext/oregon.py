"""OPEN-600: Oregon's bill text, read without the words a bill deletes from current law.

Oregon prints a change to current law with new words in bold and the words being removed in
italic and inside square brackets (each bill's own legend: "matter [italic and bracketed] is
existing law to be omitted"). There is no drawn strike line, so pdftotext keeps the removed words
beside the new ones: HB 4010 (2026R1) Introduced read "Payments [shall] must be based upon
estimates" and "due the contractor[. The interest shall commence] beginning 30 days after [receipt
of the] receiving an invoice". Measured on every 2026R1 PDF in govbot's Oregon copy (2026-11-16):
360 of 664 bill versions carry bracketed deleted text, 63,589 words in all.

Each "[...]" span is taken out of the extracted text, after the margin line numbers and headers
are gone (a span can run over line breaks, and over a page break once the header is gone). The
spacing either side is tidied as Washington's "((" "))" marks are (fulltext/wa.py): one space
between words, none at either end of a line or before punctuation, and a line left empty is
dropped. The one character ever added is that space, where Oregon prints new words hard against
the closing bracket with no space ("agencies[.]and of", SB 1534).

Not every bracket is a deletion: a chemical name ("6H-benzo[c]chromen-1-ol", HB 4139) or a
quotation in an amendment paper ("in the course of his employment[,]'", SB 1563) prints its
brackets and contents upright. The PDF's fonts say which: a span whose contents are all upright
on one line of the PDF is kept, unless the same contents also appear italic in that document. The
page number ("[2]", upright) is in that list too, but the header line holding it is already gone
from the text. The legend's own "[italic and bracketed]" is kept so the legend still reads.

Amendment papers are read the same way: their bracketed words quote the bill's own deletions
inside the text the amendment inserts ("ORS 308A.706, [and except as provided in section 2 of this
2026 Act,] additional taxes"), so dropping them gives the inserted text as it would read.

OPEN-1045: the new law a bill prints in bold is marked in the stored text with **double asterisks**
(Ramon, 2026-11-30, OPEN-896: one syntax for Oregon and Colorado; deleted law stays out of the text,
new law is wrapped). `with_bold_markers` runs after the bracket reader, on the text it returns, and
only INSERTS the two-character marker at word boundaries: stripping every "**" gives back exactly the
text the reader gave before (`strip_bold_markers`; Oregon's `clean_text` does it before two versions
are compared, so two marked versions, or a marked one against an unmarked stored one, compare on their words). New-law words are the bold 9pt body words of the
PDF (NewCenturySchlbk-Bold), not the page headings (SECTION n., SUMMARY, A BILL FOR AN ACT, Be It
Enacted ..., and the 7pt NOTE / LC lines). An Enrolled paper is marked like any other (MARK_ENROLLED, reversible). They are lined
up with the text's words in order, and a word the text does not hold (a bold word inside a removed bracket, or a spacing difference) is simply left
unmarked, never added. A marker runs over a line break only inside one paragraph: the next text line
starts flush left (a paragraph's first line is indented in Oregon's layout, the PDF's geometry says so;
the text itself has lost the indent with the margin numbers) and nothing separates the two lines. A
document that already holds a literal "**" is left unmarked so the strip stays lossless.
"""

import bisect
import re
import unicodedata

import fitz  # PyMuPDF

from .common import ExtractorFunc, Metadata

# Stands in for a removed span until spacing is tidied. A private-use character: in no bill.
_GONE = "\ue000"
_SPAN = re.compile(r"\[([^\[\]]*)\]")
_LEGEND = "italic and bracketed"
_ITALIC = 2  # PyMuPDF span flag


def bracket_fonts(data: bytes) -> tuple:
    """The contents of the bracket pairs on one line of the PDF, as two sets: those with no
    italic character inside (upright) and the rest (italic)."""
    upright, italic = set(), set()
    for page in fitz.open(stream=data, filetype="pdf"):
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                inside = None
                for span in line["spans"]:
                    is_italic = bool(span["flags"] & _ITALIC)
                    for char in span["text"]:
                        if char == "[":
                            inside = []
                        elif char == "]" and inside is not None:
                            text = "".join(c for c, _ in inside)
                            if any(i for c, i in inside if not c.isspace()):
                                italic.add(text)
                            else:
                                upright.add(text)
                            inside = None
                        elif inside is not None:
                            inside.append((char, is_italic))
    return upright, italic


def upright_brackets(data: bytes) -> set:
    """The contents of the bracket pairs that print upright, and never also italic in the same
    document."""
    upright, italic = bracket_fonts(data)
    return upright - italic


def _tidy(match: "re.Match") -> str:
    text, start, end = match.string, match.start(), match.end()
    preceding = text[start - 1] if start else "\n"
    following = text[end] if end < len(text) else "\n"
    if preceding == "\n" or following == "\n" or following in ".,;:)]}":
        return ""
    if match.group(1) or match.group(2):
        return " "
    # Oregon sets a few new words hard against the brackets, with no space printed:
    # "agencies[.]and of" (SB 1534 A-Engrossed, "and" in bold). One space keeps the words apart.
    return " " if preceding.isalnum() and following.isalnum() else ""


def drop_bracketed(text: str, keep: set = frozenset()) -> str:
    """`text` without its "[...]" spans, except a span whose contents are in `keep` or are the
    legend's "italic and bracketed"."""
    removed = False

    def gone(match: "re.Match") -> str:
        nonlocal removed
        if match.group(1) in keep or match.group(1) == _LEGEND:
            return match.group(0)
        removed = True
        return _GONE

    text = _SPAN.sub(gone, text)
    if not removed:
        return text
    lines = []
    for line in text.split("\n"):
        if _GONE in line:
            line = re.sub(r"([ \t]*)" + _GONE + r"(?:[ \t]*" + _GONE + r")*([ \t]*)", _tidy, line)
            if not line.strip():
                continue  # a line that held only removed words
        lines.append(line)
    return "\n".join(lines)


def without_bracketed_text(extract: ExtractorFunc) -> ExtractorFunc:
    """`extract`, with the bracketed words Oregon deletes from current law taken out of its
    text."""

    def read(data: bytes, metadata: Metadata) -> str:
        text = extract(data, metadata)
        if "[" not in text:
            return text
        return drop_bracketed(text, keep=upright_brackets(data))

    read.__wrapped__ = extract  # type: ignore[attr-defined]
    return read


# ── OPEN-1045: new law (bold) marked with ** ** ──────────────────────────────────────────────────────

MARK = "**"
_MARGIN_X = 85  # the margin line numbers print left of this (the text starts at 90)
_BOLD_BODY_SIZE = 9  # the body is 9pt; NOTE / LC (7pt), the bill number (20pt), "as introduced." (8pt) are not
# Page headings that print in 9pt bold and are not new law, as word sequences (each word a regex).
_HEADINGS = (
    (r"SECTION", r"\d+[A-Za-z]?\."),
    (r"SUMMARY",),
    (r"A", r"BILL", r"FOR", r"AN", r"ACT"),
    (r"Be", r"It", r"Enacted", r"by", r"the", r"People", r"of", r"the", r"State", r"of", r"Oregon:"),
    (r"NOTE:",),
)


def strip_bold_markers(text: str) -> str:
    """`text` without the ** markers `with_bold_markers` put in."""
    return text.replace(MARK, "")


def _norm(word: str) -> str:
    return unicodedata.normalize("NFKC", word)


# OPEN-1045: Enrolled papers print new law in bold too (all 153 in the 2026R1 archive; the ticket first believed
# they print none), so they are marked like every other version (Ramon, via the PM, 2026-11-30). One constant, and
# reversible: set False and an Enrolled paper (cover prints "Enrolled") gets no markers; the strip is lossless
# either way.
MARK_ENROLLED = True


def _is_enrolled(data: bytes) -> bool:
    """An Enrolled paper: its cover prints "Enrolled" in large type."""
    doc = fitz.open(stream=data, filetype="pdf")
    if not len(doc):
        return False
    return any(
        span["text"].strip() == "Enrolled" and span["size"] >= 12
        for block in doc[0].get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
    )


def _pdf_words(data: bytes) -> list:
    """The PDF's words in reading order, as (word, is_new_law, starts_line, flush_left, line_id):
    `is_new_law` is a bold 9pt word outside the headings; `flush_left` is a line that starts at the
    page's left text margin (a paragraph's first line is indented)."""
    words = []
    line_id = 0
    for page in fitz.open(stream=data, filetype="pdf"):
        rows = []  # (baseline, x0, text, bold)
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    if span["bbox"][0] < _MARGIN_X and span["text"].strip().isdigit():
                        continue  # a margin line number
                    bold = "Bold" in span["font"] and round(span["size"]) == _BOLD_BODY_SIZE
                    italic = bool(span["flags"] & _ITALIC)
                    rows.append((round(span["origin"][1]), span["bbox"][0], span["text"], bold, italic))
        rows.sort(key=lambda r: (r[0], r[1]))
        # one visual line = spans whose baselines are within 2pt
        lines, current, base = [], [], None
        for row in rows:
            if base is None or abs(row[0] - base) > 2:
                if current:
                    lines.append(current)
                current, base = [], row[0]
            current.append(row)
        if current:
            lines.append(current)
        page_lines = []
        for line in lines:
            chars = []  # (char, bold, x0 of its span)
            for _, x0, text, bold, italic in line:
                chars.extend((c, bold, x0, italic) for c in text)
            tokens, token = [], []
            for c, bold, x0, italic in chars + [(" ", False, 0, False)]:
                if c.isspace():
                    if token:
                        tokens.append(token)
                        token = []
                else:
                    token.append((c, bold, x0, italic))
            page_lines.append(tokens)
        # the left text margin: the smallest x of a line's first word
        firsts = [tokens[0][0][2] for tokens in page_lines if tokens]  # x0 of a line's first char
        margin = min(firsts) if firsts else 0
        for tokens in page_lines:
            line_id += 1
            flush = bool(tokens) and tokens[0][0][2] <= margin + 3
            # the italic words are the ones the text has lost (removed brackets): not in the list
            tokens = [t for t in tokens if not (any(c.isalnum() for c, *_ in t) and all(i for c, _, _, i in t if c.isalnum()))]
            flags = []
            for t in tokens:
                alnum = [b for c, b, _, _ in t if c.isalnum()]
                flags.append(all(alnum) if alnum else all(b for _, b, _, _ in t))
            for pattern in _HEADINGS:
                for i in range(len(tokens) - len(pattern) + 1):
                    if all(
                        re.fullmatch(p, "".join(c for c, *_ in tokens[i + j]))
                        for j, p in enumerate(pattern)
                    ):
                        for j in range(len(pattern)):
                            flags[i + j] = False
            for i, t in enumerate(tokens):
                words.append((_norm("".join(c for c, *_ in t)), flags[i], i == 0, flush, line_id))
    return words


_ANCHOR = 3  # words that must agree to line the two word lists up again after a difference
_NEAR = 40  # how far into the text's words to look for that
_FAR = 4000  # how far into the PDF's words (a removed bracket can run over a page)


def _align(pdf: list, text: list) -> list:
    """Pairs (pdf word index, text word index) of equal words, in order. The two lists are the same
    document, so they agree almost everywhere: walk both together, and where they differ (a removed
    bracket, a margin or header word the text lacks, a space added) skip ahead to the nearest place
    where `_ANCHOR` words agree again. Not difflib: a bill that reprints a section twice makes
    difflib's longest-block search line up the wrong copy."""
    grams = {}
    for i in range(len(pdf) - _ANCHOR + 1):
        grams.setdefault(tuple(pdf[i:i + _ANCHOR]), []).append(i)
    pairs, i, j = [], 0, 0
    while i < len(pdf) and j < len(text):
        if pdf[i] == text[j]:
            pairs.append((i, j))
            i += 1
            j += 1
            continue
        best = None
        for b in range(0, min(_NEAR, len(text) - j - _ANCHOR + 1)):
            starts = grams.get(tuple(text[j + b:j + b + _ANCHOR]), ())
            k = bisect.bisect_left(starts, i)
            if k < len(starts) and starts[k] - i <= _FAR:
                cost = (starts[k] - i) + b
                if best is None or cost < best[0]:
                    best = (cost, starts[k], j + b)
        if best is None:
            i += 1  # nothing to line up with: drop this PDF word
        else:
            i, j = best[1], best[2]
    return pairs


def new_law_runs(text: str, data: bytes) -> tuple:
    """(found, runs, unplaced): `found` is the (start, end) of each word of `text`; `runs` the
    [first, last] word indexes of each run of new-law words; `unplaced` how many bold body words of
    the PDF could not be lined up with a word of `text`."""
    found = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    if not MARK_ENROLLED and _is_enrolled(data):
        return found, [], 0
    pdf = _pdf_words(data)
    if not any(w[1] for w in pdf):
        return found, [], 0
    new_law = {}  # word index in `text` -> the PDF word it matched
    for a, b in _align([w[0] for w in pdf], [_norm(text[x:y]) for x, y in found]):
        if pdf[a][1]:
            new_law[b] = pdf[a]
    unplaced = sum(1 for w in pdf if w[1]) - len(new_law)
    runs = []
    for k in sorted(new_law):
        if runs and runs[-1][1] == k - 1:
            gap = text[found[k - 1][1]:found[k][0]]
            same_line = new_law[k][4] == new_law[k - 1][4]
            # over a line break only inside one paragraph: a single "\n", and the next line starts
            # flush left (a paragraph's first line is indented)
            if (same_line and gap.strip() == "") or (
                gap == "\n" and new_law[k][2] and new_law[k][3]
            ):
                runs[-1][1] = k
                continue
        runs.append([k, k])
    return found, runs, unplaced


def bold_marked(text: str, data: bytes) -> str:
    """`text` (the reader's text of the PDF `data`) with each run of new-law words wrapped in **.
    Only the markers are added; a text that already holds a literal "**" is returned as it is."""
    if MARK in text:
        return text
    found, runs, _ = new_law_runs(text, data)
    out, pos = [], 0
    for first, last in runs:
        out.append(text[pos:found[first][0]])
        out.append(MARK + text[found[first][0]:found[last][1]] + MARK)
        pos = found[last][1]
    out.append(text[pos:])
    return "".join(out)


def with_bold_markers(extract: ExtractorFunc) -> ExtractorFunc:
    """`extract`, with the new law the PDF prints in bold wrapped in ** markers."""

    def read(data: bytes, metadata: Metadata) -> str:
        return bold_marked(extract(data, metadata), data)

    read.__wrapped__ = extract  # type: ignore[attr-defined]
    return read
