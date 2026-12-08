from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from thesis.models import Project, ProjectWorkflow, WorkflowTask, ResearchProfile
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.recorridos import (
    obtener_estado_recorrido,
    crear_o_actualizar_borrador,
    validar_recorrido_borrador,
    publicar_recorrido_borrador,
    restaurar_version_recorrido,
    obtener_efectivo_prompt,
    ejecutar_personalizado_recorrido_tarea,
    obtener_ejecuciones_tarea_personalizada_recorrido,
)


@pytest.fixture
def wf_setup(db):
    User = get_user_model()
    owner = User.objects.create_user(email="wf-owner@example.org", password="pass")
    advisor = User.objects.create_user(email="wf-advisor@example.org", password="pass")
    outsider = User.objects.create_user(email="wf-outsider@example.org", password="pass")
    proyecto = crear_proyecto(owner, "Proyecto Workflow Test")
    from thesis.servicios.revisiones import asignar_asesor
    asignar_asesor(owner, proyecto.id, advisor.email)
    return owner, advisor, outsider, proyecto


def test_get_workflow_state_initializes_and_enforces_permissions(wf_setup):
    owner, advisor, outsider, proyecto = wf_setup

# A un usuario externo se le responde NOT_FOUND.
    with pytest.raises(ErrorDominio) as exc:
        obtener_estado_recorrido(outsider, proyecto.id)
    assert exc.value.code == "NOT_FOUND"

    # El propietario puede consultar el estado; el recorrido base publicado v1 se inicializa al primer acceso
    state = obtener_estado_recorrido(owner, proyecto.id)
    assert state["project_id"] == str(proyecto.id)
    assert state["published"]["version_no"] == 1
    assert state["published"]["status"] == "PUBLISHED"
    assert len(state["published"]["tasks"]) == 32
    assert state["draft"] is None
    assert len(state["history"]) == 1

# El asesor también puede consultar el estado.
    adv_state = obtener_estado_recorrido(advisor, proyecto.id)
    assert adv_state["published"]["version_no"] == 1


def test_draft_workflow_concurrency_and_diff(wf_setup):
    owner, _, outsider, proyecto = wf_setup

# Un usuario externo no puede editar el borrador.
    with pytest.raises(ErrorDominio) as exc:
        crear_o_actualizar_borrador(outsider, proyecto.id, {"tasks": []}, expected_version=0)
    assert exc.value.code == "NOT_FOUND"

# Crear el primer borrador.
    draft_payload = {
        "tasks": [
            {
                "task_id": "P01",
                "order_index": 1,
                "prompt_text": "Mi prompt personalizado para generar temas",
            },
            {
                "task_id": "P15",
                "order_index": 15,
                "is_optional": True,
                "is_active": False,  # Deactivate optional PRISMA
            }
        ]
    }
    state = crear_o_actualizar_borrador(owner, proyecto.id, draft_payload, expected_version=0)
    assert state["draft"] is not None
    assert state["draft"]["version_no"] == 2
    assert state["draft"]["status"] == "DRAFT"
    assert state["draft"]["lock_version"] == 1

# Comprobar la diferencia: cambió el prompt P01 y se desactivó P15.
    p01_task = next(t for t in state["draft"]["tasks"] if t["task_id"] == "P01")
    assert p01_task["prompt"]["prompt_text"] == "Mi prompt personalizado para generar temas"
    assert p01_task["prompt"]["provenance"] == "USER_EDITED"

    p15_task = next(t for t in state["draft"]["tasks"] if t["task_id"] == "P15")
    assert p15_task["is_active"] is False

# La segunda edición con expected_version incorrecto falla con VERSION_CONFLICT.
    with pytest.raises(ErrorDominio) as exc:
        crear_o_actualizar_borrador(owner, proyecto.id, draft_payload, expected_version=0)
    assert exc.value.code == "VERSION_CONFLICT"

# La edición válida con expected_version=1 se completa.
    state2 = crear_o_actualizar_borrador(owner, proyecto.id, {"tasks": []}, expected_version=1)
    assert state2["draft"]["lock_version"] == 2


def test_cannot_deactivate_or_optionalize_protected_task(wf_setup):
    owner, _, _, proyecto = wf_setup
    obtener_estado_recorrido(owner, proyecto.id)

# Intentar desactivar P04, que está protegido.
    payload_bad = {
        "tasks": [
            {"task_id": "P04", "is_active": False}
        ]
    }
    with pytest.raises(ErrorDominio) as exc:
        crear_o_actualizar_borrador(owner, proyecto.id, payload_bad, expected_version=0)
    assert exc.value.code == "VALIDATION_ERROR"
    assert "protegida" in exc.value.message.lower()


def test_validate_and_publish_workflow_and_reject_cycles(wf_setup):
    owner, _, _, proyecto = wf_setup
    initial_state = obtener_estado_recorrido(owner, proyecto.id)

# Crear el ciclo P01 -> P02 -> P01.
    cyclic_payload = {
        "dependencies": [
            {"source": "P01", "target": "P02", "reason": "P01 necesita P02"},
            {"source": "P02", "target": "P01", "reason": "P02 necesita P01"},
        ]
    }
    crear_o_actualizar_borrador(owner, proyecto.id, cyclic_payload, expected_version=0)

    val = validar_recorrido_borrador(owner, proyecto.id)
    assert val["valid"] is False
    assert any("cíclica" in err.lower() for err in val["errors"])

# Intentar publicar; la operación debe fallar.
    with pytest.raises(ErrorDominio) as exc:
        publicar_recorrido_borrador(owner, proyecto.id, "Publicando ciclo", expected_version=1)
    assert exc.value.code == "VALIDATION_ERROR"

# Corregir el ciclo al quitar la dependencia circular.
    clean_payload = {"dependencies": initial_state["published"]["dependencies"]}
    crear_o_actualizar_borrador(owner, proyecto.id, clean_payload, expected_version=1)
    val2 = validar_recorrido_borrador(owner, proyecto.id)
    assert val2["valid"] is True

    # Publish succeeds
    pub_state = publicar_recorrido_borrador(owner, proyecto.id, "Publicando versión 2 sin PRISMA", expected_version=2)
    assert pub_state["published"]["version_no"] == 2
    assert pub_state["published"]["status"] == "PUBLISHED"
    assert pub_state["draft"] is None
    assert len(pub_state["history"]) == 2

# Comprobar que ResearchProfile se actualizó.
    perfil = ResearchProfile.objects.get(project=proyecto)
    assert perfil.workflow_mode == "CONFIGURABLE_GRAPH"
    assert perfil.active_workflow.version_no == 2

# El prompt efectivo devuelve el texto actualizado.
    eff = obtener_efectivo_prompt(owner, proyecto.id, "P01")
    assert eff["task_id"] == "P01"


def test_restore_workflow_version_creates_new_version(wf_setup):
    owner, _, _, proyecto = wf_setup
    obtener_estado_recorrido(owner, proyecto.id)

    # Publish version 2
    crear_o_actualizar_borrador(owner, proyecto.id, {
        "tasks": [{"task_id": "P01", "prompt_text": "Prompt de v2"}]
    }, expected_version=0)
    publicar_recorrido_borrador(owner, proyecto.id, "v2 publicada", expected_version=1)

    # Now restore version 1
    restored = restaurar_version_recorrido(owner, proyecto.id, target_version_no=1, change_summary="Volviendo a base v1")
    assert restored["published"]["version_no"] == 3
    assert "Restaurado desde versión 1" in restored["published"]["change_summary"]

    eff = obtener_efectivo_prompt(owner, proyecto.id, "P01")
# En v1 el prompt contenía el texto base, no «Prompt de v2».
    assert eff["prompt_text"] != "Prompt de v2"


def test_custom_tasks_are_versioned_executable_and_check_required_fields(wf_setup):
    owner, _, _, proyecto = wf_setup
    initial = obtener_estado_recorrido(owner, proyecto.id)
    dependencies = initial["published"]["dependencies"] + [{
        "source": "USR_DOC-001", "target": "USR_SRC-001", "type": "DATA_REQUIRED",
        "field": "claim", "blocking": True, "reason": "El borrador requiere una afirmación de la fuente",
    }]
    draft = crear_o_actualizar_borrador(owner, proyecto.id, {
        "tasks": [
            {"task_id": "USR_SRC-001", "title": "Ficha de fuente", "prompt_text": "Extrae los datos trazables."},
            {"task_id": "USR_DOC-001", "title": "Nota de síntesis", "prompt_text": "Redacta una síntesis sustentada."},
        ],
        "dependencies": dependencies,
    }, expected_version=0)
    assert any(t["task_id"] == "USR_DOC-001" for t in draft["draft"]["tasks"])
    published = publicar_recorrido_borrador(owner, proyecto.id, "Agregar tareas auxiliares", expected_version=1)
    version_local = published["published"]["version_no"]

    with pytest.raises(ErrorDominio) as blocked:
        ejecutar_personalizado_recorrido_tarea(owner, proyecto.id, "USR_DOC-001", {}, {"summary": "..."}, uuid4())
    assert blocked.value.code == "PREREQUISITE_LOCKED"

    ejecutar_personalizado_recorrido_tarea(owner, proyecto.id, "USR_SRC-001", {}, {"claim": ""}, uuid4())
    with pytest.raises(ErrorDominio) as missing_field:
        ejecutar_personalizado_recorrido_tarea(owner, proyecto.id, "USR_DOC-001", {}, {"summary": "..."}, uuid4())
    assert missing_field.value.code == "PREREQUISITE_LOCKED"

    ejecutar_personalizado_recorrido_tarea(owner, proyecto.id, "USR_SRC-001", {}, {"claim": "Resultado citado"}, uuid4())
    resultado = ejecutar_personalizado_recorrido_tarea(
        owner, proyecto.id, "USR_DOC-001", {"source": "USR_SRC-001"},
        {"summary": "Síntesis trazable"}, uuid4(),
    )
    history = obtener_ejecuciones_tarea_personalizada_recorrido(owner, proyecto.id, "USR_DOC-001", version_local)
    assert resultado["workflow_version_no"] == version_local
    assert history["executions"][0]["prompt_text_used"] == "Redacta una síntesis sustentada."
    assert history["executions"][0]["output_data"] == {"summary": "Síntesis trazable"}


def test_core_academic_dependencies_cannot_be_removed(wf_setup):
    owner, _, _, proyecto = wf_setup
    obtener_estado_recorrido(owner, proyecto.id)
    crear_o_actualizar_borrador(owner, proyecto.id, {"dependencies": []}, expected_version=0)
    validation = validar_recorrido_borrador(owner, proyecto.id)
    assert validation["valid"] is False
    assert any("P06 requiere P04" in error for error in validation["errors"])


def test_base_dependencies_match_step_contracts_and_legacy_aliases():
    from thesis.servicios.contratos_pasos import CONTRACTS
    from thesis.servicios.plantilla_recorrido import (
        BASE_DEPENDENCIES,
        resolver_campo_requerido_dependencia,
    )

    for dep in BASE_DEPENDENCIES:
        campo = dep.get("field")
        if campo:
            target = dep["target"]
            assert target in CONTRACTS
            assert campo.split(".")[0] in CONTRACTS[target].model_fields, (
                f"Dependencia inválida {dep['source']}->{target}.{campo}"
            )

    assert resolver_campo_requerido_dependencia("P17", "patrones_metodologicos", {"ejes_tematicos": ["A"]}) == ["A"]
    assert resolver_campo_requerido_dependencia("P23", "modelo_conceptual", {"descripcion_relaciones": "Relación"}) == "Relación"
    assert resolver_campo_requerido_dependencia("P26", "tecnicas", {"tecnicas_seleccionadas": ["Encuesta"]}) == ["Encuesta"]
    assert resolver_campo_requerido_dependencia("P28", "consentimiento_informado", {"principios_eticos_aplicados": ["Autonomía"]}) == ["Autonomía"]
    assert resolver_campo_requerido_dependencia("P23", "descripcion_relaciones", {"descripcion_relaciones": "OK"}) == "OK"
    assert resolver_campo_requerido_dependencia("P23", "modelo_conceptual", {}) is None
