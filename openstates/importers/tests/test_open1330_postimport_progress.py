import logging
from types import SimpleNamespace
from unittest import mock

from openstates.importers.bills import resolve_related_bills


class _FakeClock:
    """A monotonic clock the test moves by hand (OPEN-1330)."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


class _FakeRelatedBill:
    """One unresolved relation; reading .bill (done once per row) costs seconds_per_row."""

    def __init__(self, clock, seconds_per_row, identifier):
        self._clock = clock
        self._seconds = seconds_per_row
        self.identifier = identifier
        self.legislative_session = "2025"
        self.related_bill = None

    @property
    def bill(self):
        self._clock.now += self._seconds
        return SimpleNamespace(identifier="HB 1")

    def save(self):
        pass


def _resolve(caplog, rows, seconds_per_row):
    clock = _FakeClock()
    # even rows match a stored bill, odd rows do not, so both branches of the loop run
    related = [
        _FakeRelatedBill(clock, seconds_per_row, "HB 1" if i % 2 == 0 else f"HB {i}")
        for i in range(rows)
    ]
    related_model = mock.MagicMock()
    related_model.objects.filter.return_value = related
    bill_model = mock.MagicMock()
    bill_model.objects.filter.return_value = [SimpleNamespace(identifier="HB 1")]
    logger = logging.getLogger("openstates.test1330")
    caplog.set_level("INFO", logger="openstates.test1330")
    with mock.patch("openstates.importers.bills.time", clock), mock.patch(
        "openstates.importers.bills.RelatedBill", related_model
    ), mock.patch("openstates.importers.bills.Bill", bill_model):
        resolve_related_bills("jid", None, logger)
    return [r.getMessage() for r in caplog.records if "checked so far" in r.getMessage()]


def test_a_long_resolution_logs_one_progress_line_per_interval_not_per_row(caplog):
    # 130 rows at 1 s each: a line after row 60 and another after row 120
    assert _resolve(caplog, rows=130, seconds_per_row=1.0) == [
        "postimport bill: 60 of 130 related bills checked so far",
        "postimport bill: 120 of 130 related bills checked so far",
    ]


def test_a_fast_resolution_logs_no_progress_line(caplog):
    assert _resolve(caplog, rows=3000, seconds_per_row=0.0) == []


def test_progress_line_carries_only_counts(caplog):
    # one row per 100 s: a line after every row, and only counts, never an identifier
    lines = _resolve(caplog, rows=2, seconds_per_row=100.0)
    assert lines == [
        "postimport bill: 1 of 2 related bills checked so far",
        "postimport bill: 2 of 2 related bills checked so far",
    ]
    assert all("HB" not in line and "jid" not in line for line in lines)
