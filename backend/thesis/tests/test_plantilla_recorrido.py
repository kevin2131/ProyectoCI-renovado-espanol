import pytest
from django.contrib.auth import get_user_model
from thesis.models import Project, ProjectWorkflow, WorkflowTask, WorkflowDependency, WorkflowPrompt
from thesis.servicios.proyectos import crear_proyecto
from thesis.servicios.plantilla_recorrido import (
    calcular_hash_recorrido,
    detect_recorrido_cycles,
    initialize_proyecto_recorrido,
    recorrido_contenido_dump,
    sincronizar_prompts_catalogo_proyecto,
)


def test_detect_workflow_cycles():
    # Linear graph: P01 -> P02 -> P03 (no cycles)
    tasks = ["P01", "P02", "P03"]
    deps = [
        {"source": "P02", "target": "P01"},
        {"source": "P03", "target": "P02"},
    ]
    cycles = detect_recorrido_cycles(tasks, deps)
    assert cycles == []

    # Cyclic graph: P01 -> P02 -> P03 -> P01
    deps_cyclic = [
        {"source": "P02", "target": "P01"},
        {"source": "P03", "target": "P02"},
        {"source": "P01", "target": "P03"},
    ]
    cycles = detect_recorrido_cycles(tasks, deps_cyclic)
    assert len(cycles) > 0
    assert "P01" in cycles or "P02" in cycles


@pytest.mark.django_db
def test_initialize_project_workflow():
    User = get_user_model()
    user = User.objects.create_user(email="tpl-test@example.org", password="pass")
    proyecto = crear_proyecto(user, "Tesis Template Test")

    wf = initialize_proyecto_recorrido(proyecto, user)
    assert wf.project == proyecto
    assert wf.status == ProjectWorkflow.Status.PUBLISHED
    assert wf.version_no == 1
    assert len(wf.content_sha256) == 64

    # El esquema de salida forma parte del contenido íntegro versionado.
    original_hash = wf.content_sha256
    tarea = WorkflowTask.objects.get(workflow=wf, task_id="P01")
    tarea.output_schema = {"type": "object", "properties": {"x": {"type": "string"}}}
    tarea.save(update_fields=["output_schema"])
    volcado_tareas, deps_dump, prompts_dump = recorrido_contenido_dump(wf)
    assert calcular_hash_recorrido(volcado_tareas, deps_dump, prompts_dump) != original_hash

    # 32 tasks
    tasks = WorkflowTask.objects.filter(workflow=wf)
    assert tasks.count() == 32

# Comprobar las tareas protegidas.
    protected_ids = set(tasks.filter(is_protected=True).values_list("task_id", flat=True))
    assert {"P04", "P16", "P20", "P28"} <= protected_ids

# Comprobar los prompts completos hidratados desde TEMPLATES_POR_PASO.
    prompts = WorkflowPrompt.objects.filter(task__workflow=wf)
    assert prompts.count() == 32
    p01_prompt = prompts.get(task__task_id="P01")
    assert "P01" in p01_prompt.prompt_text or "temas" in p01_prompt.prompt_text.lower()
    p05_prompt = prompts.get(task__task_id="P05")
    assert "Guía metodológica obligatoria" in p05_prompt.prompt_text
    assert "COMPLETAR CON DATO EMPÍRICO LOCAL" in p05_prompt.prompt_text
    assert "Contexto Internacional" in p05_prompt.prompt_text
    p20_prompt = prompts.get(task__task_id="P20")
    assert "IEEE" in p20_prompt.prompt_text

    # Comprobar que existan las dependencias.
    deps = WorkflowDependency.objects.filter(workflow=wf)
    assert deps.count() >= 25
    p06_deps = deps.filter(source_task__task_id="P06")
    assert any(d.target_task.task_id == "P04" for d in p06_deps)


@pytest.mark.django_db
def test_sincronizar_prompts_catalogo_proyecto_hidrata_placeholders():
    """Verifica que los placeholders BASE_CATALOG v1 se hidraten sin fallar por updated_at."""
    User = get_user_model()
    user = User.objects.create_user(email="sync-prompt@example.org", password="pass")
    proyecto = crear_proyecto(user, "Tesis Sync Prompts")
    wf = initialize_proyecto_recorrido(proyecto, user)

    p05_prompt = WorkflowPrompt.objects.get(task__workflow=wf, task__task_id="P05")
    p05_prompt.prompt_text = "Instrucciones metodológicas para Introducción"
    p05_prompt.save(update_fields=["prompt_text"])

    p01_prompt = WorkflowPrompt.objects.get(task__workflow=wf, task__task_id="P01")
    p01_prompt.provenance = WorkflowPrompt.Provenance.USER_EDITED
    p01_prompt.prompt_text = "Prompt editado por el usuario"
    p01_prompt.save(update_fields=["provenance", "prompt_text"])

    hash_antes = wf.content_sha256
    actualizados = sincronizar_prompts_catalogo_proyecto(wf)
    assert actualizados == 1

    wf.refresh_from_db()
    p05_prompt.refresh_from_db()
    p01_prompt.refresh_from_db()
    assert wf.content_sha256 != hash_antes
    assert "Guía metodológica obligatoria" in p05_prompt.prompt_text
    assert p01_prompt.prompt_text == "Prompt editado por el usuario"


@pytest.mark.django_db
def test_sincronizar_prompts_catalogo_proyecto_forzar_catalogo_base_respeta_editados():
    """forzar_catalogo_base actualiza prompts BASE_CATALOG v1 obsoletos sin pisar USER_EDITED."""
    User = get_user_model()
    user = User.objects.create_user(email="sync-force@example.org", password="pass")
    proyecto = crear_proyecto(user, "Tesis Sync Forzado")
    wf = initialize_proyecto_recorrido(proyecto, user)

    p05_prompt = WorkflowPrompt.objects.get(task__workflow=wf, task__task_id="P05")
    p05_prompt.prompt_text = "Guía antigua con 250 palabras obsoleta"
    p05_prompt.save(update_fields=["prompt_text"])

    p06_prompt = WorkflowPrompt.objects.get(task__workflow=wf, task__task_id="P06")
    p06_prompt.provenance = WorkflowPrompt.Provenance.USER_EDITED
    p06_prompt.prompt_text = "Prompt personalizado del tesista"
    p06_prompt.save(update_fields=["provenance", "prompt_text"])

    assert sincronizar_prompts_catalogo_proyecto(wf, forzar_catalogo_base=False) == 0
    actualizados = sincronizar_prompts_catalogo_proyecto(wf, forzar_catalogo_base=True)
    assert actualizados == 1

    p05_prompt.refresh_from_db()
    p06_prompt.refresh_from_db()
    assert "COMPLETAR CON DATO EMPÍRICO LOCAL" in p05_prompt.prompt_text
    assert p06_prompt.prompt_text == "Prompt personalizado del tesista"
