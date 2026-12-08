import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.core.management.base import CommandError

from thesis.integraciones.llm import AdaptadorProveedorSimuladoDesarrollo, establecer_sobrescritura_adaptador_pruebas
from thesis.models import (
    AIGenerationJob,
    Chapter,
    ChapterDocumentRevision,
    ChapterRevision,
    ProjectWorkflow,
    ResearchProfile,
    StepProgress,
    WorkflowTask,
    WorkflowTaskExecution,
)
from thesis.servicios.trabajos_ia import (
    _contenido_md_propuesta_aceptada,
    aceptar_ia_propuesta,
    cancelar_ia_trabajo,
    obtener_ia_trabajo,
    rechazar_ia_propuesta,
    solicitar_generacion_tarea,
    procesar_trabajo_generacion_ia,
    ejecutar_siguiente_trabajo_ia,
    fallar_trabajos_ia_interrumpidos,
)
from thesis.servicios.esquemas_salida import validar_salida_datos
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.exportaciones import exportar_borrador_docx
from thesis.servicios.documentos_capitulo import guardar_capitulo_documento
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.revisiones import asignar_asesor
from thesis.servicios.recorridos import crear_o_actualizar_borrador, obtener_estado_recorrido, publicar_recorrido_borrador


@pytest.fixture(autouse=True)
def reset_llm_adapter_override():
    establecer_sobrescritura_adaptador_pruebas(None)
    yield
    establecer_sobrescritura_adaptador_pruebas(None)


@pytest.fixture
def ai_context(db, settings):
    settings.TESISMCP_SYNC_AI_GENERATION = True
    User = get_user_model()
    owner = User.objects.create_user(email="ai-owner@example.org", password="pass")
    advisor = User.objects.create_user(email="ai-advisor@example.org", password="pass")
    stranger = User.objects.create_user(email="ai-stranger@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Tesis IA Asistida")
    asignar_asesor(owner, proyecto.id, advisor.email)

    # Activar recorrido configurable
    obtener_estado_recorrido(owner, proyecto.id)
    crear_o_actualizar_borrador(owner, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(owner, proyecto.id, "Activar recorrido base", expected_version=1)

    return owner, advisor, stranger, proyecto


def get_p01_sample_data():
    candidates = [
        {
            "id": i,
            "titulo_tentativo": f"Tema candidato automatizado número {i}",
            "pros": ["Acceso a datos primarios"],
            "contras": ["Tiempo limitado"],
            "viabilidad_preliminar": "ALTA" if i == 1 else "MEDIA",
        }
        for i in range(1, 6)
    ]
    return {"temas_propuestos": candidates, "tema_preseleccionado_id": 1}


def test_accepted_proposal_projects_only_explicit_chapter_text():
    chapter_text = "## Introducción\n\nTexto académico de la propuesta."
    assert _contenido_md_propuesta_aceptada("P05", {"contenido_markdown": chapter_text}) == chapter_text
    assert _contenido_md_propuesta_aceptada("P29", {"contenido_markdown": chapter_text}) == chapter_text

    estructurado = {"preguntas": ["¿Qué ocurre?"], "conteo": 1}
    rendered_structured = _contenido_md_propuesta_aceptada("P01", estructurado)
    assert "```json" not in rendered_structured
    assert "¿Qué ocurre?" in rendered_structured
    assert "## Mapa de temas viables" in rendered_structured
    assert "## P01." not in rendered_structured

    with pytest.raises(ErrorDominio) as invalid_text:
        _contenido_md_propuesta_aceptada("P05", {"contenido_markdown": "   "})
    assert invalid_text.value.code == "OUTPUT_INVALID"


@pytest.mark.django_db(transaction=True)
def test_concurrent_ai_workers_claim_distinct_jobs_once(ai_context, monkeypatch):
    owner, _, _, proyecto = ai_context
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    perfil = ResearchProfile.objects.get(project=proyecto)
    with override_settings(TESISMCP_SYNC_AI_GENERATION=False):
        trabajos = [
            solicitar_generacion_tarea(
                owner, proyecto.id, "P01", idempotency_key=uuid4(),
                expected_state_version=perfil.lock_version,
            )
            for _ in range(2)
        ]

    claimed_ids = []
    claimed_lock = threading.Lock()
    both_claimed = threading.Barrier(2)

    def hold_claimed_job(job_id, *, already_claimed=False):
        assert already_claimed is True
        with claimed_lock:
            claimed_ids.append(str(job_id))
        both_claimed.wait(timeout=10)

    monkeypatch.setattr("thesis.servicios.trabajos_ia.procesar_trabajo_generacion_ia", hold_claimed_job)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(ejecutar_siguiente_trabajo_ia) for _ in range(2)]
        assert [future.result(timeout=15) for future in futures] == [True, True]

    assert len(set(claimed_ids)) == 2
    persisted = list(AIGenerationJob.objects.filter(pk__in=[item["job_id"] for item in trabajos]))
    assert {job.status for job in persisted} == {AIGenerationJob.Status.RUNNING}
    assert {job.attempts for job in persisted} == {1}


def test_interrupted_ai_jobs_fail_without_automatic_retry(ai_context):
    owner, _, _, proyecto = ai_context
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    perfil = ResearchProfile.objects.get(project=proyecto)
    with override_settings(TESISMCP_SYNC_AI_GENERATION=False):
        queued = solicitar_generacion_tarea(
            owner, proyecto.id, "P01", idempotency_key=uuid4(),
            expected_state_version=perfil.lock_version,
        )
    AIGenerationJob.objects.filter(pk=queued["job_id"]).update(
        status=AIGenerationJob.Status.RUNNING, attempts=1,
    )

    assert fallar_trabajos_ia_interrumpidos() == 1
    trabajo = AIGenerationJob.objects.get(pk=queued["job_id"])
    assert trabajo.status == AIGenerationJob.Status.FAILED
    assert trabajo.error_code == "WORKER_INTERRUPTED"
    assert trabajo.finished_at is not None
    assert trabajo.attempts == 1
    assert fallar_trabajos_ia_interrumpidos() == 0


def test_ai_worker_once_rejects_more_than_one_consumer(settings):
    settings.TESISMCP_AI_WORKER_MAX_CONCURRENCY = 4
    with pytest.raises(CommandError, match="--once admite solo --concurrency 1"):
        call_command("run_ai_worker", "--once", "--concurrency", "2")


@pytest.mark.parametrize("concurrency", [0, 5])
def test_ai_worker_rejects_concurrency_outside_configured_range(settings, concurrency):
    settings.TESISMCP_AI_WORKER_MAX_CONCURRENCY = 4
    with pytest.raises(CommandError, match="--concurrency debe estar entre 1 y 4"):
        call_command("run_ai_worker", "--concurrency", str(concurrency))


def test_p05_proposal_preview_and_acceptance_replace_canonical_document(ai_context):
    owner, _, stranger, proyecto = ai_context
    client = Client()
    client.force_login(owner)
    perfil = ResearchProfile.objects.get(project=proyecto)
    original_tree = {
        "schema_version": 1,
        "blocks": [{"type": "paragraph", "id": str(uuid4()), "text": "Borrador previo del tesista."}],
    }
    original = guardar_capitulo_documento(
        owner, proyecto.id, 1, original_tree, expected_version=0, idempotency_key=uuid4(),
    )
    perfil.refresh_from_db()
    p04_output = {
        "titulo_oficial": "Uso de herramientas digitales en estudiantes de Piura durante 2026",
        "conteo_palabras": 10,
        "variables_confirmadas": ["herramientas digitales"],
        "unidad_analisis_confirmada": "estudiantes",
        "lugar_confirmado": "Piura",
        "periodo_confirmado": 2026,
    }
    StepProgress.objects.create(
        project=proyecto,
        step_code="P04",
        status=StepProgress.Status.COMPLETED,
        output_json=p04_output,
        workflow=perfil.active_workflow,
        workflow_version_no=perfil.active_workflow.version_no,
    )
    parrafo = " ".join(["palabra"] * 90)
    p05_output = {
        "contenido_markdown": "\n\n".join([parrafo, parrafo + " uno", parrafo + " dos"]),
        "num_parrafos": 3,
        "palabras_totales": 272,
    }
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=p05_output))
    generated = solicitar_generacion_tarea(
        owner, proyecto.id, "P05", input_data={}, idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
    )
    job_id = generated["job_id"]
    assert generated["status"] == AIGenerationJob.Status.SUCCEEDED

    preview_response = client.get(f"/api/v1/projects/{proyecto.id}/ai-jobs/{job_id}/document-diff")
    assert preview_response.status_code == 200
    preview = preview_response.json()
    assert preview["operation"] == "REPLACE_DOCUMENT"
    assert preview["expected_document_version"] == original["document_version"]
    assert preview["before_tree"] == original_tree
    assert len(preview["after_tree"]["blocks"]) == 3
    assert preview["source_output_sha256"] == generated["output_sha256"]
    assert client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/document").json()["content_tree"] == original_tree

    client.force_login(stranger)
    assert client.get(f"/api/v1/projects/{proyecto.id}/ai-jobs/{job_id}/document-diff").status_code == 404
    client.force_login(owner)

    with pytest.raises(ErrorDominio) as tampered_diff:
        aceptar_ia_propuesta(
            owner, proyecto.id, job_id, expected_state_version=perfil.lock_version,
            decision_key=uuid4(), expected_document_version=preview["expected_document_version"],
            proposal_sha256="0" * 64,
        )
    assert tampered_diff.value.code == "VERSION_CONFLICT"
    assert client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/document").json()["content_tree"] == original_tree

    decision_key = uuid4()
    aceptado = client.post(
        f"/api/v1/projects/{proyecto.id}/ai-jobs/{job_id}/accept",
        data=json.dumps({
            "expected_state_version": perfil.lock_version,
            "decision_key": str(decision_key),
            "expected_document_version": preview["expected_document_version"],
            "proposal_sha256": preview["proposal_sha256"],
        }),
        content_type="application/json",
    )
    assert aceptado.status_code == 200
    accepted_data = aceptado.json()
    assert accepted_data["result_document_revision_id"]

    current_document = client.get(f"/api/v1/projects/{proyecto.id}/chapters/1/document").json()
    assert current_document["document_version"] == original["document_version"] + 1
    assert current_document["content_md"] == p05_output["contenido_markdown"]
    assert current_document["source"] == ChapterDocumentRevision.Source.AI_PROPOSAL
    assert current_document["content_tree"] == preview["after_tree"]
    assert str(AIGenerationJob.objects.get(pk=job_id).result_document_revision_id) == accepted_data["result_document_revision_id"]

    repeated = aceptar_ia_propuesta(
        owner, proyecto.id, job_id, expected_state_version=perfil.lock_version,
        decision_key=decision_key,
    )
    assert repeated["idempotent"] is True
    assert repeated["result_document_revision_id"] == accepted_data["result_document_revision_id"]


def test_ai_generation_p01_success_and_acceptance(ai_context):
    owner, _, _, proyecto = ai_context
    p01_data = get_p01_sample_data()

    # Inyectar adaptador de desarrollo con respuesta válida para P01
    mock_adapter = AdaptadorProveedorSimuladoDesarrollo(default_response=p01_data)
    establecer_sobrescritura_adaptador_pruebas(mock_adapter)

    req_key = uuid4()
    perfil = ResearchProfile.objects.get(project=proyecto)
    start_lock_version = perfil.lock_version

    # Solicitar generación de P01
    res = solicitar_generacion_tarea(
        actor=owner,
        project_id=proyecto.id,
        task_id="P01",
        input_data={"enfoque_interes": "cuantitativo"},
        idempotency_key=req_key,
        expected_state_version=start_lock_version,
    )

    job_id = res["job_id"]
    trabajo = AIGenerationJob.objects.get(pk=job_id)
    assert trabajo.status == AIGenerationJob.Status.SUCCEEDED
    assert trabajo.acceptance_status == AIGenerationJob.AcceptanceStatus.PENDING_ACCEPTANCE
    assert trabajo.output_data == p01_data
    assert trabajo.output_sha256 != ""
    assert trabajo.provider == "DEVELOPMENT_MOCK"

    # Demostrar que el manuscrito canónico NO ha sido alterado aún
    assert not ChapterRevision.objects.filter(step_code="P01", chapter__project=proyecto).exists()
    assert not StepProgress.objects.filter(project=proyecto, step_code="P01", status="COMPLETED").exists()

    # Aceptar explícitamente la propuesta
    dec_key = uuid4()
    acc_res = aceptar_ia_propuesta(
        actor=owner,
        project_id=proyecto.id,
        job_id=job_id,
        expected_state_version=start_lock_version,
        decision_key=dec_key,
    )

    assert acc_res["acceptance_status"] == "ACCEPTED"
    assert acc_res["idempotent"] is False
    assert acc_res["result_revision_id"] is not None

    # Demostrar que AHORA sí existe la revisión canónica inmutable en Markdown legible (sin JSON crudo)
    rev = ChapterRevision.objects.get(pk=acc_res["result_revision_id"])
    assert rev.step_code == "P01"
    assert "```json" not in rev.content_md
    assert "Tema candidato automatizado número 1" in rev.content_md
    assert rev.workflow_version_no == perfil.active_workflow.version_no

    prog = StepProgress.objects.get(project=proyecto, step_code="P01")
    assert prog.status == StepProgress.Status.COMPLETED
    assert prog.output_json == p01_data

    # Repetir la aceptación es idempotente
    repeat_acc = aceptar_ia_propuesta(
        actor=owner,
        project_id=proyecto.id,
        job_id=job_id,
        expected_state_version=acc_res["state_version"],
        decision_key=dec_key,
    )
    assert repeat_acc["idempotent"] is True
    assert repeat_acc["result_revision_id"] == rev.pk
    with pytest.raises(ErrorDominio) as wrong_decision_key:
        aceptar_ia_propuesta(
            owner, proyecto.id, job_id,
            expected_state_version=acc_res["state_version"], decision_key=uuid4(),
        )
    assert wrong_decision_key.value.code == "IDEMPOTENCY_CONFLICT"


def test_ai_generation_usr_custom_task_success_and_reject(ai_context):
    owner, _, _, proyecto = ai_context

    # Crear tarea personalizada USR_INTERVIEW con output_schema seguro
    schema = {
        "type": "object",
        "required": ["preguntas", "categoria"],
        "properties": {
            "preguntas": {"type": "array"},
            "categoria": {"type": "string"},
        },
        "additionalProperties": False,
    }
    crear_o_actualizar_borrador(
        owner,
        proyecto.id,
        {
            "tasks": [
                {
                    "task_id": "USR_INTERVIEW",
                    "title": "Diseño de Guía de Entrevista",
                    "chapter_no": 3,
                    "order_index": 50,
                    "is_active": True,
                    "is_optional": True,
                    "prompt_text": "Genera preguntas abiertas para actores clave.",
                    "output_schema": schema,
                }
            ]
        },
        expected_version=0,
    )
    publicar_recorrido_borrador(owner, proyecto.id, "Publicar tarea personalizada", expected_version=1)

    custom_output = {
        "preguntas": ["¿Cómo evalúa la adopción tecnológica?", "¿Cuáles son los desafíos?"],
        "categoria": "Infraestructura y Procesos",
    }
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=custom_output))

    perfil = ResearchProfile.objects.get(project=proyecto)
    res = solicitar_generacion_tarea(
        actor=owner,
        project_id=proyecto.id,
        task_id="USR_INTERVIEW",
        input_data={"poblacion": "Docentes universitarios"},
        idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
    )
    job_id = res["job_id"]
    trabajo = AIGenerationJob.objects.get(pk=job_id)
    assert trabajo.status == "SUCCEEDED"

    # Rechazar explícitamente la propuesta
    dec_key = uuid4()
    rej_res = rechazar_ia_propuesta(
        actor=owner,
        project_id=proyecto.id,
        job_id=job_id,
        decision_key=dec_key,
        reason="Las preguntas son demasiado genéricas; se requiere mayor profundidad.",
    )
    assert rej_res["acceptance_status"] == "REJECTED"
    assert rej_res["idempotent"] is False

    # Demostrar que NO se alteró ninguna ejecución ni capítulo
    assert not WorkflowTaskExecution.objects.filter(task__task_id="USR_INTERVIEW").exists()
    assert not ChapterRevision.objects.filter(chapter__project=proyecto, step_code="USR_INTERVIEW").exists()

    # Intentar aceptar una propuesta rechazada debe fallar
    with pytest.raises(ErrorDominio) as err:
        aceptar_ia_propuesta(
            actor=owner,
            project_id=proyecto.id,
            job_id=job_id,
            expected_state_version=perfil.lock_version,
            decision_key=uuid4(),
        )
    assert err.value.code == "VERSION_CONFLICT"


def test_ai_generation_strict_validation_and_extra_fields(ai_context):
    owner, _, _, proyecto = ai_context

    # Proveedor devuelve campo extra en P01
    invalid_p01_data = get_p01_sample_data()
    invalid_p01_data["campo_no_permitido"] = "alucinación residual"

    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=invalid_p01_data))

    perfil = ResearchProfile.objects.get(project=proyecto)
    res = solicitar_generacion_tarea(
        actor=owner,
        project_id=proyecto.id,
        task_id="P01",
        idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
    )
    trabajo = AIGenerationJob.objects.get(pk=res["job_id"])
    assert trabajo.status == AIGenerationJob.Status.FAILED
    assert trabajo.error_code == "OUTPUT_INVALID"
    assert "extra_forbidden" in trabajo.error_message or "campo_no_permitido" in trabajo.error_message


def test_custom_json_schema_validates_nested_items_and_constraints():
    schema = {
        "type": "object",
        "required": ["preguntas"],
        "properties": {
            "preguntas": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        },
        "additionalProperties": False,
    }
    assert validar_salida_datos({"preguntas": ["Pregunta"]}, schema) == {"preguntas": ["Pregunta"]}
    with pytest.raises(ErrorDominio) as nested_error:
        validar_salida_datos({"preguntas": [123]}, schema)
    assert nested_error.value.code == "OUTPUT_INVALID"
    with pytest.raises(ErrorDominio) as constraint_error:
        validar_salida_datos({"preguntas": []}, schema)
    assert constraint_error.value.code == "OUTPUT_INVALID"


def test_generation_is_queued_by_default_and_processed_by_worker(ai_context):
    owner, _, _, proyecto = ai_context
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    perfil = ResearchProfile.objects.get(project=proyecto)
    with override_settings(TESISMCP_SYNC_AI_GENERATION=False):
        resultado = solicitar_generacion_tarea(
            owner, proyecto.id, "P01", idempotency_key=uuid4(),
            expected_state_version=perfil.lock_version,
        )
        trabajo = AIGenerationJob.objects.get(pk=resultado["job_id"])
        assert trabajo.status == AIGenerationJob.Status.QUEUED
        assert procesar_trabajo_generacion_ia(trabajo.id).status == AIGenerationJob.Status.SUCCEEDED


def test_generation_fails_closed_without_configured_provider(ai_context):
    owner, _, _, proyecto = ai_context
    establecer_sobrescritura_adaptador_pruebas(None)
    perfil = ResearchProfile.objects.get(project=proyecto)
    with override_settings(TESISMCP_LLM_PROVIDER="DISABLED", TESISMCP_SYNC_AI_GENERATION=False):
        with pytest.raises(ErrorDominio) as error:
            solicitar_generacion_tarea(
                owner, proyecto.id, "P01", idempotency_key=uuid4(),
                expected_state_version=perfil.lock_version,
            )
    assert error.value.code == "PROVIDER_UNAVAILABLE"
    assert not AIGenerationJob.objects.filter(project=proyecto).exists()


def test_ai_generation_provider_error_handling(ai_context):
    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)

    # 1. Simular Timeout
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(simulate_error="timeout"))
    res_t = solicitar_generacion_tarea(owner, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    job_t = AIGenerationJob.objects.get(pk=res_t["job_id"])
    assert job_t.status == "FAILED"
    assert job_t.error_code == "PROVIDER_TIMEOUT"

    # 2. Simular Rate Limit
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(simulate_error="rate_limit"))
    res_r = solicitar_generacion_tarea(owner, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    job_r = AIGenerationJob.objects.get(pk=res_r["job_id"])
    assert job_r.status == "FAILED"
    assert job_r.error_code == "PROVIDER_RATE_LIMITED"

    # 3. Simular Unavailable
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(simulate_error="unavailable"))
    res_u = solicitar_generacion_tarea(owner, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    job_u = AIGenerationJob.objects.get(pk=res_u["job_id"])
    assert job_u.status == "FAILED"
    assert job_u.error_code == "PROVIDER_UNAVAILABLE"


def test_ai_generation_blocks_unmet_dependencies_and_stale_context(ai_context):
    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)

    # P06 depende de P04. Como P04 no está completo, debe bloquearse
    with pytest.raises(ErrorDominio) as dep_err:
        solicitar_generacion_tarea(owner, proyecto.id, "P06", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    assert dep_err.value.code == "PREREQUISITE_LOCKED"
    assert "P04" in dep_err.value.message

    # Generar propuesta para P01
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    res = solicitar_generacion_tarea(owner, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    job_id = res["job_id"]

    # Simular cambio concurrente de contexto en el perfil
    perfil.lock_version += 1
    perfil.save(update_fields=["lock_version"])

    # El trabajo queda ligado al estado existente al solicitarse. Enviar la nueva
    # versión del perfil no debe permitir aceptar una propuesta obsoleta.
    with pytest.raises(ErrorDominio) as stale_err:
        aceptar_ia_propuesta(owner, proyecto.id, job_id, expected_state_version=perfil.lock_version, decision_key=uuid4())
    assert stale_err.value.code == "CONTEXT_STALE"


def test_ai_generation_permissions_and_cross_project_isolation(ai_context):
    owner, advisor, stranger, proyecto = ai_context
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    perfil = ResearchProfile.objects.get(project=proyecto)

    # 1. Usuario ajeno no puede solicitar generación
    with pytest.raises(ErrorDominio) as p_err:
        solicitar_generacion_tarea(stranger, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    assert p_err.value.code in ("NOT_FOUND", "PERMISSION_DENIED")

    # 2. Asesor no puede solicitar generación (solo el tesista titular)
    with pytest.raises(ErrorDominio) as adv_err:
        solicitar_generacion_tarea(advisor, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    assert adv_err.value.code in ("PERMISSION_DENIED", "NOT_FOUND")

    # Generar con el titular
    job_res = solicitar_generacion_tarea(owner, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    job_id = job_res["job_id"]

# 3. El asesor puede consultar el trabajo.
    job_view = obtener_ia_trabajo(advisor, proyecto.id, job_id)
    assert job_view["job_id"] == job_id

    # 4. Asesor NO puede aceptar la propuesta
    with pytest.raises(ErrorDominio) as adv_acc_err:
        aceptar_ia_propuesta(advisor, proyecto.id, job_id, expected_state_version=perfil.lock_version, decision_key=uuid4())
    assert adv_acc_err.value.code in ("PERMISSION_DENIED", "NOT_FOUND")

# 5. Un usuario ajeno no puede consultar el trabajo.
    with pytest.raises(ErrorDominio) as str_err:
        obtener_ia_trabajo(stranger, proyecto.id, job_id)
    assert str_err.value.code == "NOT_FOUND"


def test_ai_generation_idempotency_rules(ai_context):
    owner, _, _, proyecto = ai_context
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    perfil = ResearchProfile.objects.get(project=proyecto)

    clave = uuid4()
    # Primera solicitud
    res1 = solicitar_generacion_tarea(
        owner, proyecto.id, "P01", input_data={"filtro": "A"}, idempotency_key=clave, expected_state_version=perfil.lock_version
    )

    # Segunda solicitud idéntica
    res2 = solicitar_generacion_tarea(
        owner, proyecto.id, "P01", input_data={"filtro": "A"}, idempotency_key=clave, expected_state_version=perfil.lock_version
    )
    assert res1["job_id"] == res2["job_id"]

    # Solicitud con misma clave pero datos diferentes -> VERSION_CONFLICT
    with pytest.raises(ErrorDominio) as conf_err:
        solicitar_generacion_tarea(
            owner, proyecto.id, "P01", input_data={"filtro": "DIFERENTE"}, idempotency_key=clave, expected_state_version=perfil.lock_version
        )
    assert conf_err.value.code == "VERSION_CONFLICT"


def test_usr_outputs_are_not_automatically_in_docx(ai_context):
    owner, _, _, proyecto = ai_context

    # Guardar P01 canónico
    p01_data = get_p01_sample_data()
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=p01_data))
    perfil = ResearchProfile.objects.get(project=proyecto)
    res_p01 = solicitar_generacion_tarea(owner, proyecto.id, "P01", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    aceptar_ia_propuesta(owner, proyecto.id, res_p01["job_id"], expected_state_version=perfil.lock_version, decision_key=uuid4())

    # Crear y aceptar tarea USR_NOTES
    schema = {
        "type": "object",
        "properties": {"nota": {"type": "string"}},
        "additionalProperties": False,
    }
    crear_o_actualizar_borrador(
        owner,
        proyecto.id,
        {
            "tasks": [
                {
                    "task_id": "USR_NOTES",
                    "title": "Notas de campo",
                    "chapter_no": 1,
                    "is_active": True,
                    "is_optional": True,
                    "prompt_text": "Generar notas de campo.",
                    "output_schema": schema,
                }
            ]
        },
        expected_version=0,
    )
    publicar_recorrido_borrador(owner, proyecto.id, "Publicar USR_NOTES", expected_version=1)

    perfil.refresh_from_db()
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response={"nota": "Secreto de campo no exportable"}))
    res_usr = solicitar_generacion_tarea(owner, proyecto.id, "USR_NOTES", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    aceptar_ia_propuesta(owner, proyecto.id, res_usr["job_id"], expected_state_version=perfil.lock_version, decision_key=uuid4())

    # Generar exportación DOCX
    docx_io = exportar_borrador_docx(owner, proyecto.id)
    docx_bytes = docx_io.getvalue()
    assert len(docx_bytes) > 0

    # Demostrar que el output de USR_NOTES no fue insertado en el texto exportado
    assert b"Secreto de campo no exportable" not in docx_bytes


def test_ai_api_rest_endpoints(ai_context):
    owner, _, _, proyecto = ai_context
    client = Client()
    client.force_login(owner)

    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    perfil = ResearchProfile.objects.get(project=proyecto)

    # 1. POST generate
    gen_payload = {
        "expected_state_version": perfil.lock_version,
        "input_data": {"test": True},
        "idempotency_key": str(uuid4()),
    }
    resp = client.post(
        f"/api/v1/projects/{proyecto.id}/workflow/tasks/P01/generate",
        data=json.dumps(gen_payload),
        content_type="application/json",
    )
    assert resp.status_code in (200, 202)
    job_data = resp.json()
    job_id = job_data["job_id"]
    assert job_data["task_id"] == "P01"

# 2. GET ai-job (ruta contractual de la API).
    resp_get = client.get(f"/api/v1/projects/{proyecto.id}/ai-jobs/{job_id}")
    assert resp_get.status_code == 200
    assert resp_get.json()["job_id"] == job_id

    # 3. POST accept
    acc_payload = {
        "expected_state_version": perfil.lock_version,
        "decision_key": str(uuid4()),
    }
    resp_acc = client.post(
        f"/api/v1/projects/{proyecto.id}/ai-jobs/{job_id}/accept",
        data=json.dumps(acc_payload),
        content_type="application/json",
    )
    assert resp_acc.status_code == 200
    assert resp_acc.json()["acceptance_status"] == "ACCEPTED"


def test_p05_p29_autocalculate_counts_and_markdown_headings():
    from thesis.servicios.contratos_pasos import P05Output, P29Output
    from thesis.servicios.documentos_capitulo import markdown_a_bloques

    parrafo = " ".join(["evidencia"] * 90)
    texto = f"## Contexto Internacional\n\n{parrafo}\n\n### Contexto Local\n\n{parrafo}\n\n{parrafo}"
    out_p05 = P05Output.model_validate({
        "contenido_markdown": texto,
        "num_parrafos": 999,
        "palabras_totales": 1,
    })
    assert out_p05.num_parrafos == 5
    assert out_p05.palabras_totales == len(texto.split())

    parrafo_110 = " ".join(["evidencia"] * 110)
    out_p29 = P29Output.model_validate({
        "contenido_markdown": parrafo_110,
        "palabras_totales": 999,
    })
    assert out_p29.palabras_totales == 110

    with pytest.raises(Exception):
        P29Output.model_validate({"contenido_markdown": " ".join(["corta"] * 40), "palabras_totales": 150})

    bloques = markdown_a_bloques("## Subtitulo Nivel 2\n\n### Subtitulo Nivel 3\n\nPárrafo normal.", "k1")
    assert [(b["type"], b.get("level"), b.get("text")) for b in bloques] == [
        ("heading", 2, "Subtitulo Nivel 2"),
        ("heading", 3, "Subtitulo Nivel 3"),
        ("paragraph", None, "Párrafo normal."),
    ]


def test_non_textual_step_append_section_diff_and_acceptance(ai_context):
    owner, _, _, proyecto = ai_context
    client = Client()
    client.force_login(owner)
    perfil = ResearchProfile.objects.get(project=proyecto)
    StepProgress.objects.create(
        project=proyecto,
        step_code="P04",
        status=StepProgress.Status.COMPLETED,
        output_json={
            "titulo_oficial": "Sistema web con protocolo MCP en estudiantes de Piura, 2026",
            "conteo_palabras": 11,
            "variables_confirmadas": ["protocolo MCP"],
            "unidad_analisis_confirmada": "estudiantes",
            "lugar_confirmado": "Piura",
            "periodo_confirmado": 2026,
        },
        workflow=perfil.active_workflow,
        workflow_version_no=perfil.active_workflow.version_no,
    )
    p06_data = {
        "problema_central": "Dispersión documental y vacíos de trazabilidad en tesis universitarias de ingeniería.",
        "causas_directas": ["Uso de IA sin respaldo en extractos físicos", "Falta de control versionado por capítulo"],
        "efectos_directos": ["Citas sin página verificable", "Demoras en revisión metodológica del asesor"],
        "pregunta_general": "¿Cómo influye un sistema web con protocolo MCP en estudiantes de Piura, 2026?",
        "preguntas_especificas": ["¿Qué nivel de trazabilidad presentan los borradores?", "¿Cómo reduce errores el control humano?"],
    }
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=p06_data))
    gen = solicitar_generacion_tarea(owner, proyecto.id, "P06", idempotency_key=uuid4(), expected_state_version=perfil.lock_version)
    assert gen["status"] == AIGenerationJob.Status.SUCCEEDED

    diff_resp = client.get(f"/api/v1/projects/{proyecto.id}/ai-jobs/{gen['job_id']}/document-diff")
    assert diff_resp.status_code == 200
    diff = diff_resp.json()
    assert diff["operation"] == "APPEND_SECTION"
    assert diff["chapter_no"] == 2
    assert "```json" not in diff["after_content_md"]
    assert "### Problema Central" in diff["after_content_md"]

    acc = aceptar_ia_propuesta(
        owner, proyecto.id, gen["job_id"],
        expected_state_version=perfil.lock_version,
        decision_key=uuid4(),
        expected_document_version=diff["expected_document_version"],
        proposal_sha256=diff["proposal_sha256"],
    )
    assert acc["result_document_revision_id"] is not None
    cap2_doc = client.get(f"/api/v1/projects/{proyecto.id}/chapters/2/document").json()
    assert any(b["type"] == "heading" and b["level"] == 3 and "Problema Central" in b["text"] for b in cap2_doc["content_tree"]["blocks"])


def test_job_fallido_output_invalid_persiste_provider_y_model(ai_context):
    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    for step_code, output_json in [
        ("P04", {
            "titulo_oficial": "Protocolo MCP en proyectos de tesis UTP Lima 2026",
            "conteo_palabras": 10,
            "variables_confirmadas": ["Protocolo MCP"],
            "unidad_analisis_confirmada": "proyectos de tesis",
            "lugar_confirmado": "Lima",
            "periodo_confirmado": 2026,
        }),
        ("P06", {
            "problema_central": "Falta de trazabilidad documental en el flujo de tesis.",
            "causas_directas": ["Procesos manuales", "Falta de historial"],
            "efectos_directos": ["Demoras en revisión", "Observaciones dispersas"],
            "pregunta_general": "¿Cómo mejora el Protocolo MCP la gestión de tesis?",
            "preguntas_especificas": ["¿Qué nivel de trazabilidad se alcanza?", "¿Cómo se reducen los plazos?"],
        }),
    ]:
        StepProgress.objects.create(
            project=proyecto, step_code=step_code, status=StepProgress.Status.COMPLETED,
            output_json=output_json, workflow=perfil.active_workflow, workflow_version_no=perfil.active_workflow.version_no,
        )

    cinco_justificaciones = {
        "justificaciones": [
            {"dimension": dim, "argumento": "Argumento suficientemente extenso para superar el mínimo de sesenta caracteres requeridos por el esquema."}
            for dim in ("TEORICA", "PRACTICA", "METODOLOGICA", "SOCIAL", "TEORICA")
        ],
        "resumen_ejecutivo": "Resumen ejecutivo extenso que supera ampliamente el mínimo de ochenta caracteres exigidos en P07.",
    }
    establecer_sobrescritura_adaptador_pruebas(
        AdaptadorProveedorSimuladoDesarrollo(
            default_response=cinco_justificaciones,
            provider_name="OPENROUTER",
            model_name="nvidia/nemotron-3-ultra-550b-a55b:free",
        )
    )
    gen = solicitar_generacion_tarea(
        owner, proyecto.id, "P07", idempotency_key=uuid4(), expected_state_version=perfil.lock_version,
    )
    assert gen["status"] == AIGenerationJob.Status.FAILED
    assert gen["error_code"] == "OUTPUT_INVALID"
    job = AIGenerationJob.objects.get(pk=gen["job_id"])
    assert job.provider == "OPENROUTER"
    assert job.model == "nvidia/nemotron-3-ultra-550b-a55b:free"


def test_construir_evidencia_fuentes_prompt_recupera_pasajes_rag_interiores(ai_context, monkeypatch):
    from thesis.models import DocumentoFuente, ExtractoFuente, SourcePassage
    from thesis.integraciones.incrustaciones import NOMBRE_MODELO_INCRUSTACION
    from thesis.servicios import contexto_trabajo_ia

    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    fuente = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Efecto de un sistema web para tesis UNJBG",
        authors_json=["Leticia Dávalos"],
        publication_year=2017,
        original_filename="NAC1_UNJBG.pdf",
        storage_key="sources/test/nac1.pdf",
        sha256="a" * 64,
        page_count=147,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    ex_p1 = ExtractoFuente.objects.create(source=fuente, page_no=1, chunk_no=1, text="Carátula institucional UNJBG Tacna 2017.", text_sha256="1" * 64)
    ex_p2 = ExtractoFuente.objects.create(source=fuente, page_no=2, chunk_no=2, text="Acta de Sustentación Jurado Nota Trece 13 Regular.", text_sha256="2" * 64)
    ExtractoFuente.objects.create(source=fuente, page_no=3, chunk_no=3, text="Índice preliminar ii.", text_sha256="3" * 64)
    ex_p115 = ExtractoFuente.objects.create(
        source=fuente,
        page_no=115,
        chunk_no=4,
        text="Capítulo IV Resultados estadísticos: prueba T-Student arrojó significancia p=0.003 en reducción de tiempos.",
        text_sha256="4" * 64,
    )
    SourcePassage.objects.create(
        excerpt=ex_p2, start_char=0, text=ex_p2.text, text_sha256="5" * 64,
        embedding=[0.0, 1.0] + [0.0] * 382, embedding_model=NOMBRE_MODELO_INCRUSTACION,
    )
    SourcePassage.objects.create(
        excerpt=ex_p115, start_char=0, text=ex_p115.text, text_sha256="6" * 64,
        embedding=[1.0] + [0.0] * 383, embedding_model=NOMBRE_MODELO_INCRUSTACION,
    )

    monkeypatch.setattr(contexto_trabajo_ia, "incrustar_textos", lambda _texts: [[1.0] + [0.0] * 383])
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    gen = solicitar_generacion_tarea(
        owner,
        proyecto.id,
        "P01",
        idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
        input_data={"user_instruction": "Resultados estadísticos T-Student y p=0.003", "source_ids": [str(fuente.id)]},
        context_refs=[{"kind": "source_excerpt", "id": str(ex_p1.id)}],
    )
    job = AIGenerationJob.objects.get(pk=gen["job_id"])
    evidencia = contexto_trabajo_ia.construir_evidencia_fuentes_prompt(job)
    assert "página física 115" in evidencia
    assert "T-Student" in evidencia
    assert "Nota Trece 13 Regular" not in evidencia


def test_formatear_propuesta_markdown_deduplica_encabezados_y_acentua_p07():
    from thesis.servicios.decisiones_propuesta_ia import formatear_propuesta_markdown, _contenido_md_propuesta_aceptada

    md_p19 = formatear_propuesta_markdown("P19", {
        "antecedentes_internacionales": "## Antecedentes Internacionales\n\nEstudio ARIA de 2025.",
        "antecedentes_nacionales": "## Antecedentes Nacionales\n\nTesis UNJBG de 2017.",
        "sintesis_comparativa": "### Síntesis Comparativa\n\nComparación metodológica.",
    })
    assert md_p19.count("Antecedentes Internacionales") == 1
    assert md_p19.count("Antecedentes Nacionales") == 1
    assert md_p19.count("Síntesis Comparativa") == 1

    md_p05 = _contenido_md_propuesta_aceptada("P05", {
        "contenido_markdown": "## Realidad problemática\n\n## Realidad problemática\n\nPrimer párrafo.\n\n## Realidad problemática\n\nSegundo párrafo.",
    })
    assert md_p05.count("## Realidad problemática") == 2  # primer consecutivo eliminado; segundo tras párrafo conservado
    assert "## Realidad problemática\n\n## Realidad problemática" not in md_p05

    md_p07 = formatear_propuesta_markdown("P07", {
        "justificaciones": [
            {"dimension": "TEORICA", "argumento": "Aporte teórico."},
            {"dimension": "PRACTICA", "argumento": "Aporte práctico."},
            {"dimension": "METODOLOGICA", "argumento": "Aporte metodológico."},
            {"dimension": "SOCIAL", "argumento": "Aporte social."},
        ],
        "resumen_ejecutivo": "Síntesis final.",
    })
    for esperado in ("### Justificación Teórica", "### Justificación Práctica", "### Justificación Metodológica", "### Justificación Social"):
        assert esperado in md_p07


def _seed_dependencias_narrativas(proyecto, workflow):
    from thesis.servicios.plantilla_recorrido import calcular_hash_recorrido, recorrido_contenido_dump

    WorkflowTask.objects.filter(workflow=workflow, task_id__in=["P25", "P26", "P27", "P28", "P29"]).update(is_active=True)
    workflow.content_sha256 = calcular_hash_recorrido(*recorrido_contenido_dump(workflow))
    workflow.save(update_fields=["content_sha256"])

    semillas = [
        ("P04", {
            "titulo_oficial": "Protocolo MCP en gestión de tesis UTP Lima 2026",
            "conteo_palabras": 10,
            "variables_confirmadas": ["Protocolo MCP"],
            "unidad_analisis_confirmada": "estudiantes",
            "lugar_confirmado": "UTP Lima",
            "periodo_confirmado": 2026,
        }),
        ("P06", {
            "problema_central": "Falta de trazabilidad documental en tesis universitarias.",
            "causas_directas": ["Uso sin fuentes", "Validación manual"],
            "efectos_directos": ["Citas sin respaldo", "Demoras académicas"],
            "pregunta_general": "¿Cómo influye el Protocolo MCP en estudiantes de UTP Lima 2026?",
            "preguntas_especificas": ["¿Cómo mejora el control?", "¿Qué brechas se reducen?"],
        }),
        ("P16", {
            "estudios": [{
                "source_id": None,
                "autores": "Leticia Dávalos",
                "anio": 2017,
                "titulo": "Sistema web de gestión de tesis UNJBG",
                "metodologia": "Cuantitativa preexperimental",
                "muestra": "40 proyectos de tesis",
                "hallazgo_principal": "Reducción significativa en tiempos de gestión.",
                "metodologia_evidencia": {"excerpt_id": 1, "cita_textual": "Diseño preexperimental de grupo único."},
                "muestra_evidencia": {"excerpt_id": 2, "cita_textual": "Muestra conformada por 40 proyectos."},
                "hallazgo_evidencia": {"excerpt_id": 3, "cita_textual": "Prueba estadística significativa p=0.003."},
            }],
        }),
        ("P25", {
            "enfoque": "CUANTITATIVO",
            "diseno": "PREEXPERIMENTAL",
            "nivel_alcance": "EXPLICATIVO",
            "corte_temporal": "TRANSVERSAL",
            "justificacion_diseno": "Diseño preexperimental pretest-postest de un solo grupo con medición estructurada.",
        }),
        ("P28", {
            "consentimiento_informado_requerido": True,
            "principios_eticos_aplicados": ["Confidencialidad", "Integridad científica"],
            "politica_confidencialidad_datos": "Datos anonimizados conforme a la Ley 29733 de protección personal.",
        }),
    ]
    for code, out in semillas:
        StepProgress.objects.update_or_create(
            project=proyecto,
            step_code=code,
            defaults={
                "status": StepProgress.Status.COMPLETED,
                "output_json": out,
                "workflow": workflow,
                "workflow_version_no": workflow.version_no,
            },
        )


def test_generacion_extensa_cogwriter_todos_los_pasos_narrativos(ai_context):
    from thesis.servicios.contratos_pasos import CONTRACTS
    from thesis.servicios.decisiones_propuesta_ia import formatear_propuesta_markdown

    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    _seed_dependencias_narrativas(proyecto, perfil.active_workflow)

    llamadas_texto: list[str] = []
    llamadas_struct: list[str] = []

    def text_responder(messages):
        user_txt = messages[-1].content
        llamadas_texto.append(user_txt[:120])
        bloque = (
            "En el análisis metodológico comparado de fuentes verificadas [1], la separación entre "
            "validación determinista de esquemas y generación asistida permite detectar vacíos de trazabilidad "
            "antes de incorporar texto al manuscrito; para indicadores de campo pendientes se conserva "
            "[COMPLETAR CON DATO EMPÍRICO LOCAL]."
        )
        # Prefijo con encabezado duplicado intencional en la primera línea para validar deduplicación.
        return "### Subsección generada\n\n" + "\n\n".join([bloque] * 8)

    def custom_responder(messages, _schema):
        llamadas_struct.append(messages[-1].content[:100])
        return {
            "causas_directas": ["Uso de IA sin extractos físicos", "Falta de matriz determinista"],
            "efectos_directos": ["Riesgo de citas sintéticas", "Rechazos reiterados en revisión"],
            "pregunta_general": "¿Cómo influye el Protocolo MCP en la trazabilidad documental de estudiantes de UTP Lima?",
            "preguntas_especificas": [
                "¿Qué brecha documental persiste en fuentes locales?",
                "¿Cómo garantiza consistencia la validación por contratos?",
            ],
        }

    establecer_sobrescritura_adaptador_pruebas(
        AdaptadorProveedorSimuladoDesarrollo(
            custom_responder=custom_responder,
            text_responder=text_responder,
        )
    )

    esperado_llamadas = {
        "P05": 5,
        "P06": 4,
        "P07": 5,
        "P08": 2,
        "P19": 3,
        "P29": 5,
    }
    for task_id, num_llamadas in esperado_llamadas.items():
        llamadas_texto.clear()
        llamadas_struct.clear()
        perfil.refresh_from_db()
        res = solicitar_generacion_tarea(
            owner,
            proyecto.id,
            task_id,
            input_data={"generation_depth": "EXTENDED", "user_instruction": f"Extender {task_id}"},
            idempotency_key=uuid4(),
            expected_state_version=perfil.lock_version,
        )
        assert res["status"] == AIGenerationJob.Status.SUCCEEDED, f"{task_id} falló: {res.get('error_message')}"
        assert res["usage"]["generation_depth"] == "EXTENDED"
        assert res["usage"]["llamadas_llm"] == num_llamadas
        assert res["usage"]["progreso"]["paso_actual"] == num_llamadas
        assert res["usage"]["progreso"]["total_pasos"] == num_llamadas
        validated = CONTRACTS[task_id].model_validate(res["output_data"]).model_dump()
        if task_id in {"P05", "P29"}:
            assert validated["palabras_totales"] >= 1400
        elif task_id == "P06":
            assert len(llamadas_struct) == 1
            assert len(llamadas_texto) == 3
            assert "Protocolo MCP" in validated["pregunta_general"]
            assert len(validated["problema_central"].split()) >= 750
        elif task_id == "P07":
            assert {j["dimension"] for j in validated["justificaciones"]} == {"TEORICA", "PRACTICA", "METODOLOGICA", "SOCIAL"}
            assert "```json" not in formatear_propuesta_markdown("P07", validated)
        elif task_id == "P08":
            assert validated["estado_evidencia"] == "PENDING_EVIDENCE"
            assert len(validated["brecha_detectada"].split()) >= 250
        elif task_id == "P19":
            assert len(validated["antecedentes_internacionales"].split()) >= 250
            assert len(validated["antecedentes_nacionales"].split()) >= 250

    # Sin generation_depth conserva modo STANDARD de 1 llamada estructurada
    llamadas_texto.clear()
    llamadas_struct.clear()
    perfil.refresh_from_db()
    establecer_sobrescritura_adaptador_pruebas(
        AdaptadorProveedorSimuladoDesarrollo(
            default_response={
                "contenido_markdown": " ".join(["párrafo"] * 95) + "\n\n" + " ".join(["evidencia"] * 95) + "\n\n" + " ".join(["cierre"] * 95),
                "num_parrafos": 3,
                "palabras_totales": 285,
            }
        )
    )
    res_std = solicitar_generacion_tarea(
        owner, proyecto.id, "P05", idempotency_key=uuid4(), expected_state_version=perfil.lock_version,
    )
    assert res_std["status"] == AIGenerationJob.Status.SUCCEEDED
    assert "generation_depth" not in res_std["usage"]


def test_generacion_extensa_reintentos_429_y_fail_closed(ai_context, monkeypatch):
    from thesis.integraciones.llm import ErrorLimiteSolicitudesProveedorLLM
    from thesis.servicios import redaccion_extensa

    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    _seed_dependencias_narrativas(proyecto, perfil.active_workflow)
    monkeypatch.setattr(redaccion_extensa.time, "sleep", lambda _s: None)

    intentos = {"count": 0}

    def text_reintento_recupera(_messages):
        intentos["count"] += 1
        if intentos["count"] == 2:
            raise ErrorLimiteSolicitudesProveedorLLM("Rate limit temporal 429")
        return "\n\n".join([" ".join(["fundamentación"] * 100)] * 3)

    establecer_sobrescritura_adaptador_pruebas(
        AdaptadorProveedorSimuladoDesarrollo(
            text_responder=text_reintento_recupera,
            provider_name="OPENROUTER",
            model_name="nvidia/nemotron-3-ultra-550b-a55b:free",
        )
    )
    ok_job = solicitar_generacion_tarea(
        owner, proyecto.id, "P05",
        input_data={"generation_depth": "EXTENDED"},
        idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
    )
    assert ok_job["status"] == AIGenerationJob.Status.SUCCEEDED
    assert intentos["count"] == 6  # 5 pasadas + 1 reintento 429

    # Falla persistente tras 2 reintentos -> FAILED cerrado con progreso parcial y modelo registrados
    intentos_persistentes = {"count": 0}

    def text_falla_en_pasada_3(_messages):
        intentos_persistentes["count"] += 1
        if intentos_persistentes["count"] >= 3:
            raise ErrorLimiteSolicitudesProveedorLLM("Cuota 429 agotada")
        return "\n\n".join([" ".join(["análisis"] * 100)] * 3)

    establecer_sobrescritura_adaptador_pruebas(
        AdaptadorProveedorSimuladoDesarrollo(
            text_responder=text_falla_en_pasada_3,
            provider_name="OPENROUTER",
            model_name="nvidia/nemotron-3-ultra-550b-a55b:free",
        )
    )
    fail_job = solicitar_generacion_tarea(
        owner, proyecto.id, "P05",
        input_data={"generation_depth": "EXTENDED"},
        idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
    )
    assert fail_job["status"] == AIGenerationJob.Status.FAILED
    assert fail_job["error_code"] == "PROVIDER_RATE_LIMITED"
    assert fail_job["provider"] == "OPENROUTER"
    assert fail_job["model"] == "nvidia/nemotron-3-ultra-550b-a55b:free"
    assert fail_job["output_data"] is None
    assert fail_job["usage"]["progreso"]["paso_actual"] == 2
    assert intentos_persistentes["count"] == 5  # 2 exitosas + 3 intentos (1 inicial + 2 reintentos) en la 3ra


def test_generacion_extensa_cancelacion_cooperativa_detiene_pasadas(ai_context):
    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    _seed_dependencias_narrativas(proyecto, perfil.active_workflow)

    llamadas = {"count": 0, "job_id": None}

    def text_y_cancela(_messages):
        llamadas["count"] += 1
        if llamadas["count"] == 1:
            resp = cancelar_ia_trabajo(owner, proyecto.id, llamadas["job_id"])
            assert resp["status"] == AIGenerationJob.Status.CANCELLED
        return "\n\n".join([" ".join(["contenido"] * 100)] * 3)

    establecer_sobrescritura_adaptador_pruebas(
        AdaptadorProveedorSimuladoDesarrollo(text_responder=text_y_cancela)
    )
    with override_settings(TESISMCP_SYNC_AI_GENERATION=False):
        gen = solicitar_generacion_tarea(
            owner, proyecto.id, "P05",
            input_data={"generation_depth": "EXTENDED"},
            idempotency_key=uuid4(),
            expected_state_version=perfil.lock_version,
        )
    llamadas["job_id"] = gen["job_id"]

    ejecutado = procesar_trabajo_generacion_ia(gen["job_id"])
    ejecutado.refresh_from_db()
    assert llamadas["count"] == 1
    assert ejecutado.status == AIGenerationJob.Status.CANCELLED


def test_construir_evidencia_fuentes_prompt_personalizado_y_max_pasajes(ai_context, monkeypatch):
    from thesis.models import DocumentoFuente, ExtractoFuente, SourcePassage
    from thesis.integraciones.incrustaciones import NOMBRE_MODELO_INCRUSTACION
    from thesis.servicios import contexto_trabajo_ia

    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    fuente = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Monografía MCP",
        authors_json=["Autor Prueba"],
        publication_year=2025,
        original_filename="mcp.pdf",
        storage_key="sources/test/mcp.pdf",
        sha256="b" * 64,
        page_count=20,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    for num in range(4, 11):
        ext = ExtractoFuente.objects.create(
            source=fuente,
            page_no=num,
            chunk_no=num,
            text=f"Contenido interior verificado página {num}.",
            text_sha256=f"{num:02d}" * 32,
        )
        SourcePassage.objects.create(
            excerpt=ext,
            start_char=0,
            text=ext.text,
            text_sha256=f"f{num}" + "0" * (64 - len(f"f{num}")),
            embedding=[1.0] + [0.0] * 383,
            embedding_model=NOMBRE_MODELO_INCRUSTACION,
        )

    consultas_vistas = []

    def fake_embed(textos):
        consultas_vistas.extend(textos)
        return [[1.0] + [0.0] * 383]

    monkeypatch.setattr(contexto_trabajo_ia, "incrustar_textos", fake_embed)
    establecer_sobrescritura_adaptador_pruebas(AdaptadorProveedorSimuladoDesarrollo(default_response=get_p01_sample_data()))
    gen = solicitar_generacion_tarea(
        owner,
        proyecto.id,
        "P01",
        idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
        input_data={"source_ids": [str(fuente.id)]},
    )
    job = AIGenerationJob.objects.get(pk=gen["job_id"])
    evidencia = contexto_trabajo_ia.construir_evidencia_fuentes_prompt(
        job,
        consulta_personalizada="Contexto Nacional Peruano Metodología",
        max_pasajes_por_fuente=7,
    )
    assert any("Contexto Nacional Peruano Metodología" in c for c in consultas_vistas)
    assert evidencia.count("Extracto Semántico RAG") == 7


def test_solicitar_generacion_rechaza_generation_depth_invalido(ai_context):
    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    with pytest.raises(ErrorDominio) as exc:
        solicitar_generacion_tarea(
            owner, proyecto.id, "P01",
            input_data={"generation_depth": "MEGA"},
            idempotency_key=uuid4(),
            expected_state_version=perfil.lock_version,
        )
    assert exc.value.code == "VALIDATION_ERROR"


def test_construir_reglas_consistencia_paso_capitulos_3_5_6_7(ai_context):
    from thesis.models import Indicator, ResearchVariable, StepProgress, VariableDimension, WorkflowTask
    from thesis.servicios.redaccion_extensa import _construir_contexto_etapas_previas
    from thesis.servicios.trabajos_ia import _construir_reglas_consistencia_paso

    owner, _, _, proyecto = ai_context
    perfil = ResearchProfile.objects.get(project=proyecto)
    wf = perfil.active_workflow or proyecto.workflows.order_by("-version_no").first()

    def guardar_paso_completado(codigo: str, salida: dict):
        defaults = {
            "task_id": codigo,
            "status": StepProgress.Status.COMPLETED,
            "output_json": salida,
        }
        if wf is not None:
            defaults["workflow"] = wf
            defaults["workflow_version_no"] = wf.version_no
        StepProgress.objects.update_or_create(project=proyecto, step_code=codigo, defaults=defaults)

    guardar_paso_completado("P04", {"variables_confirmadas": ["Protocolo MCP", "Trazabilidad Documental"]})
    guardar_paso_completado("P06", {
        "pregunta_general": "¿Cómo influye Protocolo MCP en Trazabilidad Documental?",
        "preguntas_especificas": ["¿Pregunta 1?", "¿Pregunta 2?", "¿Pregunta 3?"],
    })
    guardar_paso_completado("P09", {
        "objetivo_general": "Determinar Protocolo MCP y Trazabilidad Documental.",
        "objetivos_especificos": ["Analizar A.", "Evaluar B.", "Medir C."],
    })
    guardar_paso_completado("P11", {
        "tipo_investigacion": "DESCRIPTIVA",
        "variable_independiente": "Protocolo MCP",
        "variable_dependiente": "Trazabilidad Documental",
    })
    guardar_paso_completado("P25", {"enfoque": "CUANTITATIVO", "diseno": "NO_EXPERIMENTAL"})
    var_ind = ResearchVariable.objects.create(
        project=proyecto, ordinal=1, role=ResearchVariable.Role.INDEPENDENT, name="Protocolo MCP",
    )
    dim = VariableDimension.objects.create(variable=var_ind, ordinal=1, name="Seguridad de Protocolo")
    Indicator.objects.create(dimension=dim, ordinal=1, name="Tasa de rechazo sin evidencia", measurement_scale="RAZON")

    def crear_job(task_id: str) -> AIGenerationJob:
        wf_task = WorkflowTask.objects.get(workflow=wf, task_id=task_id)
        return AIGenerationJob(
            project=proyecto,
            workflow=wf,
            workflow_version_no=wf.version_no,
            task=wf_task,
            workflow_task_id=task_id,
            requested_by=owner,
        )

    reglas_p09 = _construir_reglas_consistencia_paso(crear_job("P09"))
    assert "DETERMINAR" in reglas_p09
    assert "Protocolo MCP" in reglas_p09
    assert "EXACTAMENTE 3" in reglas_p09

    reglas_p11 = _construir_reglas_consistencia_paso(crear_job("P11"))
    assert "sin agregar paréntesis" in reglas_p11
    assert "Trazabilidad Documental" in reglas_p11

    reglas_p25 = _construir_reglas_consistencia_paso(crear_job("P25"))
    assert "DESCRIPTIVA" in reglas_p25
    assert "DESCRIPTIVO" in reglas_p25

    reglas_p30 = _construir_reglas_consistencia_paso(crear_job("P30"))
    assert "Seguridad de Protocolo" in reglas_p30
    assert "Tasa de rechazo sin evidencia" in reglas_p30

    reglas_p32 = _construir_reglas_consistencia_paso(crear_job("P32"))
    assert "REQUIERE_REVISION" in reglas_p32
    assert "0.0" in reglas_p32
    assert "[COMPLETAR CON DATO EMPÍRICO LOCAL]" in reglas_p32

    ctx_p29 = _construir_contexto_etapas_previas(crear_job("P29"), ("P11", "P25"))
    assert "DESCRIPTIVA" in ctx_p29
    assert "NO_EXPERIMENTAL" in ctx_p29


def test_formatear_propuesta_markdown_capitulos_3_5_6_7():
    from thesis.servicios.decisiones_propuesta_ia import formatear_propuesta_markdown

    md_p11 = formatear_propuesta_markdown("P11", {
        "tipo_investigacion": "CORRELACIONAL",
        "variable_independiente": "Protocolo MCP",
        "variable_dependiente": "Trazabilidad Documental",
        "hipotesis_general": "Existe relación directa.",
        "hipotesis_especificas": ["H1", "H2"],
    })
    assert "### Clasificación y Variables" in md_p11
    assert "tipo_investigacion" not in md_p11
    assert "Correlacional" in md_p11

    md_p23 = formatear_propuesta_markdown("P23", {
        "descripcion_relaciones": "Articulación conceptual.",
        "diagrama_mermaid": "```mermaid\ngraph LR\nA-->B\n```",
    })
    assert md_p23.count("```mermaid") == 1

    md_p25 = formatear_propuesta_markdown("P25", {
        "enfoque": "CUANTITATIVO",
        "diseno": "NO_EXPERIMENTAL",
        "nivel_alcance": "DESCRIPTIVO",
        "corte_temporal": "TRANSVERSAL",
        "justificacion_diseno": "Justificación metodológica.",
    })
    assert "No experimental" in md_p25
    assert "corte_temporal" not in md_p25

    md_p30 = formatear_propuesta_markdown("P30", {
        "nombre_instrumento": "Escala MCP",
        "poblacion_objetivo": "Tesistas de ingeniería",
        "banco_items": [{
            "numero": 1,
            "dimension_asociada": "Seguridad",
            "indicador": "Tasa de rechazo",
            "enunciado_reactivo": "El sistema bloquea citas no verificadas.",
            "tipo_escala": "LIKERT_5",
        }],
    })
    assert "### Banco de Ítems del Cuestionario" in md_p30
    assert "Escala Likert de 5 puntos" in md_p30

    md_p32 = formatear_propuesta_markdown("P32", {
        "tamanio_muestra_piloto": 15,
        "coeficiente_confiabilidad_obtenido": 0.0,
        "estado_instrumento": "REQUIERE_REVISION",
        "ajustes_redaccion_items": ["Pendiente [COMPLETAR CON DATO EMPÍRICO LOCAL]."],
    })
    assert "Requiere revisión" in md_p32
    assert "estado_instrumento" not in md_p32

    md_p21 = formatear_propuesta_markdown("P21", {
        "teorias": [{
            "nombre_teoria": "Ciclo de Gestión",
            "autores_principales": "Capuz et al. (2000)",
            "anio_origen": 2000,
            "postulado_central": "Planificación y control continuo de procesos académicos.",
            "aplicabilidad_al_proyecto": "Sustenta el seguimiento de versiones.",
        }],
    })
    assert "(Capuz et al. (2000))" in md_p21
    assert "(Capuz et al. (2000), 2000)" not in md_p21


def test_extraer_citas_y_aceptar_preserva_literales_y_reemplaza_seccion(ai_context):
    from thesis.models import ChapterCitationOccurrence, DocumentoFuente
    from thesis.servicios.citas_ia import extraer_citas_estructuradas_arbol
    from thesis.servicios.decisiones_propuesta_ia import obtener_ia_documento_diff
    from thesis.servicios.documentos_capitulo import obtener_capitulo_documento

    owner, _, stranger, proyecto = ai_context
    f1 = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Marco Multi-LLM",
        authors_json=["Joaquin Ramirez-Medina", "Mohammadmehdi Ataei"],
        publication_year=2025,
        publication_venue="arXiv",
        original_filename="f1.pdf",
        storage_key="sources/test/f1.pdf",
        sha256="1" * 64,
        page_count=10,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    f2 = DocumentoFuente.objects.create(
        project=proyecto,
        kind=DocumentoFuente.Kind.UPLOAD,
        title="Sistema de control UTP",
        authors_json=["Leticia Dávalos Valle"],
        publication_year=2017,
        publication_venue="UNJBG",
        original_filename="f2.pdf",
        storage_key="sources/test/f2.pdf",
        sha256="2" * 64,
        page_count=20,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )

    bid = str(uuid4())
    arbol_prueba = {
        "schema_version": 2,
        "blocks": [
            {
                "type": "paragraph",
                "id": bid,
                "text": "La evidencia muestra mejoras [1, p. 16] y contrasta casos [1, p. 20; 2, pp. 4, 8], faltando [COMPLETAR CON DATO EMPÍRICO LOCAL] y sin tocar [99].",
            }
        ],
    }
    arbol_limpio, marcas = extraer_citas_estructuradas_arbol(arbol_prueba, [f1, f2], "seed-1")
    txt_limpio = arbol_limpio["blocks"][0]["text"]
    assert "[1, p. 16]" not in txt_limpio
    assert "[1, p. 20; 2, pp. 4, 8]" not in txt_limpio
    assert "[COMPLETAR CON DATO EMPÍRICO LOCAL]" in txt_limpio
    assert "[99]" in txt_limpio
    assert len(marcas) == 2
    assert marcas[0]["sources"] == [{"source_id": str(f1.id), "locator": "p. 16"}]
    assert marcas[1]["sources"] == [
        {"source_id": str(f1.id), "locator": "p. 20"},
        {"source_id": str(f2.id), "locator": "pp. 4, 8"},
    ]

    perfil = ResearchProfile.objects.get(project=proyecto)
    wf = perfil.active_workflow
    for tid, payload in (
        ("P04", {"titulo_oficial": "Sistema MCP", "conteo_palabras": 2, "variables_confirmadas": ["MCP"], "unidad_analisis_confirmada": "Tesis", "lugar_confirmado": "Lima", "periodo_confirmado": 2026}),
        ("P12", {"matriz_operacionalizacion": [{"variable": "MCP", "definicion_conceptual": "Protocolo estándar de contexto.", "definicion_operacional": "Cumplimiento.", "dimensiones": ["Seguridad"], "indicadores": ["Tasa"], "escala_medicion": "RAZON"}]}),
    ):
        StepProgress.objects.update_or_create(
            project=proyecto,
            step_code=tid,
            defaults={
                "task_id": tid,
                "status": StepProgress.Status.COMPLETED,
                "output_json": payload,
                "workflow": wf,
                "workflow_version_no": wf.version_no,
            },
        )

    p05_texto = "\n\n".join([
        "## Introducción",
        ("El protocolo estandarizado reduce errores de trazabilidad documental en proyectos de ingeniería. " * 14).strip() + " [1, p. 5].",
        ("En el sistema universitario peruano persisten brechas operativas verificadas en tesis previas. " * 14).strip() + " [2, p. 12].",
    ])
    establecer_sobrescritura_adaptador_pruebas(
        AdaptadorProveedorSimuladoDesarrollo(
            default_response={
                "contenido_markdown": p05_texto,
                "num_parrafos": 3,
                "palabras_totales": len(p05_texto.split()),
            }
        )
    )
    gen_p05 = solicitar_generacion_tarea(
        owner,
        proyecto.id,
        "P05",
        idempotency_key=uuid4(),
        expected_state_version=perfil.lock_version,
        input_data={"source_ids": [str(f1.id), str(f2.id)]},
    )
    procesar_trabajo_generacion_ia(gen_p05["job_id"])
    # Una fuente añadida tras generar no debe reinterpretar números ya escritos.
    DocumentoFuente.objects.create(
        project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, title="Fuente nueva",
        original_filename="nueva.pdf", storage_key="sources/test/nueva.pdf",
        sha256="3" * 64, verification_status=DocumentoFuente.Status.TEXT_CHECKED,
    )
    diff_p05 = obtener_ia_documento_diff(owner, proyecto.id, gen_p05["job_id"])
    assert diff_p05["citations"] == []
    assert "[1, p. 5]" in diff_p05["after_content_md"]
    assert "[2, p. 12]" in diff_p05["after_content_md"]
    aceptar_ia_propuesta(
        owner,
        proyecto.id,
        gen_p05["job_id"],
        expected_state_version=diff_p05["expected_state_version"],
        decision_key=uuid4(),
        expected_document_version=diff_p05["expected_document_version"],
        proposal_sha256=diff_p05["proposal_sha256"],
    )
    doc_cap1 = obtener_capitulo_documento(owner, proyecto.id, 1)
    assert doc_cap1["citations"] == []
    assert "[1, p. 5]" in doc_cap1["content_md"]
    assert ChapterCitationOccurrence.objects.filter(document_revision_id=doc_cap1["revision_id"]).count() == 0

    # Regenerar P21 dos veces debe reemplazar la sección ## P21. en sitio y preservar citas
    for version_teoria in ("Primera Teoría Base", "Segunda Teoría Depurada"):
        perfil.refresh_from_db()
        establecer_sobrescritura_adaptador_pruebas(
            AdaptadorProveedorSimuladoDesarrollo(
                default_response={
                    "teorias": [{
                        "nombre_teoria": version_teoria,
                        "autores_principales": "Ramirez-Medina et al. (2025)",
                        "anio_origen": 2025,
                        "postulado_central": f"{version_teoria} sustentada en evidencia empírica [1, p. 4].",
                        "aplicabilidad_al_proyecto": "Respalda el diseño arquitectónico [2, p. 9].",
                    }],
                }
            )
        )
        gen_p21 = solicitar_generacion_tarea(
            owner,
            proyecto.id,
            "P21",
            idempotency_key=uuid4(),
            expected_state_version=perfil.lock_version,
            input_data={"source_ids": [str(f1.id), str(f2.id)]},
        )
        procesar_trabajo_generacion_ia(gen_p21["job_id"])
        diff_p21 = obtener_ia_documento_diff(owner, proyecto.id, gen_p21["job_id"])
        aceptar_ia_propuesta(
            owner,
            proyecto.id,
            gen_p21["job_id"],
            expected_state_version=diff_p21["expected_state_version"],
            decision_key=uuid4(),
            expected_document_version=diff_p21["expected_document_version"],
            proposal_sha256=diff_p21["proposal_sha256"],
        )

    doc_cap5 = obtener_capitulo_documento(owner, proyecto.id, 5)
    assert doc_cap5["content_md"].count("## 4.1 Bases teóricas") == 1
    assert "## P21." not in doc_cap5["content_md"]
    assert "Segunda Teoría Depurada" in doc_cap5["content_md"]
    assert "Primera Teoría Base" not in doc_cap5["content_md"]
    assert doc_cap5["citations"] == []
    assert "[1, p. 4]" in doc_cap5["content_md"]

    # Endpoint GET /ai-jobs respeta membresía y orden cronológico inverso
    cliente = Client()
    cliente.force_login(owner)
    lista_ok = cliente.get(f"/api/v1/projects/{proyecto.id}/ai-jobs")
    assert lista_ok.status_code == 200
    items = lista_ok.json()["items"]
    assert len(items) >= 3
    assert items[0]["task_id"] == "P21"

    cliente.force_login(stranger)
    assert cliente.get(f"/api/v1/projects/{proyecto.id}/ai-jobs").status_code == 404


def test_formateadores_p13_p17_p18_y_consistencia_p20_p23(ai_context):
    from types import SimpleNamespace
    from thesis.servicios.decisiones_propuesta_ia import formatear_propuesta_markdown
    from thesis.servicios.trabajos_ia import _construir_reglas_consistencia_paso

    _, _, _, proyecto = ai_context

    md_p13 = formatear_propuesta_markdown(
        "P13",
        {
            "ecuacion_scopus": 'TITLE-ABS-KEY("mcp" AND "thesis")',
            "ecuacion_ieee": '("Document Title":MCP) AND ("tesis")',
            "palabras_clave_es": ["trazabilidad", "tesis"],
            "palabras_clave_en": ["traceability", "thesis"],
        },
    )
    assert "ecuacion_scopus" not in md_p13
    assert "### Ecuaciones de Búsqueda" in md_p13
    assert "### Palabras Clave" in md_p13

    md_p17 = formatear_propuesta_markdown(
        "P17",
        {
            "ejes_tematicos": ["Eje 1", "Eje 2"],
            "consensos_literatura": ["Consenso A"],
            "discrepancias_o_debates": ["Debate B"],
        },
    )
    assert "ejes_tematicos" not in md_p17
    assert "### Ejes Temáticos Identificados" in md_p17

    md_p18 = formatear_propuesta_markdown(
        "P18",
        {
            "vacio_conocimiento_identificado": "Brecha empírica claramente delimitada en el sector universitario.",
            "justificacion_necesidad_estudio": "Necesidad operativa verificada de trazabilidad documental.",
        },
    )
    assert "vacio_conocimiento_identificado" not in md_p18
    assert "### Vacío de Conocimiento Identificado" in md_p18

    job_p20 = SimpleNamespace(workflow_task_id="P20", project=proyecto, project_id=proyecto.id)
    reglas_p20 = _construir_reglas_consistencia_paso(job_p20)
    assert "referencias_formateadas" in reglas_p20
    assert "PROHIBIDO inventar" in reglas_p20

    job_p23 = SimpleNamespace(workflow_task_id="P23", project=proyecto, project_id=proyecto.id)
    reglas_p23 = _construir_reglas_consistencia_paso(job_p23)
    assert "[N, p. X]" in reglas_p23
    assert "diagrama_mermaid" in reglas_p23


def test_formatear_capitulo_1_y_separadores_markdown_limpios():
    from thesis.servicios.decisiones_propuesta_ia import formatear_propuesta_markdown
    from thesis.servicios.documentos_capitulo import markdown_a_bloques

    md_p01 = formatear_propuesta_markdown(
        "P01",
        {
            "temas_propuestos": [
                {
                    "id": 1,
                    "titulo_tentativo": "Arquitectura MCP trazable para tesis",
                    "pros": ["Datos verificados"],
                    "contras": ["Requiere entrenamiento"],
                    "viabilidad_preliminar": "ALTA",
                }
            ],
            "tema_preseleccionado_id": 1,
        },
    )
    assert "Tema preseleccionado id" not in md_p01
    assert "**Tema preseleccionado:** Arquitectura MCP trazable para tesis" in md_p01
    assert "**Viabilidad preliminar:** Alta" in md_p01

    md_p02 = formatear_propuesta_markdown(
        "P02",
        {
            "matriz_comparativa": [
                {
                    "tema_id": 1,
                    "titulo": "Arquitectura MCP trazable",
                    "puntajes": {
                        "acceso_a_datos": 5,
                        "relevancia_profesional": 5,
                        "brecha_conocimiento": 4,
                        "recursos_disponibles": 5,
                    },
                    "puntaje_total": 19,
                    "justificacion_eleccion": "Respaldo sólido en corpus verificado.",
                }
            ],
            "tema_ganador_id": 1,
            "tema_ganador_titulo": "Arquitectura MCP trazable",
        },
    )
    assert "Matriz comparativa" not in md_p02
    assert "**Tema seleccionado por factibilidad:** Arquitectura MCP trazable" in md_p02
    assert "(19/20)" in md_p02

    bloques = markdown_a_bloques("## Título\n\n---\n\nPárrafo limpio.\n\n***\n", "sep-test")
    assert [b["type"] for b in bloques] == ["heading", "paragraph"]
    assert all(b["text"] not in {"---", "***"} for b in bloques)




