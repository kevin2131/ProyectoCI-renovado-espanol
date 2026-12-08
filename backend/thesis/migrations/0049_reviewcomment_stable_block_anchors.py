from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("thesis", "0048_agentconnection_runtime_choices")]

    operations = [
        migrations.AddField(
            model_name="reviewcomment",
            name="anchor_block_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="reviewcomment",
            name="anchor_segment_index",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="reviewcomment",
            name="anchor_start_cp",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="reviewcomment",
            name="anchor_end_cp",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="reviewcomment",
            constraint=models.CheckConstraint(
                condition=(
                    Q(anchor_block_id__isnull=True, anchor_segment_index__isnull=True,
                      anchor_start_cp__isnull=True, anchor_end_cp__isnull=True)
                    | Q(anchor_block_id__isnull=False, anchor_segment_index__isnull=False,
                        anchor_start_cp__isnull=False, anchor_end_cp__isnull=False,
                        anchor_end_cp__gt=models.F("anchor_start_cp"))
                ),
                name="review_comment_block_anchor_ck",
            ),
        ),
    ]
