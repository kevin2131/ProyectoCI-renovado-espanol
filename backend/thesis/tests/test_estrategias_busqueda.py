from datetime import timedelta
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.test import Client
from django.utils import timezone

from thesis.models import SearchExecution, SearchStrategy
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.estrategias_busqueda import (
    crear_busqueda_estrategia,
    obtener_busqueda_estrategia_historial,
    listar_ejecuciones_busqueda_manual,
    listar_estrategias_busqueda,
    registrar_ejecucion_busqueda_manual,
    revise_busqueda_estrategia,
)


@pytest.fixture
def search_context(db):
    users = get_user_model().objects
    owner = users.create_user(email="search-strategy-owner@example.org", password="pass")
    outsider = users.create_user(email="search-strategy-outsider@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Búsqueda reproducible")
    return owner, outsider, proyecto


def strategy_payload(**overrides):
    carga_util = {
        "provider": "SCOPUS",
        "title": "Sistemas de apoyo a tesis",
        "topic": "Asistentes digitales para metodología de investigación",
        "query_text": "thesis assistant research methodology",
        "search_equation": '("thesis" OR "research project") AND ("assistant" OR "methodology")',
        "concepts": ["thesis", "research assistant", "metodología"],
        "filters": {"year_from": 2020, "document_type": ["article", "conference paper"]},
        "search_url": "https://www.scopus.com/",
        "idempotency_key": str(uuid4()),
    }
    carga_util.update(overrides)
    return carga_util


@pytest.mark.django_db
def test_strategy_create_revise_history_and_stale_version_conflict(search_context):
    owner, _, proyecto = search_context
    first_payload = strategy_payload()
    first = crear_busqueda_estrategia(owner, proyecto.id, first_payload)
    repeated = crear_busqueda_estrategia(owner, proyecto.id, first_payload)
    assert repeated["strategy_id"] == first["strategy_id"]
    assert first["version_no"] == 1

    edited = strategy_payload(
        title="Revisión de sistemas de apoyo a tesis",
        topic="Asistentes digitales y metodología académica",
        idempotency_key=str(uuid4()),
    )
    second = revise_busqueda_estrategia(owner, proyecto.id, first["strategy_id"], 1, edited)
    assert second["version_no"] == 2
    assert second["supersedes_strategy_id"] == first["strategy_id"]
    assert len(obtener_busqueda_estrategia_historial(owner, proyecto.id, first["strategy_id"])) == 2
    assert len(listar_estrategias_busqueda(owner, proyecto.id)) == 1
    assert listar_estrategias_busqueda(owner, proyecto.id)[0]["version_no"] == 2

    with pytest.raises(ErrorDominio) as stale:
        revise_busqueda_estrategia(owner, proyecto.id, first["strategy_id"], 1,
                               strategy_payload(idempotency_key=str(uuid4())))
    assert stale.value.code == "VERSION_CONFLICT"


@pytest.mark.django_db
def test_manual_execution_is_user_declared_idempotent_and_bound_to_exact_version(search_context):
    owner, _, proyecto = search_context
    strategy = crear_busqueda_estrategia(owner, proyecto.id, strategy_payload())
    clave = uuid4()
    execution_date = timezone.localdate() - timedelta(days=2)
    resultado = registrar_ejecucion_busqueda_manual(owner, proyecto.id, strategy["strategy_id"],
                                            execution_date, 42, "Exporté RIS", clave)
    repeated = registrar_ejecucion_busqueda_manual(owner, proyecto.id, strategy["strategy_id"],
                                              execution_date, 42, "Exporté RIS", clave)
    assert repeated["execution_id"] == resultado["execution_id"]
    assert resultado["execution_mode"] == "MANUAL_USER_DECLARED"
    assert resultado["strategy_version_no"] == 1
    assert resultado["reported_result_count"] == 42
    assert len(listar_ejecuciones_busqueda_manual(owner, proyecto.id, strategy["strategy_id"])) == 1
    assert SearchExecution.objects.get(pk=resultado["execution_id"]).executed_by_id == owner.id


@pytest.mark.django_db
def test_strategy_access_url_validation_and_immutable_history(search_context):
    owner, outsider, proyecto = search_context
    with pytest.raises(ErrorDominio) as bad_url:
        crear_busqueda_estrategia(owner, proyecto.id, strategy_payload(search_url="https://evil.example/login"))
    assert bad_url.value.code == "VALIDATION_ERROR"

    strategy = crear_busqueda_estrategia(owner, proyecto.id, strategy_payload())
    with pytest.raises(ErrorDominio) as denied:
        obtener_busqueda_estrategia_historial(outsider, proyecto.id, strategy["strategy_id"])
    assert denied.value.code == "NOT_FOUND"

    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SearchStrategy.objects.filter(pk=strategy["strategy_id"]).update(title="alterado directamente")
    execution = registrar_ejecucion_busqueda_manual(owner, proyecto.id, strategy["strategy_id"],
                                               timezone.localdate(), None, "", uuid4())
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SearchExecution.objects.filter(pk=execution["execution_id"]).delete()


@pytest.mark.django_db
def test_search_strategy_http_contract_and_permissions(search_context):
    owner, outsider, proyecto = search_context
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    carga_util = strategy_payload()
    respuesta = client.post(f"/api/v1/projects/{proyecto.id}/search-strategies", carga_util,
                          content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
    assert respuesta.status_code == 201, respuesta.content
    strategy_id = respuesta.json()["strategy_id"]
    execution_response = client.post(
        f"/api/v1/projects/{proyecto.id}/search-strategies/{strategy_id}/executions/manual",
        {"execution_date": timezone.localdate().isoformat(), "reported_result_count": 12,
         "notes": "Consulta realizada por el tesista", "idempotency_key": str(uuid4())},
        content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
    )
    assert execution_response.status_code == 201, execution_response.content
    assert execution_response.json()["execution_mode"] == "MANUAL_USER_DECLARED"
    client.force_login(outsider)
    assert client.get(f"/api/v1/projects/{proyecto.id}/search-strategies").status_code == 404
