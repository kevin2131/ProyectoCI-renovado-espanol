from datetime import datetime
from unittest.mock import patch
from uuid import UUID

import pytest
from django.test import Client


@pytest.mark.django_db
def test_health_checks_database_and_exposes_instance_identity():
    cliente = Client()
    respuestas = [cliente.get(ruta) for ruta in ("/health/", "/api/v1/health/")]

    assert [respuesta.status_code for respuesta in respuestas] == [200, 200]
    cuerpo = [respuesta.json() for respuesta in respuestas]
    assert all(respuesta["status"] == "ok" for respuesta in cuerpo)
    assert cuerpo[0]["instance_id"] == cuerpo[1]["instance_id"]
    UUID(cuerpo[0]["instance_id"])
    assert datetime.fromisoformat(cuerpo[0]["started_at"]).utcoffset() is not None
    assert isinstance(cuerpo[0]["uptime_seconds"], int)
    assert cuerpo[0]["uptime_seconds"] >= 0


@pytest.mark.django_db
def test_health_returns_unavailable_when_database_cannot_be_checked():
    with patch("config.urls.connection.cursor", side_effect=RuntimeError("synthetic DB failure")):
        respuesta = Client().get("/api/v1/health/")

    assert respuesta.status_code == 503
    assert respuesta.json() == {"status": "unavailable"}
