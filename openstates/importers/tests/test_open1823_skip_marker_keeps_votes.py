"""OPEN-1823: a run whose scrape skipped items because of blocks deletes no stored vote event.

Michigan and Florida skip a blocked roll call (fewer than 3 blocks in a row) and the run exits 0.
The importer then deleted the stored vote events of that bill and chamber that were not re-emitted.
A scrape that skipped an item now leaves a marker file (Scraper.note_skipped_item); an import of that
directory keeps every stored vote event. A run with no marker deletes as before.
"""
import json
import logging

import pytest

from openstates.scrape import Scraper
from openstates.importers import VoteEventImporter, BillImporter
from openstates.data.models import VoteEvent
from openstates.importers.tests.test_open1784_vote_delete_per_chamber import (
    setup_db,
    ve,
    bill_pk,
    stored,
)
from openstates.utils.scrape_incomplete import read_markers


def import_dir(tmp_path, *events):
    for n, event in enumerate(events):
        event["_id"] = "id-%d" % n
        (tmp_path / ("vote_event_%d.json" % n)).write_text(json.dumps(event))
    VoteEventImporter("jid", BillImporter("jid")).import_directory(str(tmp_path))


class FakeScraper(Scraper):
    def scrape(self, **kwargs):
        # one object is saved, one roll call skipped because it was blocked
        self.note_skipped_item("roll call #7 (https://example.test/rc7)")
        yield ScrapeJurisdictionStub()


class ScrapeJurisdictionStub:
    """Just enough object for save_object: a type, an id, no validation work."""

    _type = "stub"
    _id = "1"
    _related = []

    def __bool__(self):
        return True

    def pre_save(self, jurisdiction):
        pass

    def as_dict(self):
        return {"_id": "1"}

    def validate(self):
        pass

    def __str__(self):
        return "stub"


def make_scraper(tmp_path):
    class J:
        pass

    return FakeScraper(J(), str(tmp_path))


@pytest.mark.django_db
def test_blocked_roll_call_skipped_so_the_stored_votes_survive(tmp_path):
    setup_db(["HF 1"])
    first = tmp_path / "a"
    first.mkdir()
    import_dir(first, ve("HF 1", "lower", "House 1"), ve("HF 1", "lower", "House 2"))
    b = bill_pk("HF 1")
    assert stored(b, "lower") == {"House 1", "House 2"}

    # the next run reads only "House 1": "House 2" was blocked and skipped, the scrape says so
    run_dir = tmp_path / "b"
    run_dir.mkdir()
    s = make_scraper(run_dir)
    s.do_scrape()
    assert read_markers(str(run_dir))[0]["skipped"] == 1
    import_dir(run_dir, ve("HF 1", "lower", "House 1"))

    assert stored(b, "lower") == {"House 1", "House 2"}


@pytest.mark.django_db
def test_no_skip_so_a_vote_that_left_the_source_is_still_deleted(tmp_path):
    setup_db(["HF 1"])
    first = tmp_path / "a"
    first.mkdir()
    import_dir(first, ve("HF 1", "lower", "House 1"), ve("HF 1", "lower", "House 2"))

    second = tmp_path / "b"  # no marker in this run's directory
    second.mkdir()
    assert read_markers(str(second)) == []
    import_dir(second, ve("HF 1", "lower", "House 1"))

    assert stored(bill_pk("HF 1"), "lower") == {"House 1"}


@pytest.mark.django_db
def test_run_with_skip_still_writes_new_and_updated_vote_events(tmp_path):
    setup_db(["HF 1"])
    first = tmp_path / "a"
    first.mkdir()
    import_dir(first, ve("HF 1", "lower", "House 1"))
    run_dir = tmp_path / "b"
    run_dir.mkdir()
    make_scraper(run_dir).do_scrape()
    import_dir(run_dir, ve("HF 1", "lower", "House 1"), ve("HF 1", "lower", "House 3"))

    assert stored(bill_pk("HF 1"), "lower") == {"House 1", "House 3"}
    assert VoteEvent.objects.count() == 2


@pytest.mark.django_db
def test_kept_count_is_logged(tmp_path, caplog):
    setup_db(["HF 1"])
    first = tmp_path / "a"
    first.mkdir()
    import_dir(first, ve("HF 1", "lower", "House 1"), ve("HF 1", "lower", "House 2"))
    run_dir = tmp_path / "b"
    run_dir.mkdir()
    make_scraper(run_dir).do_scrape()
    with caplog.at_level(logging.WARNING, logger="openstates"):
        import_dir(run_dir, ve("HF 1", "lower", "House 1"))
    assert any(
        "vote_events_kept_scrape_incomplete kept=1 scrape_skipped_items=1" in r.getMessage()
        for r in caplog.records
    )


def test_a_scrape_with_no_skip_writes_no_marker(tmp_path):
    class Quiet(FakeScraper):
        def scrape(self, **kwargs):
            yield ScrapeJurisdictionStub()

    class J:
        pass

    Quiet(J(), str(tmp_path)).do_scrape()
    assert read_markers(str(tmp_path)) == []


def test_a_skip_noted_without_a_scraper_object_reaches_the_marker(tmp_path):
    """Florida's House-vote hop is a spatula page with no handle on its scraper."""
    from openstates.utils.scrape_incomplete import note_skipped_item

    class Hop(FakeScraper):
        def scrape(self, **kwargs):
            note_skipped_item("House vote hop for HB 1")
            yield ScrapeJurisdictionStub()

    class J:
        pass

    Hop(J(), str(tmp_path)).do_scrape()
    assert read_markers(str(tmp_path))[0]["labels"] == ["House vote hop for HB 1"]


def test_a_skip_left_over_from_an_earlier_scrape_does_not_leak_into_the_next(tmp_path):
    from openstates.utils.scrape_incomplete import note_skipped_item

    note_skipped_item("stale")

    class Quiet(FakeScraper):
        def scrape(self, **kwargs):
            yield ScrapeJurisdictionStub()

    class J:
        pass

    Quiet(J(), str(tmp_path)).do_scrape()
    assert read_markers(str(tmp_path)) == []
