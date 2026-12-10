from lxml import etree

from .common import Metadata
from .utils import xml_tree_to_lines


def handle_california_bill_xml(data: bytes, metadata: Metadata) -> str:
    """
    OPEN-1496: readable text from a California bill version's own XML (the `bill_xml` of the legislature's
    bulk data dump, BILL_VERSION_TBL.dat, stored by the scraper).

    The same serializer as Utah's and Congress's XML (`xml_tree_to_lines`): one line per block-level element, inline
    markup folded into its line, so the stored text can be compared line by line with the version before it. The
    paragraphs of California's XML are XHTML `p` elements, so the fixed HTML block-tag set is passed to keep a
    paragraph that carries a bold or italic run on one line.

    OPEN-1504: every version's XML opens with a metadata block (version id, the 99/98 version number, the status
    history with dates, the year, the bill type and number, the version code, "Introduced by ...", the role words and
    the chamber and author names) before the bill's own title. Those lines are not the bill's text and drowned the
    real changes of a comparison (78 of 82 changed lines of the first stored Introduced -> Enrolled pairs), so they are
    left out: `drop_header_before_title` removes everything that comes before the first `Title` element, the element the
    scraper itself reads as the bill's title (scrapers/ca/models.py). The title, the subject and every body element
    stay. The parser does not read DTDs or entities and never goes to the network.
    """
    parser = etree.XMLParser(
        recover=True,
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        encoding="utf-8",  # the scraper stores the text as UTF-8 whatever the file's own declaration says
    )
    root = etree.fromstring(data, parser=parser)
    if root is None:
        raise ValueError("California bill XML did not parse even with recovery enabled")
    drop_header_before_title(root)
    return xml_tree_to_lines(root)


def drop_header_before_title(root: etree._Element) -> None:
    """Remove, in place, every element and text that comes before the first `Title` element in document order.

    The title's own ancestors stay (they hold it), but their own text and everything that precedes the title inside
    them goes. A document with no `Title` element is left as it is: the whole document stays the text.
    """
    titles = root.xpath("(//*[local-name() = 'Title'])[1]")
    if not titles:
        return
    node = titles[0]
    while node is not root and node.getparent() is not None:
        parent = node.getparent()
        for earlier in list(node.itersiblings(preceding=True)):
            parent.remove(earlier)
        parent.text = None
        node = parent
