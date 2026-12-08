"""Pruebas unitarias para el disparo ligero de Azure Container Apps Jobs."""

import io
import json
import urllib.error
from unittest.mock import patch

from thesis.servicios.azure_jobs import (
    disparar_worker_documental_azure,
    disparar_worker_ia_azure,
)


class _RespuestaFalsa:
    def __init__(self, status: int, body: dict):
        self.status = status
        self._body = json.dumps(body).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_disparo_azure_es_noop_si_esta_deshabilitado(monkeypatch):
    monkeypatch.delenv("TESISMCP_AZURE_JOB_TRIGGER_ENABLED", raising=False)
    with patch("thesis.servicios.azure_jobs.urllib.request.urlopen") as mock_urlopen:
        assert disparar_worker_documental_azure("job-123") is False
        assert disparar_worker_ia_azure("job-456") is False
        mock_urlopen.assert_not_called()


def test_disparo_azure_envia_peticion_arm_y_tolera_fallos(monkeypatch):
    monkeypatch.setenv("TESISMCP_AZURE_JOB_TRIGGER_ENABLED", "1")
    monkeypatch.setenv("TESISMCP_AZURE_TENANT_ID", "tenant-test")
    monkeypatch.setenv("TESISMCP_AZURE_CLIENT_ID", "client-test")
    monkeypatch.setenv("TESISMCP_AZURE_CLIENT_SECRET", "secret-test")
    monkeypatch.setenv("TESISMCP_AZURE_SUBSCRIPTION_ID", "sub-test")
    monkeypatch.setenv("TESISMCP_AZURE_RESOURCE_GROUP", "rg-tesismcp-preview")
    monkeypatch.setenv("TESISMCP_AZURE_DOC_JOB_NAME", "job-tesismcp-doc-worker")

    llamadas = []

    def fake_urlopen(req, timeout=5.0):
        llamadas.append((req.full_url, req.get_method(), dict(req.header_items())))
        if "oauth2/v2.0/token" in req.full_url:
            return _RespuestaFalsa(200, {"access_token": "tok-abc"})
        return _RespuestaFalsa(202, {"name": "exec-1"})

    with patch("thesis.servicios.azure_jobs.urllib.request.urlopen", side_effect=fake_urlopen):
        assert disparar_worker_documental_azure("job-999") is True

    assert len(llamadas) == 2
    assert "jobs/job-tesismcp-doc-worker/start?api-version=2024-03-01" in llamadas[1][0]
    assert llamadas[1][2]["Authorization"] == "Bearer tok-abc"

    with patch(
        "thesis.servicios.azure_jobs.urllib.request.urlopen",
        side_effect=urllib.error.URLError("timeout"),
    ):
        assert disparar_worker_ia_azure("job-888") is False
