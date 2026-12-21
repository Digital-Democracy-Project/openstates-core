"""OPEN-1784: a run deletes a bill's stored vote events only for the chambers it emitted.

Minnesota's call 1 (a bills scraper narrowed to resolutions) lost 199 Senate vote events: the
House votes scraper walks the whole session and emitted a vote for ~143 non-resolution bills,
the Senate votes of those bills come only from the (narrowed) bills scraper, so they were not
re-emitted and the importer deleted every stored vote event of those bills that the run did not
emit. These tests use that shape: a bill with a House and a Senate vote event stored, then a run
that emits only the House ones.
"""
import logging

import pytest

from openstates.scrape import VoteEvent as ScrapeVoteEvent
from openstates.importers import VoteEventImporter, BillImporter
from openstates.data.models import (
    Jurisdiction,
    Organization,
    Division,
    VoteEvent,
    PersonVote,
    LegislativeSession,
    Bill,
)


def setup_db(bill_identifiers):
    Division.objects.create(id="ocd-division/country:us", name="USA")
    j = Jurisdiction.objects.create(id="jid", division_id="ocd-division/country:us")
    j.legislative_sessions.create(name="1900", identifier="1900")
    lower = Organization.objects.create(name="House", classification="lower", jurisdiction=j)
    Organization.objects.create(name="Senate", classification="upper", jurisdiction=j)
    for n, identifier in enumerate(bill_identifiers):
        Bill.objects.create(
            id="bill-%d" % n,
            identifier=identifier,
            legislative_session=LegislativeSession.objects.get(),
            from_organization=lower,
        )


def ve(bill, chamber, motion, dedupe_key=None):
    event = ScrapeVoteEvent(
        legislative_session="1900",
        start_date="2013",
        classification="passage:bill",
        result="pass",
        motion_text=motion,
        bill=bill,
        bill_chamber="lower",
        chamber=chamber,
    )
    if dedupe_key:
        event.dedupe_key = dedupe_key
    event.yes("Ann Lee")
    event.no("Bo Kim")
    return event.as_dict()


def run(*events):
    # import_data (not import_item) so postimport, the delete, runs
    VoteEventImporter("jid", BillImporter("jid")).import_data(list(events))


def stored(bill_id, chamber):
    return set(
        VoteEvent.objects.filter(
            bill_id=bill_id, organization__classification=chamber
        ).values_list("motion_text", flat=True)
    )


def bill_pk(identifier):
    return Bill.objects.get(identifier=identifier).id


@pytest.mark.django_db
def test_senate_vote_events_survive_a_run_that_emits_only_the_house_ones():
    setup_db(["HF 1"])
    run(ve("HF 1", "lower", "House passage"), ve("HF 1", "upper", "Senate passage"))
    assert VoteEvent.objects.count() == 2

    # call-1 shape: only the House votes scraper reaches this bill
    run(ve("HF 1", "lower", "House passage"))

    b = bill_pk("HF 1")
    assert stored(b, "upper") == {"Senate passage"}
    assert stored(b, "lower") == {"House passage"}
    assert VoteEvent.objects.count() == 2


@pytest.mark.django_db
def test_emitted_chamber_is_replaced_and_the_other_chamber_kept():
    setup_db(["HF 1"])
    run(ve("HF 1", "lower", "House typo"), ve("HF 1", "upper", "Senate passage"))

    run(ve("HF 1", "lower", "House fixed"))  # a changed key within the emitted chamber

    b = bill_pk("HF 1")
    assert stored(b, "lower") == {"House fixed"}  # old row deleted, new one created
    assert stored(b, "upper") == {"Senate passage"}


@pytest.mark.django_db
def test_both_chambers_emitted_replaces_both_as_before():
    setup_db(["HF 1"])
    run(ve("HF 1", "lower", "House typo"), ve("HF 1", "upper", "Senate typo"))

    run(ve("HF 1", "lower", "House fixed"), ve("HF 1", "upper", "Senate fixed"))

    b = bill_pk("HF 1")
    assert stored(b, "lower") == {"House fixed"}
    assert stored(b, "upper") == {"Senate fixed"}
    assert VoteEvent.objects.count() == 2


@pytest.mark.django_db
def test_a_removed_vote_event_of_an_emitted_chamber_is_still_deleted():
    setup_db(["HF 1"])
    run(
        ve("HF 1", "lower", "House one"),
        ve("HF 1", "lower", "House two"),
        ve("HF 1", "upper", "Senate passage"),
    )

    run(ve("HF 1", "lower", "House one"))  # House two is gone from the source

    b = bill_pk("HF 1")
    assert stored(b, "lower") == {"House one"}
    assert stored(b, "upper") == {"Senate passage"}


@pytest.mark.django_db
def test_changed_dedupe_key_within_an_emitted_chamber_deletes_old_and_creates_new():
    setup_db(["HF 1"])
    run(ve("HF 1", "lower", "House passage", dedupe_key="a"), ve("HF 1", "upper", "S", dedupe_key="s"))
    old = VoteEvent.objects.get(dedupe_key="a").id

    run(ve("HF 1", "lower", "House passage", dedupe_key="b"))

    assert not VoteEvent.objects.filter(id=old).exists()
    assert VoteEvent.objects.filter(dedupe_key="b").count() == 1
    assert VoteEvent.objects.filter(dedupe_key="s").count() == 1


@pytest.mark.django_db
def test_person_votes_of_a_re_emitted_event_are_replaced():
    setup_db(["HF 1"])
    run(ve("HF 1", "lower", "House passage"))
    event_id = VoteEvent.objects.get().id
    assert PersonVote.objects.filter(vote_event_id=event_id).count() == 2

    changed = ScrapeVoteEvent(
        legislative_session="1900",
        start_date="2013",
        classification="passage:bill",
        result="pass",
        motion_text="House passage",
        bill="HF 1",
        bill_chamber="lower",
        chamber="lower",
    )
    changed.yes("Ann Lee")
    changed.yes("Bo Kim")
    changed.no("Cy Fox")
    run(changed.as_dict())

    event = VoteEvent.objects.get()
    assert event.id == event_id  # the same row, updated, not deleted
    assert sorted(event.votes.values_list("voter_name", "option")) == [
        ("Ann Lee", "yes"),
        ("Bo Kim", "yes"),
        ("Cy Fox", "no"),
    ]


@pytest.mark.django_db
def test_replay_of_minnesota_call_1_loses_no_senate_vote_event(caplog):
    # 2 bills, 4 stored events (House + Senate each). The run re-reads the House votes of HF 1
    # only (call 1's House walk) and nothing at all for HF 2 (a bill the run never saw).
    setup_db(["HF 1", "HF 2"])
    run(
        ve("HF 1", "lower", "H1 passage"),
        ve("HF 1", "upper", "S1 passage"),
        ve("HF 2", "lower", "H2 passage"),
        ve("HF 2", "upper", "S2 passage"),
    )
    assert VoteEvent.objects.count() == 4
    senate_before = set(
        VoteEvent.objects.filter(organization__classification="upper").values_list("id", flat=True)
    )

    with caplog.at_level(logging.WARNING, logger="openstates"):
        run(ve("HF 1", "lower", "H1 passage v2"))

    assert VoteEvent.objects.count() == 4
    senate_after = set(
        VoteEvent.objects.filter(organization__classification="upper").values_list("id", flat=True)
    )
    assert senate_after == senate_before  # zero Senate events lost
    assert stored(bill_pk("HF 1"), "lower") == {"H1 passage v2"}  # emitted chamber replaced
    assert stored(bill_pk("HF 2"), "lower") == {"H2 passage"}  # unseen bill untouched
    assert stored(bill_pk("HF 2"), "upper") == {"S2 passage"}


@pytest.mark.django_db
def test_warning_line_when_a_run_emits_fewer_vote_events_than_are_stored(caplog):
    setup_db(["HF 1", "HF 2"])
    run(
        ve("HF 1", "lower", "H1 passage"),
        ve("HF 1", "upper", "S1 passage"),
        ve("HF 2", "lower", "H2 passage"),
        ve("HF 2", "upper", "S2 passage"),
    )

    with caplog.at_level(logging.WARNING, logger="openstates"):
        run(ve("HF 1", "lower", "H1 passage"), ve("HF 2", "lower", "H2 passage"), ve("HF 2", "upper", "S2 passage"))

    lines = [r.getMessage() for r in caplog.records if "vote_events_fewer_than_stored" in r.getMessage()]
    assert lines == [
        "vote_events_fewer_than_stored bill=%s chambers=upper:1/0" % bill_pk("HF 1")
    ]  # one line, for HF 1 only (HF 2 emitted as many as it stored)


@pytest.mark.django_db
def test_no_warning_when_a_run_emits_every_stored_vote_event(caplog):
    setup_db(["HF 1"])
    run(ve("HF 1", "lower", "H1 passage"), ve("HF 1", "upper", "S1 passage"))

    with caplog.at_level(logging.WARNING, logger="openstates"):
        run(ve("HF 1", "lower", "H1 passage"), ve("HF 1", "upper", "S1 changed"))

    assert not [r for r in caplog.records if "vote_events_fewer_than_stored" in r.getMessage()]


@pytest.mark.django_db
def test_old_unkeyed_event_replaced_by_a_keyed_one_in_the_same_chamber(caplog):
    # Prod finding (OPEN-1753): Minnesota's events have no dedupe_key and no identifier (243 such
    # on the replica before call 1, 44 after); a run that emits a KEYED event looks it up by the
    # key only, so the old unkeyed row never matches. Real shape: 3 bills, each with an unkeyed
    # House and an unkeyed Senate event stored; a run emits keyed House events for all three.
    setup_db(["HF 1", "HF 2", "HF 3"])
    run(*[ve(b, c, "%s %s" % (b, c)) for b in ("HF 1", "HF 2", "HF 3") for c in ("lower", "upper")])
    assert VoteEvent.objects.count() == 6
    old_house = set(VoteEvent.objects.filter(organization__classification="lower").values_list("id", flat=True))
    old_senate = set(VoteEvent.objects.filter(organization__classification="upper").values_list("id", flat=True))

    with caplog.at_level(logging.WARNING, logger="openstates"):
        run(*[ve(b, "lower", "%s lower" % b, dedupe_key="k-" + b) for b in ("HF 1", "HF 2", "HF 3")])

    house = set(VoteEvent.objects.filter(organization__classification="lower").values_list("id", flat=True))
    senate = set(VoteEvent.objects.filter(organization__classification="upper").values_list("id", flat=True))
    assert not (house & old_house)  # the old unkeyed House rows are deleted ...
    assert VoteEvent.objects.filter(dedupe_key__startswith="k-").count() == 3  # ... and keyed ones created
    assert len(house) == 3  # replaced one for one: no House event lost
    assert senate == old_senate  # the Senate (not emitted) is kept
    # the warning names only the kept (not emitted) chamber, never the replaced one
    lines = [r.getMessage() for r in caplog.records if "vote_events_fewer_than_stored" in r.getMessage()]
    assert len(lines) == 3 and all(line.endswith("chambers=upper:1/0") for line in lines)


@pytest.mark.django_db
def test_unkeyed_events_not_re_emitted_by_a_keyed_run_of_their_chamber_are_still_lost_and_warned(caplog):
    # What the per-chamber rule does NOT fix (the same as upstream's rule): an emitted chamber
    # whose keyed run carries fewer events than were stored unkeyed loses the rest.
    setup_db(["HF 1"])
    run(ve("HF 1", "lower", "House one"), ve("HF 1", "lower", "House two"))

    with caplog.at_level(logging.WARNING, logger="openstates"):
        run(ve("HF 1", "lower", "House one", dedupe_key="k1"))

    assert VoteEvent.objects.count() == 1
    assert VoteEvent.objects.get().dedupe_key == "k1"
    lines = [r.getMessage() for r in caplog.records if "vote_events_fewer_than_stored" in r.getMessage()]
    assert lines == ["vote_events_fewer_than_stored bill=%s chambers=lower:2/1" % bill_pk("HF 1")]
