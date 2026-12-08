"""La cuenta compartida solo se prepara en una base de desarrollo local."""

from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from thesis.management.commands.preparar_usuario_demo import CONTRASENA_DEMO, CORREO_DEMO


@pytest.mark.django_db
def test_cuenta_demo_se_crea_y_es_idempotente():
    with override_settings(DEBUG=True):
        call_command("preparar_usuario_demo", stdout=StringIO())
        call_command("preparar_usuario_demo", stdout=StringIO())
    usuarios = get_user_model().objects.filter(email=CORREO_DEMO)
    assert usuarios.count() == 1
    assert usuarios.get().check_password(CONTRASENA_DEMO)
    assert not usuarios.get().is_staff


@pytest.mark.django_db
def test_cuenta_demo_no_sobrescribe_password_sin_opcion():
    usuario = get_user_model().objects.create_user(
        email=CORREO_DEMO, password="otra-contrasena", display_name="Existente"
    )
    with override_settings(DEBUG=True):
        call_command("preparar_usuario_demo", stdout=StringIO())
    usuario.refresh_from_db()
    assert usuario.check_password("otra-contrasena")
    with override_settings(DEBUG=True):
        call_command("preparar_usuario_demo", "--restablecer-contrasena", stdout=StringIO())
    usuario.refresh_from_db()
    assert usuario.check_password(CONTRASENA_DEMO)


@pytest.mark.django_db
def test_cuenta_demo_rechaza_entorno_sin_debug():
    with override_settings(DEBUG=False), pytest.raises(CommandError, match="DJANGO_DEBUG=1"):
        call_command("preparar_usuario_demo", stdout=StringIO())
    assert not get_user_model().objects.filter(email=CORREO_DEMO).exists()
