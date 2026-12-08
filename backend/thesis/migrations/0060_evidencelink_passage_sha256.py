from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("thesis", "0059_c4_evidence_link_provenance"),
    ]

    operations = [
        migrations.AddField(
            model_name="evidencelink",
            name="passage_sha256",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddConstraint(
            model_name="evidencelink",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(passage_id__isnull=True, passage_sha256__isnull=True)
                    | models.Q(passage_id__isnull=False, passage_sha256__regex=r"^[0-9a-f]{64}$")
                ),
                name="evidence_link_passage_hash_pair",
            ),
        ),
    ]
