"""OPEN-1507: Ohio's comparison text leaves out the version-name line ("As Introduced", "As Adopted by the House"...)
that opens every Ohio text, so two versions that differ only in that name compare as empty.

The fixtures in fixtures/open1507_oh are real stored Ohio texts (Mac replica, 2026-12-10, 136th General Assembly): HR 1
(As Offered, then As Adopted by the House: only the name differs) and SR 222 (As Introduced, then As Adopted by the
Senate: the name and one added Cosponsor line).
"""

import ast
import difflib
import importlib
import pathlib

import pytest

from openstates import ddp_states
from openstates.cli.text_extract import apply_prediff_cleaning

oh = importlib.import_module("openstates.ddp_states.oh")

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1507_oh"
KWARGS = dict(is_bill=False, prior_media_type="text/html", cur_media_type="text/html")


def _pair(name):
    with open(FIXTURES / f"{name}_prior.txt", newline="") as p, open(FIXTURES / f"{name}_current.txt", newline="") as c:
        return p.read(), c.read()


def _diff(prior, raw, state="Ohio"):
    prior, raw = apply_prediff_cleaning(prior, raw, jurisdiction_name=state, **KWARGS)
    return "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))


def _changed(diff):
    return [line for line in diff.split("\n") if line[:1] in "+-" and not line.startswith(("+++", "---"))]


def test_two_versions_that_differ_only_in_their_name_compare_as_empty():
    prior, raw = _pair("name_only")
    assert prior.splitlines()[0] == "As Offered" and raw.splitlines()[0] == "As Adopted by the House"
    assert _diff(prior, raw) == ""


def test_a_real_change_next_to_the_name_is_kept():
    prior, raw = _pair("name_and_text")
    assert _changed(_diff(prior, raw)) == ["+Cosponsor: Senator Patton"]


def test_the_name_lines_were_the_only_difference_before():
    prior, raw = _pair("name_only")
    assert _changed("\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))) == [
        "-As Offered",
        "+As Adopted by the House",
    ]


@pytest.mark.parametrize(
    "name",
    [
        "As Introduced",
        "As Offered",
        "As Enrolled",
        "As Adopted by the House",
        "As Adopted by the Senate",
        "As Passed by the House",
        "As Concurred by the Senate",
        "As Reported by the Senate Armed Services, Veterans Affairs and Public Safety Committee",
        "As Reported by the Committee of Conference",
        "As Re-Referred by the House Rules and Reference Committee",
        "As Re-Referred to the Senate Finance Committee",
        "As Re-reported by the Senate Education Committee",
        "As Referred by the House Rules and Reference Committee",
        "As Pending in the Senate Energy Committee",
        "As Recommitted to the Senate Education Committee",
        "As Reconsidered and Passed by the House",
    ],
)
def test_every_name_shape_seen_on_the_replica_is_dropped(name):
    assert oh._clean_oh_text(f"{name}\n136th General Assembly\nBill text") == "136th General Assembly\nBill text"


def test_only_the_first_line_is_dropped_and_only_when_it_is_a_name():
    # a name anywhere else is bill text
    middle = "136th General Assembly\nAs Introduced\nBill text"
    assert oh._clean_oh_text(middle) == middle
    # the 149 stored texts that open "(136th General Assembly)" have no name line: nothing is dropped
    cover = "(136th General Assembly)\n(Substitute House Bill Number 1)\nAN ACT"
    assert oh._clean_oh_text(cover) == cover
    # a first line that starts "As" but is not a version name
    prose = "As the sponsor sees fit, the Director shall act.\nBill text"
    assert oh._clean_oh_text(prose) == prose
    # a name with words after it that make it a sentence is not the name line
    assert oh._clean_oh_text("Reported by the House Finance Committee\nx") == "Reported by the House Finance Committee\nx"


@pytest.mark.parametrize(
    "line",
    [
        "As reported by the committee, the amount shall be paid.",
        "As Reported by the House Finance Committee, the amount shall be paid.",
        "As passed by the General Assembly, this section applies.",
        "As Passed by the House, the bill",
        "As pending litigation may affect the Director, the Director shall act.",
        "As Pending in the Senate Energy Committee until the Director acts",
        "As Adopted by the House of Representatives of the State",
        "As Referred to the Governor",
        "As Introduced in the 136th General Assembly",
        "As Introduced.",
    ],
)
def test_first_line_prose_that_starts_like_a_name_is_kept(line):
    assert oh._clean_oh_text(f"{line}\nBill text") == f"{line}\nBill text"


def test_a_text_that_is_only_a_name_and_an_empty_text():
    assert oh._clean_oh_text("As Introduced") == ""
    assert oh._clean_oh_text("") == ""


def test_both_sides_are_cleaned_and_the_stored_text_is_not_changed():
    prior, raw = _pair("name_and_text")
    cleaned = oh.clean_text(prior, raw, **KWARGS)
    assert cleaned == (prior.split("\n", 1)[1], raw.split("\n", 1)[1])
    assert prior.startswith("As Introduced\n") and raw.startswith("As Adopted by the Senate\n")


def test_no_other_state_is_changed():
    prior, raw = _pair("name_only")
    # Michigan's cleaner still sees the name lines: it never drops line 1 of an "As ..." text
    mi_prior, mi_raw = apply_prediff_cleaning(prior, raw, jurisdiction_name="Michigan", **KWARGS)
    assert mi_prior.splitlines()[0] == "As Offered" and mi_raw.splitlines()[0] == "As Adopted by the House"
    # a state with no cleaner of its own gets its text unchanged
    assert ddp_states.state_rule("MN", "clean_text") is None
    assert apply_prediff_cleaning(prior, raw, jurisdiction_name="Minnesota", **KWARGS) == (prior, raw)
    # Ohio's is its own function, and no other state's cleaner is it
    assert ddp_states.state_rule("OH", "clean_text") is oh.clean_text
    others = {k: v for k, v in ddp_states.state_values("clean_text").items() if k != "oh"}
    assert all(v is not oh.clean_text for v in others.values())


def test_clean_text_calls_exactly_one_underscored_function():
    """The drift check in ddp-open-states (check-jurisdiction-drift.py, `ddp_states_cleaner_table`) reads a state's
    `clean_text` from the AST: exactly one underscored function may be called in it, and the manifest's
    `quality.diff_cleaner` is that name without the underscore (`clean_oh_text`)."""
    tree = ast.parse(pathlib.Path(oh.__file__).read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "clean_text")
    called = {
        inner.func.id
        for inner in ast.walk(fn)
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id.startswith("_")
    }
    assert called == {"_clean_oh_text"}
