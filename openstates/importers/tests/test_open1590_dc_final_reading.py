"""OPEN-1590: the District of Columbia's "Final Reading" actions gain `passage` (openstates/ddp_states/dc.py).

Every text and label below is stored on the Mac replica (openstates_rds_repl_20260911, read 2026-12-12, session 26): the
Council's "Final Reading" (421) and "Final Reading, CC" (933) carry only `reading-3`.
"""

import pytest

from openstates.ddp_states import apply_action_rules, state_rule
from openstates.ddp_states.dc import classify_action


def _rule(description, labels, date="2025-03-04"):
    return classify_action(description=description, classification=labels, chamber="legislature", date=date)


@pytest.mark.parametrize("description", ["Final Reading", "Final Reading, CC"])
def test_final_reading_keeps_reading_3_and_gains_passage(description):
    assert _rule(description, ["reading-3"]) == ["reading-3", "passage"]


@pytest.mark.parametrize(
    "description,labels",
    [
        ("First Reading", ["reading-1"]),
        ("First Reading, CC", ["reading-1"]),
        ("Retained by the Council", []),
        ("Retained by the Council with comments from the Committee of the Whole", ["referral-committee"]),
        ("Signed by the Mayor and Enacted with Act Number A26-0001", ["executive-signature"]),
        ("Approved with Resolution Number ACR26-0003", ["became-law"]),
        ("Final Reading, CC, amended", ["reading-3"]),
        ("Final Reading Amendment", ["reading-3"]),
        (" Final Reading", ["reading-3"]),
        ("Final Reading ", ["reading-3"]),
        ("Final Reading\n", ["reading-3"]),
        ("final reading", ["reading-3"]),
        (None, ["reading-3"]),
        ("Final Reading", ["reading-3", "passage"]),  # already tagged: no second passage
    ],
)
def test_every_other_line_is_left_alone(description, labels):
    assert _rule(description, labels) == labels


def test_the_input_is_left_alone_and_a_second_run_changes_nothing():
    labels = ["reading-3"]
    once = _rule("Final Reading", labels)
    assert labels == ["reading-3"] and _rule("Final Reading", once) == once


def test_registered_for_dc_only_and_applied_through_the_shared_helper():
    assert state_rule("dc", "classify_action") is classify_action
    assert state_rule("ne", "classify_action") is not classify_action
    context = dict(description="Final Reading", classification=["reading-3"], chamber="legislature", date="2025-03-04")
    assert apply_action_rules(classify_action, None, identifier="B26-0001", **context) == ["reading-3", "passage"]
    # another state's rule (or none) never sees D.C.'s: the same line passes through unchanged
    assert apply_action_rules(state_rule("wy", "classify_action"), None, identifier="HB 1", **context) == ["reading-3"]
    assert apply_action_rules(None, None, identifier="HB 1", **context) == ["reading-3"]
