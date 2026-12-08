from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.test import Client
from django.utils import timezone

from thesis.models import SearchExecutionSource, DocumentoFuente
from thesis.servicios.fuentes_descubrimiento import select_discovery_candidato
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.estrategias_busqueda import crear_busqueda_estrategia, registrar_ejecucion_busqueda_manual


@pytest.fixture
def candidate_context(db):
    users = get_user_model().objects
    owner = users.create_user(email="candidate-owner@example.org", password="pass")
    outsider = users.create_user(email="candidate-outsider@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Fuentes seleccionadas")
    return owner, outsider, proyecto


def candidate_payload(**overrides):
    carga_util = {
        "provider": "SEMANTIC_SCHOLAR",
        "provider_record_id": "paper_123456",
        "title": "A study of research writing",
        "authors": ["Researcher, A."],
        "publication_year": 2024,
        "doi": "10.1234/research-writing",
        "abstract": "Abstract supplied from a discovery result.",
        "publication_venue": "Example Journal",
        "record_url": "https://www.semanticscholar.org/paper/paper_123456",
        "pdf_url": "https://example.org/open-paper.pdf",
    }
    carga_util.update(overrides)
    return carga_util


@pytest.mark.django_db
def test_select_candidate_is_idempotent_unverified_and_reports_possible_duplicates(candidate_context):
    owner, _, proyecto = candidate_context
    DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia_456",
        title="A study of research writing", doi="10.1234/research-writing", authors_json=[],
        metadata_origin=DocumentoFuente.MetadataOrigin.USER_FILE_IMPORT,
    )
    first = select_discovery_candidato(owner, proyecto.id, candidate_payload())
    second = select_discovery_candidato(owner, proyecto.id, candidate_payload())
    assert first["created"] is True
    assert second["created"] is False
    assert first["metadata_origin"] == DocumentoFuente.MetadataOrigin.USER_SELECTED_CANDIDATE
    assert first["verification_level"] == "USER_SUPPLIED_METADATA_UNVERIFIED"
    assert DocumentoFuente.objects.get(pk=first["source_id"]).verification_status == DocumentoFuente.Status.UNVERIFIED_METADATA
    assert first["full_text_inspected"] is False
    assert first["possible_duplicates"][0]["match"] == "DOI_AND_TITLE"
    assert DocumentoFuente.objects.filter(project=proyecto).count() == 2


@pytest.mark.django_db
def test_candidate_link_to_execution_is_project_scoped_and_append_only(candidate_context):
    owner, outsider, proyecto = candidate_context
    strategy = crear_busqueda_estrategia(owner, proyecto.id, {
        "provider": "OPEN_WEB", "title": "Web abierta", "topic": "Tema", "query_text": "tema de tesis",
        "idempotency_key": str(uuid4()),
    })
    execution = registrar_ejecucion_busqueda_manual(
        owner, proyecto.id, strategy["strategy_id"], timezone.localdate(),
        None, "", uuid4(),
    )
    carga_util = candidate_payload(search_execution_id=execution["execution_id"])
    seleccionado = select_discovery_candidato(owner, proyecto.id, carga_util)
    assert seleccionado["linked_to_execution"] is True
    [link] = SearchExecutionSource.objects.filter(execution_id=execution["execution_id"])
    assert link.link_kind == SearchExecutionSource.LinkKind.DISCOVERY_SELECTION
    assert link.imported_file_sha256 == ""
    with pytest.raises(ErrorDominio) as denied:
        select_discovery_candidato(outsider, proyecto.id, candidate_payload(provider_record_id="paper_other"))
    assert denied.value.code == "NOT_FOUND"
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SearchExecutionSource.objects.filter(pk=link.pk).delete()


@pytest.mark.django_db
def test_database_rejects_cross_project_execution_source_link(candidate_context):
    owner, _, proyecto = candidate_context
    other_project = crear_proyecto(owner, "Otro proyecto")
    strategy = crear_busqueda_estrategia(owner, proyecto.id, {
        "provider": "OPEN_WEB", "title": "Web abierta", "topic": "Tema", "query_text": "tema de tesis",
        "idempotency_key": str(uuid4()),
    })
    execution = registrar_ejecucion_busqueda_manual(
        owner, proyecto.id, strategy["strategy_id"], timezone.localdate(), None, "", uuid4(),
    )
    fuente = DocumentoFuente.objects.create(
        project=other_project, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia_987",
        title="Fuente de otro proyecto", authors_json=[],
    )
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SearchExecutionSource.objects.create(
                execution_id=execution["execution_id"], source=fuente,
                link_kind=SearchExecutionSource.LinkKind.DISCOVERY_SELECTION,
                imported_file_sha256="", created_by=owner,
            )


@pytest.mark.django_db
def test_candidate_rejects_invalid_provider_ids_and_non_https_urls(candidate_context):
    owner, _, proyecto = candidate_context
    with pytest.raises(ErrorDominio) as openalex_id:
        select_discovery_candidato(owner, proyecto.id, candidate_payload(provider="OPENALEX", provider_record_id="evil"))
    assert openalex_id.value.code == "VALIDATION_ERROR"
    with pytest.raises(ErrorDominio) as insecure_url:
        select_discovery_candidato(owner, proyecto.id, candidate_payload(record_url="http://example.org/paper"))
    assert insecure_url.value.code == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_select_discovery_candidate_http_requires_owner(candidate_context):
    owner, outsider, proyecto = candidate_context
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    strategy = crear_busqueda_estrategia(owner, proyecto.id, {
        "provider": "OPEN_WEB", "title": "Búsqueda web", "topic": "Tema de prueba",
        "query_text": "research assistant", "idempotency_key": str(uuid4()),
    })
    execution = registrar_ejecucion_busqueda_manual(
        owner, proyecto.id, strategy["strategy_id"], timezone.localdate(), None, "", uuid4(),
    )
    carga_util = candidate_payload(search_execution_id=execution["execution_id"])
    respuesta = client.post(
        f"/api/v1/projects/{proyecto.id}/sources/select-discovery", carga_util,
        content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert respuesta.status_code == 201, respuesta.content
    body = respuesta.json()
    assert body["verification_level"] == "USER_SUPPLIED_METADATA_UNVERIFIED"
    assert body["record_provider"] == "SEMANTIC_SCHOLAR"
    links = client.get(
        f"/api/v1/projects/{proyecto.id}/search-strategies/{strategy['strategy_id']}"
        f"/executions/{execution['execution_id']}/sources"
    )
    assert links.status_code == 200, links.content
    assert links.json()["sources"][0]["link_kind"] == "DISCOVERY_SELECTION"
    client.force_login(outsider)
    denied = client.post(
        f"/api/v1/projects/{proyecto.id}/sources/select-discovery", candidate_payload(provider_record_id="paper_other"),
        content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert denied.status_code == 404
    denied_links = client.get(
        f"/api/v1/projects/{proyecto.id}/search-strategies/{strategy['strategy_id']}"
        f"/executions/{execution['execution_id']}/sources"
    )
    assert denied_links.status_code == 404
