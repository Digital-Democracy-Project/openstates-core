import collections
import json
import typing
from .base import BaseImporter
from ._types import _JsonDict, _DBSpec, _RelatedModels
from ..utils import get_pseudo_id, _make_pseudo_id
from ..utils.scrape_incomplete import read_markers
from ..exceptions import InvalidVoteEventError
from ..data.models import VoteEvent, VoteCount, PersonVote, VoteSource, BillAction
from .organizations import OrganizationImporter
from .bills import BillImporter


class VoteEventImporter(BaseImporter):
    _type = "vote_event"
    model_class = VoteEvent
    related_models: _RelatedModels = {
        "counts": (VoteCount, "vote_event_id", {}),
        "votes": (PersonVote, "vote_event_id", {}),
        "sources": (VoteSource, "vote_event_id", {}),
    }

    def __init__(self, jurisdiction_id: str, bill_importer: BillImporter, do_postimport=True):
        super(VoteEventImporter, self).__init__(jurisdiction_id, do_postimport)
        self.org_importer = OrganizationImporter(jurisdiction_id)
        self.bill_importer = bill_importer
        self.seen_bill_ids: typing.Set[str] = set()
        self.seen_action_ids: typing.Set[str] = set()
        # OPEN-1784: for every bill seen this run, its stored vote events by chamber
        # (organization id) as (vote event id, chamber classification) rows, and how many
        # vote events the run emitted for each (bill, chamber)
        self.stored_vote_events: typing.Dict[
            str, typing.Dict[str, typing.List[typing.Tuple[str, str]]]
        ] = {}
        self.emitted_vote_events: typing.Dict[
            typing.Tuple[str, str], int
        ] = collections.Counter()
        self.vote_events_to_delete: typing.Set[str] = set()
        # OPEN-1823: items the scrape of this run skipped because of blocks (from the markers in the
        # data directory); while it is above zero postimport deletes no vote event
        self.scrape_skipped_items = 0

    def import_directory(self, datadir, allow_duplicates=False):  # type: ignore[no-untyped-def]
        self.scrape_skipped_items = sum(m.get("skipped", 0) for m in read_markers(datadir))
        return super().import_directory(datadir, allow_duplicates)

    def get_object(self, vote_event: _JsonDict) -> VoteEvent:
        spec = {"legislative_session_id": vote_event["legislative_session_id"]}

        if not vote_event["identifier"] and not vote_event["bill_id"]:
            raise InvalidVoteEventError(
                'attempt to save a VoteEvent without an "identifier" or "bill_id"'
            )

        if vote_event["bill_id"]:
            if vote_event["bill_id"] not in self.seen_bill_ids:
                self.seen_bill_ids.add(vote_event["bill_id"])
                # keep every stored vote event of the bill, by chamber: postimport deletes
                # the ones of a chamber this run emitted that it did not re-emit (OPEN-1784)
                by_chamber = self.stored_vote_events.setdefault(vote_event["bill_id"], {})
                for id_, org_id, classification in self.model_class.objects.filter(
                    bill_id=vote_event["bill_id"]
                ).values_list("id", "organization_id", "organization__classification"):
                    by_chamber.setdefault(org_id, []).append((id_, classification))
            self.emitted_vote_events[
                (vote_event["bill_id"], vote_event["organization_id"])
            ] += 1
            spec["bill_id"] = vote_event["bill_id"]

        if vote_event.get("dedupe_key"):
            # replace entire spec with dedupe key
            spec = {"dedupe_key": vote_event.get("dedupe_key")}
        elif vote_event["identifier"]:
            # if there's an identifier, just use it and the bill_id and the session
            spec["identifier"] = vote_event["identifier"]
        else:
            # otherwise use the motion, start_date, and org as well
            spec.update(
                {
                    "motion_text": vote_event["motion_text"],
                    "start_date": vote_event["start_date"],
                    "organization_id": vote_event["organization_id"],
                }
            )

        return self.model_class.objects.prefetch_related("votes__voter").get(**spec)

    def limit_spec(self, spec: _JsonDict) -> _DBSpec:
        spec["legislative_session__jurisdiction_id"] = self.jurisdiction_id
        return spec

    def prepare_for_db(self, data: _JsonDict) -> _JsonDict:
        session = self.get_session(data.pop("legislative_session"))
        data["legislative_session_id"] = session.id
        organization_classification = data.pop("organization")
        data["organization_id"] = self.org_importer.resolve_json_id(
            organization_classification
        )

        bill = data.pop("bill")
        if bill and bill.startswith("~"):
            # unpack psuedo id and apply filter in case there are any that alter it
            bill = get_pseudo_id(bill)
            self.bill_importer.apply_transformers(bill)
            bill = _make_pseudo_id(**bill)

        data["bill_id"] = self.bill_importer.resolve_json_id(bill)
        bill_action = data.pop("bill_action")
        if bill_action:
            try:
                action = BillAction.objects.get(
                    bill_id=data["bill_id"],
                    description=bill_action,
                    date=data["start_date"],
                    organization_id=data["organization_id"],
                )
                # seen_action_ids is for ones being added in this import
                # action.vote is already set if action was set on prior import
                if action.id in self.seen_action_ids or hasattr(action, "vote"):
                    self.warning(
                        "can not match two VoteEvents to %s: %s", action.id, bill_action
                    )
                else:
                    data["bill_action_id"] = action.id
                    self.seen_action_ids.add(action.id)
            except BillAction.DoesNotExist:
                self.warning(
                    "could not match VoteEvent to %s %s %s",
                    bill,
                    bill_action,
                    data["start_date"],
                )
            except BillAction.MultipleObjectsReturned as e:
                self.warning(
                    "could not match VoteEvent to %s %s %s: %s",
                    bill,
                    bill_action,
                    data["start_date"],
                    e,
                )

        self.resolve_voters(
            data["votes"], session.start_date, session.end_date,
            json.loads(organization_classification[1:]).get("classification", None),
            data["start_date"],
        )
        return data

    def resolve_voters(
        self,
        votes: typing.List[_JsonDict],
        start_date: typing.Optional[str],
        end_date: typing.Optional[str],
        org_classification: typing.Optional[str],
        date: typing.Optional[str],
    ) -> None:
        """Replace each vote's pseudo voter id with a person id (or None) in place."""
        pseudo_ids = [vote["voter_id"] for vote in votes]
        for vote, pseudo_id in zip(votes, pseudo_ids):
            # OPEN-767: the vote's own date settles a name two members share in the session
            vote["voter_id"] = self.resolve_person(
                pseudo_id, start_date, end_date, org_classification, date=date
            )

        # OPEN-844: a name several seated members fit (a bare surname, with three members of that
        # surname seated) is settled by the roll call itself when the others are already matched
        # on it under their own names: the one candidate left is matched. Two or more left, or the
        # same person left for two names, stays unmatched. A matched vote is never changed.
        matched = {vote["voter_id"] for vote in votes if vote["voter_id"]}
        left_for: typing.Dict[int, str] = {}
        for n, (vote, pseudo_id) in enumerate(zip(votes, pseudo_ids)):
            if vote["voter_id"] is None:
                left = self.ambiguous_person_candidates(
                    pseudo_id, start_date, end_date, org_classification, date
                ) - matched
                if len(left) == 1:
                    left_for[n] = left.pop()
        times_left = collections.Counter(left_for.values())
        for n, person_id in left_for.items():
            if times_left[person_id] == 1:
                votes[n]["voter_id"] = person_id
                self.info("%s matched on %s by the other voters of its roll call", pseudo_ids[n], date)

    def postimport(self) -> None:
        # be sure not to delete vote events that were imported (meaning updated) this time through
        imported = set(self.json_to_db_id.values())
        fewer: typing.Dict[str, typing.List[str]] = {}
        for bill_id, by_chamber in self.stored_vote_events.items():
            for org_id, rows in by_chamber.items():
                emitted = self.emitted_vote_events[(bill_id, org_id)]
                if emitted < len(rows):
                    fewer.setdefault(bill_id, []).append(
                        "%s:%d/%d" % (rows[0][1], len(rows), emitted)
                    )
                # OPEN-1784: a chamber the run did not emit for this bill keeps its stored
                # vote events (another scraper, or a narrowed call, may be the only source)
                if emitted:
                    self.vote_events_to_delete.update(id_ for id_, _ in rows)
        self.vote_events_to_delete.difference_update(imported)
        # one line per bill that has fewer vote events after this run than it had stored
        # (chambers as <classification>:<stored>/<emitted>); grep: vote_events_fewer_than_stored
        for bill_id, chambers in fewer.items():
            self.warning(
                "vote_events_fewer_than_stored bill=%s chambers=%s",
                bill_id,
                ",".join(sorted(chambers)),
            )
        if self.scrape_skipped_items:
            # OPEN-1823: the scrape skipped items because of blocks, so a vote event it did not
            # re-emit may be one it could not read: nothing is deleted this run
            self.warning(
                "vote_events_kept_scrape_incomplete kept=%d scrape_skipped_items=%d",
                len(self.vote_events_to_delete),
                self.scrape_skipped_items,
            )
            return
        # everything remaining, goodbye
        self.model_class.objects.filter(id__in=self.vote_events_to_delete).delete()
