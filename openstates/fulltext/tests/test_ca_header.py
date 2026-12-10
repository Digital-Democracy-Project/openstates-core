"""OPEN-1504: California's stored text leaves out the version's metadata block that comes before the bill's title.

The wording of every line below is copied from stored California documents of session 20272028 (SR 1, SB 13 and SR 4,
Introduced and Enrolled; read from the replica of the stored text). Only the stored TEXT could be read, not the
legislature's XML file itself, so the CAML element names around those lines are the shape the scraper reads
(`Title`, `Subject`, `DigestText`) with the metadata elements named after the lines they produced. No test here can
reach a network: nothing in this file opens a connection, and the reader never fetches.
"""
import socket
from unittest import mock

import pytest

from openstates.fulltext.ca import handle_california_bill_xml

NS = 'xmlns:caml="http://lc.ca.gov/legalservices/schemas/caml.v1" xmlns:xhtml="http://www.w3.org/1999/xhtml"'


@pytest.fixture(autouse=True)
def _no_network():
    boom = AssertionError("a network connection was opened: no network in tests")
    with mock.patch.object(socket.socket, "connect", side_effect=boom):
        yield


def _bill(version_id, number, history, code, title, subject, body):
    actions = "".join(
        f"<caml:Action><caml:ActionType>{kind}</caml:ActionType><caml:ActionDate>{day}</caml:ActionDate></caml:Action>"
        for kind, day in history
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<caml:Bill {NS}>
  <caml:Id>{version_id}</caml:Id>
  <caml:VersionNum>{number}</caml:VersionNum>
  <caml:History>{actions}</caml:History>
  <caml:Year>2027</caml:Year><caml:SessionNum>0</caml:SessionNum>
  <caml:MeasureType>SR</caml:MeasureType><caml:MeasureNum>1</caml:MeasureNum><caml:VersionCode>{code}</caml:VersionCode>
  <caml:Authors><caml:Introducer>Introduced by Senator Ashby</caml:Introducer>
    <caml:Legislator><caml:Contribution>LEAD_AUTHOR</caml:Contribution><caml:House>SENATE</caml:House><caml:Name>Ashby</caml:Name></caml:Legislator>
  </caml:Authors>
  <caml:Title>{title}</caml:Title>
  <caml:Subject>{subject}</caml:Subject>
  {body}
</caml:Bill>
""".encode()


# SR 1, Introduced and Enrolled (the only text difference is a space after the comma)
SR1_BODY = "<caml:Content><xhtml:p>Resolved by the Senate of the State of California,{sp}That the holdover Senators take their seats and the Senate do now organize.</xhtml:p></caml:Content>"
SR1_INT = _bill(
    "20270SR__000199INT",
    99,
    [("INTRODUCED", "2026-12-07")],
    "INT",
    "Relative to holdover Senators.",
    "holdover Senators",
    SR1_BODY.format(sp=""),
)
SR1_ENR = _bill(
    "20270SR__000198ENR",
    98,
    [
        ("INTRODUCED", "2026-12-07"),
        ("PASSED_SENATE", "2026-12-07"),
        ("ENROLLED", "2026-12-08"),
        ("CORRECTED", "2026-12-09"),
    ],
    "ENR",
    "Relative to holdover Senators.",
    "holdover Senators",
    SR1_BODY.format(sp=" "),
)

HEADER_WORDS = [
    "20270SR__000199INT", "20270SR__000198ENR", "99", "98", "INTRODUCED", "PASSED_SENATE", "ENROLLED", "CORRECTED",
    "2026-12-07", "2026-12-08", "2026-12-09", "2027", "INT", "ENR", "Introduced by Senator Ashby", "LEAD_AUTHOR",
    "SENATE", "Ashby",
]  # fmt: skip


def test_the_header_lines_are_gone_and_title_subject_and_body_stay():
    assert handle_california_bill_xml(SR1_INT, {}).split("\n") == [
        "Relative to holdover Senators.",
        "holdover Senators",
        "Resolved by the Senate of the State of California,That the holdover Senators take their seats and the Senate do now organize.",
    ]


def test_no_header_word_is_left_in_either_version():
    for xml in (SR1_INT, SR1_ENR):
        lines = handle_california_bill_xml(xml, {}).split("\n")
        assert not [line for line in lines if line in HEADER_WORDS]
        assert not any(line.startswith("Introduced by") for line in lines)


def test_an_introduced_and_enrolled_pair_differs_only_in_the_body():
    old = handle_california_bill_xml(SR1_INT, {}).split("\n")
    new = handle_california_bill_xml(SR1_ENR, {}).split("\n")
    changed = [line for line in old + new if (line in old) != (line in new)]
    assert len(changed) == 2 and all(line.startswith("Resolved by") for line in changed)
    assert old[:2] == new[:2]


# SR 4: two real changed lines of the standing rules, with a status history that grows
SR4_BODY = """<caml:Content>
  <xhtml:p>Resolved by the Senate of the State of California, That the following rules be, and the same are hereby adopted as, the Standing Rules of the Senate for the 2027–28 Regular Session:</xhtml:p>
  <xhtml:p>STANDING RULES OF THE SENATE</xhtml:p>
  <xhtml:p>(2)To pass a bill amending specified provisions of the Tobacco Tax and Health Protection Act of 1988 (Prop. 99, Nov. 8, 1988; Sec. 30130, R.&amp; T.C.).</xhtml:p>
</caml:Content>"""
SR4_TITLE = (
    "Relative to the Standing Rules of the Senate for the 2027–28 Regular Session."
)
SR4_INT = _bill(
    "20270SR__000499INT",
    99,
    [("INTRODUCED", "2026-12-07")],
    "INT",
    SR4_TITLE,
    "the Standing Rules of the Senate for the 2027–28 Regular Session",
    SR4_BODY,
)
SR4_ENR = _bill(
    "20270SR__000498ENR",
    98,
    [
        ("INTRODUCED", "2026-12-07"),
        ("PASSED_SENATE", "2026-12-07"),
        ("ENROLLED", "2026-12-08"),
    ],
    "ENR",
    SR4_TITLE,
    "the Standing Rules of the Senate for the 2027–28 Regular Session",
    SR4_BODY.replace("R.&amp; T.C.", "R. &amp; T.C."),
)


def test_a_real_text_change_is_the_only_change_of_a_pair():
    old = handle_california_bill_xml(SR4_INT, {}).split("\n")
    new = handle_california_bill_xml(SR4_ENR, {}).split("\n")
    assert [line for line in old if line not in new] == [
        "(2)To pass a bill amending specified provisions of the Tobacco Tax and Health Protection Act of 1988 (Prop. 99, Nov. 8, 1988; Sec. 30130, R.& T.C.)."
    ]
    assert [line for line in new if line not in old] == [
        "(2)To pass a bill amending specified provisions of the Tobacco Tax and Health Protection Act of 1988 (Prop. 99, Nov. 8, 1988; Sec. 30130, R. & T.C.)."
    ]
    assert (
        old[0] == SR4_TITLE
    )  # a "99" inside the body line is not a header line, and the title is first


# SB 13 (a bill): the digest, the vote flags and the numbered sections all stay
SB13 = f"""<?xml version="1.0" encoding="UTF-8"?>
<caml:Bill {NS}>
  <caml:Id>20270SB__001399INT</caml:Id><caml:VersionNum>99</caml:VersionNum>
  <caml:History><caml:Action><caml:ActionType>INTRODUCED</caml:ActionType><caml:ActionDate>2026-12-07</caml:ActionDate></caml:Action></caml:History>
  <caml:Year>2027</caml:Year><caml:SessionNum>0</caml:SessionNum><caml:MeasureType>SB</caml:MeasureType><caml:MeasureNum>13</caml:MeasureNum>
  <caml:VersionCode>INT</caml:VersionCode>
  <caml:Authors><caml:Introducer>Introduced by Senator McNerney</caml:Introducer>
    <caml:Legislator><caml:Contribution>LEAD_AUTHOR</caml:Contribution><caml:House>SENATE</caml:House><caml:Name>McNerney</caml:Name></caml:Legislator></caml:Authors>
  <caml:Title>An act to add Chapter 14.1 (commencing with Section 8898.5) to Division 1 of Title 2 of the Government Code, relating to artificial intelligence.</caml:Title>
  <caml:RelatingClause>artificial intelligence</caml:RelatingClause>
  <caml:Subject>Independent verification organizations: AI safety standards.</caml:Subject>
  <caml:Digest><caml:DigestText><xhtml:p>This bill would make legislative findings to that effect.</xhtml:p></caml:DigestText>
    <caml:VoteRequired>MAJORITY</caml:VoteRequired><caml:Appropriation>NO</caml:Appropriation><caml:FiscalCommittee>YES</caml:FiscalCommittee></caml:Digest>
  <caml:Content><caml:BillSection><caml:Num>SECTION 1.</caml:Num>
    <caml:Content><xhtml:p>Chapter 14.1 (commencing with Section 8898.5) is added to Division 1 of Title 2 of the Government Code, to read:</xhtml:p>
    <xhtml:p>(a)"Agency" means the Government Operations Agency.</xhtml:p></caml:Content></caml:BillSection></caml:Content>
</caml:Bill>
""".encode()


def test_a_bill_keeps_title_subject_digest_flags_and_every_body_line():
    assert handle_california_bill_xml(SB13, {}).split("\n") == [
        "An act to add Chapter 14.1 (commencing with Section 8898.5) to Division 1 of Title 2 of the Government Code, relating to artificial intelligence.",
        "artificial intelligence",
        "Independent verification organizations: AI safety standards.",
        "This bill would make legislative findings to that effect.",
        "MAJORITY",
        "NO",
        "YES",
        "SECTION 1.",
        "Chapter 14.1 (commencing with Section 8898.5) is added to Division 1 of Title 2 of the Government Code, to read:",
        '(a)"Agency" means the Government Operations Agency.',
    ]


def test_a_header_nested_in_wrappers_is_still_removed():
    xml = (
        f"<caml:Bill {NS}><caml:Front>front text<caml:Meta><caml:Id>X</caml:Id></caml:Meta>"
        "<caml:Head>head text <caml:VersionNum>99</caml:VersionNum><caml:Title>T</caml:Title><caml:Subject>S</caml:Subject></caml:Head>"
        "</caml:Front><caml:Content><xhtml:p>Body</xhtml:p></caml:Content></caml:Bill>"
    ).encode()
    assert handle_california_bill_xml(xml, {}).split("\n") == ["T", "S", "Body"]


def test_a_document_without_a_title_is_kept_whole():
    xml = b"<b><id>20270SR__000199INT</id><p>Body</p></b>"
    assert handle_california_bill_xml(xml, {}).split("\n") == [
        "20270SR__000199INT",
        "Body",
    ]


def test_only_the_first_title_is_the_anchor_a_later_one_stays_in_the_text():
    """The scraper reads the first `Title` (`//*[local-name() = 'Title']` in scrapers/ca/models.py); so does this."""
    xml = (
        f"<caml:Bill {NS}><caml:Id>X</caml:Id><caml:Title>First</caml:Title>"
        "<caml:Content><xhtml:p>Body</xhtml:p><caml:Title>Later</caml:Title></caml:Content></caml:Bill>"
    ).encode()
    assert handle_california_bill_xml(xml, {}).split("\n") == ["First", "Body", "Later"]
