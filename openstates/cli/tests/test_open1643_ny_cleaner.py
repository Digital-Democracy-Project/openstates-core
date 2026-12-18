"""OPEN-1643: New York's pre-diff cleaner takes spacing, budget page-footer codes, table rules, the leaked title tail,
the older whole-page layout's header and margin numbers, and capital-letter-only differences out of the comparison.

The fixtures in fixtures/ny_cleaner are whole real stored texts from the Mac replica (New York, 2025-2026 session, read
2026-12-12) each with the version before it: A 774 and A 774 A (a document that starts with the title's tail), A 7273
and A 7273 A (capital letters only), S 443 and S 443 A (spacing only), S 8682 and S 8682 A (the older whole-page
layout), and the first 150 lines of A 3003 C and D (the budget bill's footer codes and table rules).
"""

import ast
import pathlib
import re

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import ny, state_rule

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "ny_cleaner"
KW = dict(is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")


def _pair(name):
    return (FIXTURES / f"{name}_prior.txt").read_text(), (FIXTURES / f"{name}_cur.txt").read_text()


def _compare(name, state="New York"):
    prior, raw = _pair(name)
    return _compare_texts(prior, raw, jurisdiction_name=state, **KW)


def _changed(diff):
    lines = diff.split("\n")
    return [x for x in lines[2:] if x[:1] in ("+", "-")]


def test_spacing_only_changes_are_no_change():
    assert len(_changed(_compare("s443", "Nowhere"))) == 4  # "Section 1.     Section 1399-aa" against one space
    assert _compare("s443") == ""


def test_capital_letter_only_changes_are_no_change():
    assert len(_changed(_compare("a7273", "Nowhere"))) == 4  # "new title 7-a" against "new title 7-A"
    assert _compare("a7273") == ""


def test_budget_footer_codes_and_table_rules_are_in_no_changed_line():
    plain = "\n".join(_changed(_compare("a3003_cd", "Nowhere")))
    assert re.search(r"\d{5}-\d{2}-\d", plain)
    assert _changed(_compare("a3003_cd")) == []


def test_the_leaked_title_tail_is_not_a_change_but_a_real_edit_still_is():
    plain = "\n".join(_changed(_compare("a774", "Nowhere")))
    assert "committee discharged, bill amended, ordered reprinted as amended" in plain
    cleaned = "\n".join(_changed(_compare("a774")))
    assert "committee discharged" not in cleaned
    # the amendment's real rewrite of the definitions is all that is left
    assert '+11. "Content creation" shall mean video content shared on an online' in cleaned
    assert '-11. "Influencer" shall mean an individual or family that creates video' in cleaned
    assert "+[EMPLOYMENT AND EDUCATION OF] REQUIREMENTS FOR" in cleaned  # bracketed old law is kept


def test_the_older_whole_page_layout_loses_its_header_margin_numbers_and_legend():
    prior, raw = _pair("s8682")
    assert raw.lstrip().startswith("STATE OF NEW YORK")
    cleaned = ny._clean_ny_side(raw)
    assert cleaned[0].startswith("Section 1.")
    text = "\n".join(_changed(_compare("s8682")))
    for noise in ("STATE OF NEW YORK", "IN SENATE", "Introduced by", "EXPLANATION--", "is old law to be omitted", "LBD"):
        assert noise not in text
    assert not any(re.match(r"\d{1,3} {2,}", line) for line in cleaned)


def test_every_cleaned_document_is_its_own_lines_with_only_noise_removed():
    """No body line is lost: the cleaned side is the document's non-blank, non-footer, non-rule lines (spacing
    collapsed), less only what stood before the first "Section 1."."""
    for name in ("a774", "a7273", "s443", "a3003_cd"):
        for text in _pair(name):
            body = [" ".join(x.lstrip("\x0c").split()) for x in text.split("\n")]
            body = [x for x in body if x and not re.fullmatch(r"(?:LBD)?\d{5}-\d{2}-\d", x) and not re.fullmatch(r"[-=_ ]+", x)]
            cleaned = ny._clean_ny_side(text)
            assert cleaned and body[len(body) - len(cleaned) :] == cleaned
            assert all(x.startswith("Section 1.") is False for x in body[: len(body) - len(cleaned)])


def test_a_title_tail_is_cut_only_before_section_1_within_the_first_eight_lines():
    head = ["of the laws of 2006 amending the education law and the public", "Section 1. This act enacts", "body"]
    assert ny._clean_ny_side("\n".join(head)) == ["Section 1. This act enacts", "body"]
    assert ny._clean_ny_side("Section 1. A\nbody") == ["Section 1. A", "body"]
    far = ["line %d" % i for i in range(9)] + ["Section 1. late", "body"]  # not in the first eight lines
    assert ny._clean_ny_side("\n".join(far)) == far
    assert ny._clean_ny_side("no section one here\nbody") == ["no section one here", "body"]


def test_a_resolution_and_a_wrapped_real_line_are_left_alone():
    text = "WHEREAS, the legislature\n2   of the 3   members agreed;\nRESOLVED, That this body\n"
    assert ny._clean_ny_side(text) == ["WHEREAS, the legislature", "2 of the 3 members agreed;", "RESOLVED, That this body"]


def test_footer_and_rule_shapes():
    text = "a\n12553-09-5\nLBD00050-02-5\nb2\n12553-09-5\n------\n=====  =====\n- - - -\nphenol (CAS 108-95-2); and\n--\nb\n"
    assert ny._clean_ny_side("Section 1. " + text) == ["Section 1. a", "b2", "phenol (CAS 108-95-2); and", "--", "b"]


def test_a_one_off_footer_shaped_line_in_the_bills_words_stays_but_a_running_footer_goes():
    assert ny._clean_ny_side("Section 1. a\n12345-67-8\nb") == ["Section 1. a", "12345-67-8", "b"]
    assert ny._clean_ny_side("Section 1. a\n12345-67-8\nb\n12345-67-8\nc") == ["Section 1. a", "b", "c"]
    assert ny._clean_ny_side("Section 1. a\nLBD12345-67-8\nb") == ["Section 1. a", "b"]


def test_a_cite_shaped_line_in_a_plain_text_stays():
    text = "Section 1. a\nS. 6956--B 2\n12   Sum\nb"
    assert ny._clean_ny_side(text) == ["Section 1. a", "S. 6956--B 2", "12 Sum", "b"]


def test_only_a_line_that_differs_by_capital_letters_alone_is_matched():
    prior, raw = "Section 1. new title 7-a\nx", "Section 1. new title 7-A\nx\nA different line"
    p, r = ny.clean_text(prior, raw, **{k: v for k, v in KW.items()})
    assert p.split("\n")[0] == r.split("\n")[0]
    assert r.split("\n")[-1] == "A different line"
    # a line that is already in the prior text exactly is not rewritten, even if another line differs only by case
    p, r = ny.clean_text("a B\nA b", "A b\nzz", **KW)
    assert r == "A b\nzz"


def test_only_new_york_is_affected_and_the_drift_check_shape_holds():
    prior, raw = _pair("s443")
    assert apply_prediff_cleaning(prior, raw, jurisdiction_name="Alaska", **KW) == (prior, raw)
    assert apply_prediff_cleaning(prior, raw, jurisdiction_name="New York", **KW) != (prior, raw)
    assert state_rule("NY", "clean_text") is ny.clean_text
    tree = ast.parse(pathlib.Path(ny.__file__).read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "clean_text")
    called = {
        inner.func.id
        for inner in ast.walk(fn)
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id.startswith("_")
    }
    assert called == {"_clean_ny_text"}  # manifest quality.diff_cleaner = clean_ny_text


def test_older_layout_page_number_lines_and_legend_go_but_the_same_shapes_in_a_plain_text_stay():
    old = (
        "                STATE OF NEW YORK\n  ____\n\n          6956--B\n\n"
        "    AN ACT to amend the law\n\n      The People of the State of New York, represented in Senate and Assem-\n"
        "    bly, do enact as follows:\n\n"
        "1     Section 1. First.\n2   second line;\n"
        "      EXPLANATION--Matter in italics (underscored) is new; matter in brackets\n"
        "                         [ ] is old law to be omitted.\n"
        "                                       LBD03695-04-5\n"
        "\x0cS. 6956--B                          2\n\n"
        "  tail of the bill\n"
    )
    assert ny._clean_ny_side(old) == ["Section 1. First.", "second line;", "tail of the bill"]
    plain = "Section 1. First.\nS. 6956--B 2\nEXPLANATION--Matter in italics (underscored) is new; matter in brackets\n"
    assert ny._clean_ny_side(plain) == plain.split("\n")[:-1]


# ── Follow-up (2026-12-18): a title tail on BOTH versions is compared ─────────────────────────────────────────────────
# Fixtures: the first 45 lines of the real stored texts of S 3006 B and C (both begin with a tail of the title that
# differs between the two), A 3675 and A 3675 A (a tail on the amendment's side only: the introduced print has none) and
# A 1755 and A 1755 A (a one-sided tail that is the history phrase "-- reported and referred to the Committee ...").


def test_two_title_tails_that_differ_are_a_changed_title():
    diff = "\n".join(_changed(_compare("s3006_bc")))
    assert "-relating to funding a program for work force education conducted" in diff
    assert "-relating to paid, free and reduced price breakfast for eligible" in diff
    assert "+of the laws of 2016 amending the social services law relating to" in diff
    assert "+of the laws of 2020 authorizing the commissioner of education to" in diff
    assert "Section 1. This act enacts" not in diff and "Parts A through" in diff  # the rest is the bill, as before


def test_a_title_tail_on_one_version_only_is_still_the_readers_cut_not_a_change():
    for name in ("a3675", "a1755"):
        diff = "\n".join(_changed(_compare(name)))
        assert "of subdivision (c) of section 1105" not in diff, name
        assert "reported and referred" not in diff, name
    prior, raw = _pair("a3675")
    assert "of subdivision (c) of section 1105 of the tax law relating to" in prior.split("\n")[0]
    cleaned_prior, _ = ny.clean_text(prior, raw, **KW)
    assert not cleaned_prior.startswith("of subdivision")


def test_the_history_phrase_in_two_title_tails_stays_out():
    prior = "of the laws of 2020, amending the x law relating to\n-- committee discharged, bill amended, ordered reprinted as amended\nSection 1. a\nb"
    raw = "of the laws of 2021, amending the y law relating to\n-- committee discharged, bill amended, ordered reprinted as amended\nSection 1. a\nb"
    p, r = ny.clean_text(prior, raw, **KW)
    assert p == "of the laws of 2020, amending the x law relating to\nSection 1. a\nb"
    assert r == "of the laws of 2021, amending the y law relating to\nSection 1. a\nb"
    # a tail on both sides that is the same changes nothing
    assert _changed(_compare_texts(prior, prior, jurisdiction_name="New York", **KW)) == []


def test_title_tails_do_not_come_back_for_the_older_whole_page_layout():
    prior = "of the laws of 2020, amending the x law relating to\nSection 1. a\nb"
    raw = "STATE OF NEW YORK\nAN ACT to amend the x law\ndo enact as follows:\n1    Section 1. a\n2    b"
    p, r = ny.clean_text(prior, raw, **KW)
    assert p == "Section 1. a\nb" and r == "Section 1. a\nb"


# ── Follow-up 2 (2026-12-18, Ramon): a one-sided tail that names a repeal or amendment the body really makes stays in ──
# Fixtures: whole real stored texts of A 1590 and A 1590 A (the amendment's new section 2 amends a 2022 chapter law, and
# its tail names the public officers law) and S 590 and S 590 A (the amendment only repeals; its tail names the
# municipal home rule law, and the section that amended it is gone); the first 60 and 540 lines of S 9006 A and B (the
# tail "of the laws of 2006 amending the education law and the public" is a title line the other print also has, in
# its section 19); A 3675 and A 3675 A, A 1755 and A 1755 A as above.


def _one_sided(name):
    """(tail, tail side's lines, other side's lines) of a pair where only one version has a tail."""
    prior, raw = _pair(name)
    (ptail, pbody), (rtail, rbody) = ny._clean_ny_parts(prior), ny._clean_ny_parts(raw)
    assert bool(ptail) != bool(rtail)
    return (ptail, pbody, rbody) if ptail else (rtail, rbody, pbody)


def test_a_one_sided_tail_the_body_really_changed_is_kept():
    for name, words in (
        ("a1590", "of the laws of 2022 amending the public officers law relating to"),
        ("s590", "of the municipal home rule law, relating to limitations on the"),
        ("a3665", "of the municipal home rule law, relating to limitations on the"),
        ("s2392", "of the laws of 2022 amending the public officers law relating to"),
    ):
        assert ny._keep_one_sided_tail(*_one_sided(name)), name
        assert "\n+" + words + "\n" in "\n" + "\n".join(_changed(_compare(name))) + "\n", name  # a changed line now


def test_a_one_sided_tail_that_is_the_other_prints_own_title_line_stays_hidden():
    tail, tail_body, other = _one_sided("s9006")
    assert tail == ["of the laws of 2006 amending the education law and the public"]
    assert not ny._keep_one_sided_tail(tail, tail_body, other)
    assert not any(x.startswith("+of the laws of 2006 amending the education law and the public") for x in _changed(_compare("s9006")))
    prior, raw = _pair("s9006")
    assert ny.clean_text(prior, raw, **KW)[0].split("\n")[0].startswith("Section 1.")


def test_a_one_sided_tail_whose_bodies_are_the_same_stays_hidden():
    tail, tail_body, other = _one_sided("a3675")
    assert "tax law" in " ".join(tail) and not ny._keep_one_sided_tail(tail, tail_body, other)
    assert not ny._keep_one_sided_tail(["of the tax law relating to"], ["Section 1. a"], ["Section 1. a"])


def test_a_one_sided_history_phrase_alone_is_never_kept():
    tail, tail_body, other = _one_sided("a1755")
    assert tail == ["-- reported and referred to the Committee on Ways and Means --"]
    assert not ny._keep_one_sided_tail(tail, tail_body, other)
    # even with a law named in a changed line
    assert not ny._keep_one_sided_tail(["-- the public officers law --"], ["Section 1. the public officers law"], ["Section 1. x"])


def test_the_three_conditions_each_decide():
    law = ["of the laws of 2022 amending the public officers law relating to"]
    body_old, body_new = ["Section 1. a"], ["Section 1. a", "Section 2. the public officers law is amended"]
    assert ny._keep_one_sided_tail(law, body_new, body_old)
    assert not ny._keep_one_sided_tail(law, body_new, body_old + ["amending the public officers law relating to"])  # 2
    assert not ny._keep_one_sided_tail(["of the laws of 2022 amending the public officers law relating to", "limitations on the"], body_new, body_old + ["limitations on the"])  # any one line
    assert not ny._keep_one_sided_tail(["relating to limitations on the"], body_new, body_old)  # 3: names no law
    assert not ny._keep_one_sided_tail(law, body_old, body_old)  # 3: the body did not change
    assert not ny._keep_one_sided_tail(["amending the tax law relating to"], body_new, body_old)  # 3: another law changed
    assert not ny._keep_one_sided_tail(["amending the law relating to"], ["Section 1. a", "Section 2. the law is amended"], body_old)  # 3: "the law" names none
    # a tail line that ends in a hyphen is a word cut by the PDF: its first half is found in the other body
    assert not ny._keep_one_sided_tail(["the public officers law relating to", "estab-"], body_new, ["Section 1. x estab-", "lished"])
    # a word the PDF broke across two lines is the same word: "ceil-" / "ings" is "ceilings"
    wrapped = ["Section 1. the public officers law relating to assessment ceil-", "ings"]
    assert not ny._keep_one_sided_tail(["the public officers law relating to assessment ceilings"], body_new, wrapped)
    assert ny._keep_one_sided_tail(["the public officers law relating to assessment ceilings"], body_new, ["Section 1. a"])


def test_a_kept_one_sided_tail_is_the_same_on_either_side_and_clean_text_only_adds_it_to_its_own_side():
    prior, raw = _pair("a1590")
    p, r = ny.clean_text(prior, raw, **KW)
    assert r.split("\n")[0] == "of the laws of 2022 amending the public officers law relating to" and p.startswith("Section 1.")
    p2, r2 = ny.clean_text(raw, prior, **KW)  # the tail on the prior side
    assert p2 == r and r2 == p
