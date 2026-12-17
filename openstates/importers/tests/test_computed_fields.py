import pytest
from openstates.data.models import Jurisdiction, Division, Organization, Bill
from ..computed_fields import update_bill_fields


def create_data():
    Division.objects.create(id="ocd-division/country:us", name="USA")
    j = Jurisdiction.objects.create(id="jid", division_id="ocd-division/country:us")
    org = Organization.objects.create(
        jurisdiction=j, name="House", classification="lower"
    )
    j.legislative_sessions.create(identifier="1899", name="1899")
    session = j.legislative_sessions.create(identifier="1900", name="1900").id

    return session, org


@pytest.mark.django_db
def test_update_bill_basic():
    session, org = create_data()
    b = Bill.objects.create(
        identifier="HB1", title="One", legislative_session_id=session
    )
    # order doesn't matter compared to date
    b.actions.create(
        date="2020-04-20", description="Introduced", order=100, organization=org
    )
    b.actions.create(
        date="2020-04-21",
        description="Passed House",
        order=2,
        organization=org,
        classification=["passage"],
    )
    # two actions on final date, order=4 should win as latest action description
    b.actions.create(
        date="2020-04-22", description="Something Else", order=3, organization=org
    )
    b.actions.create(
        date="2020-04-22", description="Amended in Senate", order=4, organization=org
    )

    update_bill_fields(b)
    assert b.first_action_date == "2020-04-20"
    assert b.latest_action_date == "2020-04-22"
    assert b.latest_passage_date == "2020-04-21"
    assert b.latest_action_description == "Amended in Senate"


@pytest.mark.django_db
def test_update_bill_fields_sets_the_four_stage_columns():
    """BROKER-539: stage, stage_number, stage_group, stopped_in, from the actions and their organizations' chambers."""
    session, house = create_data()
    senate = Organization.objects.create(
        jurisdiction=house.jurisdiction, name="Senate", classification="upper"
    )
    b = Bill.objects.create(
        identifier="HB1",
        title="One",
        legislative_session_id=session,
        from_organization=house,
    )
    assert (b.stage, b.stage_number, b.stage_group, b.stopped_in) == (None, None, None, None)

    b.actions.create(date="2020-04-20", description="Introduced", order=0, organization=house, classification=["introduction"])
    b.actions.create(date="2020-04-21", description="Passed House", order=1, organization=house, classification=["passage"])
    update_bill_fields(b)
    assert (b.stage, b.stage_number, b.stage_group, b.stopped_in) == ("Passed one chamber", 3, "passed_one", None)
    b.refresh_from_db()  # saved, not only set
    assert (b.stage, b.stage_number, b.stage_group, b.stopped_in) == ("Passed one chamber", 3, "passed_one", None)

    # the Senate's floor vote failed: Failed, stopped in the Senate
    b.actions.create(date="2020-05-01", description="Failed", order=2, organization=senate, classification=["failure"])
    update_bill_fields(b)
    b.refresh_from_db()
    assert (b.stage, b.stage_number, b.stage_group, b.stopped_in) == ("Failed", None, "failed", "upper")

    # a later action that moves it past the House's passage clears stopped_in
    b.actions.create(date="2020-05-02", description="Passed Senate", order=3, organization=senate, classification=["passage"])
    update_bill_fields(b)
    b.refresh_from_db()
    assert (b.stage, b.stage_number, b.stage_group, b.stopped_in) == ("Passed both chambers", 4, "passed_both", None)


@pytest.mark.django_db
def test_stage_alone_changing_triggers_the_save():
    """A bill whose dates are already right but whose stage columns are NULL (every existing bill) is still written."""
    session, house = create_data()
    b = Bill.objects.create(identifier="HB2", title="Two", legislative_session_id=session, from_organization=house)
    b.actions.create(date="2020-04-20", description="Introduced", order=0, organization=house, classification=["introduction"])
    update_bill_fields(b)
    b.refresh_from_db()
    Bill.objects.filter(id=b.id).update(stage=None, stage_number=None, stage_group=None)
    b.refresh_from_db()
    update_bill_fields(b)
    b.refresh_from_db()
    assert (b.stage, b.stage_number, b.stage_group) == ("Introduced", 1, "introduced")
