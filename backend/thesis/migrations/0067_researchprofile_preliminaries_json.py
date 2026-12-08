# Generated manually for ResearchProfile.preliminaries_json

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("thesis", "0066_advisorchapternote"),
    ]

    operations = [
        migrations.AddField(
            model_name="researchprofile",
            name="preliminaries_json",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text="Metadatos de carátula UTP, dedicatoria, agradecimiento, resumen y abstract",
            ),
        ),
    ]
