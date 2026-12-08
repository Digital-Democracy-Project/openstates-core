"""OPEN-1429: South Carolina's "Introduced, adopted, sent to Senate/House" (openstates/ddp_states/sc.py).

The origin chamber's adoption of a concurrent or joint resolution is stored as ONE action tagged `introduction,
passage`. The stage reader checks `introduction` first, so the bill never read as passed by one chamber; the line now
keeps `passage` alone. "Introduced and adopted" (1,400 single-chamber adoptions, same tags) and every other line stay.

Every text, label, chamber and date is real, from the Mac replica (openstates_rds_repl_20260911, 2026-12-08, session
2025-2026); the bills are their whole stored histories.
"""

import pytest

from openstates.cli.tests.test_open546_relabel import _bill, _labels
from openstates.ddp_states.sc import classify_action
from openstates.importers import BillImporter
from openstates.importers.tests.test_open550_ne_classify_action import (
    _jurisdiction,
    _relabel_dry_run,
    _scraped,
    _stored,
)

SC = "ocd-jurisdiction/country:us/state:sc/government"
SESSION = "2025-2026"

IP = ["introduction", "passage"]
# (date, chamber, labels as stored, text)
H4213 = [
    ("2025-03-25", "lower", IP, "Introduced, adopted, sent to Senate"),
    ("2025-03-26", "upper", ["introduction"], "Introduced"),
    ("2025-03-26", "upper", ["referral-committee"], "Referred to Committee on Family and Veterans' Services"),
    ("2025-03-27", "upper", [], "Recalled from Committee on Family and Veterans' Services"),
    ("2025-03-27", "upper", ["passage"], "Adopted, returned to House with concurrence"),
]
H4244 = [
    ("2025-03-27", "lower", IP, "Introduced, adopted, sent to Senate"),
    ("2025-04-01", "upper", IP, "Introduced, adopted, returned with concurrence"),
    ("2025-04-01", "upper", IP, "Introduced, adopted, returned with concurrence"),
]
# controls: a single-chamber adoption, and a normal bill
H4073 = [("2025-02-25", "lower", IP, "Introduced and adopted")]
S216 = [
    ("2025-01-15", "upper", ["introduction", "reading-1"], "Introduced and read first time"),
    ("2025-01-15", "upper", ["referral-committee"], "Referred to Committee on Judiciary"),
]


def _rule(description, labels, chamber="lower", date="2025-03-25"):
    return classify_action(description=description, classification=labels, chamber=chamber, date=date)


@pytest.mark.parametrize(
    "chamber,description",
    [("lower", "Introduced, adopted, sent to Senate"), ("upper", "Introduced, adopted, sent to House")],
)
def test_the_origin_chambers_adoption_keeps_passage_only(chamber, description):
    assert _rule(description, IP, chamber) == ["passage"]


@pytest.mark.parametrize(
    "description,labels",
    [
        ("Introduced and adopted", IP),  # 1,400 single-chamber adoptions
        ("Introduced, adopted, returned with concurrence", IP),  # 121: the other chamber's step, not this ticket
        ("Introduced and read first time", ["introduction", "reading-1"]),
        ("Introduced", ["introduction"]),
        ("Adopted, returned to House with concurrence", ["passage"]),
        ("Introduced, adopted, sent to Senate", ["introduction"]),  # no passage tag: nothing to re-point
    ],
)
def test_every_other_line_is_left_alone(description, labels):
    assert _rule(description, labels) == labels


def test_any_other_label_stays():
    # not stored (all 148 lines carry exactly these two): the rule removes `introduction` and nothing else
    assert _rule("Introduced, adopted, sent to Senate", ["introduction", "passage", "reading-1"]) == [
        "passage",
        "reading-1",
    ]


def test_the_input_is_left_alone():
    labels = list(IP)
    assert _rule("Introduced, adopted, sent to House", labels, "upper") == ["passage"] and labels == IP


@pytest.mark.parametrize("date,chamber,labels,description", H4213 + H4244 + H4073 + S216)
def test_the_rule_is_stable_on_its_own_output(date, chamber, labels, description):
    once = _rule(description, labels, chamber, date)
    assert _rule(description, once, chamber, date) == once


def _sc():
    _jurisdiction(SC, "South Carolina", session=SESSION, chambers=("lower", "upper", "legislature"))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "ident,actions,expected",
    [
        ("H 4213", H4213, [["passage"]] + [list(a[2]) for a in H4213[1:]]),
        ("H 4244", H4244, [["passage"]] + [list(a[2]) for a in H4244[1:]]),
        ("H 4073", H4073, [list(a[2]) for a in H4073]),
        ("S 216", S216, [list(a[2]) for a in S216]),
    ],
)
def test_the_importer_stores_the_new_labels_and_only_those(ident, actions, expected):
    _sc()

    BillImporter(SC).import_item(_scraped(actions, ident, session=SESSION, chamber=actions[0][1]))

    assert _stored(ident) == expected


@pytest.mark.django_db
def test_relabel_sc_finds_only_the_sent_lines():
    bills = [
        _bill(SC, "South Carolina", ident, acts)
        for ident, acts in (("H 4213", H4213), ("H 4244", H4244), ("H 4073", H4073), ("S 216", S216))
    ]
    before = [_labels(b) for b in bills]

    result = _relabel_dry_run("sc")

    assert result.exit_code == 0, result.output
    assert "[DRY RUN] actions changed=2 unchanged=" in result.output
    assert "action: introduction, passage -> passage: 2" in result.output
    assert [_labels(b) for b in bills] == before
