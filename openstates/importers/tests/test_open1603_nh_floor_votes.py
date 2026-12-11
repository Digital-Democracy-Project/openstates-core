"""OPEN-1603: New Hampshire's `classify_action` (openstates/ddp_states/nh.py): a floor vote is `passage` only, not also
`committee-passage-favorable`, so the broker's stage reader (which reads the committee label first) can reach Passed one
chamber.

The actions are real, in stored order, from the Mac replica (2026-12-11, session 2026): HB 1000, with the labels the
scraper's categorizer gives them. The other texts are the distinct floor-vote and committee-report forms of the same
session.
"""

from unittest import mock

import pytest
from click.testing import CliRunner

from openstates.cli.tests.test_open546_relabel import _bill, _labels
from openstates.cli.text_extract import relabel
from openstates.data.models import BillAction, Division, Jurisdiction, Organization
from openstates.ddp_states import state_rule
from openstates.ddp_states.nh import classify_action
from openstates.importers import BillImporter
from openstates.scrape import Bill as ScrapeBill

NH = "ocd-jurisdiction/country:us/state:nh/government"

CP = "committee-passage-favorable"
# (date, chamber, labels as scraped, text)
NH_HB1000 = [
    (
        "2025-11-07",
        "lower",
        ["introduction", "referral-committee"],
        "Introduced 01/07/2026 and referred to Legislative Administration  HJ 1  P. 2",
    ),
    (
        "2026-01-29",
        "lower",
        [CP],
        "Committee Report: Ought to Pass with Amendment # 2026-0228h   01/22/2026 (Vote 11-0; CC)  HC 5  P. 9",
    ),
    ("2026-02-05", "lower", [], "Amendment # 2026-0228h: AA VV 02/05/2026  HJ 3  P. 13"),
    ("2026-02-05", "lower", [CP, "passage"], "Ought to Pass with Amendment 2026-0228h: MA VV 02/05/2026  HJ 3  P. 13"),
    (
        "2026-02-06",
        "upper",
        ["introduction", "referral-committee"],
        "Introduced 02/05/2026 and Referred to Judiciary;  SJ 4",
    ),
    ("2026-02-12", "upper", [CP], "Committee Report: Ought to Pass, 02/19/2026; Vote 5-0; CC; SC 6"),
    (
        "2026-02-19",
        "upper",
        [CP, "passage"],
        "Ought to Pass: MA, VV; OT3rdg; Read a Third Time, and Final Passage in the early session, MA, VV; 02/19/2026;  SJ 4",
    ),
    ("2026-02-25", "lower", [], "Signed by Governor Ayotte 02/24/2026; Chapter 3; eff. 02/24/2026"),
]
# the same, as New Hampshire's rule reads them: the two floor votes are `passage` only
NH_HB1000_RELABELLED = [
    ["introduction", "referral-committee"],
    [CP],
    [],
    ["passage"],
    ["introduction", "referral-committee"],
    [CP],
    ["passage"],
    [],
]


def _rule(description, labels, chamber="upper", date="2026-02-19"):
    return classify_action(description=description, classification=labels, chamber=chamber, date=date)


@pytest.mark.parametrize(
    "description,labels,expected",
    [
        # Senate floor vote, with and without amendments
        (
            "Ought to Pass: MA, VV; OT3rdg; Read a Third Time, and Final Passage in the early session, MA, VV; 02/19/2026;  SJ 4",
            [CP, "passage"],
            ["passage"],
        ),
        ("Ought to Pass with Amendment #2026-1313s, MA, VV; OT3rdg; 04/09/2026;  SJ 8", [CP, "passage"], ["passage"]),
        (
            "Ought to Pass with Amendments #2026-1219s, RC 23Y-1N, by necessary 3/5, MA; OT3rdg; 03/26/2026;  SJ 7",
            [CP, "passage"],
            ["passage"],
        ),
        (
            "Ought to Pass with Amendment on Sections 3; 4; and the Effective Date; MA; VV, 05/07/2026;  SJ 11",
            [CP, "passage"],
            ["passage"],
        ),
        # House floor vote
        ("Ought to Pass: MA VV 03/05/2026  HJ 6  P. 15", [CP, "passage"], ["passage"]),
        ("Ought to Pass with Amendment 2025-3007h: MA VV 01/08/2026  HJ 2  P. 69", [CP, "passage"], ["passage"]),
        # a committee report keeps its committee label (it has no passage)
        ("Committee Report: Ought to Pass, 04/09/2026; Vote 4-0; CC;  SC 13", [CP], [CP]),
        (
            "Committee Report: Ought to Pass with Amendment # 2026-0228h   01/22/2026 (Vote 11-0; CC)  HC 5  P. 9",
            [CP],
            [CP],
        ),
        (
            "Majority Committee Report: Ought to Pass with Amendment # 2026-0190h (NT)  02/13/2026 (Vote 10-8; RC)  HC 10",
            [CP],
            [CP],
        ),
        ("Minority Committee Report: Ought to Pass with Amendment # 2025-3007h", [CP], [CP]),
        # a senator's motion is not a vote
        ("Sen. Lang Moved Ought to Pass; 02/05/2026;  SJ 3", [CP], [CP]),
        ("Pending Motion Ought to Pass; 05/07/2026;  SJ 11", [CP], [CP]),
        # a failed floor vote is unchanged
        ("Inexpedient to Legislate: MF RC 159-182 01/08/2026  HJ 2  P. 67", ["failure"], ["failure"]),
        ("Inexpedient to Legislate, RC 16Y-7N, MA === BILL KILLED ===; 02/05/2026;  SJ 3", ["failure"], ["failure"]),
        (
            "Committee Report: Inexpedient to Legislate, 03/05/2026, Vote 8-0, CC;  SC 8",
            ["committee-failure"],
            ["committee-failure"],
        ),
        # other labels are never touched, nor is their order
        (
            "Ought to Pass: MA VV 03/05/2026  HJ 6  P. 15",
            ["reading-3", CP, "passage", "filing"],
            ["reading-3", "passage", "filing"],
        ),
        (
            "Introduced 01/07/2026 and referred to Legislative Administration  HJ 1  P. 2",
            ["introduction", "referral-committee"],
            ["introduction", "referral-committee"],
        ),
        ("Enrolled VV 02/19/2026  HJ 5  P. 89", [], []),
    ],
)
def test_a_floor_vote_is_passage_without_the_committee_label(description, labels, expected):
    assert _rule(description, labels) == expected


def test_the_rule_returns_a_new_list_and_leaves_its_input_alone():
    labels = [CP, "passage"]
    out = _rule("Ought to Pass: MA VV 03/05/2026  HJ 6  P. 15", labels)
    assert out == ["passage"] and out is not labels and labels == [CP, "passage"]
    only = ["passage"]
    assert _rule("Ought to Pass: MA VV 03/05/2026  HJ 6  P. 15", only) is not only


@pytest.mark.parametrize("date,chamber,labels,description", NH_HB1000)
def test_the_rule_is_stable_on_its_own_output(date, chamber, labels, description):
    once = _rule(description, labels, chamber, date)
    assert _rule(description, once, chamber, date) == once


def test_state_rule_finds_new_hampshire():
    assert state_rule("nh", "classify_action") is classify_action
    # the OPEN-1573 version-name rule is still there
    assert state_rule("nh", "version_note_stage") is not None


def _jurisdiction():
    Division.objects.get_or_create(id="ocd-division/country:us", defaults={"name": "USA"})
    j = Jurisdiction.objects.create(id=NH, name="New Hampshire", division_id="ocd-division/country:us")
    j.legislative_sessions.create(identifier="2026", name="2026", start_date="2026", end_date="2026")
    for classification in ("upper", "lower", "executive"):
        Organization.objects.create(jurisdiction=j, name=classification, classification=classification)


def _scraped(actions):
    bill = ScrapeBill("HB 1000", "2026", "A test bill", chamber="lower")
    for date, chamber, labels, description in actions:
        bill.add_action(description, date, chamber=chamber, classification=list(labels))
    return bill.as_dict()


@pytest.mark.django_db
def test_the_importer_applies_new_hampshires_rule_to_every_action():
    _jurisdiction()

    BillImporter(NH).import_data([_scraped(NH_HB1000)])

    stored = BillAction.objects.filter(bill__identifier="HB 1000").order_by("order")
    assert [list(a.classification) for a in stored] == NH_HB1000_RELABELLED
    assert [a.description for a in stored] == [d for *_, d in NH_HB1000]


@pytest.mark.django_db
def test_relabel_nh_finds_the_stored_floor_votes_and_nothing_else():
    bill = _bill(NH, "New Hampshire", "HB 1000", NH_HB1000)
    before = _labels(bill)

    with mock.patch("openstates.cli.text_extract.init_django"):
        result = CliRunner().invoke(relabel, ["nh", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "[DRY RUN] actions changed=2 unchanged=6" in result.output
    assert "action: committee-passage-favorable, passage -> passage: 2" in result.output
    assert _labels(bill) == before
