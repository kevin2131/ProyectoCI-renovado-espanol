import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.test import Client, override_settings

from thesis.integraciones.llm import AdaptadorProveedorSimuladoDesarrollo, establecer_sobrescritura_adaptador_pruebas
from thesis.models import (
    AIGenerationBatch, AIGenerationBatchItem, AIGenerationBatchSynthesis, AIGenerationJob,
    ProjectWorkflow, ResearchProfile, WorkflowDependency, WorkflowTaskExecution,
)
from thesis.servicios.lotes_ia import crear_ia_lote, obtener_ia_lote, cancelar_ia_lote, _lote_estado
from thesis.servicios.sintesis_lotes import (
    crear_lote_sintesis, decidir_lote_sintesis, obtener_lote_sintesis,
)
from thesis.servicios.trabajos_ia import ejecutar_siguiente_trabajo_ia
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.revisiones import asignar_asesor
from thesis.servicios.recorridos import crear_o_actualizar_borrador, obtener_estado_recorrido, publicar_recorrido_borrador


@pytest.fixture(autouse=True)
def reset_adapter():
    establecer_sobrescritura_adaptador_pruebas(None)
    yield
    establecer_sobrescritura_adaptador_pruebas(None)


@pytest.fixture
def batch_context(db):
    User = get_user_model()
    owner = User.objects.create_user(email="batch-owner@example.org", password="pass")
    advisor = User.objects.create_user(email="batch-advisor@example.org", password="pass")
    stranger = User.objects.create_user(email="batch-stranger@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Lotes IA")
    asignar_asesor(owner, proyecto.id, advisor.email)
    obtener_estado_recorrido(owner, proyecto.id)
    crear_o_actualizar_borrador(owner, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(owner, proyecto.id, "Activar recorrido", expected_version=1)
    crear_o_actualizar_borrador(
        owner, proyecto.id,
        {"tasks": [
            {"task_id": "USR_BATCH_A", "title": "Tarea A", "chapter_no": 1,
             "order_index": 90, "is_active": True, "is_optional": True,
             "prompt_text": "Devuelve un resultado breve.",
             "output_schema": {"type": "object", "required": ["result"],
                               "properties": {"result": {"type": "string"}},
                               "additionalProperties": False}},
            {"task_id": "USR_BATCH_B", "title": "Tarea B", "chapter_no": 1,
             "order_index": 91, "is_active": True, "is_optional": True,
             "prompt_text": "Devuelve otro resultado breve.",
             "output_schema": {"type": "object", "required": ["result"],
                               "properties": {"result": {"type": "string"}},
                               "additionalProperties": False}},
        ]}, expected_version=0,
    )
    publicar_recorrido_borrador(owner, proyecto.id, "Publicar tareas de prueba", expected_version=1)
    perfil = ResearchProfile.objects.get(project=proyecto)
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response={"result": "mock"}))
    return owner, advisor, stranger, proyecto, perfil


def payload_for(profile, tasks=None, key=None):
    return {
        "tasks": tasks or [
            {"task_id": "USR_BATCH_A", "input_data": {"x": 1}, "context_refs": []},
            {"task_id": "USR_BATCH_B", "input_data": {"x": 2}, "context_refs": []},
        ],
        "expected_state_version": profile.lock_version,
        "workflow_version_no": profile.active_workflow.version_no,
        "idempotency_key": key or uuid4(),
    }


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_creation_http_and_same_key_idempotency(batch_context):
    owner, _, _, proyecto, perfil = batch_context
    client = Client()
    client.force_login(owner)
    datos = payload_for(perfil)
    body = {**datos, "idempotency_key": str(datos["idempotency_key"])}
    respuesta = client.post(
        f"/api/v1/projects/{proyecto.id}/ai-batches", data=json.dumps(body),
        content_type="application/json",
    )
    assert respuesta.status_code == 202, respuesta.content
    resultado = respuesta.json()
    assert resultado["status"] == "QUEUED"
    assert resultado["item_count"] == 2
    assert resultado["status_counts"] == {
        "queued": 2, "running": 0, "succeeded": 0, "failed": 0, "cancelled": 0,
    }
    assert [item["task_id"] for item in resultado["items"]] == ["USR_BATCH_A", "USR_BATCH_B"]
    assert AIGenerationJob.objects.filter(project=proyecto).count() == 2
    assert AIGenerationBatchItem.objects.filter(batch_id=resultado["batch_id"]).count() == 2
    listed = client.get(f"/api/v1/projects/{proyecto.id}/ai-batches")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["batch_id"] == resultado["batch_id"]
    fetched = client.get(f"/api/v1/projects/{proyecto.id}/ai-batches/{resultado['batch_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["request_sha256"] == resultado["request_sha256"]

    repeated = client.post(
        f"/api/v1/projects/{proyecto.id}/ai-batches", data=json.dumps(body),
        content_type="application/json",
    )
    assert repeated.status_code == 202
    assert repeated.json()["batch_id"] == resultado["batch_id"]
    assert AIGenerationJob.objects.filter(project=proyecto).count() == 2

    body["tasks"][0]["input_data"] = {"x": 999}
    conflict = client.post(
        f"/api/v1/projects/{proyecto.id}/ai-batches", data=json.dumps(body),
        content_type="application/json",
    )
    assert conflict.status_code == 409
    assert AIGenerationJob.objects.filter(project=proyecto).count() == 2


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_rejects_duplicates_limit_internal_dependencies_and_non_owner(batch_context):
    owner, advisor, _, proyecto, perfil = batch_context
    same = [{"task_id": "USR_BATCH_A"}, {"task_id": "USR_BATCH_A"}]
    with pytest.raises(ErrorDominio) as duplicate:
        crear_ia_lote(owner, proyecto.id, same, perfil.lock_version,
                        perfil.active_workflow.version_no, uuid4())
    assert duplicate.value.code == "VALIDATION_ERROR"
    too_many = [{"task_id": f"USR_{i}"} for i in range(9)]
    with pytest.raises(ErrorDominio):
        crear_ia_lote(owner, proyecto.id, too_many, perfil.lock_version,
                        perfil.active_workflow.version_no, uuid4())

    task_a = perfil.active_workflow.tasks.get(task_id="USR_BATCH_A")
    task_b = perfil.active_workflow.tasks.get(task_id="USR_BATCH_B")
    WorkflowDependency.objects.create(
        workflow=perfil.active_workflow, source_task=task_a, target_task=task_b,
        dependency_type=WorkflowDependency.Type.DATA_REQUIRED, is_blocking=True,
    )
    with pytest.raises(ErrorDominio) as dependency:
        crear_ia_lote(owner, proyecto.id,
                        [{"task_id": task_a.task_id}, {"task_id": task_b.task_id}],
                        perfil.lock_version, perfil.active_workflow.version_no, uuid4())
    assert dependency.value.code == "BATCH_DEPENDENCY_CONFLICT"
    assert AIGenerationBatch.objects.filter(project=proyecto).count() == 0

    with pytest.raises(ErrorDominio) as permission:
        crear_ia_lote(advisor, proyecto.id, [{"task_id": "USR_BATCH_A"}],
                        perfil.lock_version, perfil.active_workflow.version_no, uuid4())
    assert permission.value.code == "NOT_FOUND"


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_cancel_and_aggregate_mixed_statuses(batch_context):
    owner, _, stranger, proyecto, perfil = batch_context
    creado = crear_ia_lote(owner, proyecto.id, payload_for(perfil)["tasks"],
                              perfil.lock_version, perfil.active_workflow.version_no, uuid4())
    batch_id = creado["batch_id"]
    trabajos = list(AIGenerationJob.objects.filter(project=proyecto).order_by("created_at"))
    trabajos[0].status = AIGenerationJob.Status.SUCCEEDED
    trabajos[0].output_data = {"result": "ok"}
    trabajos[0].save(update_fields=["status", "output_data"])
    mixed = obtener_ia_lote(owner, proyecto.id, batch_id)
    assert mixed["status"] == "QUEUED"  # hay una tarea en cola y ninguna en RUNNING

    cancelled = cancelar_ia_lote(owner, proyecto.id, batch_id)
    assert cancelled["cancellation"] == {"cancelled": 1, "already_terminal": 1, "still_running": 0}
    assert cancelled["status"] == "PARTIAL"
    assert AIGenerationJob.objects.get(pk=trabajos[1].pk).status == AIGenerationJob.Status.CANCELLED
    with pytest.raises(ErrorDominio) as hidden:
        obtener_ia_lote(stranger, proyecto.id, batch_id)
    assert hidden.value.code == "NOT_FOUND"


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_cancellation_does_not_interrupt_running_job(batch_context):
    owner, _, _, proyecto, perfil = batch_context
    creado = crear_ia_lote(owner, proyecto.id, payload_for(perfil)["tasks"],
                              perfil.lock_version, perfil.active_workflow.version_no, uuid4())
    trabajos = list(AIGenerationJob.objects.filter(project=proyecto).order_by("created_at"))
    trabajos[0].status = AIGenerationJob.Status.RUNNING
    trabajos[0].save(update_fields=["status"])
    client = Client()
    client.force_login(owner)
    respuesta = client.post(f"/api/v1/projects/{proyecto.id}/ai-batches/{creado['batch_id']}/cancel")
    assert respuesta.status_code == 200
    resultado = respuesta.json()
    assert resultado["cancellation"] == {"cancelled": 1, "already_terminal": 0, "still_running": 1}
    assert AIGenerationJob.objects.get(pk=trabajos[0].pk).status == AIGenerationJob.Status.RUNNING


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_and_item_rows_are_append_only_in_postgresql(batch_context):
    owner, _, _, proyecto, perfil = batch_context
    creado = crear_ia_lote(owner, proyecto.id, payload_for(perfil)["tasks"],
                              perfil.lock_version, perfil.active_workflow.version_no, uuid4())
    lote = AIGenerationBatch.objects.get(pk=creado["batch_id"])
    elemento = AIGenerationBatchItem.objects.filter(batch=lote).first()
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AIGenerationBatch.objects.filter(pk=lote.pk).update(request_sha256="0" * 64)
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AIGenerationBatchItem.objects.filter(pk=elemento.pk).update(input_sha256="0" * 64)


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_rolls_back_when_later_job_validation_fails(batch_context):
    owner, _, _, proyecto, perfil = batch_context
    task_a = perfil.active_workflow.tasks.get(task_id="USR_BATCH_A")
    task_b = perfil.active_workflow.tasks.get(task_id="USR_BATCH_B")
    external = perfil.active_workflow.tasks.get(task_id="P01")
    WorkflowDependency.objects.create(
        workflow=perfil.active_workflow, source_task=task_b, target_task=external,
        dependency_type=WorkflowDependency.Type.DATA_REQUIRED, is_blocking=True,
    )
    with pytest.raises(ErrorDominio) as blocked:
        crear_ia_lote(owner, proyecto.id,
                        [{"task_id": task_a.task_id}, {"task_id": task_b.task_id}],
                        perfil.lock_version, perfil.active_workflow.version_no, uuid4())
    assert blocked.value.code == "PREREQUISITE_LOCKED"
    assert AIGenerationBatch.objects.filter(project=proyecto).count() == 0
    assert AIGenerationJob.objects.filter(project=proyecto).count() == 0


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=True)
def test_batch_rejects_synchronous_provider_mode_without_persisting(batch_context):
    owner, _, _, proyecto, perfil = batch_context
    with pytest.raises(ErrorDominio) as sync_mode:
        crear_ia_lote(owner, proyecto.id, payload_for(perfil)["tasks"],
                        perfil.lock_version, perfil.active_workflow.version_no, uuid4())
    assert sync_mode.value.code == "ASYNC_GENERATION_REQUIRED"
    assert AIGenerationBatch.objects.filter(project=proyecto).count() == 0
    assert AIGenerationJob.objects.filter(project=proyecto).count() == 0


@pytest.mark.parametrize(("statuses", "expected"), [
    (["QUEUED", "QUEUED"], "QUEUED"),
    (["RUNNING", "QUEUED"], "RUNNING"),
    (["SUCCEEDED", "SUCCEEDED"], "SUCCEEDED"),
    (["FAILED", "FAILED"], "FAILED"),
    (["CANCELLED", "CANCELLED"], "CANCELLED"),
    (["SUCCEEDED", "FAILED"], "PARTIAL"),
    (["SUCCEEDED", "QUEUED"], "QUEUED"),
])
def test_aggregate_status_derives_all_documented_combinations(statuses, expected):
    assert _lote_estado([SimpleNamespace(status=status) for status in statuses]) == expected


def _set_job_succeeded_with_output(job, output):
    import hashlib
    job.status = AIGenerationJob.Status.SUCCEEDED
    job.output_data = output
    job.output_sha256 = hashlib.sha256(
        json.dumps(output, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    job.save(update_fields=["status", "output_data", "output_sha256"])


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_synthesis_snapshots_sources_generates_report_and_never_writes_manuscript(batch_context):
    owner, advisor, stranger, proyecto, perfil = batch_context
    creado = crear_ia_lote(
        owner, proyecto.id, payload_for(perfil)["tasks"], perfil.lock_version,
        perfil.active_workflow.version_no, uuid4(),
    )
    trabajos = list(AIGenerationJob.objects.filter(project=proyecto).order_by("created_at"))
    _set_job_succeeded_with_output(trabajos[0], {"result": "A"})
    _set_job_succeeded_with_output(trabajos[1], {"result": "B"})

    synthesis_output = {
        "summary": "Las dos tareas presentan alternativas sobre el mismo objetivo.",
        "summary_source_task_ids": ["USR_BATCH_A", "USR_BATCH_B"],
        "agreements": [{
            "claim": "Ambas proponen evaluar el mismo fenómeno.",
            "source_task_ids": ["USR_BATCH_A", "USR_BATCH_B"],
        }],
        "differences": [{
            "topic": "Unidad de análisis",
            "observations": [
                {"task_id": "USR_BATCH_A", "observation": "Propone docentes."},
                {"task_id": "USR_BATCH_B", "observation": "Propone estudiantes."},
            ],
        }],
        "gaps": [{"description": "No se proporcionó evidencia de acceso a la población."}],
        "recommendations": [{
            "recommendation": "Confirmar la unidad de análisis con el asesor.",
            "rationale": "Las tareas proponen unidades distintas.",
            "source_task_ids": ["USR_BATCH_A", "USR_BATCH_B"],
        }],
    }
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=synthesis_output))
    synthesis = crear_lote_sintesis(
        owner, proyecto.id, UUID(creado["batch_id"]),
        [trabajos[0].id, trabajos[1].id], uuid4(),
    )
    synthesis_row = AIGenerationBatchSynthesis.objects.get(pk=synthesis["synthesis_id"])
    assert synthesis["status"] == "QUEUED"
    assert synthesis["sources"][0]["task_id"] == "USR_BATCH_A"
    assert synthesis_row.source_snapshot[0]["output_data"] == {"result": "A"}

    # La entrada de la síntesis permanece fija aunque cambie la decisión del trabajo de origen.
    trabajos[0].acceptance_status = AIGenerationJob.AcceptanceStatus.REJECTED
    trabajos[0].save(update_fields=["acceptance_status"])
    assert ejecutar_siguiente_trabajo_ia() is True
    resultado = obtener_lote_sintesis(
        advisor, proyecto.id, UUID(creado["batch_id"]), UUID(synthesis["synthesis_id"]),
    )
    assert resultado["status"] == "SUCCEEDED"
    assert resultado["decision_status"] == "PENDING_REVIEW"
    assert resultado["output_data"]["summary_source_task_ids"] == ["USR_BATCH_A", "USR_BATCH_B"]
    assert resultado["sources"][0]["acceptance_status_at_snapshot"] == "PENDING_ACCEPTANCE"
    assert resultado["output_sha256"]
    assert not WorkflowTaskExecution.objects.filter(workflow=perfil.active_workflow).exists()
    assert AIGenerationBatchSynthesis.objects.get(pk=synthesis["synthesis_id"]).source_snapshot[0]["output_data"] == {"result": "A"}
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AIGenerationBatchSynthesis.objects.filter(pk=synthesis["synthesis_id"]).update(
                output_data={"summary": "alterada"},
            )
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AIGenerationBatchSynthesis.objects.filter(pk=synthesis["synthesis_id"]).update(
                decision_status=AIGenerationBatchSynthesis.DecisionStatus.ACCEPTED,
            )

    aceptado = decidir_lote_sintesis(
        owner, proyecto.id, UUID(creado["batch_id"]), UUID(synthesis["synthesis_id"]),
        "ACCEPTED", uuid4(), "Informe auxiliar revisado.",
    )
    assert aceptado["decision_status"] == "ACCEPTED"
    assert obtener_lote_sintesis(
        advisor, proyecto.id, UUID(creado["batch_id"]), UUID(synthesis["synthesis_id"]),
    )["decision_reason"] == "Informe auxiliar revisado."
    with pytest.raises(ErrorDominio):
        decidir_lote_sintesis(
            owner, proyecto.id, UUID(creado["batch_id"]), UUID(synthesis["synthesis_id"]),
            "REJECTED", uuid4(), "Cambio de decisión",
        )
    with pytest.raises(ErrorDominio):
        obtener_lote_sintesis(
            stranger, proyecto.id, UUID(creado["batch_id"]), UUID(synthesis["synthesis_id"]),
        )


@pytest.mark.django_db
@override_settings(TESISMCP_SYNC_AI_GENERATION=False)
def test_batch_synthesis_rejects_unselected_task_references_and_preserves_snapshot(batch_context):
    owner, _, _, proyecto, perfil = batch_context
    creado = crear_ia_lote(
        owner, proyecto.id, payload_for(perfil)["tasks"], perfil.lock_version,
        perfil.active_workflow.version_no, uuid4(),
    )
    trabajos = list(AIGenerationJob.objects.filter(project=proyecto).order_by("created_at"))
    _set_job_succeeded_with_output(trabajos[0], {"result": "A"})
    _set_job_succeeded_with_output(trabajos[1], {"result": "B"})
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response={
        "summary": "Resumen con una referencia inexistente.",
        "summary_source_task_ids": ["USR_NOT_SELECTED"],
        "agreements": [], "differences": [], "gaps": [], "recommendations": [],
    }))
    synthesis = crear_lote_sintesis(
        owner, proyecto.id, UUID(creado["batch_id"]), [trabajos[0].id, trabajos[1].id], uuid4(),
    )
    assert ejecutar_siguiente_trabajo_ia() is True
    failed = AIGenerationBatchSynthesis.objects.get(pk=synthesis["synthesis_id"])
    assert failed.status == AIGenerationBatchSynthesis.Status.FAILED
    assert failed.error_code == "OUTPUT_INVALID"
    assert failed.attempts == 1
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AIGenerationBatchSynthesis.objects.filter(pk=failed.pk).update(source_snapshot=[])
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AIGenerationBatchSynthesis.objects.filter(pk=failed.pk).delete()
