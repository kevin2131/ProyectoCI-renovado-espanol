from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.test import Client

from thesis.models import DocumentoFuente, SourceDuplicateDecision
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.decisiones_duplicado_fuente import decidir_fuente_duplicado, listar_fuente_duplicado_decisiones


@pytest.fixture
def duplicate_context(db):
    owner = get_user_model().objects.create_user(email="duplicate-owner@example.org", password="pass")
    outsider = get_user_model().objects.create_user(email="duplicate-outsider@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Decisiones de duplicados")
    source_a = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-duplicate-a",
        title="Análisis de sistemas académicos", doi="10.1234/shared", authors_json=[],
    )
    source_b = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.OPENALEX, provider_record_id="W1234567890",
        openalex_id="https://openalex.org/W1234567890", title="Analisis de sistemas academicos",
        doi="10.1234/shared", authors_json=[],
    )
    return owner, outsider, proyecto, source_a, source_b


@pytest.mark.django_db
def test_duplicate_decisions_append_history_without_merging_sources(duplicate_context):
    owner, _, proyecto, source_a, source_b = duplicate_context
    first = decidir_fuente_duplicado(owner, proyecto.id, source_a.id, source_b.id,
                                    "MARK_DUPLICATE", "Coinciden DOI y título", uuid4())
    repeated = decidir_fuente_duplicado(owner, proyecto.id, source_b.id, source_a.id,
                                       "MARK_DUPLICATE", "Coinciden DOI y título", first["idempotency_key"])
    ultimo = decidir_fuente_duplicado(owner, proyecto.id, source_b.id, source_a.id,
                                     "KEEP_SEPARATE", "Revisión manual: son trabajos distintos", uuid4())
    assert first["decision_no"] == 1 and first["created"] is True
    assert repeated["created"] is False and repeated["decision_id"] == first["decision_id"]
    assert ultimo["decision_no"] == 2 and ultimo["is_current"] is True
    assert SourceDuplicateDecision.objects.filter(project=proyecto).count() == 2
    assert DocumentoFuente.objects.filter(project=proyecto).count() == 2
    history = listar_fuente_duplicado_decisiones(owner, proyecto.id)["decisions"]
    assert [row["is_current"] for row in history] == [False, True]
    assert {source_a.id, source_b.id} == set(DocumentoFuente.objects.filter(project=proyecto).values_list("id", flat=True))


@pytest.mark.django_db
def test_duplicate_decision_requires_owner_and_matching_pair(duplicate_context):
    owner, outsider, proyecto, source_a, source_b = duplicate_context
    with pytest.raises(ErrorDominio) as denied:
        decidir_fuente_duplicado(outsider, proyecto.id, source_a.id, source_b.id,
                                "MARK_DUPLICATE", "", uuid4())
    assert denied.value.code == "NOT_FOUND"
    source_c = DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-unrelated",
        title="Otro tema completamente distinto", authors_json=[],
    )
    with pytest.raises(ErrorDominio) as unrelated:
        decidir_fuente_duplicado(owner, proyecto.id, source_a.id, source_c.id,
                                "MARK_DUPLICATE", "", uuid4())
    assert unrelated.value.code == "VALIDATION_ERROR"
    with pytest.raises(ErrorDominio) as idempotency:
        decidir_fuente_duplicado(owner, proyecto.id, source_a.id, source_b.id,
                                "KEEP_SEPARATE", "", "invalid-uuid")
    assert idempotency.value.code == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_duplicate_decision_http_contract_and_history(duplicate_context):
    owner, outsider, proyecto, source_a, source_b = duplicate_context
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    client.get("/api/v1/docs")
    csrf = client.cookies["csrftoken"].value
    carga_util = {
        "source_id": str(source_a.id), "other_source_id": str(source_b.id),
        "decision": "SET_PRIMARY", "primary_source_id": str(source_a.id),
        "note": "Registro preferido por revisión humana",
        "idempotency_key": str(uuid4()),
    }
    respuesta = client.post(f"/api/v1/projects/{proyecto.id}/sources/duplicate-decisions", carga_util,
                           content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()["decision"] == "SET_PRIMARY"
    assert respuesta.json()["primary_source_id"] == str(source_a.id)
    history = client.get(f"/api/v1/projects/{proyecto.id}/sources/duplicate-decisions")
    assert history.status_code == 200
    assert len(history.json()["decisions"]) == 1
    client.force_login(outsider)
    denied = client.get(f"/api/v1/projects/{proyecto.id}/sources/duplicate-decisions")
    assert denied.status_code == 404


@pytest.mark.django_db
def test_duplicate_decision_history_is_append_only_in_postgres(duplicate_context):
    owner, _, proyecto, source_a, source_b = duplicate_context
    resultado = decidir_fuente_duplicado(owner, proyecto.id, source_a.id, source_b.id,
                                    "MARK_DUPLICATE", "", uuid4())
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SourceDuplicateDecision.objects.filter(pk=resultado["decision_id"]).update(note="edited")
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SourceDuplicateDecision.objects.filter(pk=resultado["decision_id"]).delete()


@pytest.mark.django_db
def test_database_rejects_cross_project_duplicate_decision(duplicate_context):
    owner, _, proyecto, source_a, _ = duplicate_context
    other_project = crear_proyecto(owner, "Proyecto aislado")
    source_other = DocumentoFuente.objects.create(
        project=other_project, kind=DocumentoFuente.Kind.EXTERNAL,
        record_provider=DocumentoFuente.RecordProvider.ALICIA, provider_record_id="alicia-other-project",
        title=source_a.title, doi=source_a.doi, authors_json=[],
    )
    first, second = sorted([source_a, source_other], key=lambda source: str(source.id))
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            SourceDuplicateDecision.objects.create(
                project=proyecto, source_a=first, source_b=second, decision_no=1,
                decision=SourceDuplicateDecision.Decision.MARK_DUPLICATE,
                created_by=owner, idempotency_key=uuid4(),
            )
