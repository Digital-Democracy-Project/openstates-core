import datetime
import time
from typing import Optional, Union
from .base import BaseImporter, PROGRESS_LOG_SECONDS, _is_full_date
from ._types import _JsonDict, Model
from ..data.models import (
    Organization,
    Bill,
    RelatedBill,
    BillAbstract,
    BillTitle,
    BillIdentifier,
    BillAction,
    BillActionRelatedEntity,
    BillSponsorship,
    BillSource,
    BillDocument,
    BillVersion,
    BillDocumentLink,
    BillVersionLink,
)
from .computed_fields import update_bill_fields
from .organizations import OrganizationImporter
from ..utils.sponsor_words import ORIGINAL_WORDS_KEY, normalize_sponsorship
from ..utils.version_ordering import ACTIONS_REVERSED_KEY, ORIGINAL_CLASSIFICATION_KEY
from ..ddp_states import apply_action_rules, state_rule
from ..utils import get_pseudo_id, jid_to_abbr


def resolve_related_bills(jurisdiction_id: str, session: Union[str, None], logger) -> None:
    # go through all RelatedBill objs that are attached to a bill in this jurisdiction and
    # are currently unresolved
    if session is not None:
        session_log = f"-{session}"
        related_bills = RelatedBill.objects.filter(
            bill__legislative_session__jurisdiction_id=jurisdiction_id,
            bill__legislative_session__identifier=session,
            related_bill=None,
        )
    else:
        session_log = ""
        related_bills = RelatedBill.objects.filter(
            bill__legislative_session__jurisdiction_id=jurisdiction_id,
            related_bill=None,
        )
    logger.info(f"Found {len(related_bills)} unresolved bill relationships in {jurisdiction_id}{session_log}")

    # go session-by-session and see if we can find matching candidates
    # we do this to reduce the number of SELECT queries we run in cases where there are many relations unresolved
    sessions = {}
    for rb in related_bills:
        if rb.legislative_session not in sessions:
            sessions[rb.legislative_session] = [rb.identifier]
        else:
            sessions[rb.legislative_session].append(rb.identifier)

    session_candidate_bills = {}
    for session in dict.keys(sessions):
        candidates = list(
            Bill.objects.filter(
                identifier__in=sessions[session],
                legislative_session__identifier=session,
                legislative_session__jurisdiction_id=jurisdiction_id,
            )
        )
        session_candidate_bills[session] = {}
        for bill in candidates:
            session_candidate_bills[session][bill.identifier] = bill

    matches_found = 0
    # OPEN-1330: this loop saves and looks up one row at a time and can run for a long time
    # with no other log line; see PROGRESS_LOG_SECONDS in base.py
    checked = 0
    last_progress = time.monotonic()
    for rb in related_bills:
        if rb.identifier in session_candidate_bills[rb.legislative_session]:
            rb.related_bill = session_candidate_bills[rb.legislative_session][rb.identifier]
            rb.save()
            matches_found += 1
            logger.debug(f"Resolved {rb.legislative_session} {rb.bill.identifier}")
        else:
            logger.debug(f"FAILED to resolve {rb.legislative_session} {rb.bill.identifier}")
        checked += 1
        if time.monotonic() - last_progress >= PROGRESS_LOG_SECONDS:
            logger.info(
                f"postimport bill: {checked} of {len(related_bills)} related bills checked so far"
            )
            last_progress = time.monotonic()

    logger.info(f"Resolved {matches_found} bills out of {len(related_bills)} bills needing resolution")


def _is_real_day(day: str) -> bool:
    try:
        datetime.date.fromisoformat(day)
        return True
    except ValueError:
        return False


def first_action_day(actions: list) -> str:
    """The day a bill was introduced: its first dated action (a full, real date); "" when none has one."""
    days = [a["date"][:10] for a in actions if _is_full_date(a.get("date")) and _is_real_day(a["date"][:10])]
    return min(days) if days else ""


def carried_over_since(actions: list, session_start: str) -> str:
    """OPEN-809: the day a bill was introduced (its first dated action) when that is before its session began,
    so the bill was carried over from an earlier session; "" otherwise, or when either date is unknown."""
    introduced = first_action_day(actions)
    return introduced if _is_full_date(session_start) and introduced and introduced < session_start[:10] else ""


class BillImporter(BaseImporter):
    _type = "bill"
    model_class = Bill
    related_models = {
        "abstracts": (BillAbstract, "bill_id", {}),
        "other_titles": (BillTitle, "bill_id", {}),
        "other_identifiers": (BillIdentifier, "bill_id", {}),
        "actions": (
            BillAction,
            "bill_id",
            {"related_entities": (BillActionRelatedEntity, "action_id", {})},
        ),
        "related_bills": (RelatedBill, "bill_id", {}),
        "sponsorships": (BillSponsorship, "bill_id", {}),
        "sources": (BillSource, "bill_id", {}),
        "documents": (
            BillDocument,
            "bill_id",
            {"links": (BillDocumentLink, "document_id", {})},
        ),
        "versions": (
            BillVersion,
            "bill_id",
            {"links": (BillVersionLink, "version_id", {})},
        ),
    }
    preserve_order = {"actions"}
    keep_extras_keys = (ORIGINAL_CLASSIFICATION_KEY, ACTIONS_REVERSED_KEY, ORIGINAL_WORDS_KEY)

    def __init__(self, jurisdiction_id: str, do_postimport=True):
        super(BillImporter, self).__init__(jurisdiction_id, do_postimport)
        self.org_importer = OrganizationImporter(jurisdiction_id)
        # OPEN-550: the state's own action-label rule (openstates/ddp_states/<state>.py), applied to every imported
        # action so a re-scrape gives the labels `os-text-extract relabel` wrote. None (nothing to do) for a state
        # without one, or a jurisdiction that is not a state in the metadata.
        try:
            state = jid_to_abbr(jurisdiction_id)
        except KeyError:
            state = None
        self.classify_action = state_rule(state, "classify_action") if state else None
        # OPEN-1244: the rule that also reads the bill's identifier (Oklahoma's veto override)
        self.classify_bill_action = state_rule(state, "classify_bill_action") if state else None
        # OPEN-1792: the state's opt-in for the same-chamber sponsor tie-break (`SPONSOR_SAME_CHAMBER_TIEBREAK = True` in
        # its ddp_states module); absent, a jurisdiction that is not a state, and every state not North Carolina: off
        self.sponsor_same_chamber_tiebreak = bool(
            state and state_rule(state, "SPONSOR_SAME_CHAMBER_TIEBREAK")
        )
        self.org_classification_cache: dict = {}

    def get_object(self, bill: _JsonDict) -> Model:
        spec = {
            "legislative_session_id": bill["legislative_session_id"],
            "identifier": bill["identifier"],
        }
        # bills should be unique per session + identifier, no need to use organization
        #   (note: this used to be different, but allowed duplicates)

        return self.model_class.objects.prefetch_related(
            "actions__related_entities", "versions__links", "documents__links"
        ).get(**spec)

    def limit_spec(self, spec: _JsonDict) -> _JsonDict:
        spec["legislative_session__jurisdiction_id"] = self.jurisdiction_id
        return spec

    def prepare_for_db(self, data: _JsonDict) -> _JsonDict:
        session = self.get_session(data.pop("legislative_session"))
        data["legislative_session_id"] = session.id

        if data["from_organization"]:
            data["from_organization_id"] = self.org_importer.resolve_json_id(
                data.pop("from_organization")
            )

        for action in data["actions"]:
            action["organization_id"] = self.org_importer.resolve_json_id(
                action["organization_id"]
            )
            if self.classify_action or self.classify_bill_action:
                action["classification"] = self.apply_state_action_rule(action, data["identifier"])
            for entity in action["related_entities"]:
                if "organization_id" in entity:
                    entity["organization_id"] = self.org_importer.resolve_json_id(
                        entity["organization_id"]
                    )
                elif "person_id" in entity:
                    entity["person_id"] = self.resolve_person(
                        entity["person_id"], session.start_date, session.end_date
                    )

        introduced = carried_over_since(data["actions"], session.start_date)
        first_day = first_action_day(data["actions"])
        changed_words = []
        for sponsor in data["sponsorships"]:
            # OPEN-1791: the legislature's word (author, coauthor, sponsor ...) -> `primary` / `cosponsor`, for every state;
            # the original word of each row the map changed is kept in the bill's extras
            word = sponsor.get("classification")
            sponsor["classification"], flag = normalize_sponsorship(word, sponsor.get("primary"))
            if "primary" in sponsor:
                sponsor["primary"] = flag
            if sponsor["classification"] != word:
                changed_words.append({"name": sponsor.get("name"), "word": word})
            if sponsor.get("person_id"):
                pseudo_id = sponsor["person_id"]
                # the session lookup's key (resolve_person's): no chamber, no OPEN-817 vote day
                session_key = (pseudo_id, session.start_date, session.end_date, None, None)
                sponsor["person_id"] = self.resolve_person(
                    pseudo_id,
                    session.start_date,
                    session.end_date,
                )
                # OPEN-1792: only for a state whose ETL module declares SPONSOR_SAME_CHAMBER_TIEBREAK (North Carolina), a name
                # this session's members share across the two chambers (North Carolina's Smith, Jones,
                # Jackson and Johnson: the legislature prints only the surname) is looked up again among the members of
                # the BILL's own chamber, and taken only if that finds exactly one person. Only a name the session match
                # left blank for being ambiguous (a name that resolves is never re-decided), and it goes before the day
                # rules below, which still run on a name the chamber leaves blank: the chamber is the stronger fact (it is
                # printed on the bill, a day match can pick a member of the other chamber), and a name two same-chamber
                # members share stays blank here, as it does today. A cross-chamber sponsor whose surname is unique across
                # the session already resolved above and is not touched.
                if (
                    self.sponsor_same_chamber_tiebreak
                    and sponsor["person_id"] is None
                    and session_key in self.ambiguous_people
                ):
                    sponsor["person_id"] = self._resolve_sponsor_in_bill_chamber(
                        pseudo_id, session, data.get("from_organization_id")
                    )
                # OPEN-809: a bill carried over from an earlier session keeps sponsors who left before this
                # session began (Hawaii 2026: two members who left in 2025, on January 2025 bills). When this
                # session's members give nobody (not several people), the members seated on the day the bill
                # was introduced decide, through the same lookup with that day as the window (its bounds are
                # strict, so the day before to the day after: a seat starting or ending on the day counts, as in
                # OPEN-767) and, for a tie, OPEN-767's match on the day. A sponsor this session already matches
                # is never re-decided.
                if (
                    sponsor["person_id"] is None
                    and introduced
                    and session_key not in self.ambiguous_people
                ):
                    day = datetime.date.fromisoformat(introduced)
                    sponsor["person_id"] = self.resolve_person(
                        pseudo_id,
                        str(day - datetime.timedelta(days=1)),
                        str(day + datetime.timedelta(days=1)),
                        date=introduced,
                    )
                # OPEN-1700: a name this session's members share (several people fit, none is the one holding office
                # now: South Carolina's two Coxes) is settled by OPEN-767's day match, on the day the bill was
                # introduced (its first dated action, which may fall after the session's formal end: South Carolina's
                # 126th ends 2025-05-08 and runs through 2026): the one of those same people who held a matching seat
                # that day, else it stays blank. Only a name the session match left blank for being ambiguous (a name
                # that resolves today is never re-decided), only a bill introduced inside or after its session (a
                # carried-over bill keeps OPEN-809's rule), and never by who holds office now (OPEN-603).
                elif (
                    sponsor["person_id"] is None
                    and first_day
                    and not introduced
                    and session_key in self.ambiguous_people
                ):
                    sponsor["person_id"] = self._resolve_person_on_date(session_key, first_day)
            if sponsor.get("organization_id"):
                sponsor["organization_id"] = self.org_importer.resolve_json_id(
                    sponsor["organization_id"], allow_no_match=True
                )
        if changed_words:
            data["extras"] = {**(data.get("extras") or {}), ORIGINAL_WORDS_KEY: changed_words}

        return data

    def _organization_classification(self, org_id: Optional[str]) -> Optional[str]:
        if org_id not in self.org_classification_cache:
            self.org_classification_cache[org_id] = (
                Organization.objects.filter(id=org_id)
                .values_list("classification", flat=True)
                .first()
            )
        return self.org_classification_cache[org_id]

    def _resolve_sponsor_in_bill_chamber(
        self, pseudo_id: str, session: Model, org_id: Optional[str]
    ) -> Optional[str]:
        """OPEN-1792: the one member of the bill's own chamber (upper or lower) the name fits in the session, else None.
        Same lookup and same session window as the plain match, only narrowed by chamber: a name that still fits
        several members of that chamber (or none) stays blank. A bill with no chamber of its own (a joint or unicameral
        bill) and a pseudo id that already names a chamber are left as they were."""
        chamber = self._organization_classification(org_id) if org_id else None
        if chamber not in ("upper", "lower") or "chamber" in get_pseudo_id(pseudo_id):
            return None
        return self.resolve_person(
            pseudo_id, session.start_date, session.end_date, org_classification=chamber
        )

    def apply_state_action_rule(self, action: _JsonDict, identifier: Optional[str] = None) -> list:
        """
        OPEN-550: the action's labels as the state's `classify_action` gives them, read exactly as `os-text-extract
        relabel` reads a stored action (`_relabel_plan`): its text, its labels, its organization's classification as
        the chamber and its date string, duplicates dropped. So an import and a relabel of the same line agree, and a
        state relabelled once keeps its new labels when it is re-scraped.
        """
        org_id = action["organization_id"]
        return list(
            dict.fromkeys(
                apply_action_rules(
                    self.classify_action,
                    self.classify_bill_action,
                    identifier=identifier,
                    description=action["description"],
                    classification=list(action["classification"]),
                    chamber=self._organization_classification(org_id),
                    date=action["date"],
                )
            )
        )

    def postimport(self) -> None:
        resolve_related_bills(self.jurisdiction_id, None, self.logger)

    def update_computed_fields(self, obj: Model) -> None:
        update_bill_fields(obj, save=False)
