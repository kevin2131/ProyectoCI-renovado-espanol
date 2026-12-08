from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("thesis", "0054_document_job_leases"),
    ]

    operations = [
        migrations.AddField(
            model_name="correooutbox",
            name="tipo",
            field=models.CharField(
                choices=[("PASSWORD_RESET", "Recuperación de contraseña"), ("INVITATION", "Invitación de cuenta")],
                default="PASSWORD_RESET",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="correooutbox",
            name="invitacion",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="correo_outbox",
                to="thesis.invitacioncuenta",
            ),
        ),
        migrations.AddField(
            model_name="correooutbox",
            name="token_cifrado",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AlterField(
            model_name="correooutbox",
            name="estado",
            field=models.CharField(
                choices=[
                    ("PENDING", "Pendiente"),
                    ("PROCESSING", "En proceso"),
                    ("SENT", "Aceptado por backend"),
                    ("SKIPPED", "Omitido"),
                    ("FAILED", "Fallido"),
                    ("CANCELLED", "Cancelado"),
                ],
                default="PENDING",
                max_length=12,
            ),
        ),
    ]
