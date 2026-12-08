from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model

from thesis.integraciones.semantic_scholar import buscar_articulos
from thesis.servicios.descubrimiento import busqueda_semantic_scholar
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto


def test_semantic_scholar_results_are_metadata_only():
    carga_util = {"data": [{
        "paperId": "paper-1", "title": "Artículo de prueba", "year": 2024,
        "authors": [{"name": "Autora"}], "url": "https://example.org/record",
        "externalIds": {"DOI": "10.1234/test"},
        "openAccessPdf": {"url": "https://example.org/test.pdf"},
    }]}
    from unittest.mock import MagicMock
    respuesta = MagicMock()
    respuesta.__enter__.return_value = respuesta
    with patch("thesis.integraciones.semantic_scholar.urlopen", return_value=respuesta), \
         patch("thesis.integraciones.semantic_scholar.json.load", return_value=carga_util):
        papers = buscar_articulos("consulta de prueba")
    assert papers[0]["title"] == "Artículo de prueba"
    assert papers[0]["verification_level"] == "METADATA_ONLY"
    assert papers[0]["full_text_inspected"] is False


def test_semantic_scholar_429_reports_rate_limit():
    from urllib.error import HTTPError
    error_429 = HTTPError("https://api.semanticscholar.org", 429, "Too Many Requests", {}, None)
    with patch("thesis.integraciones.semantic_scholar.urlopen", side_effect=error_429):
        with pytest.raises(ErrorDominio) as exc:
            buscar_articulos("consulta de prueba")
    assert exc.value.code == "SEARCH_UNAVAILABLE"
    assert "429" in exc.value.message


@pytest.mark.django_db
def test_semantic_scholar_search_requires_project_access():
    users = get_user_model().objects
    owner = users.create_user(email="discovery-owner@example.org", password="pass")
    other = users.create_user(email="discovery-other@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Prueba")
    with patch("thesis.servicios.descubrimiento.buscar_articulos", return_value=[]) as provider:
        resultado = busqueda_semantic_scholar(owner, proyecto.id, "investigación educativa")
    provider.assert_called_once()
    assert resultado["full_text_inspected"] is False
    with pytest.raises(ErrorDominio) as denied:
        busqueda_semantic_scholar(other, proyecto.id, "investigación educativa")
    assert denied.value.code == "NOT_FOUND"
