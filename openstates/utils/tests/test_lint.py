import pytest  # type: ignore
import datetime
from pathlib import Path
from openstates.utils.people.lint_people import (
    validate_name,
    validate_roles,
    validate_offices,
    get_expected_districts,
    compare_districts,
    Validator,
    BadVacancy,
    PersonType,
    validate_roles_key,
    lint_lookahead,
    lookahead_dates,
)  # noqa
from openstates.models.people import Person, Role, Party, Office


EXAMPLE_OCD_JURISDICTION_ID = "ocd-jurisdiction/country:us/government"
EXAMPLE_OCD_PERSON_ID = "ocd-person/12345678-0000-1111-2222-1234567890ab"
EXAMPLE_OCD_ORG_ID = "ocd-organization/00001111-2222-3333-aaaa-444455556666"


@pytest.mark.parametrize(
    "person,expected",
    [
        (Person(id=EXAMPLE_OCD_PERSON_ID, name="Phillip J Swoozle", roles=[]), []),
        (
            Person(id=EXAMPLE_OCD_PERSON_ID, name="Phillip Swoozle", roles=[]),
            [
                "missing given_name that could be set to 'Phillip', run with --fix",
                "missing family_name that could be set to 'Swoozle', run with --fix",
            ],
        ),
        (
            Person(
                id=EXAMPLE_OCD_PERSON_ID,
                name="Phillip Swoozle",
                given_name="Phil",
                roles=[],
            ),
            [
                "missing family_name that could be set to 'Swoozle', run with --fix",
            ],
        ),
        (
            Person(
                id=EXAMPLE_OCD_PERSON_ID,
                name="Phillip Swoozle",
                given_name="Phil",
                family_name="Swoozle",
                roles=[],
            ),
            [],
        ),
    ],
)
def test_validate_name_errors(person, expected):
    assert validate_name(person, PersonType.LEGISLATIVE, fix=False, ignore_role_warnings=False).errors == expected
    assert validate_name(person, PersonType.LEGISLATIVE, fix=False, ignore_role_warnings=False).warnings == []
    assert validate_name(person, PersonType.LEGISLATIVE, fix=False, ignore_role_warnings=False).fixes == []


def test_validate_name_fixes():
    person = Person(id=EXAMPLE_OCD_PERSON_ID, name="Phillip Swoozle", roles=[])
    result = validate_name(person, PersonType.LEGISLATIVE, fix=True, ignore_role_warnings=False)
    assert result.errors == []
    assert len(result.fixes) == 2
    assert person.given_name == "Phillip"
    assert person.family_name == "Swoozle"

    # no fixes on an OK name
    result = validate_name(person, PersonType.LEGISLATIVE, fix=True, ignore_role_warnings=False)
    assert result.errors == result.fixes == []


@pytest.mark.parametrize(
    "roles,expected",
    [
        (
            [Role(type="lower", jurisdiction=EXAMPLE_OCD_JURISDICTION_ID, district=3)],
            [],
        ),
        (
            [
                Role(
                    type="upper", jurisdiction=EXAMPLE_OCD_JURISDICTION_ID, district=3
                ),
                Role(
                    type="lower", jurisdiction=EXAMPLE_OCD_JURISDICTION_ID, district=3
                ),
            ],
            ["2 active roles"],
        ),
        ([], ["no active roles"]),
        (
            [
                Role(
                    type="governor",
                    jurisdiction=EXAMPLE_OCD_JURISDICTION_ID,
                    end_date="1990",
                )
            ],
            ["no active roles"],
        ),
    ],
)
def test_validate_roles_roles(roles, expected):
    person = Person(
        id=EXAMPLE_OCD_PERSON_ID,
        name="Example Person",
        roles=roles,
        party=[Party(name="Republican")],
    )
    assert validate_roles(person, "roles") == expected


@pytest.mark.parametrize(
    "roles,expected",
    [
        (
            [Role(type="lower", jurisdiction=EXAMPLE_OCD_JURISDICTION_ID, district=3)],
            ["1 active roles on retired person"],
        ),
        (
            [
                Role(
                    type="upper", jurisdiction=EXAMPLE_OCD_JURISDICTION_ID, district=3
                ),
                Role(
                    type="lower", jurisdiction=EXAMPLE_OCD_JURISDICTION_ID, district=3
                ),
            ],
            ["2 active roles on retired person"],
        ),
        ([], []),
        (
            [
                Role(
                    type="governor",
                    jurisdiction=EXAMPLE_OCD_JURISDICTION_ID,
                    end_date="1990",
                )
            ],
            [],
        ),
    ],
)
def test_validate_roles_retired(roles, expected):
    person = Person(
        id=EXAMPLE_OCD_PERSON_ID,
        name="Example Person",
        roles=roles,
        party=[Party(name="Republican")],
    )
    assert validate_roles(person, "roles", retired=True) == expected


@pytest.mark.parametrize(
    "offices,expected",
    [
        ([], []),
        (
            [
                {"classification": "district", "voice": "111-222-4333"},
                {"classification": "district", "voice": "555-555-5555"},
            ],
            [],
        ),
    ],
)
def test_validate_offices(offices, expected):
    person = Person(
        id=EXAMPLE_OCD_PERSON_ID,
        name="Example Person",
        roles=[],
        offices=[Office(**c) for c in offices],
    )
    assert validate_offices(person) == expected


def test_get_expected_districts():
    expected = get_expected_districts({}, "ne")
    assert len(expected["legislature"]) == 49
    assert expected["legislature"]["1"] == 1

    expected = get_expected_districts({}, "md")
    print(expected)
    assert expected["lower"]["43A"] == 2
    assert expected["lower"]["43B"] == 1


def test_expected_districts_vacancies():
    vacancies = {
        "ne": {
            "vacancies": [
                {
                    "chamber": "legislature",
                    "district": "1",
                    "vacant_until": datetime.date(2100, 1, 1),
                }
            ]
        }
    }
    expected = get_expected_districts(vacancies, "ne")
    assert expected["legislature"]["1"] == 0

    with pytest.raises(BadVacancy):
        get_expected_districts(
            {
                "ne": {
                    "vacancies": [
                        {
                            "chamber": "upper",
                            "district": "2",
                            "vacant_until": datetime.date(2000, 1, 1),
                        }
                    ]
                }
            },
            "ne",
        )


@pytest.mark.parametrize(
    "expected,actual,errors",
    [
        ({"A": 1, "B": 1}, {"A": ["a"], "B": ["a"]}, 0),  # good
        ({"A": 1}, {"A": ["a"], "B": ["a"]}, 1),  # extra district
        ({"A": 1, "B": 1}, {"A": ["a"]}, 1),  # missing district
        ({"A": 1, "B": 1}, {"A": [], "B": ["a"]}, 1),  # missing leg
    ],
)
def test_compare_districts(expected, actual, errors):
    e = compare_districts({"upper": expected}, {"upper": actual})
    assert len(e) == errors


def test_compare_districts_overfill():
    expected = {"A": 1}
    actual = {"A": ["Anne", "Bob"]}
    e = compare_districts({"upper": expected}, {"upper": actual})
    assert len(e) == 1
    assert "Anne" in e[0]
    assert "Bob" in e[0]


def test_person_duplicates():
    v = Validator("ak", {}, False, False, False)

    people = [
        # duplicates across people
        {
            "id": "ocd-person/11111111-1111-1111-1111-111111111111",
            "name": "One",
            "ids": {"twitter": "no-twitter", "youtube": "fake"},
            "roles": [],
        },
        {
            "id": "ocd-person/22222222-2222-2222-2222-222222222222",
            "name": "Two",
            "ids": {"twitter": "no-twitter", "youtube": "fake"},
            "roles": [],
        },
        # duplicate on same person
        {
            "id": "ocd-person/33333333-3333-3333-3333-333333333333",
            "name": "Three",
            "ids": {"twitter": "no-twitter"},
            "other_identifiers": [
                {"scheme": "external_service_id", "identifier": "XYZ"},
                {"scheme": "external_service_id", "identifier": "XYZ"},
            ],
            "roles": [],
        },
        {
            "id": "ocd-person/44444444-4444-4444-4444-444444444444",
            "name": "Four",
            "ids": {"twitter": "no-twitter"},
            "roles": [],
        },
    ]
    for p in people:
        v.validate_person(p, Path(p["name"] + ".yml"), PersonType.LEGISLATIVE)
    errors = v.check_duplicates()
    assert len(errors) == 3
    assert 'duplicate youtube: "fake" One.yml, Two.yml' in errors
    assert 'duplicate external_service_id: "XYZ" Three.yml, Three.yml' in errors
    assert (
        'duplicate twitter: "no-twitter" One.yml, Two.yml, Three.yml and 1 more...'
        in errors
    )


def test_filename_id_test():
    person = dict(
        id=EXAMPLE_OCD_PERSON_ID,
        name="Jane Smith",
        roles=[],
    )
    v = Validator("ak", {}, False, False, False)
    v.validate_person(person, Path("bad-filename"), PersonType.LEGISLATIVE)
    for err in v.errors["bad-filename"]:
        if "not in filename" in err:
            break
    else:
        raise AssertionError("did not check for id in filename")


# --- future-dated roles, --date and the look-ahead -----------------------------------

D = datetime.date
# a start date near enough to be "pending" whatever day the tests run
SOON = (datetime.date.today() + datetime.timedelta(days=90)).isoformat()
EARLIER = (datetime.date.today() + datetime.timedelta(days=60)).isoformat()
NE = "ocd-jurisdiction/country:us/state:ne/government"


def _person(n, roles, party=True):
    return {
        "id": f"ocd-person/{n:08d}-0000-1111-2222-1234567890ab",
        "name": f"Person {n}",
        "given_name": "Person",
        "family_name": str(n),
        "party": [{"name": "Republican"}] if party else [],
        "roles": roles,
    }


def _role(district, start="", end=""):
    r = {"type": "legislature", "district": str(district), "jurisdiction": NE}
    if start:
        r["start_date"] = start
    if end:
        r["end_date"] = end
    return r


def _person_obj(roles):
    return Person(**_person(1, roles))


def test_is_active_as_of():
    role = Role(type="legislature", jurisdiction=NE, district="1",
                start_date="2030-01-01", end_date="2031-01-01")
    assert not role.is_active()  # today is before 2030
    assert role.is_active(D(2030, 1, 1))  # start inclusive
    assert role.is_active(D(2030, 12, 31))
    assert not role.is_active(D(2031, 1, 1))  # end exclusive
    assert not role.is_active(D(2029, 12, 31))


def test_validate_roles_as_of():
    person = _person_obj([_role(1, start="2030-01-01")])
    assert validate_roles(person, "roles") == ["no active roles"]
    assert validate_roles(person, "roles", as_of=D(2030, 1, 1)) == []
    assert validate_roles(person, "roles", retired=True, as_of=D(2030, 1, 1)) == [
        "1 active roles on retired person"
    ]


def test_pending_person_is_a_note_not_an_error():
    person = _person_obj([_role(1, start=SOON)])
    result = validate_roles_key(person, PersonType.LEGISLATIVE, False, False)
    assert result.errors == []
    assert result.warnings == ["pending: starts " + SOON]
    # --ignore-role-warnings silences the note, still no error
    result = validate_roles_key(person, PersonType.LEGISLATIVE, False, True)
    assert result.errors == result.warnings == []


def test_person_with_only_past_roles_still_errors():
    person = _person_obj([_role(1, start="2000-01-01", end="2001-01-01")])
    result = validate_roles_key(person, PersonType.LEGISLATIVE, False, False)
    assert result.errors == ["no active roles"]


def test_pending_person_whose_role_is_not_legislative_still_errors():
    person = _person_obj(
        [{"type": "governor", "jurisdiction": NE, "start_date": SOON,
          "end_date": "2100-01-01"}]
    )
    result = validate_roles_key(person, PersonType.LEGISLATIVE, False, False)
    assert result.errors == ["no active roles"]


def _validator(people, settings=None, as_of=None):
    v = Validator("ne", settings or {}, False, False, False, as_of=as_of)
    for p in people:
        v.validate_person(p, Path(f"{p['id'].split('/')[1]}.yml"), PersonType.LEGISLATIVE)
    return v


def _all_seats_but_one(missing="1"):
    people = []
    for d in range(1, 50):
        if str(d) != missing:
            people.append(_person(100 + d, [_role(d, start="2020-01-01")]))
    return people


def _seat_errors(v):
    from openstates.utils.people.lint_people import compare_districts

    return compare_districts(v.expected, v.active_legislators, v.pending_legislators)


def test_pending_person_waives_the_seat():
    people = _all_seats_but_one() + [_person(1, [_role(1, start=SOON)])]
    v = _validator(people)
    assert not any(v.errors.values())
    assert _seat_errors(v) == []


def test_seat_with_no_holder_and_no_pending_still_errors():
    v = _validator(_all_seats_but_one())
    assert _seat_errors(v) == ["missing legislator for legislature 1"]


def test_pending_person_for_another_district_does_not_waive():
    people = _all_seats_but_one() + [_person(1, [_role(2, start=SOON)])]
    v = _validator(people)
    assert _seat_errors(v) == ["missing legislator for legislature 1"]


def test_pending_persons_waive_only_as_many_seats_as_they_are():
    # district 1 has one seat; the vacancy line takes it to zero, a pending
    # person on top of the vacancy is not an error today, and nothing else is hidden
    people = _all_seats_but_one() + [_person(1, [_role(1, start=SOON)])]
    v = _validator(people)
    assert _seat_errors(v) == []
    people = _all_seats_but_one(missing="1")
    people = [p for p in people if p["name"] != "Person 105"] + [
        _person(5, [_role(5, start=SOON)])
    ]
    v = _validator(people)  # districts 1 and 5 missing, one pending (5)
    assert _seat_errors(v) == ["missing legislator for legislature 1"]


def test_pending_person_in_unexpected_district_errors():
    people = _all_seats_but_one(missing="none") + [
        _person(1, [_role(77, start=SOON)])
    ]
    v = _validator(people)
    assert _seat_errors(v) == ["extra legislator for unexpected seat legislature 77"]


def test_date_moves_validation():
    p = _person(1, [_role(1, start=SOON)])
    v = _validator([p], as_of=datetime.date.fromisoformat(SOON))
    assert v.pending_legislators == {}
    assert list(v.active_legislators["legislature"]) == ["1"]
    assert not any(v.warnings.values())
    # before the start date the same person is pending, not active
    v = _validator([p])
    assert list(v.pending_legislators["legislature"]) == ["1"]
    assert list(v.active_legislators["legislature"]) == []


def test_date_moves_vacancy_expiry():
    settings = {
        "ne": {
            "vacancies": [
                {"chamber": "legislature", "district": "1", "vacant_until": D(2050, 1, 1)}
            ]
        }
    }
    assert get_expected_districts(settings, "ne", D(2049, 12, 31))["legislature"]["1"] == 0
    with pytest.raises(BadVacancy):
        get_expected_districts(settings, "ne", D(2050, 1, 1))
    # not reporting: the seat counts again instead of aborting
    quiet = get_expected_districts(settings, "ne", D(2050, 1, 1), report=False)
    assert quiet["legislature"]["1"] == 1


def _entries(people, person_type=PersonType.LEGISLATIVE):
    return [(person_type, Path(f"p{i}.yml"), p) for i, p in enumerate(people)]


def test_lookahead_dates():
    people = [
        Person(**_person(1, [_role(1, start="2027-01-06", end="2028-01-01")])),
        Person(**_person(2, [_role(2, start="2027", end="2027-03")])),
        Person(**_person(3, [_role(3, start="2020-01-01")])),
    ]
    vac = [{"vacant_until": D(2027, 2, 1)}, {"vacant_until": D(2030, 1, 1)}]
    assert lookahead_dates(people, vac, D(2026, 12, 3), 100) == [
        D(2027, 1, 1),
        D(2027, 1, 6),
        D(2027, 2, 1),
        D(2027, 3, 1),
    ]
    assert lookahead_dates(people, vac, D(2026, 12, 3), 10) == []


def test_lookahead_catches_overlap():
    # predecessor has no end date: fine today, two holders once the winner starts
    people = _all_seats_but_one(missing="none")
    people.append(_person(1, [_role(1, start="2027-01-06")]))
    failures = lint_lookahead("ne", {}, _entries(people), D(2026, 12, 3), 60)
    assert [d for d, _ in failures] == [D(2027, 1, 6)]
    assert any("extra legislator for legislature 1" in e for e in failures[0][1])


def test_lookahead_catches_gap_when_role_ends_without_successor():
    people = _all_seats_but_one(missing="1")
    people.append(_person(1, [_role(1, start="2020-01-01", end="2027-01-01")]))
    failures = lint_lookahead("ne", {}, _entries(people), D(2026, 12, 3), 60)
    assert [d for d, _ in failures] == [D(2027, 1, 1)]
    assert any(e.endswith(": no active roles") for e in failures[0][1])


def test_lookahead_green_when_vacancy_is_filled_on_the_day():
    people = _all_seats_but_one(missing="1")
    people.append(_person(1, [_role(1, start="2027-01-06")]))
    settings = {
        "ne": {
            "vacancies": [
                {"chamber": "legislature", "district": "1", "vacant_until": D(2027, 1, 6)}
            ]
        }
    }
    assert lint_lookahead("ne", settings, _entries(people), D(2026, 12, 3), 60) == []


def test_lookahead_catches_retired_file_with_active_role():
    retired = _person(9, [_role(5, start="2027-01-01")])
    people = _entries(_all_seats_but_one(missing="none"))
    people += _entries([retired], PersonType.RETIRED)
    failures = lint_lookahead("ne", {}, people, D(2026, 12, 3), 60)
    assert [d for d, _ in failures] == [D(2027, 1, 1)]
    assert any("active roles on retired person" in e for e in failures[0][1])


def test_lookahead_catches_vacancy_running_out():
    people = _all_seats_but_one(missing="1")
    settings = {
        "ne": {
            "vacancies": [
                {"chamber": "legislature", "district": "1", "vacant_until": D(2027, 1, 20)}
            ]
        }
    }
    failures = lint_lookahead("ne", settings, _entries(people), D(2026, 12, 3), 60)
    assert [d for d, _ in failures] == [D(2027, 1, 20)]
    assert failures[0][1] == ["missing legislator for legislature 1"]


def test_lookahead_window_is_respected():
    people = _all_seats_but_one(missing="none")
    people.append(_person(1, [_role(1, start="2027-01-06")]))
    assert lint_lookahead("ne", {}, _entries(people), D(2026, 12, 3), 30) == []


def test_lookahead_includes_the_last_day():
    people = _all_seats_but_one(missing="none")
    people.append(_person(1, [_role(1, start="2027-01-06")]))
    start = D(2026, 12, 7)
    assert lint_lookahead("ne", {}, _entries(people), start, 29) == []
    assert [d for d, _ in lint_lookahead("ne", {}, _entries(people), start, 30)] == [
        D(2027, 1, 6)
    ]


def _write_people_dir(tmp_path, people):
    import yaml

    state = tmp_path / "data" / "ne"
    for sub in ("legislature", "retired", "executive", "municipalities"):
        (state / sub).mkdir(parents=True)
    (tmp_path / "settings.yml").write_text("{}\n")
    for p in people:
        name = p["name"].replace(" ", "-") + "-" + p["id"].split("/")[1] + ".yml"
        (state / "legislature" / name).write_text(yaml.safe_dump(p))


def _run_lint(monkeypatch, tmp_path, *args):
    from click.testing import CliRunner
    from openstates.cli.people import lint

    monkeypatch.setenv("OS_PEOPLE_DIRECTORY", str(tmp_path))
    return CliRunner().invoke(lint, ["ne", "--no-municipal", *args])


def test_cli_future_only_person_is_green_and_lookahead_names_the_date(
    monkeypatch, tmp_path
):
    people = _all_seats_but_one(missing="none") + [
        _person(1, [_role(1, start=SOON)])
    ]
    # district 1 has a current holder who never ends: overlap from SOON
    _write_people_dir(tmp_path, people)
    assert _run_lint(monkeypatch, tmp_path).exit_code == 0
    assert _run_lint(monkeypatch, tmp_path, "--lookahead-days", "5").exit_code == 0
    # --date moves the lint date: on SOON the overlap is a plain error
    result = _run_lint(monkeypatch, tmp_path, "--date", SOON)
    assert result.exit_code == 99
    assert "extra legislator for legislature 1" in result.output
    result = _run_lint(
        monkeypatch, tmp_path, "--date", EARLIER, "--lookahead-days", "60"
    )
    assert result.exit_code == 99
    assert f"on {SOON} (look-ahead)" in result.output
    assert "extra legislator for legislature 1" in result.output


def test_cli_rejects_a_bad_date(monkeypatch, tmp_path):
    _write_people_dir(tmp_path, [])
    result = _run_lint(monkeypatch, tmp_path, "--date", "next tuesday")
    assert result.exit_code == 2
    assert "YYYY-MM-DD" in result.output


def test_start_date_far_in_the_future_is_not_pending():
    # a typo like 2072 must not silently waive a seat: the person is an error
    person = _person_obj([_role(1, start="2072-01-01")])
    result = validate_roles_key(person, PersonType.LEGISLATIVE, False, False)
    assert result.errors == ["no active roles"]
    assert result.warnings == []


def test_start_date_at_the_limit_is_still_pending():
    from openstates.utils.people.lint_people import MAX_PENDING_DAYS

    edge = (datetime.date.today() + datetime.timedelta(days=MAX_PENDING_DAYS)).isoformat()
    person = _person_obj([_role(1, start=edge)])
    result = validate_roles_key(person, PersonType.LEGISLATIVE, False, False)
    assert result.errors == []
    beyond = (
        datetime.date.today() + datetime.timedelta(days=MAX_PENDING_DAYS + 1)
    ).isoformat()
    person = _person_obj([_role(1, start=beyond)])
    result = validate_roles_key(person, PersonType.LEGISLATIVE, False, False)
    assert result.errors == ["no active roles"]
