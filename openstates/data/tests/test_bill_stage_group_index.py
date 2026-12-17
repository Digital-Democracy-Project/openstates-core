"""BROKER-539: migration 0054 builds one index on opencivicdata_bill.stage_group, and can be taken back."""
import pytest
from django.apps import apps
from django.db import connection
from django.db.migrations.autodetector import MigrationAutodetector
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.state import ProjectState

INDEX = "opencivicdata_bill_stage_idx"


def _index_definition():
    with connection.cursor() as c:
        c.execute(
            "SELECT indexdef FROM pg_indexes WHERE tablename = 'opencivicdata_bill' AND indexname = %s",
            [INDEX],
        )
        row = c.fetchone()
    return row[0] if row else None


def _migrate(target):
    executor = MigrationExecutor(connection)
    executor.migrate([("data", target)])


# transaction=True: the migration is non-atomic (CREATE INDEX CONCURRENTLY cannot run inside a transaction), so the
# test must not wrap it in one either.
@pytest.mark.django_db(transaction=True)
def test_index_exists_on_stage_group_and_is_reversible():
    assert len(INDEX) <= 30  # Django's E034
    definition = _index_definition()
    assert definition is not None
    assert "USING btree (stage_group)" in definition

    _migrate("0053_bill_stage")
    try:
        assert _index_definition() is None  # taken back: the index is gone, the column is not
        with connection.cursor() as c:
            c.execute(
                "SELECT 1 FROM information_schema.columns WHERE table_name = 'opencivicdata_bill' "
                "AND column_name = 'stage_group'"
            )
            assert c.fetchone() is not None
    finally:
        _migrate("0054_bill_stage_group_index")
    assert _index_definition() == definition


def test_the_migration_is_not_atomic():
    from importlib import import_module

    migration = import_module(
        "openstates.data.migrations.0054_bill_stage_group_index"
    ).Migration
    assert migration.atomic is False


@pytest.mark.django_db
def test_model_and_migrations_agree_about_the_bill_table():
    """The Bill model's indexes match the migrations (no drift for `bill`). A whole-app `makemigrations --check` is not
    used: on main it already reports three unrelated pending changes (a voteevent index and two fields)."""
    loader = MigrationLoader(connection)
    changes = MigrationAutodetector(
        loader.project_state(), ProjectState.from_apps(apps)
    ).changes(graph=loader.graph)
    bill_ops = [
        op.describe()
        for migration in changes.get("data", [])
        for op in migration.operations
        if getattr(op, "model_name", getattr(op, "name", "")).lower() == "bill"
    ]
    assert bill_ops == []
