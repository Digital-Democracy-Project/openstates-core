"""
California's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""
import re
import typing
from urllib.parse import parse_qs, urlparse

# ── Bill text from the bulk data dump (OPEN-1496) ────────────────────────────────────────────────────────────────────
# leginfo.legislature.ca.gov's pages (faces/billPdf.xhtml, faces/billNavClient.xhtml) answer HTTP 403 to the archive even
# with a browser client name (OPEN-1487), but the text of every bill version is already in the bulk data dump the scraper
# downloads (BILL_VERSION_TBL.dat: one `bill_xml` file per version). So the scraper stores each version's XML in the
# memory store, under `<MEMORY_PREFIX>/ca/_bill_text/<bill_version_id>.xml`, and lists it as a `text/xml` version link
# whose address is the dump's own host with the version id (`https://downloads.leginfo.legislature.ca.gov/
# pubinfo_load.zip?bill_version_id=<id>`: a truthful source address that is never fetched). The archive reads that
# object, not the address. The user-facing billPdf link stays in the data and is not downloaded.
# scrapers/ca/bill_text_store.py in openstates-scrapers writes the same layout; both tests pin it.
DUMP_HOST = "downloads.leginfo.legislature.ca.gov"
DUMP_PATH = "/pubinfo_load.zip"
STORED_TEXT_FOLDER = "ca/_bill_text"
_VERSION_ID = re.compile(r"\A[A-Za-z0-9_]+\Z")


def stored_text_version_id(url: str) -> typing.Optional[str]:
    """The bill version id of a stored-text address, or None when `url` is not one (any other host, no or odd id)."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != DUMP_HOST or parsed.path != DUMP_PATH:
        return None
    ids = parse_qs(parsed.query).get("bill_version_id", [])
    if len(ids) != 1 or not _VERSION_ID.match(ids[0]):
        return None
    return ids[0]


def stored_text_key(prefix: str, version_id: str) -> str:
    return f"{prefix}/{STORED_TEXT_FOLDER}/{version_id}.xml"


def readers():
    """California's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.ca import handle_california_bill_xml

    # `text/xml` is the stored text. The `application/pdf` link (billPdf.xhtml) is kept for people to click and is not
    # fetched, and neither is a leginfo status page (`text/html`, billNavClient.xhtml: rows the scraper stored before
    # OPEN-1488): both answer 403 to the archive, and upstream's readers for them were the only reason it asked.
    return {
        "text/xml": handle_california_bill_xml,
        "application/pdf": DoNotDownload,
        "text/html": DoNotDownload,
    }
