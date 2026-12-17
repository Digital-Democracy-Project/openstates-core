"""BROKER-539: `openstates/utils/bill_stage.py`, the broker's stage rule lifted into core, plus the six groups and
`stopped_in`.

`bill_stage_cases.json` holds 41 real bills (215 real action lines; WA, UT, FL, NE, ME, NH, KS, MT, NY, CA, VA, MA, NJ, SD,
US), SELECTed from the Mac replica on 2026-12-17 (stored order, the action's own organization classification). Each carries
`broker_entries`: what ddp-broker-py's module returned for it, produced offline with

    git -C ddp-broker-py show origin/main:apps/ddp-broker/fetch/interfaces/OpenStates/bill_stage.py   # @ e70d9737
    broker.stage_entries([StageAction(desc, date, tags, chamber) ...], origin)      # no jurisdiction argument

and `expected`, core's four columns for it, read through by hand (the rule tests below state each outcome on its own).
The parity test fails on any difference in stage, entry KEY, date or text: a changed key would re-announce old stage alerts if
the broker ever imports this copy.
"""
import json
import os

import pytest

from openstates.utils import bill_stage as bs
from openstates.utils.bill_stage import StageAction, bill_stage, stage_entries

CASES = json.load(open(os.path.join(os.path.dirname(__file__), "bill_stage_cases.json")))


def _actions(case):
    return [StageAction(d, dt, tuple(t), ch) for dt, ch, t, d in case["actions"]]


def _ids(cases):
    return [f"{c['state']} {c['bill']}" for c in cases]


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_parity_with_broker_entries_and_keys(case):
    entries = stage_entries(_actions(case), case["origin"])
    assert [[e.stage, e.key, e.date, e.description] for e in entries] == case["broker_entries"]


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_four_columns_for_real_bills(case):
    got = bill_stage(_actions(case), case["origin"])
    assert {
        "stage": got.stage,
        "stage_number": got.number,
        "stage_group": got.group,
        "stopped_in": got.stopped_in,
    } == case["expected"]


def test_the_lifted_vocabulary_and_numbers():
    assert bs._RANK == {
        "Introduced": 1,
        "In committee": 2,
        "Passed one chamber": 3,
        "Passed both chambers": 4,
        "Sent to governor": 5,
        "Signed into law": 6,
    }
    types = dict(bs._TYPE_STAGE)
    assert types["failure"] == types["committee-failure"] == types["veto-override-failure"] == "Failed"
    assert types["executive-veto"] == "Vetoed"


def test_group_lookup_covers_every_stage_once():
    assert bs.STAGE_GROUPS == {
        "Introduced": "introduced",
        "In committee": "committee",
        "Passed one chamber": "passed_one",
        "Passed both chambers": "passed_both",
        "Sent to governor": "passed_both",
        "Signed into law": "law",
        "Vetoed": "failed",
        "Failed": "failed",
    }
    assert set(bs.STAGE_GROUPS) == set(bs._RANK) | bs._SPECIAL


def _a(date, chamber, tags, text="x"):
    return StageAction(text, date, tuple(tags), chamber)


INTRO = _a("2026-01-01", "lower", ["introduction"])
REFER = _a("2026-01-02", "lower", ["referral-committee"])
HOUSE_PASS = _a("2026-02-01", "lower", ["passage"])
SENATE_PASS = _a("2026-03-01", "upper", ["passage"])


def test_floor_failure_takes_the_failing_chamber():
    lower = bill_stage([INTRO, _a("2026-02-01", "lower", ["failure"])], "lower")
    upper = bill_stage([INTRO, HOUSE_PASS, _a("2026-03-01", "upper", ["failure"])], "lower")
    assert (lower.stage, lower.group, lower.number, lower.stopped_in) == ("Failed", "failed", None, "lower")
    assert (upper.stage, upper.stopped_in) == ("Failed", "upper")


def test_committee_failure_takes_the_committees_chamber():
    got = bill_stage([INTRO, REFER, _a("2026-02-01", "upper", ["committee-failure"])], "upper")
    assert (got.stage, got.stopped_in) == ("Failed", "upper")


def test_veto_override_failure_takes_its_chamber():
    acts = [
        INTRO,
        HOUSE_PASS,
        SENATE_PASS,
        _a("2026-03-02", "executive", ["executive-receipt"]),
        _a("2026-03-10", "executive", ["executive-veto"]),
        _a("2026-03-20", "lower", ["veto-override-failure"]),
    ]
    got = bill_stage(acts, "lower")
    assert (got.stage, got.group, got.stopped_in) == ("Failed", "failed", "lower")


def test_veto_is_the_executive_whatever_chamber_the_action_is_stored_under():
    acts = [INTRO, HOUSE_PASS, SENATE_PASS, _a("2026-03-10", "upper", ["executive-veto"])]
    got = bill_stage(acts, "lower")
    assert (got.stage, got.group, got.number, got.stopped_in) == ("Vetoed", "failed", None, "executive")


def test_one_house_legislature_failure_is_the_legislature():
    got = bill_stage([_a("2026-01-01", "legislature", ["introduction"]), _a("2026-02-01", "legislature", ["failure"])], "legislature")
    assert (got.stage, got.stopped_in) == ("Failed", "legislature")


def test_failure_with_no_chamber_is_null():
    got = bill_stage([INTRO, _a("2026-02-01", None, ["failure"])], "lower")
    assert (got.stage, got.stopped_in) == ("Failed", None)


def test_failed_vote_on_a_rule_or_motion_has_no_tag_so_no_change():
    acts = [INTRO, REFER, _a("2026-02-01", "lower", [], "Rule H. Res. 1691 failed passage of House")]
    got = bill_stage(acts, "lower")
    assert (got.stage, got.group, got.stopped_in) == ("In committee", "committee", None)


def test_a_later_higher_stage_clears_stopped_in():
    acts = [INTRO, REFER, _a("2026-02-01", "lower", ["failure"]), _a("2026-02-05", "lower", ["referral-committee"])]
    got = bill_stage(acts, "lower")
    assert (got.stage, got.stopped_in) == ("In committee", None)
    acts = [INTRO, _a("2026-02-01", "lower", ["failure"]), _a("2026-03-01", "lower", ["passage"])]
    got = bill_stage(acts, "lower")
    assert (got.stage, got.stopped_in) == ("Passed one chamber", None)


def test_a_veto_then_a_signature_clears_stopped_in():
    acts = [INTRO, HOUSE_PASS, SENATE_PASS, _a("2026-03-10", "executive", ["executive-veto"]), _a("2026-03-20", "executive", ["executive-signature"])]
    got = bill_stage(acts, "lower")
    assert (got.stage, got.group, got.number, got.stopped_in) == ("Signed into law", "law", 6, None)


def test_a_veto_then_a_failed_override_reports_the_override_chamber():
    acts = [INTRO, HOUSE_PASS, SENATE_PASS, _a("2026-03-10", "executive", ["executive-veto"]), _a("2026-03-20", "upper", ["veto-override-failure"])]
    got = bill_stage(acts, "lower")
    assert (got.stage, got.stopped_in) == ("Failed", "upper")


def test_no_actions_is_introduced():
    assert bill_stage([], "lower") == bs.BillStage("Introduced", 1, "introduced", None)


def test_numbers_and_groups_of_the_live_path():
    sent = [INTRO, HOUSE_PASS, SENATE_PASS, _a("2026-03-02", "executive", ["executive-receipt"])]
    got = bill_stage(sent, "lower")
    assert (got.stage, got.number, got.group) == ("Sent to governor", 5, "passed_both")
    for acts, want in ((sent[:3], ("Passed both chambers", 4, "passed_both")), (sent[:2], ("Passed one chamber", 3, "passed_one"))):
        got = bill_stage(acts, "lower")
        assert (got.stage, got.number, got.group) == want


# --- one-house legislature (UNICAMERAL): Nebraska's passage clears the whole legislature ----------------------------------


def _case(state, bill):
    return next(c for c in CASES if c["state"] == state and c["bill"] == bill)


def test_a_one_house_passage_enters_both_chamber_stages_from_the_one_action():
    passage = _a("2026-02-01", "legislature", ["passage"], "Passed on Final Reading")
    for origin in ("legislature", "lower", None):  # the bill's origin chamber does not matter there
        entries = stage_entries([INTRO, passage], origin)
        assert [e.stage for e in entries] == ["Introduced", "Passed one chamber", "Passed both chambers"]
        assert entries[1].date == entries[2].date == "2026-02-01"


def test_a_two_chamber_passage_does_not_get_the_one_house_rule():
    # the rule is keyed on the acting body being `legislature`: a House or Senate passage makes exactly one stage
    assert [e.stage for e in stage_entries([HOUSE_PASS], "lower")] == ["Passed one chamber"]
    assert [e.stage for e in stage_entries([SENATE_PASS], "lower")] == ["Passed both chambers"]
    assert [e.stage for e in stage_entries([HOUSE_PASS], "upper")] == ["Passed both chambers"]
    assert [e.stage for e in stage_entries([SENATE_PASS], "upper")] == ["Passed one chamber"]
    # and a `legislature` passage with a two-chamber bill still follows the one-house rule (the broker's rule, lifted)
    assert [e.stage for e in stage_entries([_a("2026-02-01", "legislature", ["passage"])], "lower")] == [
        "Passed one chamber",
        "Passed both chambers",
    ]


def test_real_nebraska_bills_read_as_a_one_house_legislature():
    # (bill, stage, number, stopped_in): LB 530A signed; LB 1029 passed and sent to the governor; LR 19CA passed (a
    # constitutional amendment, to the voters); LB 841A and LB 1110A died in committee (the legislature's own body)
    want = {
        "LB 530A": ("Signed into law", 6, None),
        "LB 1029": ("Sent to governor", 5, None),
        "LR 19CA": ("Passed both chambers", 4, None),
        "LB 841A": ("Failed", None, "legislature"),
        "LB 1110A": ("Failed", None, "legislature"),
    }
    for bill, (stage, number, stopped) in want.items():
        case = _case("NE", bill)
        got = bill_stage(_actions(case), case["origin"])
        assert (got.stage, got.number, got.stopped_in) == (stage, number, stopped), bill
        assert "legislature" in {a[1] for a in case["actions"]}


def test_nebraska_failed_override_is_stored_under_the_executive_body_so_stopped_in_follows_it():
    """LB 1256 (and LB 287, 319, 839, 878, 929): "Failed to become law notwithstanding the objections of the Governor
    23-22-4" is the legislature's failed override vote, but Nebraska files it under the `executive` body with the tag
    `failure` (not `veto-override-failure`). The lifted rule reads the tag and the stored body, so stopped_in is
    `executive`. Not a bug in the lift: the stored label is what is off, and Nebraska's classify_action is where it is
    fixed. This test pins today's reading so a change there is a visible, deliberate change."""
    case = _case("NE", "LB 1256")
    failing = [a for a in case["actions"] if "failure" in a[2]]
    assert [(a[1], a[3][:36]) for a in failing] == [("executive", "Failed to become law notwithstanding")]
    got = bill_stage(_actions(case), case["origin"])
    assert (got.stage, got.group, got.stopped_in) == ("Failed", "failed", "executive")
