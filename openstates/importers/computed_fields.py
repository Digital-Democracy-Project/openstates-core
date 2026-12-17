"""
functions in this module should take a single object and update it in place

optionally, they can take a save parameter, that should default to False
but can be set to True to force a save if changes were made
(this allows for usage from CLI)
"""
from ._types import Model
from ..utils.bill_stage import StageAction, bill_stage

# the four bill-stage columns (BROKER-539), set beside the dates below
STAGE_FIELDS = ("stage", "stage_number", "stage_group", "stopped_in")


def update_bill_fields(bill: Model, *, save: bool = False) -> None:
    first_action_date = None
    latest_action_date = None
    latest_action_description = ""
    latest_passage_date = None

    stage_actions = []

    # iterate over according to order
    # first action date will use first by order (<)
    # latest will use latest by order (>=)
    for action in bill.actions.select_related("organization").order_by("order"):
        stage_actions.append(
            StageAction(
                action.description,
                action.date,
                tuple(action.classification),
                action.organization.classification,
            )
        )
        if not first_action_date or action.date < first_action_date:
            first_action_date = action.date
        if not latest_action_date or action.date >= latest_action_date:
            latest_action_date = action.date
            latest_action_description = action.description
        if "passage" in action.classification and (
            not latest_passage_date or action.date >= latest_passage_date
        ):
            latest_passage_date = action.date

    origin = bill.from_organization.classification if bill.from_organization else None
    stage = bill_stage(stage_actions, origin)
    stage_values = (stage.stage, stage.number, stage.group, stage.stopped_in)

    if (
        any(getattr(bill, f) != v for f, v in zip(STAGE_FIELDS, stage_values))
        or bill.first_action_date != first_action_date
        or bill.latest_action_date != latest_action_date
        or bill.latest_passage_date != latest_passage_date
        or bill.latest_action_description != latest_action_description
    ):
        bill.first_action_date = first_action_date
        bill.latest_passage_date = latest_passage_date
        bill.latest_action_date = latest_action_date
        bill.latest_action_description = latest_action_description
        for f, v in zip(STAGE_FIELDS, stage_values):
            setattr(bill, f, v)
        bill.save()
