"""OPEN-977: South Carolina's bill text (HTML), read without its struck-out words or the page's chrome.

scstatehouse.gov serves each bill version as a Word export. An amendment is the new text with the old
text still in the page: `register of deeds <span class="scstrike">shall </span><span
class="scinsert">may </span>not` (a browser shows "shall" crossed out and "may" underlined). The old
reader (upstream's `extract_from_p_tags_html`, every `<p>` on the page) kept every word, so a version
read "shall may not". It also kept the page's own text around the bill: the "Download This Bill"
line, the status block, the table of legislative actions, the list of version dates and the "last
updated" footer, none of which is in the printed bill and some of which changes with every action.

The bill itself is the page's top-level `<div class="document">` (the current "Filed" `/bills/N.htm`
page and most dated `/prever/` pages) or its `<div class="WordSection1">` and `WordSection2` (the cover
sheet, then the body, on the others). The current page also has a `<div class="statusCoverSheet
WordSection1">` of status text, which is not read. This reader takes the bill's divs, removes every
struck run with its words, and reads the rest as the other Word-export states do. Characters are
never added.

Once the governor signs a bill, or the legislature overrides a veto, the site rewrites the current page
(OPEN-1497) without any of those divs: the page's chrome and the act are all `<p>` tags straight under
`<body>`. The act starts after the `<center>(Text matches printed bills. ...)</center>` line (or,
on a bill ratified but not yet signed, the `<b>NOTE: THIS IS A TEMPORARY VERSION ...</b>` line) and ends
before the first `<center>____</center>` rule, which is the one before the "last updated" footer or, on
that unsigned page, the one above the signature lines. Those paragraphs
are read in place of the divs. A page with neither layout is still an error.

The Word (.docx) copy that the scraper adds beside the current page's HTML is the same text with the
same markup (its runs carry the `scstrike` / `scinsert` character styles), so it is not read: see
`CONVERSION_FUNCTIONS["sc"]`.
"""

import re
from html.entities import html5, name2codepoint

from lxml import html

from .common import Metadata
from .utils import clean

_BILL = '//body/div[@class="document" or starts-with(@class, "WordSection")]'
# A struck run is a `span` with the page's strike class (`sc_strike` on pages the site made in 2022 and
# early 2023, `scstrike` on the later ones, in both sessions) or, for a strike Word applied directly, an `<s>`.
_IS_STRUCK = (
    'self::s or self::strike or self::del or self::span[@class="scstrike" or @class="sc_strike"]'
)
_STRUCK = f".//*[{_IS_STRUCK}]"
# The newer page carries Word's `<meta>` and a `<style>` block (CSS text) inside the bill's div (OPEN-1742).
_NOT_TEXT = ".//style | .//script"
# The act page of an enacted bill (OPEN-1497): the marker line before the act, and where the act ends.
_ACT_START = (
    '//body/center[starts-with(normalize-space(.), "(Text matches printed bills")]'
    ' | //body/b[starts-with(normalize-space(.), "NOTE: THIS IS A TEMPORARY VERSION")]'
)
_ACT_END = "This web page was last updated"
# The page's HTML parser (libxml2) decodes only the HTML 4 entity names, in lower case. The site's pages also carry
# `&QUOT;`, `&leq;` and `&GreaterEqual;`, which a browser shows as ", <= and >= but the parser leaves as literal text.
# They are rewritten as numeric references in the page's bytes BEFORE it is parsed, while an escaped `&amp;QUOT;` is
# still told apart from a direct `&QUOT;` (the first has no `&` in front of QUOT); a browser shows the first as typed.
# A name the parser knows (the HTML 4 set) is left to it: HTML 5 gives `&lang;` and `&rang;` other characters, and the
# stored text has always had the parser's. A name HTML 5 does not know is left as it is.
_ENTITY = re.compile(rb"&([A-Za-z][A-Za-z0-9]*);")


def _numeric_references_for_html5_only_entities(data: bytes) -> bytes:
    def rewrite(match):
        name = match.group(1).decode("ascii")
        if name in name2codepoint or name + ";" not in html5:
            return match.group(0)
        return "".join(f"&#{ord(c)};" for c in html5[name + ";"]).encode("ascii")

    return _ENTITY.sub(rewrite, data)


def _act_page_paragraphs(root) -> list:
    """The elements of the act on an enacted bill's page: the siblings after the marker line, up to the
    rule (`____`) or footer that closes it. Empty if the page has no marker or nothing
    but blanks after it."""
    markers = root.xpath(_ACT_START)
    if not markers:
        return []
    elements = []
    for el in markers[0].itersiblings():
        text = el.text_content().strip()
        is_rule = el.tag == "center" and text and set(text) == {"_"}
        if is_rule or text.startswith(_ACT_END):
            break
        elements.append(el)
    return elements if any(el.text_content().strip() for el in elements) else []


def handle_south_carolina_html(data: bytes, metadata: Metadata) -> str:
    root = html.fromstring(_numeric_references_for_html5_only_entities(data))
    matching_elements = root.xpath(_BILL) or _act_page_paragraphs(root)
    # As upstream's helpers: exit non-zero if the page's layout is not the one this reads.
    assert matching_elements, f"no match for {_BILL}"
    for el in matching_elements:
        for struck in el.xpath(_STRUCK):
            struck.drop_tree()  # keeps the tail; one nested in another goes with it
        for not_text in el.xpath(_NOT_TEXT):
            not_text.drop_tree()  # CSS or script is not the bill's words (OPEN-1742)
    return clean("\n".join(el.text_content() for el in matching_elements))
