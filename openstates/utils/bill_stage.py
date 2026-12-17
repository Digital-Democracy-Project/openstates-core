"""
BROKER-539: a bill's stage, worked out from its OpenStates action list.

VENDORED from ddp-broker-py ``apps/ddp-broker/fetch/interfaces/OpenStates/bill_stage.py`` @ e70d9737 (origin/main,
2026-12-17), the replay rule the alerts engine already uses (BROKER-240; PLAN-notifications-alert-engine.md 15.3.1).
``openstates/utils/tests/test_bill_stage.py`` pins it: the same inputs give the same stage entries (and the same entry
KEYS, which decide which alerts fire) as the broker's module.

Lifted unchanged: the eight stage names, ``_RANK``, ``_TYPE_STAGE`` (Failed from ``failure``, ``committee-failure`` and
``veto-override-failure``), ``_mapped_stages``, ``UNICAMERAL``, ``StageAction``, ``_entry_key``, ``stage_entries``,
``current_stage``. Left out on purpose: the broker's seven per-state readers (``_read_utah`` ... ``_read_washington``,
``_STATE_READERS``, ``read_actions``, and ``stage_entries``' ``jurisdiction`` argument). They are legacy; each state's
correction belongs in its ``classify_action`` (``openstates/ddp_states/<st>.py``), which relabels the stored actions this
function then reads (the 2026-11-30 rule: no state code in this module). The stage of a state is therefore right only once
that state's labels are right (UT OPEN-547/622, MI 548, VA 549, NE 550, MA 551, AZ 552, WA 982 are the broker's readers).
Added here: ``StageEntry.chamber`` (the acting chamber), the six website groups, ``stopped_in`` and ``bill_stage``.

The rule (from the broker's docstring): the actions are replayed oldest first (stored ``order``). Each move into a stage is
an *entry*. Stages 1-6 are ordered (Introduced ... Signed into law); a numbered action makes an entry only when its stage is
higher than the current one. Vetoed and Failed are entered by their action types from any stage, and are left by a later
Signed action or by a numbered action at or above the stage held before (and, for a veto, dated after it). An action with no
mapped type makes no entry. A bill with no entries is Introduced. ``passage`` is the only chamber-dependent type: the
action's chamber against the bill's origin chamber; a one-house legislature's (Nebraska) passage enters Passed one chamber
and Passed both chambers together.

THE COLUMN CONTRACT (``Bill`` model, ``opencivicdata_bill``; all four nullable, NULL until computed):

  ``stage``         text, max 20   the stage name: one of the eight above
  ``stage_number``  smallint       1 Introduced ... 6 Signed into law; NULL for Vetoed and Failed (they have no number)
  ``stage_group``   text, max 20   introduced | committee | passed_one | passed_both | law | failed
  ``stopped_in``    text, max 20   only when ``stage`` is Failed or Vetoed: the chamber of the action that put the bill
                                   there (an organization classification: lower | upper | legislature | executive);
                                   Vetoed is always ``executive``; NULL otherwise, and NULL once a later stage clears it

A bill with no actions is Introduced / 1 / introduced / NULL. Died-at-adjournment is NOT computed here (a later pass).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterable, Sequence

INTRODUCED = "Introduced"
IN_COMMITTEE = "In committee"
PASSED_ONE = "Passed one chamber"
PASSED_BOTH = "Passed both chambers"
SENT_TO_GOVERNOR = "Sent to governor"
SIGNED = "Signed into law"
VETOED = "Vetoed"
FAILED = "Failed"

_RANK = {
    INTRODUCED: 1,
    IN_COMMITTEE: 2,
    PASSED_ONE: 3,
    PASSED_BOTH: 4,
    SENT_TO_GOVERNOR: 5,
    SIGNED: 6,
}
_SPECIAL = {VETOED, FAILED}

# Action types that map to a stage regardless of chamber. First match wins, in
# this order, so an action tagged with several types gets its strongest stage.
_TYPE_STAGE = (
    ("executive-veto", VETOED),
    ("veto-override-failure", FAILED),
    ("executive-signature", SIGNED),
    ("became-law", SIGNED),
    ("executive-receipt", SENT_TO_GOVERNOR),
    ("committee-failure", FAILED),
    ("failure", FAILED),
    ("concurrence", PASSED_BOTH),
    ("referral-committee", IN_COMMITTEE),
    ("committee-passage", IN_COMMITTEE),
    ("committee-passage-favorable", IN_COMMITTEE),
    ("committee-passage-unfavorable", IN_COMMITTEE),
    ("reported-out-of-committee", IN_COMMITTEE),
    ("hearing-held", IN_COMMITTEE),
    ("introduction", INTRODUCED),
    ("filing", INTRODUCED),
)

# OpenStates' classification of a one-house legislature's chamber (Nebraska)
UNICAMERAL = "legislature"

_NO_ENTRIES_KEY = f"stage:{INTRODUCED}:bill"


@dataclass(frozen=True)
class StageAction:
    """One OpenStates bill action, reduced to what the rule reads.

    :param description: The action text.
    :param date: The action's date string exactly as OpenStates gives it.
    :param classification: The action's type tags.
    :param chamber: The action organization's classification ("upper",
        "lower", "executive", "legislature", ...), or None when absent.
    """

    description: str
    date: str
    classification: tuple[str, ...]
    chamber: str | None = None


@dataclass(frozen=True)
class StageEntry:
    stage: str
    key: str
    date: str
    description: str
    # BROKER-539, the one addition to the vendored class: the chamber of the action that made the entry
    chamber: str | None = None


def _mapped_stages(
    action: StageAction, origin_chamber: str | None
) -> tuple[str, ...]:
    """The stages ``action`` maps to: none, one, or both chamber stages for a
    one-house legislature's passage (in that order)."""
    tags = set(action.classification)
    for tag, stage in _TYPE_STAGE:
        if tag in tags:
            return (stage,)
    if "passage" in tags:
        if action.chamber == UNICAMERAL:
            return (PASSED_ONE, PASSED_BOTH)
        if action.chamber not in ("upper", "lower") or origin_chamber not in (
            "upper",
            "lower",
        ):
            return ()
        return (PASSED_ONE,) if action.chamber == origin_chamber else (PASSED_BOTH,)
    return ()


def _entry_key(stage: str, action: StageAction, counts: dict) -> str:
    digest = hashlib.sha1(
        action.description.strip().encode("utf-8")
    ).hexdigest()[:8]
    base = (stage, action.date, digest)
    counts[base] = counts.get(base, 0) + 1
    return f"stage:{stage}:{action.date}:{digest}:{counts[base]}"


def stage_entries(
    actions: Iterable[StageAction],
    origin_chamber: str | None,
) -> list[StageEntry]:
    """Replay ``actions`` (in OpenStates ``order``) into ordered stage entries.

    :param origin_chamber: The bill's ``from_organization`` classification
        ("upper" or "lower").
    """
    entries: list[StageEntry] = []
    counts: dict = {}
    current: str | None = None
    before_special_rank = 0  # numbered rank the bill held before Vetoed/Failed
    veto_date = ""  # the date of the current Vetoed entry

    for action, stage in (
        (action, stage)
        for action in actions
        for stage in _mapped_stages(action, origin_chamber)
    ):
        if stage in _SPECIAL:
            if stage == FAILED and current == FAILED:
                continue  # already failed: a second failure is not news
            # Vetoed <-> Failed keeps the numbered rank held before either.
            if current in _RANK:
                before_special_rank = _RANK[current]
            # A repeat Vetoed is an entry (a bill vetoed twice alerts twice).
            current = stage
            veto_date = action.date if stage == VETOED else veto_date
            entries.append(
                StageEntry(
                    stage,
                    _entry_key(stage, action, counts),
                    action.date,
                    action.description,
                    action.chamber,
                )
            )
            continue

        rank = _RANK[stage]
        if current in _SPECIAL:
            leaves = stage == SIGNED if current == VETOED else False
            # BROKER-481: a governor's transmittal dated on or before the veto is the one that led to it, stored after the
            # veto on the same day (Arizona, 17 bills in 2026: "Vetoed by Governor", then "Transmit to Governor", both
            # 2026-05-05); it does not undo the veto. Only an action dated after the veto, or a signing, leaves it.
            later = not (current == VETOED and action.date and veto_date and action.date[:10] <= veto_date[:10])
            leaves = leaves or (rank >= before_special_rank and later)
            if not leaves:
                continue
        elif current is not None and rank <= _RANK[current]:
            continue
        current = stage
        entries.append(
            StageEntry(
                stage,
                _entry_key(stage, action, counts),
                action.date,
                action.description,
                action.chamber,
            )
        )

    if not entries:
        entries.append(StageEntry(INTRODUCED, _NO_ENTRIES_KEY, "", ""))
    return entries


def current_stage(entries: Sequence[StageEntry]) -> str:
    """The stage after the last entry."""
    return entries[-1].stage


# --- BROKER-539: new in core (everything above is the broker's rule) -------------------------------------------------

# The six website groups: a view of the eight stage names above, not a second vocabulary.
STAGE_GROUPS = {
    INTRODUCED: "introduced",
    IN_COMMITTEE: "committee",
    PASSED_ONE: "passed_one",
    PASSED_BOTH: "passed_both",
    SENT_TO_GOVERNOR: "passed_both",
    SIGNED: "law",
    VETOED: "failed",
    FAILED: "failed",
}


def stopped_in(entries: Sequence[StageEntry]) -> str | None:
    """Where the bill stopped, only while it is Failed or Vetoed: the chamber of the action that put it there.

    A veto is the governor's (``executive``). A failure takes its action's chamber (an organization classification), or
    None when the action has none. Any later higher stage leaves Failed/Vetoed, so the last entry is no longer special and
    the answer is None. A failed vote on a rule or motion carries no failure tag, so it never gets here."""
    last = entries[-1]
    if last.stage == VETOED:
        return "executive"
    if last.stage == FAILED:
        return last.chamber or None
    return None


@dataclass(frozen=True)
class BillStage:
    stage: str
    number: int | None
    group: str
    stopped_in: str | None


def bill_stage(actions: Iterable[StageAction], origin_chamber: str | None) -> BillStage:
    """The four stored values for a bill: ``actions`` in stored order, ``origin_chamber`` the bill's
    ``from_organization`` classification."""
    entries = stage_entries(actions, origin_chamber)
    stage = current_stage(entries)
    return BillStage(stage, _RANK.get(stage), STAGE_GROUPS[stage], stopped_in(entries))
