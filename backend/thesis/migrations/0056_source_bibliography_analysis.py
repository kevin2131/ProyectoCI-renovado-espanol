from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("thesis", "0055_correo_outbox_invitaciones"),
    ]

    operations = [
        migrations.AlterField(
            model_name="documentjob",
            name="kind",
            field=models.CharField(
                choices=[
                    ("GROBID", "Analizar PDF con GROBID"),
                    ("BIBLIOGRAPHY", "Extraer bibliografía local"),
                    ("INDEX", "Indexar pasajes"),
                    ("OCR", "Reconocer texto del PDF"),
                    ("DOI_CHECK", "Cotejar registro DOI"),
                    ("DOCX", "Convertir borrador Word"),
                    ("PDF_EXTRACT", "Extraer páginas PDF"),
                    ("OPENALEX_PDF", "Descargar y extraer PDF OpenAlex"),
                    ("FORMAT_EXTRACT", "Extraer estructura de documento multiformato"),
                ],
                max_length=16,
            ),
        ),
        migrations.CreateModel(
            name="SourceBibliographyAnalysis",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("input_sha256", models.CharField(max_length=64)),
                ("engine", models.CharField(max_length=40)),
                ("engine_version", models.CharField(max_length=64)),
                ("output_sha256", models.CharField(max_length=64)),
                ("extracted_title", models.TextField(blank=True)),
                ("extracted_authors_json", models.JSONField(default=list)),
                ("metadata_origin", models.CharField(blank=True, max_length=24)),
                ("analysis_details_json", models.JSONField(default=dict)),
                ("references_json", models.JSONField(default=list)),
                ("api_requests_json", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("source", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="bibliography_analyses", to="thesis.sourcedocument")),
            ],
            options={"db_table": "source_bibliography_analysis"},
        ),
        migrations.AddConstraint(
            model_name="sourcebibliographyanalysis",
            constraint=models.UniqueConstraint(
                fields=("source", "input_sha256", "engine", "engine_version"),
                name="source_bibliography_cache_unique",
            ),
        ),
        migrations.AddIndex(
            model_name="sourcebibliographyanalysis",
            index=models.Index(fields=["source", "input_sha256"], name="source_bibliography_hash_idx"),
        ),
    ]
