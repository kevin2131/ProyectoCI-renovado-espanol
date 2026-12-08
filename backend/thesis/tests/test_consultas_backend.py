"""Protege consultas de respuestas que crecen con el contenido del proyecto."""

import hashlib
import json

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from uuid import uuid4

from thesis.models import (
    DocumentoFuente, ExtractoFuente, Indicator, Instrument, InstrumentItem,
    ProjectWorkflow, ResearchProfile, ResearchVariable, SegmentoFuente,
    StepProgress, VariableDimension, WorkflowDependency, WorkflowTask,
    WorkflowTaskExecution,
)
from thesis.servicios.contexto_trabajo_ia import _construir_contexto_instantanea
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.fuentes import listar_fuentes
from thesis.servicios.proyectos import crear_proyecto, obtener_estado_proyecto
from thesis.servicios.recorridos import (
    crear_o_actualizar_borrador, obtener_estado_recorrido,
    publicar_recorrido_borrador,
)
from thesis.servicios.trabajos_ia import solicitar_generacion_tarea


@pytest.mark.django_db
def test_estado_proyecto_mantiene_orden_y_consultas_acotadas():
    actor = get_user_model().objects.create_user(
        email="consultas-proyecto@example.org", password="test-pass", display_name="Ana",
    )
    proyecto = crear_proyecto(actor, "Proyecto con variables")
    for ordinal in (3, 1, 2):
        variable = ResearchVariable.objects.create(
            project=proyecto, ordinal=ordinal, role=ResearchVariable.Role.OTHER,
            name=f"Variable {ordinal}",
        )
        for numero in (2, 1):
            dimension = VariableDimension.objects.create(
                variable=variable, ordinal=numero, name=f"Dimensión {numero}",
            )
            Indicator.objects.create(
                dimension=dimension, ordinal=1, name=f"Indicador {ordinal}-{numero}",
            )
    for numero in range(3):
        instrumento = Instrument.objects.create(
            project=proyecto, name=f"Instrumento {numero}", kind=Instrument.Kind.QUESTIONNAIRE,
        )
        for ordinal in range(1, numero + 2):
            InstrumentItem.objects.create(
                instrument=instrumento, ordinal=ordinal, prompt_text=f"Pregunta {ordinal}",
            )

    with CaptureQueriesContext(connection) as consultas:
        estado = obtener_estado_proyecto(actor, proyecto.id)

    assert len(consultas) <= 8
    assert [variable["ordinal"] for variable in estado["variables"]] == [1, 2, 3]
    assert all(
        [dimension["ordinal"] for dimension in variable["dimensions"]] == [1, 2]
        for variable in estado["variables"]
    )
    assert [instrumento["items_count"] for instrumento in estado["instruments"]] == [1, 2, 3]


@pytest.mark.django_db
def test_listar_fuentes_conserva_conteos_sin_consultas_por_fuente():
    actor = get_user_model().objects.create_user(
        email="consultas-fuentes@example.org", password="test-pass", display_name="Ana",
    )
    proyecto = crear_proyecto(actor, "Proyecto con fuentes")
    for numero in range(3):
        fuente = DocumentoFuente.objects.create(project=proyecto, title=f"Fuente {numero}")
        for chunk_no in range(1, numero + 2):
            texto = f"Texto {numero}-{chunk_no}"
            ExtractoFuente.objects.create(
                source=fuente, chunk_no=chunk_no, page_no=1, text=texto,
                text_sha256=hashlib.sha256(texto.encode()).hexdigest(),
            )
        if numero:
            SegmentoFuente.objects.create(
                source=fuente, sequence_no=1, kind=SegmentoFuente.Kind.PARAGRAPH,
                text="Párrafo", text_sha256=hashlib.sha256("Párrafo".encode()).hexdigest(),
                extraction_method="TEST", extraction_version="1",
            )

    with CaptureQueriesContext(connection) as consultas:
        fuentes = listar_fuentes(actor, proyecto.id)

    assert len(consultas) <= 4
    por_titulo = {fuente["display_label"]: fuente for fuente in fuentes}
    assert [por_titulo[f"Fuente {numero}"]["excerpt_count"] for numero in range(3)] == [1, 2, 3]
    assert [por_titulo[f"Fuente {numero}"]["segment_count"] for numero in range(3)] == [0, 1, 1]


@pytest.mark.django_db
def test_contexto_instantanea_reconstruye_orden_hash_y_ultimas_revisiones():
    actor = get_user_model().objects.create_user(
        email="contexto-consultas@example.org", password="test-pass", display_name="Ana",
    )
    proyecto = crear_proyecto(actor, "Proyecto contexto")
    obtener_estado_recorrido(actor, proyecto.id)
    crear_o_actualizar_borrador(actor, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(actor, proyecto.id, "Publicar recorrido", expected_version=1)

    perfil = ResearchProfile.objects.get(project=proyecto)
    recorrido = ProjectWorkflow.objects.get(pk=perfil.active_workflow_id)
    tarea = WorkflowTask.objects.create(
        workflow=recorrido, task_id="USR_CONTEXT_REQUESTER", title="Tarea solicitante",
    )
    tareas_personalizadas = [
        WorkflowTask.objects.create(
            workflow=recorrido, task_id=f"USR_CONTEXT_TARGET_{letra}", title=f"Tarea previa {letra}",
        )
        for letra in ("A", "B")
    ]
    dependencias_esperadas = []
    for codigo in ("P01", "P02", "P03"):
        destino = WorkflowTask.objects.get(workflow=recorrido, task_id=codigo)
        WorkflowDependency.objects.create(
            workflow=recorrido, source_task=tarea, target_task=destino,
        )
        dependencias_esperadas.append((codigo, {"paso": codigo}))
        StepProgress.objects.create(
            project=proyecto, step_code=codigo, workflow=recorrido,
            workflow_version_no=recorrido.version_no, output_json={"paso": codigo},
        )
    for indice, tarea_personalizada in enumerate(tareas_personalizadas, start=1):
        WorkflowDependency.objects.create(
            workflow=recorrido, source_task=tarea, target_task=tarea_personalizada,
        )
        for revision, resultado in ((1, f"anterior-{indice}"), (2, f"vigente-{indice}")):
            WorkflowTaskExecution.objects.create(
                task=tarea_personalizada, workflow=recorrido, revision_no=revision,
                idempotency_key=uuid4(), input_json={}, output_json={"resultado": resultado},
                output_sha256=hashlib.sha256(resultado.encode()).hexdigest(), created_by=actor,
            )
        dependencias_esperadas.append(
            (tarea_personalizada.task_id, {"resultado": f"vigente-{indice}"})
        )

    fuente = DocumentoFuente.objects.create(project=proyecto, title="Fuente de contexto")
    refs = []
    extractos_esperados = {}
    for numero in range(1, 5):
        texto = f"Evidencia {numero}"
        extracto = ExtractoFuente.objects.create(
            source=fuente, chunk_no=numero, page_no=numero,
            text=texto, text_sha256=hashlib.sha256(texto.encode()).hexdigest(),
        )
        refs.append({"kind": "source_excerpt", "id": str(extracto.id)})
        extractos_esperados[str(extracto.id)] = {
            "kind": "source_excerpt", "id": str(extracto.id), "page_no": numero,
            "text": texto, "text_sha256": hashlib.sha256(texto.encode()).hexdigest(),
        }
    refs = [refs[2], refs[0], refs[2], refs[3], refs[1]]

    esperado = {
        "approach": perfil.approach,
        "ods_code": perfil.ods_code,
        "unit_of_analysis": perfil.unit_of_analysis,
        "place": perfil.place,
        "period_text": perfil.period_text,
        "problem_statement": perfil.problem_statement,
        "dependency_outputs": {},
        "context_refs": [extractos_esperados[ref["id"]] for ref in refs],
    }
    salidas_esperadas = dict(dependencias_esperadas)
    orden_dependencias = tarea.prerequisite_dependencies.select_related(
        "target_task",
    ).values_list("target_task__task_id", flat=True)
    esperado["dependency_outputs"] = {
        codigo: salidas_esperadas[codigo] for codigo in orden_dependencias
    }

    # Ejecuta la resolución anterior sobre la misma carga para fijar equivalencia y baseline.
    with CaptureQueriesContext(connection) as consultas_anteriores:
        anterior = {
            "approach": perfil.approach,
            "ods_code": perfil.ods_code,
            "unit_of_analysis": perfil.unit_of_analysis,
            "place": perfil.place,
            "period_text": perfil.period_text,
            "problem_statement": perfil.problem_statement,
            "dependency_outputs": {},
        }
        for dependencia in tarea.prerequisite_dependencies.all().select_related("target_task"):
            destino = dependencia.target_task
            if destino.task_id.startswith("USR_"):
                ejecucion = WorkflowTaskExecution.objects.filter(
                    task=destino, workflow=recorrido,
                ).order_by("-revision_no").first()
                if ejecucion:
                    anterior["dependency_outputs"][destino.task_id] = ejecucion.output_json
            else:
                progreso = StepProgress.objects.filter(
                    project=proyecto, step_code=destino.task_id,
                    workflow=recorrido, workflow_version_no=recorrido.version_no,
                ).first()
                if progreso and progreso.output_json:
                    anterior["dependency_outputs"][destino.task_id] = progreso.output_json
        anterior["context_refs"] = []
        for ref in refs:
            extracto = ExtractoFuente.objects.filter(
                source__project=proyecto, pk=ref["id"],
            ).first()
            anterior["context_refs"].append({
                "kind": "source_excerpt", "id": str(extracto.id),
                "page_no": extracto.page_no, "text": extracto.text,
                "text_sha256": extracto.text_sha256,
            })

    with CaptureQueriesContext(connection) as consultas:
        actual = _construir_contexto_instantanea(proyecto, perfil, recorrido, tarea, refs)

    assert anterior == esperado
    assert actual == esperado
    assert list(actual["dependency_outputs"]) == list(anterior["dependency_outputs"])
    assert [ref["id"] for ref in actual["context_refs"]] == [ref["id"] for ref in refs]
    hash_esperado = hashlib.sha256(
        json.dumps(esperado, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    hash_actual = hashlib.sha256(
        json.dumps(actual, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert hash_actual == hash_esperado
    assert len(consultas_anteriores) == 11
    assert len(consultas) == 4


@pytest.mark.django_db
def test_contexto_instantanea_no_expone_extractos_de_otro_proyecto():
    User = get_user_model()
    actor = User.objects.create_user(
        email="contexto-aislamiento@example.org", password="test-pass", display_name="Ana",
    )
    proyecto = crear_proyecto(actor, "Proyecto propietario")
    otro_proyecto = crear_proyecto(actor, "Proyecto ajeno")
    obtener_estado_recorrido(actor, proyecto.id)
    crear_o_actualizar_borrador(actor, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(actor, proyecto.id, "Publicar recorrido", expected_version=1)
    perfil = ResearchProfile.objects.get(project=proyecto)
    recorrido = perfil.active_workflow
    tarea = WorkflowTask.objects.get(workflow=recorrido, task_id="P01")
    fuente_ajena = DocumentoFuente.objects.create(project=otro_proyecto, title="Privada")
    extracto_ajeno = ExtractoFuente.objects.create(
        source=fuente_ajena, chunk_no=1, page_no=7, text="No debe cruzar proyectos",
        text_sha256=hashlib.sha256(b"No debe cruzar proyectos").hexdigest(),
    )

    with pytest.raises(ErrorDominio) as error:
        _construir_contexto_instantanea(
            proyecto, perfil, recorrido, tarea,
            [{"kind": "source_excerpt", "id": str(extracto_ajeno.id)}],
        )

    assert error.value.code == "NOT_FOUND"


@pytest.mark.django_db
def test_contexto_instantanea_conserva_precedencia_de_errores_en_referencias_invalidas():
    actor = get_user_model().objects.create_user(
        email="contexto-errores@example.org", password="test-pass", display_name="Ana",
    )
    proyecto = crear_proyecto(actor, "Proyecto errores contexto")
    obtener_estado_recorrido(actor, proyecto.id)
    crear_o_actualizar_borrador(actor, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(actor, proyecto.id, "Publicar recorrido", expected_version=1)
    perfil = ResearchProfile.objects.get(project=proyecto)
    recorrido = perfil.active_workflow
    tarea = WorkflowTask.objects.get(workflow=recorrido, task_id="P01")
    extracto_inexistente_id = "999999999"

    with pytest.raises(ErrorDominio) as error:
        _construir_contexto_instantanea(
            proyecto, perfil, recorrido, tarea,
            [
                {"kind": "source_excerpt", "id": extracto_inexistente_id},
                {"kind": "source_excerpt", "id": "no-es-un-entero"},
            ],
        )

    assert error.value.code == "NOT_FOUND"
    assert extracto_inexistente_id in error.value.message


@pytest.mark.django_db
def test_solicitud_ia_agrupa_consultas_de_prerrequisitos_y_preserva_aislamiento():
    actor = get_user_model().objects.create_user(
        email="consultas-prerrequisitos@example.org", password="test-pass", display_name="Ana",
    )
    proyecto = crear_proyecto(actor, "Proyecto con prerrequisitos")
    obtener_estado_recorrido(actor, proyecto.id)
    crear_o_actualizar_borrador(actor, proyecto.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(actor, proyecto.id, "Publicar recorrido", expected_version=1)
    perfil = ResearchProfile.objects.get(project=proyecto)
    recorrido = perfil.active_workflow
    solicitante = WorkflowTask.objects.create(
        workflow=recorrido, task_id="USR_OPT_REQUESTER", title="Tarea solicitante",
    )

    proyecto_ajeno = crear_proyecto(actor, "Proyecto con avances ajenos")
    obtener_estado_recorrido(actor, proyecto_ajeno.id)
    crear_o_actualizar_borrador(actor, proyecto_ajeno.id, {"tasks": []}, expected_version=0)
    publicar_recorrido_borrador(actor, proyecto_ajeno.id, "Publicar recorrido", expected_version=1)
    perfil_ajeno = ResearchProfile.objects.get(project=proyecto_ajeno)
    recorrido_ajeno = perfil_ajeno.active_workflow
    StepProgress.objects.create(
        project=proyecto_ajeno, step_code="P01", status=StepProgress.Status.COMPLETED,
        output_json={"aislamiento": "proyecto ajeno"}, workflow=recorrido_ajeno,
        workflow_version_no=recorrido_ajeno.version_no,
    )

    destinos = [WorkflowTask.objects.get(workflow=recorrido, task_id=f"P0{n}") for n in (1, 2, 3)]
    destinos += [
        WorkflowTask.objects.create(
            workflow=recorrido, task_id=f"USR_OPT_PRE_{letra}", title=f"Prerrequisito {letra}",
        )
        for letra in ("A", "B", "C")
    ]
    inactivo = WorkflowTask.objects.create(
        workflow=recorrido, task_id="USR_OPT_INACTIVE", title="Prerrequisito inactivo", is_active=False,
    )
    for destino in (*destinos, inactivo):
        WorkflowDependency.objects.create(
            workflow=recorrido, source_task=solicitante, target_task=destino,
            reason=f"razón-{destino.task_id}",
        )

    StepProgress.objects.create(
        project=proyecto, step_code="P03", status=StepProgress.Status.COMPLETED,
        output_json={"completado": True}, workflow=recorrido, workflow_version_no=recorrido.version_no,
    )
    tarea_custom_completa = destinos[4]
    WorkflowTaskExecution.objects.create(
        task=tarea_custom_completa, workflow=recorrido, revision_no=1, idempotency_key=uuid4(),
        input_json={}, output_json={"completado": True}, output_sha256=hashlib.sha256(b"ok").hexdigest(),
        created_by=actor,
    )
    tarea_custom_ajena = WorkflowTask.objects.create(
        workflow=recorrido_ajeno, task_id="USR_OPT_PRE_A", title="Mismo código en otro recorrido",
    )
    WorkflowTaskExecution.objects.create(
        task=tarea_custom_ajena, workflow=recorrido_ajeno, revision_no=1, idempotency_key=uuid4(),
        input_json={}, output_json={"aislamiento": "proyecto ajeno"},
        output_sha256=hashlib.sha256(b"ajeno").hexdigest(), created_by=actor,
    )

    dependencias = list(
        solicitante.prerequisite_dependencies.filter(is_blocking=True).select_related("target_task")
    )
    faltantes_esperados = []
    with CaptureQueriesContext(connection) as consultas_secuenciales:
        for dependencia in dependencias:
            destino = dependencia.target_task
            if not destino.is_active:
                continue
            if destino.task_id.startswith("USR_"):
                completado = WorkflowTaskExecution.objects.filter(
                    task=destino, workflow=recorrido,
                ).exists()
            else:
                completado = StepProgress.objects.filter(
                    project=proyecto, step_code=destino.task_id, status=StepProgress.Status.COMPLETED,
                ).exists()
            if not completado:
                motivo = f" ({dependencia.reason})" if dependencia.reason else ""
                faltantes_esperados.append(f"{destino.task_id}{motivo}")
    assert len(consultas_secuenciales) == 6

    with CaptureQueriesContext(connection) as consultas_agrupadas:
        with pytest.raises(ErrorDominio) as error:
            solicitar_generacion_tarea(
                actor, proyecto.id, solicitante.task_id, idempotency_key=uuid4(),
                expected_state_version=perfil.lock_version,
            )

    esperado = (
        f"Dependencias bloqueantes pendientes para '{solicitante.task_id}': "
        f"completa {', '.join(faltantes_esperados)} antes de generar"
    )
    assert error.value.code == "PREREQUISITE_LOCKED"
    assert error.value.message == esperado
    assert "USR_OPT_INACTIVE" not in error.value.message
    assert "P01" in error.value.message
    assert "USR_OPT_PRE_A" in error.value.message

    solicitante_pequeno = WorkflowTask.objects.create(
        workflow=recorrido, task_id="USR_OPT_SMALL_REQUESTER", title="Tarea con dos prerrequisitos",
    )
    WorkflowDependency.objects.create(
        workflow=recorrido, source_task=solicitante_pequeno, target_task=destinos[0],
    )
    WorkflowDependency.objects.create(
        workflow=recorrido, source_task=solicitante_pequeno, target_task=destinos[5],
    )
    with CaptureQueriesContext(connection) as consultas_pocas_dependencias:
        with pytest.raises(ErrorDominio) as error_pequeno:
            solicitar_generacion_tarea(
                actor, proyecto.id, solicitante_pequeno.task_id, idempotency_key=uuid4(),
                expected_state_version=perfil.lock_version,
            )

    assert error_pequeno.value.code == "PREREQUISITE_LOCKED"
    assert len(consultas_agrupadas) <= 10
    assert len(consultas_agrupadas) == len(consultas_pocas_dependencias)
