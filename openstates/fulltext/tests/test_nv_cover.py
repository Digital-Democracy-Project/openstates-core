"""OPEN-1776: Nevada's stored bill text kept the Legislative Counsel's Digest and the numbered body but not the printed
cover block above them ("SUMMARY-<one sentence>. (BDR ...)" and "FISCAL NOTE: ..."): 0 of 248 stored "As Introduced"
texts (and 0 of 22 "Reprint <N>") held it, though every one of those PDFs prints it.

Fixtures are page 1 of real PDFs from the archive (the bytes the stored text was read from, Mac copy 2026-12-20):
SB 1 (36th Special Session; a short fiscal note), AB 6 (36th Special Session; a fiscal note with an unfunded-mandate
line), ACR 2 (36th Special Session; a resolution: a SUMMARY and no fiscal note), AB 111 (84th session; an
appropriation bill with no digest, so its body starts right after the cover), and ACR 2's printed "As Enrolled" paper.
"""

from pathlib import Path

import pytest

from openstates.ddp_states import nv
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf

TESTDATA = Path(__file__).parent / "testdata"
READ = CONVERSION_FUNCTIONS["nv"]["application/pdf"]


def _read(name):
    return READ((TESTDATA / name).read_bytes(), {})


def test_sb1_keeps_the_summary_and_fiscal_note_in_front_of_the_digest():
    text = _read("nv_sb1_introduced_p1.pdf")
    assert text.startswith(
        "SUMMARY—Revises provisions governing the short-term lease of\n"
        "a passenger car. (BDR 43-26)\n"
        "FISCAL NOTE: Effect on Local Government: No.\n"
        "Effect on the State: No.\n"
        "Existing law requires a short-term lessor to require, as a condition for the lease\n"
    )
    # nothing else of the cover page comes along: no running header, committee line, "~" mark or EXPLANATION line
    for left_out in ("S.B. 1", "PREFILED", "Referred to", "~", "EXPLANATION", "AN ACT relating"):
        assert left_out not in text


def test_ab6_keeps_the_unfunded_mandate_lines_of_the_fiscal_note():
    text = _read("nv_ab6_introduced_p1.pdf")
    assert text.startswith(
        "SUMMARY—Revises provisions governing traffic laws.\n"
        "(BDR 43-23)\n"
        "FISCAL NOTE: Effect on Local Government: Increases or Newly\n"
        "Provides for Term of Imprisonment in County or City\n"
        "Jail or Detention Facility.\n"
        "Effect on the State: Yes.\n"
        "CONTAINS UNFUNDED MANDATE (§§ 24, 25, 35, 36)\n"
        "(NOT REQUESTED BY AFFECTED LOCAL GOVERNMENT)\n"
        "Existing law requires the governing body of a local government"
    )


def test_a_resolution_keeps_its_summary_when_there_is_no_fiscal_note():
    text = _read("nv_acr2_introduced_p1.pdf")
    assert text.startswith(
        "SUMMARY—Authorizes certain reimbursement for travel.\n"
        "(BDR R-5)\n"
        "RESOLVED BY THE ASSEMBLY OF THE STATE OF NEVADA, THE\n"
    )


def test_a_bill_without_a_digest_keeps_the_cover_in_front_of_section_1():
    text = _read("nv_ab111_introduced_p1.pdf")
    assert text.startswith("SUMMARY—Makes appropriations to the Three Square Food\n")
    assert "Effect on the State Highway Fund: No.\nSection 1. 1. There is hereby appropriated" in text


def test_the_body_after_the_cover_is_what_the_old_reader_gave():
    for name in ("nv_sb1_introduced_p1.pdf", "nv_ab6_introduced_p1.pdf", "nv_ab111_introduced_p1.pdf"):
        data = (TESTDATA / name).read_bytes()
        old = extract_sometimes_numbered_pdf(data, {})
        new = nv.read_nevada_pdf(data, {})
        assert new.endswith(old), name
        assert new != old, name
        assert new[: len(new) - len(old)].startswith("SUMMARY—"), name


@pytest.mark.parametrize("name", ["nv_acr2_enrolled_p1.pdf", "nv_ab4_r1_p2.pdf", "nv_ab4_r1_p6.pdf", "nv_ab4_r1_p28.pdf"])
def test_a_page_with_no_cover_block_reads_exactly_as_before(name):
    data = (TESTDATA / name).read_bytes()
    assert nv.read_nevada_pdf(data, {}) == extract_sometimes_numbered_pdf(data, {})
    assert "SUMMARY" not in nv.read_nevada_pdf(data, {})


@pytest.mark.parametrize("name", ["nv_sb1_introduced_p1.pdf", "nv_ab111_introduced_p1.pdf", "nv_acr2_introduced_p1.pdf"])
def test_the_pre_diff_cleaner_still_drops_the_cover_so_comparisons_do_not_change(name):
    """A stored text with the cover and the same text without it clean to the same lines (the cover is front matter, as
    the digest is), so the comparison of a re-extracted text against one stored before this change shows no difference."""
    data = (TESTDATA / name).read_bytes()
    new = nv.read_nevada_pdf(data, {})
    old = extract_sometimes_numbered_pdf(data, {})
    assert nv._clean_nv_text(new) == nv._clean_nv_text(old)
    assert "SUMMARY" not in nv._clean_nv_text(new)


def test_the_cover_ends_at_the_explanation_line_when_no_tilde_line_comes_first():
    # Every real Nevada PDF prints a "~" line before the EXPLANATION line (none of the 270 archived PDFs with a cover
    # has an EXPLANATION line without one), so no real page pins the EXPLANATION end marker alone. This fixture is
    # BUILT, not real: nv_acr2_introduced_p1.pdf with the one "~" text operator in its page content replaced by a
    # blank (same bytes otherwise). The title line printed after the EXPLANATION line must not join the cover.
    built = (TESTDATA / "nv_acr2_no_tilde_p1.pdf").read_bytes()
    assert "~" not in extract_sometimes_numbered_pdf(built, {})
    text = nv.read_nevada_pdf(built, {})
    assert text.startswith(
        "SUMMARY—Authorizes certain reimbursement for travel.\n"
        "(BDR R-5)\n"
        "RESOLVED BY THE ASSEMBLY OF THE STATE OF NEVADA, THE\n"
    )
    assert "EXPLANATION" not in text
    assert "CONCURRENT RESOLUTION—Authorizing" not in text
    # the numbered text follows unchanged, and is the same as the real page's
    real = nv.read_nevada_pdf((TESTDATA / "nv_acr2_introduced_p1.pdf").read_bytes(), {})
    assert text == real
