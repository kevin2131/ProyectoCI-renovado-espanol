"""El aviso previo refleja los prerrequisitos de tareas del envío."""
import hashlib
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model

from thesis.models import ResearchProfile, StepProgress, WorkflowTask, WorkflowTaskExecution
from thesis.servicios.consultas_capitulo import obtener_capitulo
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.recorridos import (
    crear_o_actualizar_borrador, obtener_estado_recorrido, publicar_recorrido_borrador,
)


@pytest.mark.django_db
def test_pendientes_legado_filtra_progreso_por_proyecto_y_version():
    actor = get_user_model().objects.create_user(email="pendientes@example.test", password="prueba")
    proyecto = crear_proyecto(actor, "Pendientes")
    otro = crear_proyecto(actor, "Otro")
    obtener_estado_recorrido(actor, proyecto.id)  # plantilla publicada no cambia el modo legado
    StepProgress.objects.create(project=otro, step_code="P01", status="COMPLETED", output_json={})
    StepProgress.objects.create(project=proyecto, step_code="P02", status="COMPLETED", output_json={})
    pendientes = obtener_capitulo(actor, proyecto.id, 1)["pending_submission_tasks"]
    assert [t["task_id"] for t in pendientes] == ["P01", "P03", "P04", "P05"]
    assert pendientes[0]["title"]


@pytest.mark.django_db
def test_pendientes_configurable_respeta_version_y_tareas_personalizadas():
    actor = get_user_model().objects.create_user(email="pendientes-grafo@example.test", password="prueba")
    proyecto = crear_proyecto(actor, "Grafo")
    obtener_estado_recorrido(actor, proyecto.id)
    crear_o_actualizar_borrador(actor, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(actor, proyecto.id, "Publicación", expected_version=1)
    perfil = ResearchProfile.objects.get(project=proyecto)
    recorrido = perfil.active_workflow
    WorkflowTask.objects.filter(workflow=recorrido, task_id="P03").update(is_optional=True)
    WorkflowTask.objects.filter(workflow=recorrido, task_id="P04").update(is_active=False)
    personalizada = WorkflowTask.objects.create(
        workflow=recorrido, task_id="USR_PRUEBA", title="Tarea adicional", chapter_no=1,
        is_active=True, is_optional=False,
    )
    StepProgress.objects.create(project=proyecto, step_code="P01", status="COMPLETED", output_json={},
                                workflow=recorrido, workflow_version_no=recorrido.version_no)
    ids = {t["task_id"] for t in obtener_capitulo(actor, proyecto.id, 1)["pending_submission_tasks"]}
    assert ids == {"P02", "P05", "USR_PRUEBA"}
    WorkflowTaskExecution.objects.create(
        task=personalizada, workflow=recorrido, revision_no=1, idempotency_key=uuid4(),
        input_json={}, output_json={}, output_sha256=hashlib.sha256(b"{}").hexdigest(), created_by=actor,
    )
    ids = {t["task_id"] for t in obtener_capitulo(actor, proyecto.id, 1)["pending_submission_tasks"]}
    assert ids == {"P02", "P05"}
