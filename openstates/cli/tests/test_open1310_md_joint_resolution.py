"""OPEN-1310: a Maryland joint resolution's law carries running heads under "J.R. n" instead of "Ch. n". Real lines of
Senate Joint Resolution 2 (2026RS, `Chapters_noln/JR_2_sj0002f.pdf`, Mac replica 2026-12-05): the cover, the even-page
head in the middle of a sentence and the odd-page head between two rows of the salary table. Each of the four joint
resolutions' stored text (SJ 1, SJ 2, HJ 5, HJ 6) is the only Maryland text that changes."""

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states.md import _clean_md_text

SJ2 = (
    "                                WES MOORE, Governor                               J.R. 2\n"
    "\n"
    "Joint Resolution 2\n"
    "\n"
    "                              (Senate Joint Resolution 2)\n"
    "\n"
    "A Senate Joint Resolution concerning\n"
    "\n"
    "      RESOLVED BY THE GENERAL ASSEMBLY OF MARYLAND, That after\n"
    "                             –1–\n"
    "\x0c J.R. 2                     2026 LAWS OF MARYLAND\n"
    "\n"
    "considering the recommendations of the Judicial Compensation Commission, beginning\n"
    "July 1, 2026, the salaries are:\n"
    "        Chief Judge                      273,133\n"
    "                                         –2–\n"
    "\x0c                               WES MOORE, Governor                               J.R. 2\n"
    "\n"
    "        Judge                            241,333\n"
)


def test_the_joint_resolution_running_heads_and_cover_are_dropped():
    cleaned = _clean_md_text(SJ2)
    assert "LAWS OF MARYLAND" not in cleaned and "WES MOORE" not in cleaned and "J.R." not in cleaned
    assert "Joint Resolution 2" not in cleaned.split("\n")[0]
    assert cleaned.startswith("A Senate Joint Resolution concerning")
    # the sentence and the table are whole again
    assert "That after considering the recommendations of the Judicial Compensation Commission, beginning" in cleaned
    assert "Chief Judge 273,133 Judge 241,333" in cleaned


def test_a_real_line_with_the_same_words_is_kept():
    # "THE LAWS OF MARYLAND." ends a real sentence (SB 346, HB 351); a Joint Resolution named in the text stays
    assert _clean_md_text("(5) THE LAWS OF MARYLAND.") == "(5) THE LAWS OF MARYLAND."
    kept = _clean_md_text("This Joint Resolution 2 applies.\nSee Joint Resolution 3 of 2026 for the salaries.")
    assert kept == "This Joint Resolution 2 applies.\nSee Joint Resolution 3 of 2026 for the salaries."


def test_the_chapter_law_cover_rules_still_apply():
    assert _clean_md_text("WES MOORE, Governor   Ch. 374\nChapter 374\n(House Bill 300)\nAN ACT concerning x") == "AN ACT concerning x"


def test_a_page_header_is_no_longer_a_changed_line():
    introduced = "RESOLVED, That after considering the\nrecommendations.\n"
    chapter = "RESOLVED, That after\n J.R. 2                     2026 LAWS OF MARYLAND\n\nconsidering the\nrecommendations.\n"
    diff = _compare_texts(
        introduced,
        chapter,
        jurisdiction_name="Maryland",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert diff == ""


def test_house_joint_resolution_5_cover_and_heads():
    """House Joint Resolution 5 is law "J.R. 3" (`Chapters_noln/JR_3_hj0005f.pdf`): the cover names the House form."""
    hj5 = (
        "                                WES MOORE, Governor                               J.R. 3\n"
        "\n"
        "Joint Resolution 3\n"
        "\n"
        "                              (House Joint Resolution 5)\n"
        "\n"
        "A House Joint Resolution concerning\n"
        "\n"
        "For the first year, $195,000;\n"
        "                             –2–\n"
        "\x0c J.R. 3                     2026 LAWS OF MARYLAND\n"
        "\n"
        "for the second year, $200,000.\n"
    )
    assert _clean_md_text(hj5) == "A House Joint Resolution concerning For the first year, $195,000;\nfor the second year, $200,000."
