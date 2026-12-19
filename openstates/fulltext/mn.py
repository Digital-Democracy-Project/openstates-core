"""OPEN-1646: Minnesota's bill text (HTML), for both page layouts revisor.mn.gov uses.

A bill, a House resolution and most other pages keep the text in `<div id="document">`, which is what upstream's
reader takes. A Senate resolution page (80 "SR" and 2 "SC" Introductions, the 82 documents that were stored with no
text) has no such element: the text is in the page's one `<div class="xtend">`, each printed line number in its own
`<var>` tag (`<var>1.1</var>A Senate resolution`). The `<div id="document">` pages carry no line numbers in their text,
so this reader leaves the `<var>` numbers out to read the same shape. A page with neither layout is still an error.
"""

from lxml import html

from .common import Metadata
from .utils import clean, text_content_with_block_breaks

# the screen-reader markers `<span class="sr-only">new text begin </span>` that surround inserted and deleted text
_MARKER_CLASSES = frozenset({"sr-only"})


def _read_document_div(data: bytes, metadata: Metadata) -> str:
    """The same one-match check and `clean` as upstream's by-id extractor, with block boundaries kept (OPEN-1765)."""
    matching = html.fromstring(data).findall(".//div[@id='document']")
    assert len(matching) == 1, f"{len(matching)} matches for .//div[@id='document']"
    return clean(text_content_with_block_breaks(matching[0], _MARKER_CLASSES))


def handle_minnesota_html(data: bytes, metadata: Metadata) -> str:
    page = html.fromstring(data)
    if page.xpath('.//div[@id="document"]'):
        return _read_document_div(data, metadata)
    # exactly one is expected: more or fewer means the page changed and the reader needs a look (as the other readers)
    found = page.xpath('.//div[@class="xtend"]')
    if len(found) != 1:
        raise ValueError(f"{len(found)} matches for .//div[@class='xtend'] and no div#document")
    for number in found[0].xpath(".//var"):
        number.drop_tree()
    return clean(text_content_with_block_breaks(found[0], _MARKER_CLASSES))
