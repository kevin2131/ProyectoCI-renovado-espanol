import hashlib

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from thesis.integraciones.importacion_bibliografica import analizar_bibliografia
from thesis.models import SearchExecutionSource, DocumentoFuente
from thesis.servicios.bibliografia import importar_bibliografia
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.estrategias_busqueda import crear_busqueda_estrategia, registrar_ejecucion_busqueda_manual


RIS = b"""TY  - JOUR
TI  - A review of academic writing
AU  - Maria Garcia
AU  - Li, Wei
PY  - 2023
DO  - https://doi.org/10.1234/review
JO  - Journal of Examples
AB  - A useful abstract.
ER  -
"""

BIBTEX = b"""@article{garcia2024,
  title = {A {Nested} Title},
  author = {Maria Garcia and Li, Wei},
  year = {2024},
  doi = {10.1234/nested},
  journal = {Example Journal}
}
"""

CSV = b"titulo,autores,a\xc3\xb1o,doi,link\nA title,Garcia; Wei,2022,10.1234/csv,https://example.org/item\n"


@pytest.mark.parametrize(("content", "file_format", "expected_title", "expected_authors", "expected_year"), [
    (RIS, "ris", "A review of academic writing", ["Maria Garcia", "Li, Wei"], 2023),
    (BIBTEX, "bib", "A Nested Title", ["Maria Garcia", "Li, Wei"], 2024),
    (CSV, "csv", "A title", ["Garcia", "Wei"], 2022),
])
def test_supported_bibliography_formats_normalize_metadata(content, file_format, expected_title, expected_authors, expected_year):
    [registro] = analizar_bibliografia(content, file_format)
    assert registro["title"] == expected_title
    assert registro["authors"] == expected_authors
    assert registro["year"] == expected_year
    assert registro["doi"]


def test_parser_rejects_invalid_encoding_format_and_oversized_file():
    for contenido, formato_archivo in [(b"\xff", "ris"), (b"anything", "pdf"), (b"x" * (5 * 1024 * 1024 + 1), "csv")]:
        with pytest.raises(ErrorDominio) as error:
            analizar_bibliografia(contenido, formato_archivo)
        assert error.value.code == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_import_persists_provenance_and_reports_possible_duplicates():
    owner = get_user_model().objects.create_user(email="bib-owner@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Importación bibliográfica")
    first = SimpleUploadedFile("export.ris", RIS, content_type="application/x-research-info-systems")
    importado = importar_bibliografia(owner, proyecto.id, first, "SCOPUS")
    assert importado["records_created"] == 1
    assert importado["provider"] == DocumentoFuente.RecordProvider.SCOPUS
    fuente = DocumentoFuente.objects.get(pk=importado["results"][0]["source_id"])
    assert fuente.imported_by_id == owner.id
    assert fuente.imported_file_sha256 == hashlib.sha256(RIS).hexdigest()
    assert fuente.metadata_origin == DocumentoFuente.MetadataOrigin.USER_FILE_IMPORT
    assert fuente.provider_record_id == f"{importado['file_sha256']}:1"
    assert fuente.verification_status == DocumentoFuente.Status.UNVERIFIED_METADATA

    second = SimpleUploadedFile("again.ris", RIS, content_type="application/x-research-info-systems")
    repeated = importar_bibliografia(owner, proyecto.id, second, "SCOPUS")
    assert repeated["records_already_imported"] == 1
    assert repeated["results"][0]["possible_duplicates"] == []
    assert DocumentoFuente.objects.filter(project=proyecto).count() == 1


@pytest.mark.django_db
def test_import_is_project_scoped_and_returns_cross_provider_duplicate_candidate():
    owner = get_user_model().objects.create_user(email="bib-owner2@example.org", password="pass")
    outsider = get_user_model().objects.create_user(email="bib-outsider@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Bibliografía")
    DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-44",
        title="A review of academic writing", doi="10.1234/review", authors_json=[],
    )
    resultado = importar_bibliografia(owner, proyecto.id, SimpleUploadedFile("export.ris", RIS), "WOS")
    importado = resultado["results"][0]
    assert importado["created"] is True
    assert importado["possible_duplicates"][0]["match"] == "DOI_AND_TITLE"
    with pytest.raises(ErrorDominio) as denied:
        importar_bibliografia(outsider, proyecto.id, SimpleUploadedFile("export.ris", RIS), "WOS")
    assert denied.value.code == "NOT_FOUND"


@pytest.mark.django_db
def test_bibliography_and_peru_discovery_http_contracts():
    owner = get_user_model().objects.create_user(email="bib-http@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Búsqueda web")
    proyecto.profile.place = "Piura"
    proyecto.profile.save(update_fields=["place"])
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    respuesta = client.post(
        f"/api/v1/projects/{proyecto.id}/sources/import-bibliography",
        {"provider": "SCOPUS", "file": SimpleUploadedFile("export.ris", RIS)},
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["records_created"] == 1
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr("thesis.servicios.descubrimiento_peru.buscar_tesis_alicia", lambda *args, **kwargs: [])
        monkeypatch.setattr("thesis.servicios.descubrimiento_peru.buscar_articulos_con_afiliacion_peru", lambda *args, **kwargs: [])
        resultado = client.get(f"/api/v1/projects/{proyecto.id}/discovery/peru?query=tesis")
    assert resultado.status_code == 200, resultado.content
    assert resultado.json()["verification_level"] == "METADATA_ONLY"


@pytest.mark.django_db
def test_import_can_link_each_record_to_exact_manual_search_execution_idempotently():
    owner = get_user_model().objects.create_user(email="bib-execution@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Importación vinculada")
    strategy = crear_busqueda_estrategia(owner, proyecto.id, {
        "provider": "SCOPUS", "title": "Estrategia de prueba", "topic": "Búsqueda de trabajos", 
        "query_text": "academic writing", "idempotency_key": "123e4567-e89b-42d3-a456-426614174000",
    })
    execution = registrar_ejecucion_busqueda_manual(
        owner, proyecto.id, strategy["strategy_id"], timezone.localdate(), 1, "Consulta manual",
        "123e4567-e89b-42d3-a456-426614174001",
    )
    uploaded = SimpleUploadedFile("export.ris", RIS)
    resultado = importar_bibliografia(owner, proyecto.id, uploaded, "SCOPUS", execution["execution_id"])
    assert resultado["search_execution_id"] == execution["execution_id"]
    assert resultado["sources_linked_to_execution"] == 1
    link = SearchExecutionSource.objects.get(execution_id=execution["execution_id"])
    assert str(link.source_id) == resultado["results"][0]["source_id"]
    assert link.link_kind == SearchExecutionSource.LinkKind.BIBLIOGRAPHY_IMPORT
    assert link.imported_file_sha256 == hashlib.sha256(RIS).hexdigest()

    repeat = importar_bibliografia(owner, proyecto.id, SimpleUploadedFile("again.ris", RIS), "SCOPUS",
                                 execution["execution_id"])
    assert repeat["records_created"] == 0
    assert repeat["records_already_imported"] == 1
    assert repeat["sources_linked_to_execution"] == 0
    assert SearchExecutionSource.objects.filter(execution_id=execution["execution_id"]).count() == 1


@pytest.mark.django_db
def test_import_rejects_execution_from_another_project():
    owner = get_user_model().objects.create_user(email="bib-other-project@example.org", password="pass")
    project_a = crear_proyecto(owner, "Proyecto A")
    project_b = crear_proyecto(owner, "Proyecto B")
    strategy = crear_busqueda_estrategia(owner, project_a.id, {
        "provider": "SCOPUS", "title": "Estrategia", "topic": "Tema de búsqueda", 
        "query_text": "research methods", "idempotency_key": "123e4567-e89b-42d3-a456-426614174002",
    })
    execution = registrar_ejecucion_busqueda_manual(
        owner, project_a.id, strategy["strategy_id"], timezone.localdate(), None, "",
        "123e4567-e89b-42d3-a456-426614174003",
    )
    with pytest.raises(ErrorDominio) as not_found:
        importar_bibliografia(owner, project_b.id, SimpleUploadedFile("export.ris", RIS), "SCOPUS",
                            execution["execution_id"])
    assert not_found.value.code == "NOT_FOUND"


@pytest.mark.django_db
def test_bibliography_http_form_can_link_import_to_execution():
    owner = get_user_model().objects.create_user(email="bib-execution-http@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Importación enlazada por API")
    strategy = crear_busqueda_estrategia(owner, proyecto.id, {
        "provider": "WEB_OF_SCIENCE", "title": "Consulta WoS", "topic": "Tema de investigación",
        "query_text": "academic writing", "idempotency_key": "123e4567-e89b-42d3-a456-426614174004",
    })
    execution = registrar_ejecucion_busqueda_manual(
        owner, proyecto.id, strategy["strategy_id"], timezone.localdate(), 1, "",
        "123e4567-e89b-42d3-a456-426614174005",
    )
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    respuesta = client.post(
        f"/api/v1/projects/{proyecto.id}/sources/import-bibliography",
        {"provider": "WOS", "execution_id": execution["execution_id"],
         "file": SimpleUploadedFile("export.ris", RIS)},
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["search_execution_id"] == execution["execution_id"]
    assert respuesta.json()["sources_linked_to_execution"] == 1
