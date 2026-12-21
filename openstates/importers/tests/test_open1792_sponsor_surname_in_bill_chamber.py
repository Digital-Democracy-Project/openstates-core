"""OPEN-1792: a bare-surname sponsor that fits members of BOTH chambers is looked up again among the members of the bill's
own chamber, and taken only if that finds exactly one person. Only for a state whose ETL module declares
`SPONSOR_SAME_CHAMBER_TIEBREAK = True` (North Carolina; every other state keeps the plain session lookup, so a cross-chamber
sponsor with a shared surname stays blank instead of being taken for the bill's own chamber's member).

Real shape (production replica, 2026-12-21): North Carolina 2025 prints only the surname ("Smith"); 710 sponsorships stayed
without a person: SB Smith 324 (one senator, three representatives), HB Johnson 180 (one representative Jake, one senator
Todd), SB Johnson 93, SB Jones 75, SB Jackson 34, a few resolutions.
"""
import pytest
from openstates.scrape import Bill as ScrapeBill
from openstates.importers import BillImporter
from openstates.data.models import Jurisdiction, Person, Organization, Division, Bill

JID = "ocd-jurisdiction/country:us/state:nc/government"  # North Carolina: the one state that opts in
CURRENT = {"title": "Representative", "district": "1"}


def world(jid):
    Division.objects.create(id="ocd-division/country:us", name="USA")
    j = Jurisdiction.objects.create(id=jid, division_id="ocd-division/country:us")
    j.legislative_sessions.create(name="2025", identifier="2025", start_date="2025-01-15", end_date="2026-12-31")
    upper = Organization.objects.create(name="Senate", classification="upper", jurisdiction=j)
    lower = Organization.objects.create(name="House", classification="lower", jurisdiction=j)
    return upper, lower


@pytest.fixture
def nc():
    return world(JID)


def member(org, name, current=True):
    p = Person.objects.create(
        name=name, family_name=name.split()[-1], current_role=CURRENT if current else None
    )
    p.memberships.create(organization=org, start_date="2025-01-15")
    return p


def import_bill(chamber, sponsor, identifier="1", session="2025", jid=JID):
    bill = ScrapeBill(f"{'S' if chamber == 'upper' else 'H'} {identifier}", session, "A bill", chamber=chamber)
    bill.add_sponsorship(sponsor, "primary", "person", True)
    BillImporter(jid).import_data([bill.as_dict()])
    return Bill.objects.get(identifier=bill.identifier).sponsorships.get().person


@pytest.fixture
def smiths(nc):
    upper, lower = nc
    return {
        "kandie": member(upper, "Kandie Smith"),
        "carson": member(lower, "Carson Smith"),
        "charles": member(lower, "Charles Smith"),
        "patricia": member(lower, "Patricia Smith"),
    }


@pytest.mark.django_db
def test_a_senate_bill_surname_shared_with_house_members_is_the_senator(smiths):
    assert import_bill("upper", "Smith") == smiths["kandie"]


@pytest.mark.django_db
def test_a_house_bill_surname_shared_by_several_representatives_stays_blank(smiths):
    assert import_bill("lower", "Smith") is None


@pytest.mark.django_db
def test_a_house_bill_surname_with_one_representative_is_that_representative(nc):
    upper, lower = nc
    jake = member(lower, "Jake Johnson")
    member(upper, "Todd Johnson")
    assert import_bill("lower", "Johnson") == jake


@pytest.mark.django_db
def test_the_chamber_lookup_never_overrides_a_name_that_already_resolves(nc):
    # one Lee in the House, none in the Senate: the plain lookup resolves it on a Senate bill (a cross-chamber sponsor)
    upper, lower = nc
    lee = member(lower, "Ann Lee")
    assert import_bill("upper", "Lee") == lee


@pytest.mark.django_db
def test_a_name_resolved_by_the_current_member_is_not_redecided_by_the_chamber(nc):
    # Doe: a retired senator and the current representative: the plain lookup picks the current one, on a Senate bill too
    upper, lower = nc
    retired = Person.objects.create(name="Ed Doe", family_name="Doe")
    retired.memberships.create(organization=upper, start_date="2025-01-15", end_date="2025-06-30")
    now = member(lower, "Flo Doe")
    assert import_bill("upper", "Doe") == now


@pytest.mark.django_db
def test_a_cross_chamber_sponsor_with_a_unique_surname_still_resolves(nc):
    upper, lower = nc
    member(upper, "Kandie Smith")
    member(lower, "Carson Smith")
    rep = member(lower, "Zed Quill")
    member(upper, "Pat Quillen")
    assert import_bill("upper", "Quill") == rep


@pytest.mark.django_db
def test_two_senators_with_the_surname_on_a_senate_bill_stay_blank(nc):
    upper, lower = nc
    member(upper, "Dana Jones")
    member(upper, "Dee Jones")
    member(lower, "Abe Jones")
    assert import_bill("upper", "Jones") is None


@pytest.mark.django_db
def test_a_bill_with_no_chamber_of_its_own_is_left_as_it_was(smiths):
    importer = BillImporter(JID)
    session = importer.get_session("2025")
    assert importer._resolve_sponsor_in_bill_chamber("~{\"name\": \"Smith\"}", session, None) is None


@pytest.mark.django_db
def test_a_pseudo_id_that_already_names_a_chamber_is_left_as_it_was(smiths):
    importer = BillImporter(JID)
    session = importer.get_session("2025")
    upper = Organization.objects.get(classification="upper")
    assert importer._resolve_sponsor_in_bill_chamber('~{"name": "Smith", "chamber": "lower"}', session, upper.id) is None


@pytest.mark.django_db
def test_a_state_with_no_ambiguity_is_unchanged(nc):
    upper, lower = nc
    sen = member(upper, "Sue Park")
    rep = member(lower, "Rob Reed")
    assert import_bill("upper", "Park", "1") == sen
    assert import_bill("upper", "Reed", "2") == rep
    assert import_bill("upper", "Nobody", "3") is None


@pytest.mark.django_db
def test_the_chamber_rule_goes_before_the_day_rule_and_the_day_rule_still_runs_after_it(nc):
    # two same-chamber Foxes and one in the other chamber: the chamber leaves it blank, OPEN-1700's day match still decides
    upper, lower = nc
    gus = Person.objects.create(name="Gus Fox", family_name="Fox")
    gus.memberships.create(organization=upper, start_date="2025-06-01")
    early = Person.objects.create(name="Al Fox", family_name="Fox")
    early.memberships.create(organization=lower, start_date="2010-01-01", end_date="2025-02-01")
    late = Person.objects.create(name="Bo Fox", family_name="Fox")
    late.memberships.create(organization=lower, start_date="2025-03-01", end_date="2026-12-31")
    bill = ScrapeBill("H 9", "2025", "A bill", chamber="lower")
    bill.add_action("Introduced", "2025-01-20", chamber="lower")
    bill.add_sponsorship("Fox", "primary", "person", True)
    BillImporter(JID).import_data([bill.as_dict()])
    assert Bill.objects.get().sponsorships.get().person == early


@pytest.mark.django_db
def test_the_chamber_lookup_is_made_only_for_a_name_the_session_found_ambiguous(smiths, monkeypatch):
    seen = []
    real = BillImporter.resolve_person

    def spy(self, pseudo_id, start=None, end=None, org_classification=None, date=None):
        seen.append(org_classification)
        return real(self, pseudo_id, start, end, org_classification, date)

    monkeypatch.setattr(BillImporter, "resolve_person", spy)
    assert import_bill("upper", "Nobody", "1") is None  # nobody fits: no second lookup
    assert import_bill("upper", "Kandie Smith", "2") == smiths["kandie"]  # a full name resolves: no second lookup
    assert seen == [None, None]
    assert import_bill("upper", "Smith", "3") == smiths["kandie"]  # ambiguous: the plain lookup, then the chamber's
    assert seen[2:] == [None, "upper"]


# ── the opt-in: only a state whose ETL module declares SPONSOR_SAME_CHAMBER_TIEBREAK = True uses the chamber lookup ──────

NOT_OPTED_IN = [
    "ocd-jurisdiction/country:us/state:wi/government",  # a state with an ETL module and no flag
    "ocd-jurisdiction/country:us/state:sc/government",
    "ocd-jurisdiction/country:us/state:ma/government",
    "ocd-jurisdiction/country:us/state:wy/government",
]


def add_smiths(upper, lower):
    return {"kandie": member(upper, "Kandie Smith"), "carson": member(lower, "Carson Smith")}


@pytest.mark.django_db
@pytest.mark.parametrize("jid", NOT_OPTED_IN)
def test_a_state_that_has_not_opted_in_leaves_the_ambiguous_surname_blank_exactly_as_before(jid):
    upper, lower = world(jid)
    add_smiths(upper, lower)
    # a cross-chamber sponsor: the bill's real sponsor may be the House Smith; the chamber lookup would take the senator
    assert import_bill("upper", "Smith", jid=jid) is None
    assert import_bill("lower", "Smith", "2", jid=jid) is None


@pytest.mark.django_db
@pytest.mark.parametrize("jid", NOT_OPTED_IN)
def test_a_state_that_has_not_opted_in_makes_no_chamber_lookup(jid, monkeypatch):
    upper, lower = world(jid)
    add_smiths(upper, lower)
    seen = []
    real = BillImporter.resolve_person

    def spy(self, pseudo_id, start=None, end=None, org_classification=None, date=None):
        seen.append(org_classification)
        return real(self, pseudo_id, start, end, org_classification, date)

    monkeypatch.setattr(BillImporter, "resolve_person", spy)
    import_bill("upper", "Smith", jid=jid)
    assert "upper" not in seen and "lower" not in seen


@pytest.mark.django_db
def test_the_same_fixture_in_north_carolina_resolves_the_senator(nc):
    upper, lower = nc
    people = add_smiths(upper, lower)
    assert import_bill("upper", "Smith") == people["kandie"]
    assert import_bill("lower", "Smith", "2") == people["carson"]


@pytest.mark.django_db
@pytest.mark.parametrize("jid", NOT_OPTED_IN + [JID])
def test_the_standard_cases_are_the_same_in_every_state(jid):
    """Unique surnames, full names, no-match and the current member (the plain lookup) do not depend on the opt-in."""
    upper, lower = world(jid)
    sen = member(upper, "Sue Park")
    rep = member(lower, "Rob Reed")
    lee = member(lower, "Ann Lee")
    assert import_bill("upper", "Park", "1", jid=jid) == sen
    assert import_bill("upper", "Reed", "2", jid=jid) == rep  # cross-chamber, unique surname
    assert import_bill("upper", "Nobody", "3", jid=jid) is None
    assert import_bill("upper", "Ann Lee", "4", jid=jid) == lee
    retired = Person.objects.create(name="Ed Doe", family_name="Doe")
    retired.memberships.create(organization=upper, start_date="2025-01-15", end_date="2025-06-30")
    now = member(lower, "Flo Doe")
    assert import_bill("upper", "Doe", "5", jid=jid) == now


def test_only_north_carolina_declares_the_flag_and_it_is_read_through_the_state_rule_loader():
    from openstates.ddp_states import state_rule, state_values

    assert state_values("SPONSOR_SAME_CHAMBER_TIEBREAK") == {"nc": True}
    assert state_rule("nc", "SPONSOR_SAME_CHAMBER_TIEBREAK") is True
    assert state_rule("wi", "SPONSOR_SAME_CHAMBER_TIEBREAK") is None
    assert BillImporter.__init__  # the importer reads the flag at construction (below)


@pytest.mark.django_db
def test_the_importer_reads_the_flag_of_its_own_state(nc):
    nc_importer = BillImporter(JID)
    other = "ocd-jurisdiction/country:us/state:wi/government"
    Jurisdiction.objects.create(id=other, division_id="ocd-division/country:us")
    assert nc_importer.sponsor_same_chamber_tiebreak is True
    assert BillImporter(other).sponsor_same_chamber_tiebreak is False
