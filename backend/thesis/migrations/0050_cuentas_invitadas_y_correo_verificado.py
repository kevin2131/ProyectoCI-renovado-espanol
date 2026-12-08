from django.conf import settings
from django.db import migrations, models
from django.db.models import Q
from django.db.models.functions import Lower
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("thesis", "0049_reviewcomment_stable_block_anchors"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="correo_verificado_en",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Correo verificado el"),
        ),
        migrations.CreateModel(
            name="InvitacionCuenta",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("correo", models.EmailField(max_length=254, verbose_name="Correo")),
                ("hash_token", models.CharField(max_length=64, unique=True, verbose_name="Hash del token")),
                ("estado", models.CharField(choices=[("PENDIENTE", "Pendiente"), ("ACEPTADA", "Aceptada"), ("REVOCADA", "Revocada"), ("EXPIRADA", "Expirada")], default="PENDIENTE", max_length=12)),
                ("creada_en", models.DateTimeField(auto_now_add=True, verbose_name="Creada el")),
                ("expira_en", models.DateTimeField(verbose_name="Expira el")),
                ("aceptada_en", models.DateTimeField(blank=True, null=True, verbose_name="Aceptada el")),
                ("revocada_en", models.DateTimeField(blank=True, null=True, verbose_name="Revocada el")),
                ("invitada_por", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="invitaciones_cuenta_enviadas", to=settings.AUTH_USER_MODEL, verbose_name="Invitada por")),
            ],
            options={
                "db_table": "invitacion_cuenta",
                "ordering": ("-creada_en",),
            },
        ),
        migrations.AddIndex(
            model_name="invitacioncuenta",
            index=models.Index(fields=["estado", "expira_en"], name="cuenta_invite_estado_exp_idx"),
        ),
        migrations.AddConstraint(
            model_name="invitacioncuenta",
            constraint=models.UniqueConstraint(Lower("correo"), condition=Q(estado="PENDIENTE"), name="cuenta_invite_correo_pendiente_unq"),
        ),
    ]
