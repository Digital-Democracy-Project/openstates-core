"""OPEN-998: a printed voter name no seated person matches exactly is matched on its folded spelling (case, accents,
hyphens and dashes read as spaces), then on its first and last word when it has an extra middle word; never when more
than one person fits, and never for a name the exact lookup already matches.

Real shapes (Kansas, 2026-04-10 votes; Ohio, 2025-06-11): the vote page prints "Faust Goudeau" and "Sawyer Clayton" for
members the people data holds as "Oletha Faust-Goudeau" and "Stephanie Sawyer-Clayton", and "Beryl Brown Piccolantonio"
for "Beryl Piccolantonio". Not covered, by design: "Brownlee Paige" for Wanda Paige, whose only other name is the
glued "BrownleePaige" (an other name "Brownlee Paige" in the people data is the fix; see the last test).
"""
import pytest
from openstates.data.models import Division, Jurisdiction, Organization, Person, VoteEvent
from openstates.importers import BillImporter, VoteEventImporter
from openstates.importers.base import _fold_name
from openstates.scrape import Bill as ScrapeBill, VoteEvent as ScrapeVoteEvent

CURRENT = {"title": "Senator", "district": "1"}


@pytest.fixture
def senate():
    Division.objects.create(id="ocd-division/country:us", name="USA")
    j = Jurisdiction.objects.create(id="jid", division_id="ocd-division/country:us")
    j.legislative_sessions.create(name="S", identifier="S", start_date="2025-01-13", end_date="2026-05-01")
    return Organization.objects.create(name="Senate", classification="upper", jurisdiction=j)


def member(org, name, given_name="", family_name="", other_name=None, end_date="", current_role=CURRENT, start_date="2025-01-01"):
    person = Person.objects.create(
        name=name, given_name=given_name, family_name=family_name, current_role=current_role
    )
    person.memberships.create(organization=org, start_date=start_date, end_date=end_date)
    if other_name:
        person.other_names.create(name=other_name)
    return person


def vote(*names, chamber="upper", date="2026-04-10"):
    """One roll call, all yes: {printed name: voter}."""
    bill = ScrapeBill("SB 1", "S", "A bill", chamber=chamber)
    ve = ScrapeVoteEvent(
        legislative_session="S",
        motion_text="Pass",
        identifier="RC",
        start_date=date,
        classification="passage",
        result="pass",
        bill="SB 1",
        bill_chamber=chamber,
        chamber=chamber,
    )
    for name in names:
        ve.yes(name)
    bi = BillImporter("jid")
    bi.import_data([bill.as_dict()])
    VoteEventImporter("jid", bi).import_data([ve.as_dict()])
    return {pv.voter_name: pv.voter for pv in VoteEvent.objects.get(identifier="RC").votes.all()}


@pytest.mark.parametrize(
    "printed,expected",
    [
        ("Faust-Goudeau", "faust goudeau"),
        ("Faust Goudeau", "faust goudeau"),
        ("FAUST  GOUDEAU ", "faust goudeau"),
        ("Faust–Goudeau", "faust goudeau"),  # en dash
        ("José García", "jose garcia"),
        ("Jose Garcia", "jose garcia"),
        ("Peña", "pena"),
        ("O'Brien", "o'brien"),  # an apostrophe is part of the name
    ],
)
def test_the_fold(printed, expected):
    assert _fold_name(printed) == expected


# ── rule 1: hyphen, accent, case ──────────────────────────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_a_printed_space_matches_a_stored_hyphen(senate):
    oletha = member(senate, "Oletha Faust-Goudeau", "Oletha", "Faust-Goudeau")
    stephanie = member(senate, "Stephanie Sawyer-Clayton", "Stephanie", "Sawyer-Clayton")

    voters = vote("Faust Goudeau", "Sawyer Clayton")

    assert voters == {"Faust Goudeau": oletha, "Sawyer Clayton": stephanie}


@pytest.mark.django_db
def test_a_glued_other_name_is_not_split_and_a_spaced_one_matches(senate):
    # real: Wanda Paige's only other name is "BrownleePaige", so the printed "Brownlee Paige" is not hers by any
    # rule here; adding the spaced other name in the people data is what settles it
    wanda = member(senate, "Wanda Paige", "Wanda", "Paige", other_name="BrownleePaige")
    assert vote("Brownlee Paige") == {"Brownlee Paige": None}

    VoteEvent.objects.all().delete()
    wanda.other_names.create(name="Brownlee-Paige")
    assert vote("Brownlee Paige") == {"Brownlee Paige": wanda}


@pytest.mark.django_db
def test_a_printed_hyphen_matches_a_stored_space(senate):
    oletha = member(senate, "Oletha Faust Goudeau", "Oletha", "Faust Goudeau")

    assert vote("Faust-Goudeau") == {"Faust-Goudeau": oletha}


@pytest.mark.django_db
def test_accents_and_case_are_folded(senate):
    jose = member(senate, "José García", "José", "García")
    anna = member(senate, "Anna Peña", "Anna", "Peña", other_name="Peña, A.")

    assert vote("Jose Garcia", "ANNA PENA") == {"Jose Garcia": jose, "ANNA PENA": anna}


@pytest.mark.django_db
def test_two_people_the_fold_cannot_tell_apart_stay_unmatched(senate):
    # "Ann Lee-Park" and "Ann Lee Park" are two people. An en dash is neither exactly: it fits both, so no guess.
    member(senate, "Ann Lee-Park", "Ann", "Lee-Park")
    member(senate, "Ann Lee Park", "Ann", "Lee Park")

    assert vote("Ann Lee–Park") == {"Ann Lee–Park": None}


@pytest.mark.django_db
def test_an_exact_spelling_is_never_replaced_by_the_fold(senate):
    # the exact lookup finds each of them first, so neither spelling is read as the other
    hyphen = member(senate, "Ann Lee-Park", "Ann", "Lee-Park")
    space = member(senate, "Ann Lee Park", "Ann", "Lee Park")

    assert vote("Ann Lee-Park", "Ann Lee Park") == {"Ann Lee-Park": hyphen, "Ann Lee Park": space}


@pytest.mark.django_db
def test_the_fold_does_not_match_a_different_name(senate):
    member(senate, "Oletha Faust-Goudeau", "Oletha", "Faust-Goudeau")

    assert vote("Faust Gordon") == {"Faust Gordon": None}


@pytest.mark.django_db
def test_the_fold_only_looks_at_the_chamber_and_seats_the_exact_lookup_does(senate):
    house = Organization.objects.create(name="House", classification="lower", jurisdiction=senate.jurisdiction)
    member(house, "Oletha Faust-Goudeau", "Oletha", "Faust-Goudeau")  # a House member: not in the Senate vote
    member(senate, "Mary Retired-Name", "Mary", "Retired-Name", end_date="2024-12-31")  # left before the session

    assert vote("Faust Goudeau", "Retired Name") == {"Faust Goudeau": None, "Retired Name": None}


# ── rule 2: an extra middle word ──────────────────────────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_an_extra_middle_word_matches_the_one_person_with_that_first_and_last_word(senate):
    beryl = member(senate, "Beryl Piccolantonio", "Beryl", "Piccolantonio")

    assert vote("Beryl Brown Piccolantonio") == {"Beryl Brown Piccolantonio": beryl}


@pytest.mark.django_db
def test_an_extra_middle_word_that_fits_two_people_stays_unmatched(senate):
    member(senate, "Beryl Piccolantonio", "Beryl", "Piccolantonio")
    member(senate, "Beryl R. Piccolantonio", "Beryl", "Piccolantonio")

    assert vote("Beryl Brown Piccolantonio") == {"Beryl Brown Piccolantonio": None}


@pytest.mark.django_db
def test_two_words_are_never_read_as_a_middle_word_match(senate):
    # the person's given and family names are Beryl and Piccolantonio, but she is listed as "B. Piccolantonio"
    member(senate, "B. Piccolantonio", "Beryl", "Piccolantonio")

    assert vote("Beryl Piccolantonio") == {"Beryl Piccolantonio": None}


@pytest.mark.django_db
def test_the_middle_word_fallback_does_not_run_when_the_fold_matches(senate):
    # three printed words that the fold matches exactly are the fold's match, not a first-and-last-word guess
    spaced = member(senate, "Mary Ann Smith", "Mary Ann", "Smith")
    member(senate, "Mary Jones", "Mary", "Smith")  # also first word Mary, last word Smith

    assert vote("Mary-Ann Smith") == {"Mary-Ann Smith": spaced}


@pytest.mark.django_db
def test_a_middle_word_for_a_person_not_seated_stays_unmatched(senate):
    member(senate, "Beryl Piccolantonio", "Beryl", "Piccolantonio", end_date="2024-12-31")

    assert vote("Beryl Brown Piccolantonio") == {"Beryl Brown Piccolantonio": None}


# ── nothing that matched before changes ───────────────────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_names_the_exact_lookup_matches_keep_their_person(senate):
    smith = member(senate, "Jane Smith", "Jane", "Smith")
    other = member(senate, "Paul Garcia", "Paul", "Garcia", other_name="P. Garcia")
    member(senate, "Paula Garcia-Smith", "Paula", "Garcia-Smith")  # a folded neighbour must not take them

    assert vote("Jane Smith", "Smith", "P. Garcia", "paul garcia") == {
        "Jane Smith": smith,
        "Smith": smith,
        "P. Garcia": other,
        "paul garcia": other,
    }


@pytest.mark.django_db
def test_the_fold_in_any_seat_window_outranks_the_middle_word_rule_in_the_first(senate):
    # a vote dated before the session began also looks at people who held the seat that day. The printed
    # "Beryl Brown-Piccolantonio" folds to the full name of the member who left before the session (the fold's one
    # match); the sitting Beryl Piccolantonio fits only the weaker first-and-last-word rule. The fold wins.
    member(senate, "Beryl Piccolantonio", "Beryl", "Piccolantonio")
    earlier = member(
        senate, "Beryl Brown Piccolantonio", "Beryl", "Brown Piccolantonio", start_date="2023-01-01", end_date="2024-12-31"
    )

    voters = vote("Beryl Brown-Piccolantonio", date="2024-11-01")

    assert voters == {"Beryl Brown-Piccolantonio": earlier}
