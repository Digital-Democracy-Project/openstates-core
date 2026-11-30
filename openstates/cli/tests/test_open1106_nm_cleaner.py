"""OPEN-1106: New Mexico's pre-diff cleaner drops the header block, page lines, tracking numbers and the running bill
tag, and reflows, so a different wrap width or spacing is not a change.

The fixtures in fixtures/open1106_nm are whole real stored texts from the Mac replica (New Mexico, 2026 regular
session): SB 38's introduced text with the FS substitute compared against it, that substitute with the Final Version
compared against it, and SB 30's introduced text with its Final Version (the same words, a different header and wrap).
"""

import ast
import collections
import pathlib

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import nm, state_rule

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1106_nm"
KW = dict(is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")


def _read(name):
    return (FIXTURES / name).read_text()


def _compare(prior, raw, state="New Mexico"):
    return _compare_texts(prior, raw, jurisdiction_name=state, **KW)


def _changed_lines(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def _net_words(diff):
    minus = collections.Counter(w for line in _changed_lines(diff) if line[0] == "-" for w in line[1:].split())
    plus = collections.Counter(w for line in _changed_lines(diff) if line[0] == "+" for w in line[1:].split())
    return minus - plus, plus - minus


def test_the_same_bill_printed_with_a_different_header_and_wrap_is_no_change():
    prior, raw = _read("empty_sb30_prior.txt"), _read("empty_sb30_cur.txt")
    # Without the cleaner the Final Version's missing header and different wrap read as changed lines.
    assert len(_changed_lines(_compare(prior, raw, "Nowhere"))) > 10
    assert _compare(prior, raw) == ""


def test_a_real_change_between_substitute_and_final_version_is_all_that_is_left():
    prior, raw = _read("sb38_fs_to_final_prior.txt"), _read("sb38_fs_to_final_cur.txt")
    removed, added = _net_words(_compare(prior, raw))
    # The final text drops section 2 and rewords the title ("SECTION 6; PROVIDING A DELAYED" -> "SECTION 6 TO REMOVE
    # THE DELAYED"): nothing else.
    assert set(removed) >= {"SECTION", "2.", "DELAYED", "REPEAL.--Section", "76-19A-10.1", "NMSA", "1978", "2033."}
    assert added == collections.Counter({"6": 1, "TO": 1, "REMOVE": 1, "THE": 1})
    # The header, the session line, the tracking number and the running tag are in no changed line.
    text = "\n".join(_changed_lines(_compare(prior, raw)))
    for noise in ("SENATE BILL 38", "LEGISLATURE", ".233818.1", "SB 38"):
        assert noise not in text


def test_the_introduced_to_substitute_comparison_has_no_sponsor_or_header_lines():
    prior, raw = _read("sb38_intro_to_fs_prior.txt"), _read("sb38_intro_to_fs_cur.txt")
    plain = "\n".join(_changed_lines(_compare(prior, raw, "Nowhere")))
    assert "INTRODUCED BY" in plain and ".232288.1" in plain
    cleaned = "\n".join(_changed_lines(_compare(prior, raw)))
    for noise in ("INTRODUCED BY", "Peter Wirth", ".232288.1", ".233818.1", "LEGISLATURE", "SENATE BILL"):
        assert noise not in cleaned
    removed, added = _net_words(_compare(prior, raw))
    assert {"PROVIDING", "DELAYED", "76-19A-10.1"} <= set(added) and {"TO", "REMOVE"} <= set(removed)


def test_a_changed_word_is_never_lost():
    prior = "AN ACT\nThe board shall pay ten dollars to each\nmember who attends.   Money is paid\nmonthly.\n"
    raw = "AN ACT\nThe board shall pay twelve dollars to\neach member who attends.   Money is\npaid monthly.\n"
    removed, added = _net_words(_compare(prior, raw))
    assert removed == collections.Counter({"ten": 1}) and added == collections.Counter({"twelve": 1})


def test_header_page_tracking_and_tag_lines_are_dropped_and_body_lines_kept():
    text = (
        "HOUSE BILL 4\n"
        "57TH LEGISLATURE - STATE OF NEW MEXICO - SECOND SESSION, 2026\n"
        "INTRODUCED BY\n"
        "Ann Example and Bo Sample\n"
        "FOR THE LEGISLATIVE FINANCE COMMITTEE\n"
        "AN ACT\n"
        "RELATING TO TAXES.\n"
        "SECTION 1.   Spacing.--The tax is  one\n"
        "percent.                         HAFC/HB 4/a\n"
        "- 2 -\n"
        ".233128.4\n"
    )
    assert nm._clean_nm_text(text) == "AN ACT RELATING TO TAXES.\nSECTION 1. Spacing.--The tax is one percent."


def test_introduced_by_without_a_title_line_drops_only_that_line():
    text = "INTRODUCED BY\nSECTION 1. Body line one.\nSECTION 2. Body line two.\n"
    assert nm._clean_nm_text(text) == "SECTION 1. Body line one.\nSECTION 2. Body line two."


def test_a_line_that_only_mentions_a_bill_number_or_ends_in_a_single_space_tag_is_kept():
    text = "See House Bill 4 for the rule.\nPay under SECTION 4\nand the rest. Then HB 4"
    # a single space before "HB 4" is body text, not the running tag (which has two or more spaces)
    assert nm._clean_nm_text(text) == "See House Bill 4 for the rule.\nPay under SECTION 4 and the rest.\nThen HB 4"


def test_bracketed_deleted_language_and_new_material_markers_are_kept():
    text = "SECTION 1. [NEW MATERIAL] A thing.\nThe [old words] stay marked.\n"
    assert nm._clean_nm_text(text) == "SECTION 1. [NEW MATERIAL] A thing.\nThe [old words] stay marked."


def test_the_cleaner_runs_through_the_state_file_for_new_mexico_only():
    text = "HOUSE BILL 4\nAN ACT\nBody  text\nhere.   HB 4\n"
    prior, raw = apply_prediff_cleaning(text, text, jurisdiction_name="New Mexico", **KW)
    assert prior == raw == "AN ACT Body text here."
    assert apply_prediff_cleaning(text, text, jurisdiction_name="Nebraska", **{**KW})[0] != prior
    assert apply_prediff_cleaning(text, text, jurisdiction_name="Alaska", **KW) == (text, text)
    assert state_rule("nm", "clean_text") is nm.clean_text


def test_clean_text_calls_exactly_one_underscored_cleaner():
    # the drift rule (ddp-open-states check-jurisdiction-drift.py, ddp_states_cleaner_table)
    tree = ast.parse(pathlib.Path(nm.__file__).read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "clean_text")
    called = {
        n.func.id
        for n in ast.walk(fn)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id.startswith("_")
    }
    assert called == {"_clean_nm_text"}


def test_a_committee_line_among_the_sponsor_lines_goes_with_them():
    text = (
        "INTRODUCED BY\nAnn Example and Bo Sample\nFOR THE LEGISLATIVE FINANCE COMMITTEE\nAN ACT\nRELATING TO TAXES.\n"
    )
    assert nm._clean_nm_text(text) == "AN ACT RELATING TO TAXES."


def test_introduced_by_with_no_title_line_close_by_does_not_swallow_the_text():
    words = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda".split()
    text = "INTRODUCED BY\n" + "".join(f"Body line {w}.\n" for w in words) + "AN ACT\n"
    cleaned = nm._clean_nm_text(text)
    assert cleaned.startswith("Body line alpha.\n") and "Body line lambda." in cleaned


def test_the_sponsor_block_ends_at_a_title_line_up_to_eight_lines_below_and_not_beyond():
    def text(sponsor_lines):
        return "INTRODUCED BY\n" + "".join(f"Sponsor {n}\n" for n in range(sponsor_lines)) + "AN ACT\nBody.\n"

    # title at 8 lines below "INTRODUCED BY": the whole block goes
    assert nm._clean_nm_text(text(7)) == "AN ACT Body."
    # title at 9 lines below: the limit is hit, only "INTRODUCED BY" goes, the sponsor names stay
    assert nm._clean_nm_text(text(8)).startswith("Sponsor 0 ")
