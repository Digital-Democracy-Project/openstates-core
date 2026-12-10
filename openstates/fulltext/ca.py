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
    paragraph that carries a bold or italic run on one line. Nothing is dropped: the whole document is the text.
    The parser does not read DTDs or entities and never goes to the network.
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
    return xml_tree_to_lines(root)
