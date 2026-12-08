"""Cuenta compartida exclusivamente para bases locales de demostración."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


CORREO_DEMO = "tesista.prueba@example.test"
CONTRASENA_DEMO = "7QRREIFPpp44IXRbalGqf1g8"


class Command(BaseCommand):
    help = "Crea la cuenta demo local en modo DEBUG; no modifica cuentas existentes salvo petición explícita."

    def add_arguments(self, parser):
        parser.add_argument(
            "--restablecer-contrasena",
            action="store_true",
            help="Aplica la contraseña demo a esta cuenta si ya existe (solo desarrollo local).",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("La cuenta demo solo se puede preparar con DJANGO_DEBUG=1.")

        with transaction.atomic():
            usuario, creado = get_user_model().objects.select_for_update().get_or_create(
                email=CORREO_DEMO,
                defaults={"display_name": "Tesista de prueba"},
            )
            if usuario.is_staff or usuario.is_superuser:
                raise CommandError("El correo demo corresponde a una cuenta privilegiada; no se modificó.")
            if not usuario.is_active:
                raise CommandError("La cuenta demo existente está inactiva; no se reactivó.")
            if creado or options["restablecer_contrasena"]:
                usuario.set_password(CONTRASENA_DEMO)
                usuario.save(update_fields=["password"])
            elif not usuario.check_password(CONTRASENA_DEMO):
                self.stdout.write(self.style.WARNING(
                    "La cuenta demo ya existe con otra contraseña. "
                    "No se cambió; usa --restablecer-contrasena si deseas aplicar la compartida."
                ))
                return

        estado = "creada" if creado else "disponible"
        self.stdout.write(self.style.SUCCESS(f"Cuenta demo {estado}: {CORREO_DEMO}"))
