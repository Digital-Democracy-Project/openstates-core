# BROKER-539: the bill's stage, stored (the column contract is in openstates/utils/bill_stage.py).
# Four nullable columns with no default: on PostgreSQL each is a catalog-only change (no table rewrite), existing rows stay
# NULL until `update_bill_fields` computes them (at import, by `relabel`, or by the guarded fill, a later step), and no
# existing query changes. No index here: api-v3 adds the ones its sorts and filters need.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0052_relatedbill_ddp_relation_label'),
    ]

    operations = [
        migrations.AddField(
            model_name='bill',
            name='stage',
            field=models.CharField(default=None, max_length=20, null=True),
        ),
        migrations.AddField(
            model_name='bill',
            name='stage_number',
            field=models.SmallIntegerField(default=None, null=True),
        ),
        migrations.AddField(
            model_name='bill',
            name='stage_group',
            field=models.CharField(default=None, max_length=20, null=True),
        ),
        migrations.AddField(
            model_name='bill',
            name='stopped_in',
            field=models.CharField(default=None, max_length=20, null=True),
        ),
    ]
