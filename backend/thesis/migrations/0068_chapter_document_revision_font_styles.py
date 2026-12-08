from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("thesis", "0067_researchprofile_preliminaries_json"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="chapterdocumentrevision",
            name="chapter_doc_revision_schema_supported_ck",
        ),
        migrations.AddConstraint(
            model_name="chapterdocumentrevision",
            constraint=models.CheckConstraint(
                condition=Q(schema_version__in=[1, 2, 3]),
                name="chapter_doc_revision_schema_supported_ck",
            ),
        ),
    ]
