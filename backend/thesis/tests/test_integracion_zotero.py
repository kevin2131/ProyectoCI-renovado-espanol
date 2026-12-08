import pytest
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import Client
from django.test import RequestFactory
from django.contrib.sessions.middleware import SessionMiddleware
from django.utils import timezone

from thesis.models import ZoteroConnection
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.zotero import (
    _api_clave, _autores, _oauth_configuracion, _anio_publicacion,
    obtener_zotero_conexion_estado, iniciar_zotero_oauth,
)


@pytest.mark.django_db
def test_zotero_status_is_private_and_unconfigured_oauth_fails_closed(monkeypatch):
    monkeypatch.delenv("ZOTERO_OAUTH_CLIENT_KEY", raising=False)
    monkeypatch.delenv("ZOTERO_OAUTH_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("ZOTERO_OAUTH_CALLBACK_URL", raising=False)
    user = get_user_model().objects.create_user(email="zotero-user@example.org", password="pass")
    assert obtener_zotero_conexion_estado(user) == {
        "provider": "ZOTERO", "connected": False, "oauth_configured": False,
        "zotero_user_id": None, "granted_scopes": [], "connected_at": None,
    }
    solicitud = RequestFactory().get("/api/v1/integrations/zotero/connect")
    solicitud.user = user
    SessionMiddleware(lambda req: None).process_request(solicitud)
    solicitud.session.save()
    client = Client()
    client.force_login(user)
    status_response = client.get("/api/v1/integrations/zotero")
    assert status_response.status_code == 200
    assert status_response.json()["connected"] is False
    monkeypatch.delenv("ZOTERO_OAUTH_CLIENT_KEY", raising=False)
    monkeypatch.delenv("ZOTERO_OAUTH_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("ZOTERO_OAUTH_CALLBACK_URL", raising=False)
    with pytest.raises(ErrorDominio) as error:
        iniciar_zotero_oauth(user, solicitud)
    assert error.value.code == "CONFIG_ERROR"


def test_zotero_callback_url_requires_https_or_exact_localhost(monkeypatch):
    monkeypatch.setenv("ZOTERO_OAUTH_CLIENT_KEY", "client")
    monkeypatch.setenv("ZOTERO_OAUTH_CLIENT_SECRET", "secret")
    monkeypatch.setenv("ZOTERO_OAUTH_CALLBACK_URL", "https://app.example.org/oauth/zotero")
    assert _oauth_configuracion()[2] == "https://app.example.org/oauth/zotero"
    monkeypatch.setenv("ZOTERO_OAUTH_CALLBACK_URL", "http://localhost:8000/oauth/zotero")
    assert _oauth_configuracion()[2] == "http://localhost:8000/oauth/zotero"
    monkeypatch.setenv("ZOTERO_OAUTH_CALLBACK_URL", "https://localhost.bad.example/oauth/zotero")
    assert _oauth_configuracion()[2] == "https://localhost.bad.example/oauth/zotero"
    monkeypatch.setenv("ZOTERO_OAUTH_CALLBACK_URL", "http://attackerlocalhost.example/oauth/zotero")
    with pytest.raises(ErrorDominio) as error:
        _oauth_configuracion()
    assert error.value.code == "CONFIG_ERROR"


@pytest.mark.django_db
def test_zotero_api_key_is_encrypted_at_rest_and_metadata_helpers_are_conservative(monkeypatch):
    user = get_user_model().objects.create_user(email="zotero-encrypted@example.org", password="pass")
    clave = Fernet.generate_key()
    monkeypatch.setenv("ZOTERO_CREDENTIAL_ENCRYPTION_KEY", clave.decode("ascii"))
    cipher = Fernet(clave).encrypt(b"secret-zotero-api-key").decode("ascii")
    conexion = ZoteroConnection.objects.create(
        user=user, zotero_user_id="123456", api_key_ciphertext=cipher,
        granted_scopes=["personal_library:read"], connected_at=timezone.now(),
    )
    assert "secret-zotero-api-key" not in conexion.api_key_ciphertext
    assert _api_clave(conexion) == "secret-zotero-api-key"
    assert _autores([
        {"creatorType": "author", "firstName": "Ada", "lastName": "Lovelace"},
        {"creatorType": "editor", "name": "Editor Uno"},
    ]) == ["Ada Lovelace"]
    assert _anio_publicacion("2021-09-04") == 2021
    assert _anio_publicacion("forthcoming") is None


@pytest.mark.django_db
def test_zotero_library_and_import_require_project_member_and_connected_account():
    from thesis.servicios.zotero import importar_zotero_elemento, listar_elementos_zotero

    user = get_user_model().objects.create_user(email="zotero-project@example.org", password="pass")
    proyecto = crear_proyecto(user, "Zotero")
    with pytest.raises(ErrorDominio) as list_error:
        listar_elementos_zotero(user, proyecto.id)
    assert list_error.value.code == "NOT_FOUND"
    with pytest.raises(ErrorDominio) as import_error:
        importar_zotero_elemento(user, proyecto.id, "ABCD1234")
    assert import_error.value.code == "NOT_FOUND"


def test_resolver_callback_oauth_zotero_multi_dominio(settings):
    from django.test import RequestFactory
    from thesis.servicios.zotero import _resolver_callback_oauth

    settings.CSRF_TRUSTED_ORIGINS = [
        "https://tesias.app",
        "https://preview-qa.tesismcp-g1-sintetico.pages.dev",
    ]
    rf = RequestFactory()
    fallback = "https://tesismcp-g1-sintetico.pages.dev/api/v1/integrations/zotero/callback"

    req_tesias = rf.get("/api/v1/integrations/zotero/connect", HTTP_ORIGIN="https://tesias.app")
    assert _resolver_callback_oauth(req_tesias, fallback) == "https://tesias.app/api/v1/integrations/zotero/callback"

    req_no_confiable = rf.get("/api/v1/integrations/zotero/connect", HTTP_ORIGIN="https://evil.example.com")
    assert _resolver_callback_oauth(req_no_confiable, fallback) == fallback
