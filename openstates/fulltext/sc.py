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

The Word (.docx) copy that the scraper adds beside the current page's HTML is the same text with the
same markup (its runs carry the `scstrike` / `scinsert` character styles), so it is not read: see
`CONVERSION_FUNCTIONS["sc"]`.
"""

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


def handle_south_carolina_html(data: bytes, metadata: Metadata) -> str:
    matching_elements = html.fromstring(data).xpath(_BILL)
    # As upstream's helpers: exit non-zero if the page's layout is not the one this reads.
    assert matching_elements, f"no match for {_BILL}"
    for el in matching_elements:
        for struck in el.xpath(_STRUCK):
            struck.drop_tree()  # keeps the tail; one nested in another goes with it
    return clean("\n".join(el.text_content() for el in matching_elements))
