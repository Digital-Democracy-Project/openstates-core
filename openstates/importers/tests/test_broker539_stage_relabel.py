"""BROKER-539: the relabel dry run counts the four stage columns like the other computed fields, and writes nothing."""

import pytest

from openstates.cli.tests.test_open546_relabel import _bill
from openstates.data.models import Bill
from openstates.importers.tests.test_open550_ne_classify_action import _relabel_dry_run
from openstates.importers.tests.test_open552_az_classify_action import AZ, AZ_HB2689, AZ_HB2946


@pytest.mark.django_db
def test_relabel_dry_run_counts_stage_changes_and_writes_none():
    _bill(AZ, "Arizona", "HB 2946", AZ_HB2946)
    _bill(AZ, "Arizona", "HB 2689", AZ_HB2689)

    result = _relabel_dry_run("az")

    assert result.exit_code == 0, result.output
    # both bills have NULL stage columns, so the real rule on the new labels changes all four on each
    for field in ("stage", "stage_number", "stage_group"):
        assert f"{field}=2" in result.output
    # HB 2689's only floor line (a bare "FAILED") loses its failure tag: no Failed stage, so stopped_in stays NULL on it
    assert "stopped_in=0" in result.output
    assert Bill.objects.filter(stage__isnull=False).count() == 0
