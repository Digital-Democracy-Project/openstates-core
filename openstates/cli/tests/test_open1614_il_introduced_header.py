"""OPEN-1614: Illinois's Introduced paper prints a header (sponsor line, "SYNOPSIS AS INTRODUCED:", statute citations,
synopsis) that the Engrossed and Enrolled papers do not, so a comparison read it as a removed change. The pre-diff
cleaner (`ddp_states/il.py`, `_clean_il_text`) drops it.

The fixtures are real stored texts of the 104th General Assembly (the reader's output, change marks and all), HB 5011
and SB 3645 whole, the rest cut to their first lines; they were measured in the production replica on 2026-12-11.
"""

from pathlib import Path

import pytest

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states import il
from openstates.fulltext.il import without_change_marks

FIXTURES = Path(__file__).parent / "fixtures" / "open1614_il"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text()


def _compare(prior: str, current: str) -> str:
    return _compare_texts(
        prior,
        current,
        jurisdiction_name="Illinois",
        is_bill=True,
        prior_media_type="text/html",
        cur_media_type="text/html",
    )


@pytest.mark.parametrize("bill", ["hb5011", "sb3645"])
def test_header_only_change_gives_an_empty_comparison(bill):
    """HB 5011 and SB 3645, Introduced to Engrossed: the whole old comparison was the removed header block."""
    introduced, engrossed = _read(f"{bill}_introduced.txt"), _read(f"{bill}_engrossed.txt")
    assert _compare(introduced, engrossed) == ""


def test_the_header_is_all_that_goes():
    text = _read("hb5011_introduced.txt")
    cleaned = il._clean_il_text(text)
    # sponsor line, SYNOPSIS line, one citation, the synopsis: four lines
    assert cleaned == "\n".join(without_change_marks(text).split("\n")[4:])
    assert cleaned.startswith("    AN ACT concerning local government.\n    Be it enacted")
    assert "SYNOPSIS" not in cleaned and "Introduced 2/10/2026" not in cleaned


def test_a_real_change_after_the_header_still_shows():
    introduced = _read("sb3645_introduced.txt")
    changed = introduced.replace("Be it enacted by the People", "Be it enacted by all the People")
    diff = _compare(introduced, changed)
    assert "-    Be it enacted by the People" in diff and "+    Be it enacted by all the People" in diff
    assert "SYNOPSIS" not in diff


@pytest.mark.parametrize(
    "name, body_start",
    [
        ("approp_introduced_head.txt", "    AN ACT concerning appropriations."),  # synopsis of several lines, amounts
        ("wrapped_sponsor_head.txt", "    AN ACT concerning State government."),  # "Introduced <date>___, by" wraps
        ("hjcr_introduced_head.txt", "HOUSE JOINT RESOLUTION"),  # a joint resolution's body starts at its title
    ],
)
def test_header_shapes_end_where_the_body_begins(name, body_start):
    assert il._clean_il_text(_read(name)).split("\n")[0] == body_start


@pytest.mark.parametrize(
    "name",
    [
        "hr713_house_amendment_001.txt",  # amendment to a resolution
        "hr713_enrolled.txt",  # a resolution
        "hb4_house_amendment_001.txt",  # an amendment paper: sponsor line, "Filed:", "AMENDMENT TO HOUSE BILL 4"
        "hb5011_engrossed.txt",  # a bill paper with no header
    ],
)
def test_papers_without_the_header_are_untouched(name):
    text = _read(name)
    assert il._clean_il_text(text) == without_change_marks(text)


@pytest.mark.parametrize(
    "text",
    [
        "Introduced 1/1/2025, by Rep. A\nno synopsis line\n    AN ACT concerning x.\n",  # not the header shape
        "Introduced 1/1/2025, by Rep. A\nSYNOPSIS AS INTRODUCED:\nBe it enacted by the People\n    AN ACT x\n",
        "Introduced 1/1/2025, by Rep. A\nSYNOPSIS AS INTRODUCED:\n    synopsis only, no body start\n",
    ],
)
def test_text_that_is_not_the_header_shape_is_left_alone(text):
    assert il._clean_il_text(text) == without_change_marks(text)


def test_the_body_of_an_introduced_text_is_what_the_old_cleaner_gave():
    """Acceptance 1 on the fixtures; the all-rows run is in the PR body."""
    for name in ["hb5011_introduced.txt", "sb3645_introduced.txt"]:
        old = without_change_marks(_read(name)).split("\n")
        new = il._clean_il_text(_read(name)).split("\n")
        assert old[len(old) - len(new) :] == new
        assert old[0].startswith("Introduced") and len(old) > len(new)
