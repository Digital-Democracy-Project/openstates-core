"""OPEN-1791: the legislature's sponsorship word -> `primary` / `cosponsor`, for every state, in the bill importer.

Real shapes (production replica, 2026-12-21): California stores `author` (primary true 5,367; primary false 645), `coauthor`
(30,528) and `principal coauthor` (1,173); Indiana `author` (1,295), `sponsor` (397) and `coauthor` (2,751); Colorado and
Nevada `sponsor` (3,543 and 253), all primary true. Every other state already stores `primary` (primary true) and
`cosponsor` (primary false): 526,298 and 898,491 rows, which must come out bit for bit as they went in.
"""
import pytest

from openstates.data.models import Bill, BillSponsorship, Division, Jurisdiction, Organization
from openstates.importers import BillImporter
from openstates.importers.bills import BillImporter as _BI
from openstates.scrape import Bill as ScrapeBill
from openstates.utils.sponsor_words import ORIGINAL_WORDS_KEY, normalize_sponsorship

# EVERY distinct (word, primary) pair stored in the replica across all states -> (classification, primary) expected
REPLICA_PAIRS = {
    ("author", True): ("primary", True),
    ("author", False): ("cosponsor", False),
    ("coauthor", False): ("cosponsor", False),
    ("cosponsor", False): ("cosponsor", False),
    ("primary", True): ("primary", True),
    ("principal coauthor", False): ("cosponsor", False),
    ("sponsor", True): ("primary", True),
}


@pytest.mark.parametrize("pair,expected", sorted(REPLICA_PAIRS.items()))
def test_every_stored_word_and_flag_pair(pair, expected):
    assert normalize_sponsorship(*pair) == expected


@pytest.mark.parametrize("word", ["primary", "cosponsor"])
@pytest.mark.parametrize("flag", [True, False])
def test_the_standard_words_are_never_changed_whatever_the_flag(word, flag):
    assert normalize_sponsorship(word, flag) == (word, flag)


@pytest.mark.parametrize("word", ["coauthor", "co-author", "Co-Author", "principal coauthor", "Principal Co-Author",
                                  "co-sponsor", "co sponsor", " coauthor "])
@pytest.mark.parametrize("flag", [True, False])
def test_a_coauthor_word_is_a_cosponsor_and_not_primary(word, flag):
    assert normalize_sponsorship(word, flag) == ("cosponsor", False)


@pytest.mark.parametrize("word", ["author", "sponsor", "primary sponsor", "Chief Sponsor", "something new"])
def test_any_other_word_follows_the_rows_own_flag(word):
    assert normalize_sponsorship(word, True) == ("primary", True)
    assert normalize_sponsorship(word, False) == ("cosponsor", False)


@pytest.fixture
def jurisdiction():
    Division.objects.create(id="ocd-division/country:us", name="USA")
    j = Jurisdiction.objects.create(id="jid", division_id="ocd-division/country:us")
    j.legislative_sessions.create(name="2026", identifier="2026", start_date="2026-01-01", end_date="2026-12-31")
    Organization.objects.create(name="House", classification="lower", jurisdiction=j)


def scraped(rows, identifier="HB 1"):
    bill = ScrapeBill(identifier, "2026", "A bill", chamber="lower")
    for name, word, primary in rows:
        bill.add_sponsorship(name, word, "person", primary)
    return bill.as_dict()


def stored(identifier="HB 1"):
    bill = Bill.objects.get(identifier=identifier)
    rows = sorted((s.name, s.classification, s.primary) for s in bill.sponsorships.all())
    return rows, bill.extras


CA = [("Member A", "author", True), ("Member B", "author", False), ("Member C", "coauthor", False),
      ("Member D", "principal coauthor", False)]
IN = [("Member A", "author", True), ("Member B", "sponsor", True), ("Member C", "coauthor", False)]
CO_NV = [("Member A", "sponsor", True), ("Member B", "cosponsor", False)]


@pytest.mark.django_db
@pytest.mark.parametrize("rows,expected,changed", [
    (CA, [("Member A", "primary", True), ("Member B", "cosponsor", False), ("Member C", "cosponsor", False),
          ("Member D", "cosponsor", False)],
     [{"name": n, "word": w} for n, w, _ in CA]),
    (IN, [("Member A", "primary", True), ("Member B", "primary", True), ("Member C", "cosponsor", False)],
     [{"name": n, "word": w} for n, w, _ in IN]),
    (CO_NV, [("Member A", "primary", True), ("Member B", "cosponsor", False)], [{"name": "Member A", "word": "sponsor"}]),
])
def test_the_four_states_real_shapes_are_stored_standard_and_the_original_word_is_kept(jurisdiction, rows, expected, changed):
    BillImporter("jid").import_data([scraped(rows)])

    got, extras = stored()
    assert got == expected
    assert extras[ORIGINAL_WORDS_KEY] == changed


@pytest.mark.django_db
def test_a_state_with_standard_words_is_stored_exactly_as_scraped_and_gets_no_extras_key(jurisdiction):
    rows = [("Member A", "primary", True), ("Member B", "cosponsor", False), ("Member C", "cosponsor", False)]
    BillImporter("jid").import_data([scraped(rows)])

    got, extras = stored()
    assert got == sorted(rows)
    assert ORIGINAL_WORDS_KEY not in extras


@pytest.mark.django_db
def test_a_second_read_of_the_same_bill_changes_nothing(jurisdiction):
    BillImporter("jid").import_data([scraped(CA)])
    first = stored()
    ids = sorted(BillSponsorship.objects.values_list("id", flat=True))

    _, what = BillImporter("jid").import_item(scraped(CA))

    assert what == "noop"
    assert stored() == first
    assert sorted(BillSponsorship.objects.values_list("id", flat=True)) == ids  # the rows were not replaced


@pytest.mark.django_db
def test_a_read_after_the_tool_updated_the_rows_does_not_replace_the_sponsorships(jurisdiction):
    """The database tool writes only `classification` (no extras): a later read finds equal rows, and only the bill's
    extras gain the original-words key."""
    BillImporter("jid").import_data([scraped(CA)])
    Bill.objects.update(extras={})
    ids = sorted(BillSponsorship.objects.values_list("id", flat=True))

    BillImporter("jid").import_item(scraped(CA))

    assert sorted(BillSponsorship.objects.values_list("id", flat=True)) == ids
    assert stored()[1][ORIGINAL_WORDS_KEY]


@pytest.mark.django_db
def test_the_original_words_key_is_kept_when_a_read_sends_no_changed_word(jurisdiction):
    assert ORIGINAL_WORDS_KEY in _BI.keep_extras_keys
    BillImporter("jid").import_data([scraped(CA)])
    kept = stored()[1][ORIGINAL_WORDS_KEY]

    BillImporter("jid").import_item(scraped([(n, "cosponsor" if not p else "primary", p) for n, _, p in CA]))

    assert stored()[1][ORIGINAL_WORDS_KEY] == kept
