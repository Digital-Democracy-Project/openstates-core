import re
import datetime
import click
import typing
from pathlib import Path
from dataclasses import dataclass
from collections import defaultdict, Counter
from openstates import metadata
from enum import Enum, auto
from pydantic import ValidationError
from .retire import retire_file
from .general import (
    dump_obj,
    legacy_districts,
    load_municipalities,
)
from ...models.people import Person, LEGISLATIVE_ROLES


class BadVacancy(Exception):
    pass


class PersonType(Enum):
    LEGISLATIVE = auto()
    RETIRED = auto()
    EXECUTIVE = auto()
    MUNICIPAL = auto()


@dataclass
class CheckResult:
    errors: list[str]
    warnings: list[str]
    fixes: list[str]


JURISDICTION_RE = re.compile(
    r"ocd-jurisdiction/country:us/(state|district|territory):\w\w/((place|county):[a-z_]+/)?government"
)

# constant to check for this particular fix
MOVED_TO_RETIRED = "moved to retired"


class Missing:
    pass


# How far ahead a role's start_date may be and still count as "pending" (about
# two years: long enough for any elected term to be loaded after an election).
MAX_PENDING_DAYS = 800


def pending_legislative_roles(
        person: Person, as_of: typing.Optional[datetime.date] = None
) -> list[typing.Any]:
    """
    Legislative roles that have not started yet on ``as_of`` (default: today),
    earliest start first. Only roles with a start_date count: a role with no
    start_date is active from the beginning of time, never "pending".
    """
    today = as_of or datetime.datetime.utcnow().date()
    date = today.isoformat()
    # a start date far in the future is almost certainly a typo: it must not
    # silently waive a seat, so it is not "pending" (the person then errors as
    # having no active role)
    limit = (today + datetime.timedelta(days=MAX_PENDING_DAYS)).isoformat()
    pending = [
        role
        for role in person.roles
        if role.type in LEGISLATIVE_ROLES
        and role.start_date != ""
        and date < str(role.start_date) <= limit
    ]
    return sorted(pending, key=lambda role: str(role.start_date))


def validate_roles(
        person: Person,
        roles_key: str,
        retired: bool = False,
        as_of: typing.Optional[datetime.date] = None,
) -> list[str]:
    active = [
        role for role in getattr(person, roles_key) if role.is_active(as_of)
    ]
    if len(active) == 0 and not retired:
        return [f"no active {roles_key}"]
    elif roles_key == "roles" and retired and len(active) > 0:
        return [f"{len(active)} active roles on retired person"]
    elif roles_key == "roles" and len(active) > 1:
        return [f"{len(active)} active roles"]
    return []


def validate_roles_key(
        person: Person,
        person_type: PersonType,
        fix: bool,
        ignore_role_warnings: bool,
        as_of: typing.Optional[datetime.date] = None,
) -> CheckResult:
    resp = CheckResult([], [], [])
    role_issues = validate_roles(
        person,
        "roles",
        person_type == PersonType.RETIRED,
        as_of,
    )

    pending = (
        pending_legislative_roles(person, as_of)
        if person_type == PersonType.LEGISLATIVE
        else []
    )
    if pending and role_issues == ["no active roles"]:
        # a newly elected member added before the start date: not an error, the
        # seat accounting (compare_districts) accounts for them separately
        if not ignore_role_warnings:
            resp.warnings.append(f"pending: starts {pending[0].start_date}")
    elif person_type in (PersonType.MUNICIPAL, PersonType.EXECUTIVE) and role_issues == [
        "no active roles"
    ]:
        # municipals missing roles is a warning to avoid blocking lint
        if fix:
            resp.fixes = [MOVED_TO_RETIRED]
        elif not ignore_role_warnings:
            resp.warnings.extend(role_issues)
    else:
        resp.errors.extend(role_issues)
    return resp


def validate_offices(person: Person) -> list[str]:
    errors = []
    type_counter: Counter[str] = Counter()
    seen_values: dict[str, str] = {}
    for office in person.offices:
        type_counter[office.classification] += 1
        for key, value in office.dict().items():
            if key == "classification" or key == "voice" or key == "fax" or not value:
                continue
            # reverse lookup to see if we've used this phone number/etc. before
            location_str = f"{office.classification} {key}"
            if value in seen_values:
                errors.append(
                    f"Value '{value}' used multiple times: {seen_values[value]} and {location_str}"
                )
            seen_values[value] = location_str
    # We have found legit instances where electeds have multiple offices of these types
    # if type_counter["District Office"] > 1:
    #     errors.append("Multiple district offices.")
    # if type_counter["capitol"] > 1:
    #     errors.append("Multiple capitol offices, condense to one.")
    return errors


def validate_name(
        person: Person,
        person_type: PersonType,
        fix: bool,
        ignore_role_warnings: bool,
        as_of: typing.Optional[datetime.date] = None,
) -> CheckResult:
    """some basic checks on a persons name"""
    errors = []
    fixes = []
    spaces_in_name = person.name.count(" ")
    if spaces_in_name == 1:
        given_cand, family_cand = person.name.split()
        given = person.given_name
        family = person.family_name
        if not given and not family and fix:
            person.given_name = given = given_cand
            person.family_name = family = family_cand
            fixes.append(f"set given_name={given}")
            fixes.append(f"set family_name={family}")
        if not given:
            errors.append(
                f"missing given_name that could be set to '{given_cand}', run with --fix"
            )
        if not family:
            errors.append(
                f"missing family_name that could be set to '{family_cand}', run with --fix"
            )
        # expected_name = f"{given} {family}"
        # if not errors and person.data["name"] != expected_name:
        #     errors.append(f"names do not match given={given} family={family}, but name={person.data['name']}")
    return CheckResult(errors, [], fixes)


def validate_jurisdictions(person: Person, municipalities: list[str]) -> list[str]:
    errors = []
    for role in person.roles:
        try:
            metadata.lookup(jurisdiction_id=role.jurisdiction)
        except KeyError:
            if role.jurisdiction not in municipalities:
                errors.append(f"{role.jurisdiction} is not a valid jurisdiction_id")
    return errors


_EXPECTED_DISTRICTS_TYPE = dict[str, dict[str, int]]
_ACTUAL_DISTRICTS_TYPE = defaultdict[str, defaultdict[str, list[str]]]


def get_expected_districts(
        settings: dict[str, dict],
        abbr: str,
        as_of: typing.Optional[datetime.date] = None,
        report: bool = True,
) -> _EXPECTED_DISTRICTS_TYPE:
    """
    Seats expected on ``as_of`` (default: today). With ``report=False`` nothing is
    printed and a vacancy that has expired by ``as_of`` is not an error: its seat
    simply counts again (used by the look-ahead, where the seat then shows up as
    missing on the date it matters).
    """
    today = as_of or datetime.date.today()
    expected = {}

    state = metadata.lookup(abbr=abbr)
    for chamber in state.chambers:
        chtype = (
            "legislature"
            if chamber.chamber_type == "unicameral"
            else chamber.chamber_type
        )
        expected[chtype] = {
            district.name: district.num_seats for district in chamber.districts
        }

    # remove vacancies
    vacancies = settings.get(abbr, {}).get("vacancies", [])
    if vacancies and report:
        click.secho(f"Processing {len(vacancies)} vacancies:")
    for vacancy in vacancies:
        if today < vacancy["vacant_until"]:
            expected[vacancy["chamber"]][str(vacancy["district"])] -= 1
            if report:
                click.secho(
                    "\t{chamber}-{district} (until {vacant_until})".format(**vacancy),
                    fg="green",
                )
        elif not report:
            continue
        else:
            click.secho(
                "\t{chamber}-{district} expired {vacant_until} remove & re-run".format(
                    **vacancy
                ),
                fg="red",
            )
            raise BadVacancy()

    return expected


def compare_districts(
        expected: _EXPECTED_DISTRICTS_TYPE,
        actual: _ACTUAL_DISTRICTS_TYPE,
        pending: typing.Optional[_ACTUAL_DISTRICTS_TYPE] = None,
) -> list[str]:
    """
    ``pending`` (chamber -> district -> filenames) are people who hold no active role
    yet but have one starting later: each one waives one missing seat in their
    own chamber and district. Seats with neither an active nor a pending holder,
    and every excess of holders over seats, are still errors.
    """
    errors = []

    def waived(chamber: str, district: str) -> int:
        if pending is None or chamber not in pending:
            return 0
        return len(pending[chamber].get(district, []))

    if expected.keys() != actual.keys():
        errors.append(f"expected districts for {expected.keys()}, got {actual.keys()}")
        return errors

    for chamber in expected:
        expected_districts = set(expected[chamber].keys())
        actual_districts = set(actual[chamber].keys())
        for district in sorted(expected_districts - actual_districts):
            if expected[chamber][district] > waived(chamber, district):
                errors.append(f"missing legislator for {chamber} {district}")
        for district in sorted(actual_districts - expected_districts):
            errors.append(f"extra legislator for unexpected seat {chamber} {district}")
        if pending is not None:
            for district in sorted(
                set(pending.get(chamber, {}).keys())
                - expected_districts
                - actual_districts
            ):
                errors.append(
                    f"extra legislator for unexpected seat {chamber} {district}"
                )
        for district in sorted(actual_districts & expected_districts):
            if (
                len(actual[chamber][district]) + waived(chamber, district)
                < expected[chamber][district]
            ):
                errors.append(f"missing legislator for {chamber} {district}")
            if len(actual[chamber][district]) > expected[chamber][district]:
                people = "\n\t".join(actual[chamber][district])
                errors.append(
                    f"extra legislator for {chamber} {district}:\n\t" + people
                )
    return errors


def _change_date(value: typing.Any) -> typing.Optional[datetime.date]:
    """
    The first day a start/end date takes effect. A partial date ("2027",
    "2027-03") compares like its first day, see TimeScoped.is_active.
    """
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.date.fromisoformat((value + "-01-01")[:10])
        except ValueError:
            return None
    return None


def lookahead_dates(
        people: list[Person],
        vacancies: list[dict],
        start: datetime.date,
        days: int,
) -> list[datetime.date]:
    """
    Dates after ``start``, up to ``days`` days later, on which a role starts or
    ends or a vacancy runs out: the only dates on which the result can change.
    """
    last = start + datetime.timedelta(days=days)
    found = set()
    for person in people:
        for role in person.roles:
            for value in (role.start_date, role.end_date):
                d = _change_date(value)
                if d and start < d <= last:
                    found.add(d)
    for vacancy in vacancies:
        d = _change_date(vacancy.get("vacant_until"))
        if d and start < d <= last:
            found.add(d)
    return sorted(found)


def lint_lookahead(
        abbr: str,
        settings: dict[str, dict],
        entries: list[tuple[PersonType, Path, dict[str, typing.Any]]],
        start: datetime.date,
        days: int,
) -> list[tuple[datetime.date, list[str]]]:
    """
    Re-check the date-dependent rules (roles per person, seats per district) on
    every upcoming date within ``days`` where something changes, so an overlap,
    a gap or a wrong end date is reported before the day it would turn the
    lint red. Returns (date, errors) for each date that fails.
    """
    people = []
    for person_type, filename, data in entries:
        if person_type not in (PersonType.LEGISLATIVE, PersonType.RETIRED):
            continue
        try:
            people.append((person_type, filename.name, Person(**data)))
        except ValidationError:
            continue  # reported by the normal pass
    vacancies = settings.get(abbr, {}).get("vacancies", [])
    failures = []
    for date in lookahead_dates([p for _, _, p in people], vacancies, start, days):
        v = Validator(abbr, settings, False, False, True, as_of=date, report=False)
        errors = []
        for person_type, name, person in people:
            result = validate_roles_key(person, person_type, False, True, date)
            errors.extend(f"{name}: {err}" for err in result.errors)
            v.record_legislator(person, person_type, name)
        errors.extend(
            compare_districts(v.expected, v.active_legislators, v.pending_legislators)
        )
        if errors:
            failures.append((date, errors))
    return failures


class Validator:
    def __init__(
            self,
            abbr: str,
            settings: dict,
            fix: bool,
            save_all: bool,
            ignore_role_warnings: bool,
            as_of: typing.Optional[datetime.date] = None,
            report: bool = True,
    ):
        self.fix = fix
        self.save_all = save_all
        self.ignore_role_warnings = ignore_role_warnings
        self.as_of = as_of
        self.expected = get_expected_districts(settings, abbr, as_of, report)
        self.errors: defaultdict[str, list[str]] = defaultdict(list)
        self.warnings: defaultdict[str, list[str]] = defaultdict(list)
        self.fixes: defaultdict[str, list[str]] = defaultdict(list)
        # role type -> district -> filename
        self.active_legislators: defaultdict[
            str, defaultdict[str, list[str]]
        ] = defaultdict(lambda: defaultdict(list))
        # role type -> district -> filename, for people whose only legislative
        # role starts after the lint date
        self.pending_legislators: defaultdict[
            str, defaultdict[str, list[str]]
        ] = defaultdict(lambda: defaultdict(list))
        # field name -> value -> filename
        self.duplicate_values: defaultdict[
            str, defaultdict[str, list[str]]
        ] = defaultdict(lambda: defaultdict(list))
        self.legacy_districts = legacy_districts(abbr=abbr)
        self.municipalities = [m["id"] for m in load_municipalities(abbr=abbr)]
        for m in self.municipalities:
            if not JURISDICTION_RE.match(m):
                raise ValueError(f"invalid municipality id {m}")

    def process_validator_result(
            self,
            validator_func: typing.Callable[..., CheckResult],
            person: Person,
            person_type: PersonType,
            original_filename: Path,
    ) -> None:
        result = validator_func(
            person, person_type, self.fix, self.ignore_role_warnings, self.as_of
        )
        self.errors[original_filename.name].extend(result.errors)
        self.warnings[original_filename.name].extend(result.warnings)
        if result.fixes:
            self.fixes[original_filename.name].extend(result.fixes)
            dump_obj(person, filename=original_filename)

    def validate_person(
            self,
            data: dict[str, typing.Any],
            filename: Path,
            person_type: PersonType,
    ) -> None:
        print_filename = filename.name
        try:
            person = Person(**data)
            self.errors[print_filename] = []
        except ValidationError as ve:
            self.errors[print_filename] = [
                f"  {'.'.join(str(loc) for loc in error['loc'])}: {error['msg']}"
                for error in ve.errors()
            ]
            # if we couldn't create a valid person, bail now
            return

        uid = person.id.split("/")[1]
        if uid not in print_filename:
            self.errors[print_filename].append(f"id piece {uid} not in filename")

        self.errors[print_filename].extend(
            validate_jurisdictions(person, self.municipalities)
        )

        # looser validation for upstream-maintained unitedstates.io data
        if "/us/legislature" not in str(filename):
            self.errors[print_filename].extend(validate_offices(person))

        self.process_validator_result(validate_roles_key, person, person_type, filename)
        self.process_validator_result(validate_name, person, person_type, filename)

        if person_type == PersonType.RETIRED:
            self.errors[print_filename].extend(self.validate_old_district_names(person))

        # check duplicate IDs
        self.duplicate_values["openstates"][person.id].append(print_filename)
        for scheme, value in person.ids.dict().items():
            if value:
                self.duplicate_values[scheme][value].append(print_filename)
        for ident in person.other_identifiers:
            self.duplicate_values[ident.scheme][ident.identifier].append(print_filename)

        self.record_legislator(person, person_type, print_filename)

        # special case for the auto-retirement fix
        if MOVED_TO_RETIRED in self.fixes[print_filename]:
            retire_file(filename)

        if self.save_all:
            # save person if save_all, will re-order fields/etc.
            click.secho(f"re-saving {filename}", fg="green")
            dump_obj(person, filename=filename)

    def record_legislator(
            self, person: Person, person_type: PersonType, print_filename: str
    ) -> None:
        """Count a legislative person toward their seat on the lint date."""
        if person_type != PersonType.LEGISLATIVE:
            return
        role_type = district = None
        for role in person.roles:
            if role.is_active(self.as_of):
                role_type = role.type
                district = role.district
                break
        if role_type is None:
            pending = pending_legislative_roles(person, self.as_of)
            if pending:
                self.pending_legislators[str(pending[0].type)][
                    str(pending[0].district)
                ].append(print_filename)
                # make sure the chamber is known even if nobody holds a seat yet
                self.active_legislators[str(pending[0].type)]
                return
        self.active_legislators[str(role_type)][str(district)].append(print_filename)

    def validate_old_district_names(self, person: Person) -> list[str]:
        errors = []
        for role in person.roles:
            if (
                    role.district
                    and role.district not in self.expected[role.type]
                    and role.district not in self.legacy_districts[role.type]
            ):
                errors.append(f"unknown district name: {role.type} {role.district}")
        return errors

    def check_duplicates(self) -> list[str]:
        """
        duplicates should already be stored in self.duplicate_values
        this method just needs to turn them into errors
        """
        errors = []
        for key, values in self.duplicate_values.items():
            for value, instances in values.items():
                if len(instances) > 1:
                    if len(instances) > 3:
                        instance_str = ", ".join(instances[:3])
                        instance_str += " and {} more...".format(len(instances) - 3)
                    else:
                        instance_str = ", ".join(instances)
                    errors.append(f'duplicate {key}: "{value}" {instance_str}')
        return errors

    def print_validation_report(self, verbose: bool) -> int:  # pragma: no cover
        error_count = 0

        for fn, errors in self.errors.items():
            warnings = self.warnings[fn]
            fixes = self.fixes[fn]
            if errors or warnings or fixes:
                click.echo(fn)
                for fix in fixes:
                    click.secho(" " + fix, fg="green")
                for err in errors:
                    click.secho(" " + err, fg="red")
                    error_count += 1
                for warning in warnings:
                    click.secho(" " + warning, fg="yellow")
            if not errors and verbose > 0:
                click.secho(fn + " OK!", fg="green")

        for err in self.check_duplicates():
            click.secho(err, fg="red")
            error_count += 1

        errors = compare_districts(
            self.expected, self.active_legislators, self.pending_legislators
        )
        for err in errors:
            click.secho(err, fg="red")
            error_count += 1

        return error_count
