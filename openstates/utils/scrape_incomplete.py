"""OPEN-1823: the marker a scrape leaves when it skipped items because of blocks.

A scraper that skips an item because the source refused it (a WAF block, a 4xx/5xx that stayed
after the retries) and carries on calls ``Scraper.note_skipped_item`` (or this module's
``note_skipped_item`` where no scraper object is in reach). At the end of the scrape
``write_marker`` saves one small json file next to the scraped objects. It is not an importer
type (importers read ``<type>_*.json``), so it changes nothing else, and it travels with the
scraped files wherever they go (the collector publishes every file of the run, the loader
fetches them all into one data directory). ``read_markers`` is what the vote event importer
asks: a run with any marker never deletes stored vote events it did not re-emit, because the
missing ones may be the roll calls the scrape could not read.
"""
import glob
import json
import os
import typing
import uuid

MARKER_PREFIX = "scrape_incomplete_"
# labels kept in the marker (the count is always whole)
MAX_LABELS = 50


# Skips noted during the scrape in progress. Module level on purpose: a page object of a spatula
# scraper (Florida's House-vote hop) has no handle on its scraper, and do_scrape runs one scraper
# at a time. do_scrape empties it before the scrape and drains it into the marker after.
_skipped_items: typing.List[str] = []


def note_skipped_item(label: str) -> None:
    _skipped_items.append(str(label))


def reset_skipped_items() -> None:
    del _skipped_items[:]


def take_skipped_items() -> typing.List[str]:
    taken = list(_skipped_items)
    reset_skipped_items()
    return taken


def write_marker(datadir: str, scraper: str, labels: typing.List[str]) -> str:
    path = os.path.join(datadir, f"{MARKER_PREFIX}{uuid.uuid1()}.json")
    with open(path, "w") as f:
        json.dump(
            {"scraper": scraper, "skipped": len(labels), "labels": labels[:MAX_LABELS]},
            f,
        )
    return path


def read_markers(datadir: str) -> typing.List[typing.Dict[str, typing.Any]]:
    markers = []
    for fname in sorted(glob.glob(os.path.join(datadir, MARKER_PREFIX + "*.json"))):
        with open(fname) as f:
            markers.append(json.load(f))
    return markers
