# BROKER-539: one index on opencivicdata_bill.stage_group, for api-v3's six-way `stage_group` filter (0053 added the column).
# CREATE INDEX CONCURRENTLY takes no lock that blocks reads or writes of the table (a plain CREATE INDEX would block every
# write of the importer while it builds), so the migration is non-atomic: Postgres refuses CONCURRENTLY inside a
# transaction. The reverse is DROP INDEX CONCURRENTLY. The name is under 30 characters (Django's E034 limit).
# Applied by hand on RDS and on the Mac logical replica (DDL does not replicate), after 0053 and ideally after the
# stage fill: an index that exists before the fill is updated by every one of the fill's writes.

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ('data', '0053_bill_stage'),
    ]

    operations = [
        AddIndexConcurrently(
            model_name='bill',
            index=models.Index(
                fields=['stage_group'], name='opencivicdata_bill_stage_idx'
            ),
        ),
    ]
