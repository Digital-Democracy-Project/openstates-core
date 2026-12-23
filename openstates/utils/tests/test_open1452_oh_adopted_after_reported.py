"""OPEN-1452: in Ohio a resolution's "As Adopted by the House/Senate" comes after its committee's "As Reported by ..."
(`openstates/ddp_states/oh.py` `version_rank`), and nothing else moves: not Vermont's identical names, not
another Ohio note, not any note's stage. (Michigan's own rule, OPEN-1805, moves only the chamber that is not the bill's
origin by a step, tested in test_open1805_mi_version_ties.py.)"""

import types

import pytest  # type: ignore

from openstates.cli.text_extract import recomputed_diffs_for_documents
from openstates.utils.version_ordering import (
    STAGE_CHAMBER_PASSAGE,
    version_sort_key,
    version_stage,
)

# real stored notes (Mac replica, 2026-12-10)
SCR_1 = [
    "As Introduced",
    "As Reported by the Senate Armed Services, Veterans Affairs and Public Safety Committee",
    "As Adopted by the Senate",
]
HCR_7 = [  # both chambers' committees report: URL order 00_IN 01_RS(H) 02_AH 03_RS(S) 04_AS 05_EN
    "As Introduced",
    "As Reported by the House Education Committee",
    "As Adopted by the House",
    "As Reported by the Senate Education Committee",
    "As Adopted by the Senate",
    "As Enrolled",
]
ADOPTIONS = ["As Adopted by the House", "As Adopted by the Senate"]
# the names the shared rule gives other chains, which must not change for Ohio
OTHER_NOTES = [
    "As Introduced",
    "As Offered",
    "As Reported by the House Finance Committee",
    "As Passed by the Senate",
    "As Reconsidered and Passed by the House",
    "As Pending in the Senate Energy Committee",
    "As Enrolled",
    "As Concurred by the House",
]


def _sorted(notes, origin, state="Ohio"):
    return sorted(reversed(notes), key=lambda n: version_sort_key(n, "", [], origin, state))


def test_ohio_adoption_follows_the_committee_report():
    assert _sorted(SCR_1, "senate") == SCR_1  # input is reversed: the sort alone restores the legislature's order


def test_a_resolution_both_committees_report_has_both_reports_before_both_adoptions():
    # the flat rank: the origin chamber's adoption still follows the other chamber's report (URL order is H-report,
    # H-adopted, S-report, S-adopted), as the module comment says; what must hold is report-before-its-own-adoption
    order = _sorted(HCR_7, "house")  # the two reports tie (same rank), so their own order is the storage order
    assert order[0] == HCR_7[0] and order[-1] == HCR_7[-1]
    assert set(order[1:3]) == {HCR_7[1], HCR_7[3]} and set(order[3:5]) == {HCR_7[2], HCR_7[4]}


def test_ohio_adoption_is_after_the_report_in_both_chambers():
    for chamber in ("House", "Senate"):
        report = f"As Reported by the {chamber} Rules and Reference Committee"
        adopted = f"As Adopted by the {chamber}"
        assert version_sort_key(report, "", [], chamber.lower(), "Ohio") < version_sort_key(
            adopted, "", [], chamber.lower(), "Ohio"
        )
        assert version_sort_key(adopted, "", [], chamber.lower(), "Ohio") < version_sort_key(
            "As Enrolled", "", [], chamber.lower(), "Ohio"
        )


@pytest.mark.parametrize("state", ["Vermont", "Kentucky", None])
@pytest.mark.parametrize("origin", ["house", "senate", None])
def test_other_states_keep_the_shared_rank_of_the_same_names(state, origin):
    for note in ADOPTIONS + ["As Adopted By the House (OfficialOpens in a new window)"]:
        assert version_sort_key(note, "", [], origin, state) == version_sort_key(note, "", [], origin, "Alaska")
    # the stage-2 / ordinal-0.0 rank (OPEN-720) is still what they get
    assert version_sort_key("As Adopted by the House", "", [], origin, state) == (STAGE_CHAMBER_PASSAGE, "", 0.0, 0)


def test_michigan_orders_its_adoptions_as_before_except_the_other_chambers_step():
    # Michigan's "As Adopted by ..." beside its other names: the shared rank, which is what ran before, except that the
    # chamber that is not the bill's origin is a step later (OPEN-1805: the two adoptions of one resolution tied)
    notes = ["Introduced", "House Adopted Resolution", "As Adopted by the House", "As Adopted by the Senate"]
    for origin in ("house", "senate"):
        for n in notes:
            got = version_sort_key(n, "", [], origin, "Michigan")
            shared = version_sort_key(n, "", [], origin, None)
            other = n.endswith("Senate") if origin == "house" else n.endswith("House")
            if n.startswith("As Adopted") and other:
                assert got == (shared[0], "", shared[2] + 0.01, 0)
            else:
                assert got == shared


@pytest.mark.parametrize("note", ADOPTIONS + OTHER_NOTES + SCR_1 + HCR_7)
def test_ohio_stages_and_other_notes_do_not_move(note):
    assert version_stage("Ohio", note)[0] == version_stage(None, note)[0]  # the Stage 3 gate counts the same
    if note not in ADOPTIONS:
        for origin in ("house", "senate"):
            assert version_sort_key(note, "", [], origin, "Ohio") == version_sort_key(note, "", [], origin, None)


def test_the_comparison_of_a_resolution_runs_reported_to_adopted():
    """The recompute's own walk on SCR 1 (storage order as the scraper saved it: adopted before reported)."""

    def doc(i, note, text):
        return types.SimpleNamespace(
            id=i,
            version_note=note,
            version_date="",
            source_url=f"https://search-prod.lis.state.oh.us/api/v2/general_assembly_136/legislation/scr1/0{i}_X/html/",
            media_type="text/html",
            raw_text=text,
            diff_from_previous_version=None,
            diff_baseline_id=None,
            is_bill_version=True,
            is_error=False,
        )

    docs = [
        doc(1, "As Introduced", "A\nB\n"),
        doc(2, "As Adopted by the Senate", "A\nB\nC\nD\n"),
        doc(3, SCR_1[1], "A\nB\nC\n"),
    ]
    result = recomputed_diffs_for_documents(docs, jurisdiction_name="Ohio", is_bill=False, bill_identifier="SCR 1")
    baseline = {d.id: (b.id if b else None) for d, b in result["baselines"]}
    assert baseline == {1: None, 3: 1, 2: 3}  # adopted is compared with the report, the report with the introduced text
    # ... and the same stored documents under Michigan's rules keep the old order (adopted first)
    result = recomputed_diffs_for_documents(docs, jurisdiction_name="Michigan", is_bill=False, bill_identifier="SCR 1")
    baseline = {d.id: (b.id if b else None) for d, b in result["baselines"]}
    assert baseline[3] == 2


def test_a_resolution_both_committees_report_is_compared_in_report_then_adoption_order():
    """HCR 7 (one of the 10 such resolutions; 33 Ohio bills change in all, the 23 reversed pairs and these 10). Stored
    as the scraper saved it, the two adoptions came first and the first report was compared with the second adoption."""

    def doc(i, note):
        return types.SimpleNamespace(
            id=i,
            version_note=note,
            version_date="",
            source_url=f"https://search-prod.lis.state.oh.us/api/v2/general_assembly_136/legislation/hcr7/0{i}_X/html/",
            media_type="text/html",
            raw_text=f"text {i}\n",
            diff_from_previous_version=None,
            diff_baseline_id=None,
            is_bill_version=True,
            is_error=False,
        )

    stored = [HCR_7[0], HCR_7[2], HCR_7[4], HCR_7[1], HCR_7[3], HCR_7[5]]  # IN, AH, AS, RS(H), RS(S), EN
    docs = [doc(i, n) for i, n in enumerate(stored)]
    result = recomputed_diffs_for_documents(docs, jurisdiction_name="Ohio", is_bill=False, bill_identifier="HCR 7")
    baseline = {d.id: (b.id if b else None) for d, b in result["baselines"]}
    # IN=0, AH=1, AS=2, RS(H)=3, RS(S)=4, EN=5: reports first, then the adoptions, then Enrolled
    assert baseline == {0: None, 3: 0, 4: 3, 1: 4, 2: 1, 5: 2}
