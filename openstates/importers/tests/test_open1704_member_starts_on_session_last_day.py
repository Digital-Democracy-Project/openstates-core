"""OPEN-1704: a member whose seat starts on the session's last day is in that session.

Real shape (production replica, 2026-12-14): California's 2025-26 Special Session 1 starts and ends 2024-12-02, the day
the new Senate was sworn in. Fourteen senators' seats start that day (some moved from the Assembly or an earlier Senate
role that ended 2024-12-01). The session window kept a member only if the seat started BEFORE the session's end, so all
fourteen voters of SCR 1 stayed unmatched.
"""
import pytest
from openstates.scrape import VoteEvent as ScrapeVoteEvent, Bill as ScrapeBill
from openstates.importers import VoteEventImporter, BillImporter
from openstates.data.models import Jurisdiction, Person, Organization, Division, VoteEvent

CURRENT = {"title": "Senator", "district": "1"}
DAY = "2024-12-02"


def make_state(start=DAY, end=DAY):
    Division.objects.create(id="ocd-division/country:us", name="USA")
    j = Jurisdiction.objects.create(id="jid", division_id="ocd-division/country:us")
    j.legislative_sessions.create(name="S", identifier="S", start_date=start, end_date=end)
    return Organization.objects.create(name="upper", classification="upper", jurisdiction=j)


def import_vote(voter_name, day=DAY):
    bill = ScrapeBill("SCR 1", "S", "A resolution", chamber="upper")
    ve = ScrapeVoteEvent(
        legislative_session="S", motion_text="Adopt", identifier="RC1", start_date=day,
        classification="passage", result="pass", bill="SCR 1", bill_chamber="upper", chamber="upper",
    )
    ve.yes(voter_name)
    bi = BillImporter("jid")
    bi.import_data([bill.as_dict()])
    VoteEventImporter("jid", bi).import_data([ve.as_dict()])
    return VoteEvent.objects.get().votes.get().voter


@pytest.mark.django_db
def test_senator_seated_on_a_one_day_sessions_only_day_is_matched():
    senate = make_state()
    new = Person.objects.create(name="Chris Cabaldon", family_name="Cabaldon", current_role=CURRENT)
    new.memberships.create(organization=senate, start_date=DAY)
    assert import_vote("Cabaldon") == new


@pytest.mark.django_db
def test_senator_who_moved_chambers_that_day_is_matched():
    # an earlier seat ended the day before (2024-12-01), the Senate seat starts on the session's only day
    senate = make_state()
    lower = Organization.objects.create(name="lower", classification="lower", jurisdiction_id="jid")
    moved = Person.objects.create(name="Megan Dahle", family_name="Dahle", current_role=CURRENT)
    moved.memberships.create(organization=lower, start_date="2019-11-12", end_date="2024-12-01")
    moved.memberships.create(organization=senate, start_date=DAY)
    assert import_vote("Dahle") == moved


@pytest.mark.django_db
def test_member_seated_the_day_after_the_session_ended_is_still_not_matched():
    senate = make_state()
    later = Person.objects.create(name="Lee Later", family_name="Later", current_role=CURRENT)
    later.memberships.create(organization=senate, start_date="2024-12-03")
    assert import_vote("Later") is None


@pytest.mark.django_db
def test_a_surname_shared_with_a_last_day_member_still_finds_the_sitting_member_on_an_earlier_day():
    # the new rule adds the last-day member to the candidates; the vote's own date (OPEN-767) takes him out again
    senate = make_state(start="2024-01-01", end=DAY)
    sitting = Person.objects.create(name="Ann Smith", family_name="Smith", current_role=CURRENT)
    sitting.memberships.create(organization=senate, start_date="2020-01-01")
    late = Person.objects.create(name="Bob Smith", family_name="Smith", current_role=CURRENT)
    late.memberships.create(organization=senate, start_date=DAY)
    assert import_vote("Smith", day="2024-06-01") == sitting
