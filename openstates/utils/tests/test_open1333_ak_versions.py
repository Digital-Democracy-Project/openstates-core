"""OPEN-1333: Alaska's version names have a stage, and its versions are ordered by the site's version letter
(openstates/ddp_states/ak.py, utils/version_ordering.py).

The notes and links are stored Alaska version notes from the Mac replica (34th Legislature, 1,529 versions, scraped
2026-12-06). The expected stage of each name is what the name says (the legislature's own prefixes, see ak.py); the
expected order is the version letter in the link the legislature publishes (A, B, C ... Z), which is not code under test.
"""
import pytest  # type: ignore
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_CHAMBER_PASSAGE,
    STAGE_FINAL_PASSAGE,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    document_number,
    note_stage,
    version_sort_key,
)

BASIS = "https://www.akleg.gov/basis/Bill/Text/34?Hsid="
PDF = "https://www.akleg.gov/PDF/34/Bills/"

INTRODUCED = [
    "HB 215", "SB 23", "HJR 31", "SJR 5", "HCR 9", "SCR 12", "HR 6", "SR 1", "HSCR 1", "SSCR 1", "HB 1001", "SB 3002",
]  # fmt: skip

# Committee substitutes (the committee's code in brackets), substitutes, the other chamber's committee substitutes, and
# texts amended on the floor, with the bracketed notes the chambers add.
AMENDED = [
    "CSHB 1(STA)", "CSSB 147(L&C)", "CSHJR 31(JUD)", "CSSJR 26(RES)", "CSHCR 9(STA)", "CSSCR 1(JUD)",
    "CSSB 89(2d L&C)", "CSSB 130(RES)(Corrected)",
    "SCS CSHB 123(FIN)", "SCS HB 110(FIN)", "HCS CSSB 24(FIN)", "HCS SB 146(FIN)", "SCS HCR 4(HSS)", "HCS SJR 29(FIN)",
    "SSHB 29", "SSSB 54", "SSHCR 5", "CSSSSB 54(L&C)", "CSSSHB 13(CRA)", "SCS CSSSHB 13(CRA)",
    "CSHB 26(TRA) am", "CSHB 16(STA) am S", "SCS CSHB 173(FIN) am S", "HCS CSSB 24(FIN) am H", "HB 110 am",
    "HB 314 am S", "SB 239 am H", "SCR 19 am H", "HJR 6 am", "CSHCR 9(STA) am",
    "HB 10 am(efd add)", "CSHB 56(FIN) am(brf sup maj fld)", "CSHB 53(FIN) am(brf sup maj fld)(efd fld)",
    "HB 14 am S(efd add S)", "CSHB 289(FIN)(brf sup maj fld)", "SCS CSHB 23(FIN)(efd add S)",
]  # fmt: skip

CONFERENCE = ["CCS HB 263", "CCS HB 263(brf sup maj fld H)", "CCS HB 381(fld H)"]

ENROLLED = ["Enrolled HB 298", "Enrolled SCR 12", "Enrolled HJR 15", "Enrolled SSCR 1", "Enrolled SCR202"]

# A bare name with a bracketed note: the stored link says it is a later text than the introduced one ("B"), and the
# name does not say which.
NOT_PLACED = ["HCR 7(fld H)", "SCR 3(fld H)", "SCR 15(fld S)", "HCR 12(fld H)"]


@pytest.mark.parametrize("note", INTRODUCED)
def test_bare_name_is_the_introduced_text(note):
    assert note_stage(note) == (STAGE_INTRODUCED, 0.0)


@pytest.mark.parametrize("note", AMENDED)
def test_substitutes_and_amended_texts_are_amendment_stage(note):
    assert note_stage(note) == (STAGE_AMENDMENT, 0.0)


@pytest.mark.parametrize("note", CONFERENCE)
def test_conference_committee_substitute_is_after_the_chambers_texts(note):
    # chamber passage + 0.25 is where every "conference" text ranks (note_stage's own rule)
    assert note_stage(note) == (STAGE_CHAMBER_PASSAGE, 0.25)


@pytest.mark.parametrize("note", ENROLLED)
def test_enrolled_keeps_its_stage(note):
    assert note_stage(note) == (STAGE_FINAL_PASSAGE, 0.0)


@pytest.mark.parametrize("note", NOT_PLACED)
def test_bare_name_with_a_bracketed_note_is_not_guessed(note):
    assert note_stage(note)[0] == STAGE_UNKNOWN


@pytest.mark.parametrize(
    "note",
    [
        # Close shapes are not Alaska's names: the rule is its own grammar, nothing wider.
        "HB215", "HB 215 A", "House Bill 215", "XB 215", "CSHB(STA)", "CSHB 1(STA) foo", "CS HB 1", "Draft HB 215",
        "HB 215 am X", "SCS", "CCS", "HB", "SB 23 (", "CSHB 1 (STA)",
    ],
)  # fmt: skip
def test_close_shapes_are_not_alaska_names(note):
    assert note_stage(note)[0] == STAGE_UNKNOWN


def test_a_reengrossed_text_keeps_the_existing_engrossed_rule():
    # the one Alaska name the "engross" rule above already claims (SCS CSHB 57(FIN) am S(reengrossed)): chamber passage
    assert note_stage("SCS CSHB 57(FIN) am S(reengrossed)")[0] == STAGE_CHAMBER_PASSAGE


# HB 263, whose eight texts have the most steps in the 34th Legislature's sample, as stored (name, version letter).
HB_263 = [
    ("HB 263", "A"),
    ("CSHB 263(FIN)", "B"),
    ("CSHB 263(FIN) am", "C"),
    ("SCS CSHB 263(FIN)", "D"),
    ("SCS CSHB 263(FIN) am S", "E"),
    ("CCS HB 263", "F"),
    ("CCS HB 263(brf sup maj fld H)", "G"),
    ("Enrolled HB 263", "Z"),
]


def _urls(letter, bill="HB0263"):
    return [BASIS + bill + letter, PDF + bill + letter + ".PDF"]


def _order(versions, bill="HB0263", identifier="HB 263"):
    from openstates.utils.version_ordering import origin_chamber

    keyed = sorted(
        versions,
        key=lambda v: version_sort_key(v[0], None, _urls(v[1], bill), origin_chamber(identifier), "Alaska"),
    )
    return [v[0] for v in keyed]


def test_versions_come_out_in_the_sites_letter_order_whatever_order_they_are_stored_in():
    expected = [name for name, _ in HB_263]
    for stored in (HB_263, list(reversed(HB_263)), HB_263[3:] + HB_263[:3], HB_263[::2] + HB_263[1::2]):
        assert _order(stored) == expected


def test_substitutes_of_one_stage_are_ordered_by_letter_not_by_name():
    # three amendment-stage texts that tie on stage: B, C, D by the site, the reverse of the alphabet of their names
    versions = [("SCS CSHB 1(STA)", "D"), ("CSHB 1(STA) am", "C"), ("CSHB 1(FIN)", "B"), ("HB 1", "A")]
    assert _order(versions, "HB0001", "HB 1") == ["HB 1", "CSHB 1(FIN)", "CSHB 1(STA) am", "SCS CSHB 1(STA)"]


@pytest.mark.parametrize("letter,number", [("A", 1), ("B", 2), ("G", 7), ("Z", 26)])
def test_document_number_is_the_version_letter(letter, number):
    assert document_number(_urls(letter)) == number
    assert document_number(_urls(letter, "SB0054")) == number
    assert document_number([BASIS + "HJR0031" + letter]) == number
    assert document_number([PDF + "SCR0012" + letter + ".PDF"]) == number


@pytest.mark.parametrize(
    "url",
    [
        "https://www.example.com/basis/Bill/Text/34?Hsid=HB0263C",
        "https://www.akleg.gov/basis/Bill/Text/34?Hsid=HB0263",
        "https://www.akleg.gov/basis/Bill/Text/34?Hsid=HB0263C&x=1",
        "https://www.akleg.gov/PDF/34/Bills/HB0263C.DOCX",
        None,
        "",
    ],
)
def test_document_number_does_not_read_other_links(url):
    assert document_number([url]) == 0


def test_alaska_rule_does_not_change_any_other_states_order():
    # a Virginia-style and a Georgia-style link keep their own numbers
    assert document_number(["https://lis.blob.core.windows.net/files/1234.PDF"]) == 1234
    assert document_number(["https://www.legis.ga.gov/api/legislation/document/20252026/231234"]) == 231234
