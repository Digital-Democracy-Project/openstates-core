"""BROKER-539 step 2: `os-text-extract fill-bill-stage <state>` stores the four stage columns for one state.

Eight small bills in Alaska (one per outcome, incl. a Failed and a Vetoed with `stopped_in`) and one in Alabama that
must stay untouched. The expected stages are written by hand from the broker's rule, not read back from the fill.
The point of the command is what it does NOT do: `updated_at` stays (it is `auto_now`; `save()` would bump it), no
signal fires, nothing but the four columns of the named state's bills changes.
"""

import collections
from unittest import mock

import pytest
from click.testing import CliRunner
from django.db import connection
from django.db.models.signals import post_save, pre_save
from django.utils import timezone

from openstates.cli import text_extract
from openstates.cli.text_extract import _stage_columns_present, fill_bill_stage, main
from openstates.data.models import Bill, BillAction, Division, Jurisdiction, Organization

AK = "ocd-jurisdiction/country:us/state:ak/government"
AL = "ocd-jurisdiction/country:us/state:al/government"
STAGE_FIELDS = ("stage", "stage_number", "stage_group", "stopped_in")

# (identifier, [(classification, chamber, description)], (stage, number, group, stopped_in))
BILLS = [
    ("HB 1", [], ("Introduced", 1, "introduced", None)),
    ("HB 2", [(["introduction"], "lower", "Read the first time")], ("Introduced", 1, "introduced", None)),
    ("HB 3", [(["referral-committee"], "lower", "Referred to Judiciary")], ("In committee", 2, "committee", None)),
    ("HB 4", [(["passage"], "lower", "Passed the House")], ("Passed one chamber", 3, "passed_one", None)),
    (
        "HB 5",
        [(["passage"], "lower", "Passed the House"), (["passage"], "upper", "Passed the Senate")],
        ("Passed both chambers", 4, "passed_both", None),
    ),
    (
        "HB 6",
        [(["passage"], "lower", "Passed the House"), (["executive-signature"], "executive", "Signed by Governor")],
        ("Signed into law", 6, "law", None),
    ),
    (
        "HB 7",
        [(["referral-committee"], "upper", "Referred to Finance"), (["failure"], "upper", "Failed in the Senate")],
        ("Failed", None, "failed", "upper"),
    ),
    (
        "HB 8",
        [(["passage"], "lower", "Passed the House"), (["executive-veto"], "upper", "Vetoed by Governor")],
        ("Vetoed", None, "failed", "executive"),
    ),
]


def _org(jur, chamber):
    return Organization.objects.get_or_create(jurisdiction=jur, name=chamber, classification=chamber)[0]


def _state(jid, name, bills):
    Division.objects.get_or_create(id="ocd-division/country:us", defaults={"name": "USA"})
    jur, _ = Jurisdiction.objects.get_or_create(
        id=jid, defaults={"division_id": "ocd-division/country:us", "name": name}
    )
    session = jur.legislative_sessions.create(identifier="2026", name="2026")
    for identifier, actions, _ in bills:
        bill = Bill.objects.create(
            identifier=identifier, title="t " + identifier, legislative_session=session, from_organization=_org(jur, "lower")
        )
        for n, (cls, chamber, desc) in enumerate(actions):
            BillAction.objects.create(
                bill=bill, organization=_org(jur, chamber), description=desc, date=f"2026-02-{n + 1:02d}", classification=cls, order=n
            )
    return jur


@pytest.fixture
def ak():
    _state(AL, "Alabama", [("HB 99", [(["passage"], "lower", "Passed the House")], None)])
    _state(AK, "Alaska", BILLS)
    # an old stamp, so a bump on write shows (auto_now would move it to now)
    Bill.objects.update(updated_at=timezone.now() - timezone.timedelta(days=30))


def _run(*args):
    return CliRunner().invoke(fill_bill_stage, list(args))


def _stamps():
    return {b.pk: b.updated_at for b in Bill.objects.all()}


def _others():
    """Every column of every bill except the four, to prove nothing else is written."""
    skip = set(STAGE_FIELDS)
    return {
        b.pk: {f.name: getattr(b, f.attname) for f in Bill._meta.concrete_fields if f.name not in skip}
        for b in Bill.objects.all()
    }


def _ak(identifier):
    return Bill.objects.get(legislative_session__jurisdiction_id=AK, identifier=identifier)


@pytest.mark.django_db
def test_dry_run_writes_nothing_and_prints_counts_and_samples(ak):
    stamps, others = _stamps(), _others()
    result = _run("ak")
    assert result.exit_code == 0, result.output
    assert Bill.objects.filter(stage__isnull=False).count() == 0
    assert (_stamps(), _others()) == (stamps, others)
    out = result.output
    assert "[DRY RUN] bills=8 would_change=8 already_equal=0" in out
    for stage, n in {
        "Introduced": 2, "In committee": 1, "Passed one chamber": 1, "Passed both chambers": 1,
        "Signed into law": 1, "Failed": 1, "Vetoed": 1,
    }.items():
        assert f"stage {stage}: {n}   sample ids: " in out
    assert "stopped_in upper: 1" in out and "stopped_in executive: 1" in out
    # ids only, five at most per stage, and only the named state's bills
    assert str(_ak("HB 7").pk) in out and "HB 99" not in out
    assert "after: not run (dry run)" in out


@pytest.mark.django_db
def test_commit_sets_the_four_columns_and_leaves_updated_at_and_everything_else(ak):
    stamps, others = _stamps(), _others()
    result = _run("ak", "--commit")
    assert result.exit_code == 0, result.output
    for identifier, _, expected in BILLS:
        b = _ak(identifier)
        assert (b.stage, b.stage_number, b.stage_group, b.stopped_in) == expected, identifier
    assert _stamps() == stamps  # updated_at UNCHANGED, every bill
    assert _others() == others  # no other column of any bill
    al = Bill.objects.get(identifier="HB 99")
    assert (al.stage, al.stage_number, al.stage_group, al.stopped_in) == (None, None, None, None)
    assert "[COMMITTED] bills=8 would_change=8" in result.output and "after: 0 bills still differ" in result.output


@pytest.mark.django_db
def test_a_save_would_have_bumped_updated_at(ak):
    # the control for the test above: the stamp is capable of moving, so "unchanged" means something
    before = _ak("HB 1").updated_at
    b = _ak("HB 1")
    b.stage = "Introduced"
    b.save()
    assert _ak("HB 1").updated_at > before


@pytest.mark.django_db
def test_no_signal_and_no_trigger_and_no_other_table(ak):
    seen = []
    pre = lambda **kw: seen.append("pre_save")  # noqa: E731
    post = lambda **kw: seen.append("post_save")  # noqa: E731
    post_save.connect(post, weak=False)
    pre_save.connect(pre, weak=False)
    counts = {m: m.objects.count() for m in (BillAction, Organization, Jurisdiction)}
    try:
        assert _run("ak", "--commit").exit_code == 0
    finally:
        post_save.disconnect(post)
        pre_save.disconnect(pre)
    assert seen == []
    assert {m: m.objects.count() for m in counts} == counts
    # a database trigger on the bill table would also fire on a queryset update (internal FK triggers excepted)
    with connection.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM pg_trigger WHERE tgrelid = 'opencivicdata_bill'::regclass AND NOT tgisinternal"
        )
        assert cur.fetchone()[0] == 0


@pytest.mark.django_db
def test_second_run_changes_nothing(ak):
    assert _run("ak", "--commit").exit_code == 0
    after_first, stamps = _others(), _stamps()
    result = _run("ak", "--commit", "--expect", "0")
    assert result.exit_code == 0, result.output
    assert "would_change=0 already_equal=8" in result.output and "after: 0 bills still differ" in result.output
    assert (_others(), _stamps()) == (after_first, stamps)


@pytest.mark.django_db
def test_expect_mismatch_refuses_and_writes_nothing(ak):
    result = _run("ak", "--commit", "--expect", "7")
    assert result.exit_code != 0
    assert "8 bills would change, not the expected 7; nothing written" in result.output
    assert Bill.objects.filter(stage__isnull=False).count() == 0
    assert _run("ak", "--commit", "--expect", "8").exit_code == 0


@pytest.mark.django_db
def test_a_state_is_required_and_all_is_refused(ak):
    assert _run("--commit").exit_code != 0
    for bad in ("all", "ALL"):
        result = _run(bad, "--commit")
        assert result.exit_code != 0 and "one state per run" in result.output
    assert Bill.objects.filter(stage__isnull=False).count() == 0


@pytest.mark.django_db
def test_refuses_when_the_migration_is_absent(ak):
    assert _stage_columns_present()  # the test database has migration 0053
    real = connection.introspection.get_table_description

    def without_stage(cursor, table):
        return [c for c in real(cursor, table) if c.name not in STAGE_FIELDS]

    with mock.patch.object(connection.introspection, "get_table_description", without_stage):
        assert not _stage_columns_present()
        for args in (["ak"], ["ak", "--commit"]):
            result = _run(*args)
            assert result.exit_code != 0
            assert "apply migration 0053_bill_stage first; nothing written" in result.output
    assert Bill.objects.filter(stage__isnull=False).count() == 0


@pytest.mark.django_db
def test_without_commit_nothing_is_written_even_with_expect(ak):
    assert _run("ak", "--expect", "8").exit_code == 0
    assert Bill.objects.filter(stage__isnull=False).count() == 0


@pytest.mark.django_db
def test_batches_cover_every_bill(ak):
    result = _run("ak", "--commit", "--batch-size", "3")
    assert result.exit_code == 0, result.output
    got = collections.Counter(Bill.objects.filter(legislative_session__jurisdiction_id=AK).values_list("stage", flat=True))
    assert got["Introduced"] == 2 and sum(got.values()) == 8 and None not in got


@pytest.mark.django_db
def test_fill_agrees_with_update_bill_fields(ak):
    # one rule: what the importer stores on a bill is what the fill stores
    from openstates.importers.computed_fields import update_bill_fields

    assert _run("ak", "--commit").exit_code == 0
    for identifier, _, expected in BILLS:
        b = _ak(identifier)
        stored = tuple(getattr(b, f) for f in STAGE_FIELDS)
        Bill.objects.filter(pk=b.pk).update(stage=None, stage_number=None, stage_group=None, stopped_in=None)
        b = Bill.objects.get(pk=b.pk)
        update_bill_fields(b)
        assert tuple(getattr(Bill.objects.get(pk=b.pk), f) for f in STAGE_FIELDS) == stored == expected


def test_it_is_registered_on_the_os_text_extract_group():
    result = CliRunner().invoke(main, ["fill-bill-stage", "--help"])
    assert result.exit_code == 0 and "--expect" in result.output and "--batch-size" in result.output


@pytest.mark.django_db
def test_a_plan_that_changed_since_the_dry_run_rolls_back_even_with_the_same_count(ak):
    # still 8 bills to change, but HB 1 now computes Failed: an action lands between the first read and the locked re-read
    real = text_extract._stage_fill_plan
    calls = []

    def plan(bills, batch_size):
        calls.append(1)
        if len(calls) == 2:
            org = _org(Jurisdiction.objects.get(id=AK), "upper")
            BillAction.objects.create(
                bill=_ak("HB 1"), organization=org, description="Failed", date="2026-03-01", classification=["failure"], order=0
            )
        return real(bills, batch_size)

    with mock.patch.object(text_extract, "_stage_fill_plan", plan):
        result = _run("ak", "--commit", "--expect", "8")
    assert result.exit_code != 0 and "rolled back, nothing written" in result.output
    assert Bill.objects.filter(stage__isnull=False).count() == 0
