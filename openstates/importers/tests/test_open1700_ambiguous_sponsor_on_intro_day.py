"""OPEN-1700: a bare-surname sponsor that fits several members of the session (none the one holding office now) is
settled by who held a matching seat on the day the bill was introduced (its first dated action), by OPEN-767's rule.

Real shape (production replica, 2026-12-14): South Carolina's 126th (2025-01-14 to 2025-05-08). Bobby Cox (House 21,
to 2026-01-24) and Brandon Cox (House 92, from 2022, to 2026-11-08) both overlap it; neither holds office now, so
"Cox" (566 rows) went unresolved.
"""
import pytest
from openstates.scrape import Bill as ScrapeBill
from openstates.importers import BillImporter
from openstates.importers.bills import first_action_day
from openstates.data.models import Jurisdiction, Person, Organization, Division, Bill

CURRENT = {"title": "Representative", "district": "1"}


@pytest.fixture
def sc():
    Division.objects.create(id="ocd-division/country:us", name="USA")
    j = Jurisdiction.objects.create(id="jid", division_id="ocd-division/country:us")
    j.legislative_sessions.create(name="126th", identifier="126", start_date="2025-01-14", end_date="2025-05-08")
    Organization.objects.create(name="Senate", classification="upper", jurisdiction=j)
    return Organization.objects.create(name="House", classification="lower", jurisdiction=j)


@pytest.fixture
def coxes(sc):
    bobby = Person.objects.create(name="Bobby Cox", family_name="Cox")
    bobby.memberships.create(organization=sc, start_date="2018-11-12", end_date="2026-01-24")
    brandon = Person.objects.create(name="Brandon Cox", family_name="Cox")
    brandon.memberships.create(organization=sc, start_date="2022-11-14", end_date="2026-11-08")
    return bobby, brandon


def import_bill(sponsor, *action_dates):
    bill = ScrapeBill("H 1", "126", "A bill", chamber="lower")
    for d in action_dates:
        bill.add_action("Introduced", d, chamber="lower")
    bill.add_sponsorship(sponsor, "primary", "person", True)
    BillImporter("jid").import_data([bill.as_dict()])
    return Bill.objects.get().sponsorships.get().person


@pytest.mark.django_db
def test_a_surname_two_retired_members_share_resolves_by_the_introduction_day(coxes):
    bobby, brandon = coxes
    # in the session, but after Bobby left: only Brandon held a seat
    assert import_bill("Cox", "2026-02-03") == brandon


@pytest.mark.django_db
def test_both_in_office_on_the_introduction_day_stays_blank(coxes):
    assert import_bill("Cox", "2025-03-04") is None


@pytest.mark.django_db
def test_the_first_dated_action_decides_not_a_later_one(coxes):
    bobby, brandon = coxes
    assert import_bill("Cox", "2026-02-03", "2025-03-04", "2026-03-01") is None


@pytest.mark.django_db
def test_a_member_in_the_window_who_started_late_is_picked_by_the_day(sc):
    # a Taylor-like pair where one member's seat covers only the later part of the session window
    early = Person.objects.create(name="Al Tay", family_name="Tay")
    early.memberships.create(organization=sc, start_date="2010-01-01", end_date="2025-02-01")
    late = Person.objects.create(name="Bo Tay", family_name="Tay")
    late.memberships.create(organization=sc, start_date="2025-03-01", end_date="2026-12-31")

    assert import_bill("Tay", "2025-01-20") == early


@pytest.mark.django_db
def test_nobody_seated_that_day_stays_blank(sc):
    for first in ("Al", "Bo"):
        p = Person.objects.create(name=f"{first} Ono", family_name="Ono")
        p.memberships.create(organization=sc, start_date="2010-01-01", end_date="2024-12-31")
        p.memberships.create(organization=sc, start_date="2025-04-01", end_date="2026-12-31")

    assert import_bill("Ono", "2025-02-01") is None


@pytest.mark.django_db
def test_a_name_that_resolves_today_is_not_changed(sc):
    # the current member is the session's answer even though the retired one sat on the introduction day
    old = Person.objects.create(name="Jermaine Doe", family_name="Doe")
    old.memberships.create(organization=sc, start_date="2010-01-01", end_date="2025-03-01")
    now = Person.objects.create(name="Jeff Doe", family_name="Doe", current_role=CURRENT)
    now.memberships.create(organization=sc, start_date="2020-01-01")

    assert import_bill("Doe", "2025-01-20") == now


@pytest.mark.django_db
def test_a_bill_with_no_dated_action_stays_blank(coxes):
    assert import_bill("Cox") is None
    Bill.objects.all().delete()
    assert import_bill("Cox", "2026") is None


@pytest.mark.django_db
def test_a_bill_introduced_before_the_session_keeps_open_809s_rule(sc):
    # carried over (first action before the session): only Ann sat on 2025-01-02, but the day match is not applied to a
    # name the session match left ambiguous, as in OPEN-809's own "several session members" test
    ann = Person.objects.create(name="Ann Fox", family_name="Fox")
    ann.memberships.create(organization=sc, start_date="2010-01-01", end_date="2025-02-01")
    bea = Person.objects.create(name="Bea Fox", family_name="Fox")
    bea.memberships.create(organization=sc, start_date="2025-01-10", end_date="2026-12-31")

    assert import_bill("Fox", "2025-01-02") is None


def test_first_action_day_is_the_earliest_real_full_date():
    actions = [{"date": "2025-12-01"}, {"date": "2025-01-17T09:00:00"}, {"date": "2025"}, {"date": "2025-02-30"}, {}]
    assert first_action_day(actions) == "2025-01-17"
    assert first_action_day([{"date": "2025"}]) == ""
    assert first_action_day([]) == ""
