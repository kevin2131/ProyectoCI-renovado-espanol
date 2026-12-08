"""Servicio de dominio para generación de tareas con IA y ciclo de aceptación."""

import hashlib
import json
import logging
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError

from thesis.integraciones.llm import (
    ErrorLLM,
    MensajeLLM,
    ErrorSalidaLLMInvalida,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorTiempoAgotadoProveedorLLM,
    ErrorProveedorLLMNoDisponible,
    asegurar_proveedor_llm_disponible,
    obtener_adaptador_llm,
)
from thesis.servicios.credenciales_llm import obtener_config_llm_usuario
from thesis.models import (
    AIGenerationBatchSynthesis,
    AIGenerationJob,
    ChapterQualityAssessment,
    AgentConnection,
    Indicator,
    ProjectWorkflow,
    ResearchProfile,
    ResearchVariable,
    StepProgress,
    VariableDimension,
    WorkflowTask,
    WorkflowTaskExecution,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.azure_jobs import disparar_worker_ia_azure
from thesis.servicios.serializacion_trabajo_ia import presentar_ia_trabajo
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.esquemas_salida import validar_salida_datos, validar_salida_esquema_definition
from thesis.servicios.contratos_pasos import CONTRACTS, VERBOS_BLOOM_PERMITIDOS
from thesis.servicios.materializadores_pasos.instrumentos import SCOPE_EQUIVALENCE
from thesis.servicios.materializadores_pasos.registro import _obtener_salida_paso_completado

logger = logging.getLogger(__name__)


from thesis.servicios.contexto_trabajo_ia import (
    _construir_contexto_instantanea,
    _contexto_trabajo_es_actual,
    construir_evidencia_fuentes_prompt,
)
from thesis.servicios.decisiones_propuesta_ia import (
    TAREAS_DE_CONTENIDO_TEXTUAL, _contenido_md_propuesta_aceptada, _validated_trabajo_salida,
    obtener_ia_documento_diff, aceptar_ia_propuesta, rechazar_ia_propuesta,
)
from thesis.servicios.redaccion_extensa import (
    MODO_GENERACION_ESTANDAR,
    MODO_GENERACION_EXTENSO,
    PASOS_REDACCION_EXTENSA,
    TrabajoInterrumpidoEnCurso,
    ejecutar_redaccion_extensa,
)












def solicitar_generacion_tarea(
    actor: Any,
    project_id: UUID,
    task_id: str,
    input_data: dict[str, Any] | None = None,
    context_refs: list[dict[str, Any]] | None = None,
    idempotency_key: str | UUID | None = None,
    expected_state_version: int | None = None,
    workflow_version_no: int | None = None,
    execution_mode: str = AIGenerationJob.ExecutionMode.SERVER,
    agent_connection_id: UUID | None = None,
    prompt_override: str | None = None,
) -> dict[str, Any]:
    """Solicita la generación asistida con IA de una propuesta estructurada."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if not idempotency_key:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key es obligatorio")
    try:
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser un UUID válido") from exc

    input_data = input_data or {}
    if "generation_depth" in input_data and input_data.get("generation_depth") is not None:
        profundidad_solicitada = str(input_data.get("generation_depth") or "").strip().upper()
        if profundidad_solicitada not in {MODO_GENERACION_ESTANDAR, MODO_GENERACION_EXTENSO}:
            raise ErrorDominio("VALIDATION_ERROR", "generation_depth debe ser STANDARD o EXTENDED")
    if execution_mode not in AIGenerationJob.ExecutionMode.values:
        raise ErrorDominio("VALIDATION_ERROR", "execution_mode debe ser SERVER o BYOA")
    agent_connection = None
    if execution_mode == AIGenerationJob.ExecutionMode.BYOA:
        if not agent_connection_id:
            raise ErrorDominio("VALIDATION_ERROR", "agent_connection_id es obligatorio para BYOA")
        agent_connection = AgentConnection.objects.filter(
            pk=agent_connection_id, user=actor, project=proyecto, revoked_at__isnull=True,
            expires_at__gt=timezone.now(), project__status="ACTIVE",
        ).first()
        if agent_connection is None:
            raise ErrorDominio("NOT_FOUND", "Conexión BYOA no encontrada para este proyecto")
    elif agent_connection_id is not None:
        raise ErrorDominio("VALIDATION_ERROR", "agent_connection_id solo se permite con execution_mode=BYOA")

    with transaction.atomic():
        perfil = ResearchProfile.objects.select_for_update().get(project=proyecto)
        if expected_state_version is not None and perfil.lock_version != expected_state_version:
            raise ErrorDominio(
                "VERSION_CONFLICT",
                f"El estado del proyecto cambió (versión esperada: {expected_state_version}, actual: {perfil.lock_version})",
            )

        recorrido_activo = perfil.active_workflow
        if not recorrido_activo:
            recorrido_activo = (
                ProjectWorkflow.objects.filter(project=proyecto, status=ProjectWorkflow.Status.PUBLISHED)
                .order_by("-version_no")
                .first()
            )
        if not recorrido_activo:
            raise ErrorDominio("NOT_FOUND", "No existe un recorrido publicado para este proyecto")

        if workflow_version_no is not None and recorrido_activo.version_no != workflow_version_no:
            raise ErrorDominio(
                "VERSION_CONFLICT",
                f"La versión del recorrido cambió (esperada: {workflow_version_no}, actual: {recorrido_activo.version_no})",
            )

        tarea = (
            WorkflowTask.objects.select_related("prompt")
            .filter(workflow=recorrido_activo, task_id=task_id)
            .first()
        )
        if not tarea:
            raise ErrorDominio("NOT_FOUND", f"La tarea '{task_id}' no existe en el recorrido publicado activo")
        if not tarea.is_active:
            raise ErrorDominio("PREREQUISITE_LOCKED", f"La tarea '{task_id}' está desactivada en el recorrido")

        # Resolver prerrequisitos con consultas por tipo y conservar su orden
        # de presentación en el recorrido.
        dependencias = list(
            tarea.prerequisite_dependencies.filter(is_blocking=True).select_related("target_task")
        )
        tareas_personalizadas_activas = {
            dependencia.target_task.task_id
            for dependencia in dependencias
            if dependencia.target_task.is_active and dependencia.target_task.task_id.startswith("USR_")
        }
        pasos_activos = {
            dependencia.target_task.task_id
            for dependencia in dependencias
            if dependencia.target_task.is_active and not dependencia.target_task.task_id.startswith("USR_")
        }
        ejecuciones_personalizadas = set(
            WorkflowTaskExecution.objects.filter(
                workflow=recorrido_activo, task__task_id__in=tareas_personalizadas_activas,
            ).values_list("task__task_id", flat=True).distinct()
        ) if tareas_personalizadas_activas else set()
        pasos_completados = set(
            StepProgress.objects.filter(
                project=proyecto, step_code__in=pasos_activos, status=StepProgress.Status.COMPLETED,
            ).values_list("step_code", flat=True).distinct()
        ) if pasos_activos else set()

        faltantes = []
        for dependencia in dependencias:
            id_destino = dependencia.target_task.task_id
            if dependencia.target_task.is_active:
                if id_destino.startswith("USR_"):
                    done = id_destino in ejecuciones_personalizadas
                else:
                    done = id_destino in pasos_completados
                if not done:
                    motivo = f" ({dependencia.reason})" if dependencia.reason else ""
                    faltantes.append(f"{id_destino}{motivo}")
        if faltantes:
            raise ErrorDominio(
                "PREREQUISITE_LOCKED",
                f"Dependencias bloqueantes pendientes para '{task_id}': completa {', '.join(faltantes)} antes de generar",
            )

        # Idempotencia de solicitud
        existente = AIGenerationJob.objects.filter(project=proyecto, idempotency_key=clave).first()
        if existente:
            if (existente.workflow_task_id != task_id or existente.input_data != input_data
                    or existente.execution_mode != execution_mode
                    or existente.agent_connection_id != getattr(agent_connection, "pk", None)):
                raise ErrorDominio(
                    "VERSION_CONFLICT",
                    "La clave de idempotencia ya fue utilizada con otra tarea o datos de entrada diferentes",
                )
            return presentar_ia_trabajo(existente)

        # Rechazar la solicitud con un error de dominio estable si el proveedor
        # está deshabilitado o no tiene configuración; no crear un trabajo ficticio.
        if execution_mode == AIGenerationJob.ExecutionMode.SERVER:
            try:
                asegurar_proveedor_llm_disponible(actor)
            except ErrorProveedorLLMNoDisponible as exc:
                raise ErrorDominio("PROVIDER_UNAVAILABLE", str(exc)) from exc

        instantanea_contexto = _construir_contexto_instantanea(proyecto, perfil, recorrido_activo, tarea, context_refs)

        hash_contexto_sha256 = hashlib.sha256(
            json.dumps(instantanea_contexto, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()

        objeto_prompt = getattr(tarea, "prompt", None)
        texto_prompt_base = objeto_prompt.prompt_text if objeto_prompt else ""
        if prompt_override is not None:
            if not isinstance(prompt_override, str):
                raise ErrorDominio("VALIDATION_ERROR", "prompt_override debe ser texto")
            limpio_override = prompt_override.strip()
            if len(limpio_override) > 6000:
                raise ErrorDominio("VALIDATION_ERROR", "prompt_override no puede exceder 6000 caracteres")
            texto_prompt_usado = limpio_override or texto_prompt_base
        else:
            texto_prompt_usado = texto_prompt_base
        version_prompt_usada = objeto_prompt.prompt_version if objeto_prompt else 1

        # Determinar output_schema
        if task_id in CONTRACTS:
            esquema_salida_usado = CONTRACTS[task_id].model_json_schema()
        else:
            esquema_salida_usado = validar_salida_esquema_definition(tarea.output_schema)

        trabajo = AIGenerationJob.objects.create(
            project=proyecto,
            requested_by=actor,
            workflow=recorrido_activo,
            workflow_version_no=recorrido_activo.version_no,
            state_version_at_request=perfil.lock_version,
            task=tarea,
            workflow_task_id=task_id,
            prompt=objeto_prompt,
            prompt_text_used=texto_prompt_usado,
            prompt_version_used=version_prompt_usada,
            status=AIGenerationJob.Status.QUEUED,
            execution_mode=execution_mode,
            agent_connection=agent_connection,
            acceptance_status=AIGenerationJob.AcceptanceStatus.PENDING_ACCEPTANCE,
            idempotency_key=clave,
            input_data=input_data,
            context_snapshot=instantanea_contexto,
            context_sha256=hash_contexto_sha256,
            output_schema_used=esquema_salida_usado,
        )

        # La API siempre agrega el trabajo a la cola. El proceso trabajador lo ejecuta fuera de la petición HTTP.
        if (execution_mode == AIGenerationJob.ExecutionMode.SERVER
                and not getattr(settings, "TESISMCP_SYNC_AI_GENERATION", False)):
            transaction.on_commit(lambda job_id=trabajo.id: disparar_worker_ia_azure(job_id))
    if (execution_mode == AIGenerationJob.ExecutionMode.SERVER
            and getattr(settings, "TESISMCP_SYNC_AI_GENERATION", False)):
        procesar_trabajo_generacion_ia(trabajo.id)
        trabajo.refresh_from_db()

    return presentar_ia_trabajo(trabajo)


def _fallar_trabajo(
    job: AIGenerationJob,
    error_code: str,
    error_message: str,
    *,
    provider: str | None = None,
    model: str | None = None,
    usage_data: dict[str, Any] | None = None,
) -> None:
    campos_actualizados = ["status", "error_code", "error_message", "finished_at", "attempts"]
    job.status = AIGenerationJob.Status.FAILED
    job.error_code = error_code
    job.error_message = error_message
    job.finished_at = timezone.now()
    if provider is not None:
        job.provider = str(provider).strip()[:50]
        campos_actualizados.append("provider")
    if model is not None:
        job.model = str(model).strip()[:100]
        campos_actualizados.append("model")
    if usage_data is not None:
        job.usage_data = usage_data
        campos_actualizados.append("usage_data")
    job.save(update_fields=campos_actualizados)


_TAREAS_CON_REGLAS_CONSISTENCIA = frozenset({
    "P09", "P10", "P11", "P12", "P20", "P22", "P23", "P25", "P30", "P31", "P32",
})


def _salidas_completadas_pasos(project, task_ids: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    """Obtiene salidas aceptadas de pasos previos reutilizando el criterio de registro."""
    return {
        tid: salida
        for tid in task_ids
        if (salida := _obtener_salida_paso_completado(project, tid))
    }


def _variables_proyecto_para_prompt(project) -> list[str]:
    nombres = list(
        ResearchVariable.objects.filter(project=project)
        .order_by("ordinal")
        .values_list("name", flat=True)
    )
    if nombres:
        return nombres
    salidas = _salidas_completadas_pasos(project, ("P11", "P04"))
    datos_p11 = salidas.get("P11", {})
    de_p11 = [
        str(datos_p11[k]).strip()
        for k in ("variable_independiente", "variable_dependiente")
        if str(datos_p11.get(k, "")).strip()
    ]
    if de_p11:
        return de_p11
    return [
        str(v).strip()
        for v in (salidas.get("P04", {}).get("variables_confirmadas") or [])
        if str(v).strip()
    ]


def _construir_reglas_consistencia_paso(job: AIGenerationJob) -> str:
    """Inyecta invariantes deterministas de materializadores y contratos por paso."""
    task_id = job.workflow_task_id
    if task_id not in _TAREAS_CON_REGLAS_CONSISTENCIA:
        return ""

    reglas: list[str] = []
    if task_id == "P09":
        salidas = _salidas_completadas_pasos(job.project, ("P04", "P06"))
        verbos = ", ".join(sorted(VERBOS_BLOOM_PERMITIDOS))
        reglas.append(
            f"- Tanto `objetivo_general` como CADA elemento de `objetivos_especificos` DEBEN iniciar "
            f"con un verbo exacto de la lista Bloom permitida: {verbos}."
        )
        vars_p04 = [
            str(v).strip()
            for v in (salidas.get("P04", {}).get("variables_confirmadas") or [])
            if str(v).strip()
        ]
        if vars_p04:
            reglas.append(
                f"- `objetivo_general` DEBE incluir textualmente todas las variables confirmadas en P04: "
                f"{json.dumps(vars_p04, ensure_ascii=False)}."
            )
        pregs_p06 = salidas.get("P06", {}).get("preguntas_especificas") or []
        if pregs_p06:
            reglas.append(
                f"- `objetivos_especificos` DEBE tener EXACTAMENTE {len(pregs_p06)} elementos en correspondencia "
                f"1 a 1 con las preguntas específicas de P06: {json.dumps(pregs_p06, ensure_ascii=False)}."
            )

    elif task_id == "P10":
        salidas = _salidas_completadas_pasos(job.project, ("P09",))
        reglas.append(
            "- `pregunta_general` y CADA elemento de `preguntas_especificas` DEBEN iniciar con '¿' y terminar con '?'."
        )
        objs_p09 = salidas.get("P09", {}).get("objetivos_especificos") or []
        if objs_p09:
            reglas.append(
                f"- `preguntas_especificas` DEBE tener EXACTAMENTE {len(objs_p09)} elementos alineados "
                f"1 a 1 con los objetivos específicos de P09: {json.dumps(objs_p09, ensure_ascii=False)}."
            )

    elif task_id == "P11":
        salidas = _salidas_completadas_pasos(job.project, ("P04", "P09"))
        vars_p04 = [
            str(v).strip()
            for v in (salidas.get("P04", {}).get("variables_confirmadas") or [])
            if str(v).strip()
        ]
        if vars_p04:
            reglas.append(
                f"- `variable_independiente` y `variable_dependiente` DEBEN copiar exactamente (sin agregar paréntesis "
                f"ni siglas adicionales) las variables confirmadas en P04: {json.dumps(vars_p04, ensure_ascii=False)}."
            )
        objs_p09 = salidas.get("P09", {}).get("objetivos_especificos") or []
        if objs_p09:
            reglas.append(
                f"- `hipotesis_especificas` DEBE contener EXACTAMENTE {len(objs_p09)} elementos en correspondencia "
                f"1 a 1 con los objetivos específicos de P09: {json.dumps(objs_p09, ensure_ascii=False)}."
            )
        reglas.append(
            "- `tipo_investigacion` solo admite: APLICADA, BASICA, DESCRIPTIVA, CORRELACIONAL o EXPLICATIVA "
            "(si corresponde al alcance de la tesis, usa DESCRIPTIVA, CORRELACIONAL o EXPLICATIVA para coherencia directa con P25)."
        )

    elif task_id == "P12":
        nombres_vars = _variables_proyecto_para_prompt(job.project)
        if nombres_vars:
            reglas.append(
                f"- `matriz_operacionalizacion` DEBE contener exactamente una fila por cada variable de P11 "
                f"con su nombre idéntico letra por letra: {json.dumps(nombres_vars, ensure_ascii=False)}."
            )
        reglas.append(
            "- En cada fila define al menos 2 `dimensiones` y al menos tantos `indicadores` medibles como dimensiones "
            "(en orden paralelo para su trazabilidad directa en P30); `escala_medicion` solo admite "
            "NOMINAL, ORDINAL, INTERVALO o RAZON."
        )

    elif task_id == "P20":
        salidas_p16 = _salidas_completadas_pasos(job.project, ("P16",)).get("P16", {})
        estudios = salidas_p16.get("estudios") or []
        titulos = [str(e.get("titulo", "")).strip() for e in estudios if str(e.get("titulo", "")).strip()]
        reglas.append(
            "- `referencias_formateadas` DEBE incluir ÚNICAMENTE las fuentes verificadas del catálogo documental "
            "del proyecto y los estudios analizados en P16 (PROHIBIDO inventar referencias externas, DOI ficticios "
            "o artículos ausentes del catálogo)."
        )
        if titulos:
            reglas.append(
                f"- Estudios verificados registrados en P16: {json.dumps(titulos, ensure_ascii=False)}."
            )

    elif task_id == "P22":
        nombres_vars = _variables_proyecto_para_prompt(job.project)
        if nombres_vars:
            reglas.append(
                f"- El arreglo `constructos` DEBE incluir definiciones cuyo campo `termino` contenga literalmente "
                f"cada variable confirmada del proyecto: {json.dumps(nombres_vars, ensure_ascii=False)} "
                "(puedes añadir constructos teóricos adicionales del dominio)."
            )
        reglas.append("- Cita en `cita_fuente` únicamente fuentes verificadas del catálogo.")

    elif task_id == "P23":
        reglas.append(
            "- En `descripcion_relaciones`, cita las fuentes verificadas usando ÚNICAMENTE marcadores `[N, p. X]` "
            "(ejemplo: `[1, p. 11]`). PROHIBIDO mezclar o duplicar citas parentéticas `(Autor et al., Año, p. X)` "
            "junto a `[N]` en la misma oración."
        )
        reglas.append(
            "- Genera en `diagrama_mermaid` sintaxis Mermaid válida (`flowchart LR` o `flowchart TD`, sin cercas "
            "```mermaid externas ni nodos ambiguos) que articule coherentemente las variables y procesos del proyecto."
        )

    elif task_id == "P25":
        datos_p11 = _salidas_completadas_pasos(job.project, ("P11",)).get("P11", {})
        tipo_p11 = str(datos_p11.get("tipo_investigacion", "")).strip()
        scope_esperado = SCOPE_EQUIVALENCE.get(tipo_p11)
        if scope_esperado:
            reglas.append(
                f"- `tipo_investigacion` declarado en P11 es `{tipo_p11}`; por consistencia obligatoria, "
                f"`nivel_alcance` en P25 DEBE ser exactamente `{scope_esperado}`."
            )
        reglas.append(
            "- Valores válidos: `enfoque` in {CUANTITATIVO, CUALITATIVO, MIXTO}; "
            "`diseno` in {EXPERIMENTAL, PREEXPERIMENTAL, CUASIEXPERIMENTAL, NO_EXPERIMENTAL}; "
            "`nivel_alcance` in {EXPLORATORIO, DESCRIPTIVO, CORRELACIONAL, EXPLICATIVO}; "
            "`corte_temporal` in {TRANSVERSAL, LONGITUDINAL}."
        )

    elif task_id == "P30":
        dims = list(
            VariableDimension.objects.filter(variable__project_id=job.project_id)
            .order_by("variable__ordinal", "ordinal")
        )
        inds = list(
            Indicator.objects.filter(dimension__variable__project_id=job.project_id)
            .order_by("dimension_id", "ordinal")
        )
        id_a_nombre = {d.id: d.name for d in dims}
        mapa_dims: dict[str, list[str]] = {d.name: [] for d in dims}
        for ind in inds:
            nombre_dim = id_a_nombre.get(ind.dimension_id)
            if nombre_dim is not None:
                mapa_dims[nombre_dim].append(ind.name)
        if mapa_dims:
            reglas.append(
                f"- CADA ítem de `banco_items` (entre 5 y 60 ítems con `numero` consecutivo 1..N sin duplicados) "
                f"DEBE usar exactamente una `dimension_asociada` y uno de SUS indicadores vinculados definidos en P12 "
                f"(sin parafrasear ni mover indicadores entre dimensiones): {json.dumps(mapa_dims, ensure_ascii=False)}."
            )
        reglas.append("- `tipo_escala` solo acepta LIKERT_5, LIKERT_7 o DICOTOMICA.")

    elif task_id == "P31":
        nombres_dims = list(
            VariableDimension.objects.filter(variable__project_id=job.project_id)
            .order_by("variable__ordinal", "ordinal")
            .values_list("name", flat=True)
        )
        if nombres_dims:
            reglas.append(
                f"- Genera entre 3 y 25 `preguntas` numeradas 1..N sin duplicados, vinculando `eje_tematico` "
                f"con las dimensiones operacionalizadas en P12: {json.dumps(nombres_dims, ensure_ascii=False)}."
            )

    elif task_id == "P32":
        reglas.append(
            "- PROHIBICIÓN ESTRICTA DE DATOS PILOTO FABRICADOS: si ni los documentos fuente ni las instrucciones del tesista "
            "reportan una prueba piloto empírica ya ejecutada sobre este instrumento con tamaño muestral y confiabilidad real "
            "medidos, NO inventes un coeficiente positivo ni declares el instrumento como `CALIBRADO`."
        )
        reglas.append(
            "- En ausencia de piloto empírico real ejecutado: fija `coeficiente_confiabilidad_obtenido = 0.0`, "
            "`estado_instrumento = 'REQUIERE_REVISION'`, asigna una muestra mínima planificada en `tamanio_muestra_piloto` (>= 5) "
            "y coloca `[COMPLETAR CON DATO EMPÍRICO LOCAL]` en `ajustes_redaccion_items` aclarando que la validación piloto "
            "queda pendiente de aplicación en campo."
        )

    reglas.append(
        "- PRIORIDAD ABSOLUTA A LA INSTRUCCIÓN DEL TESISTA: si el usuario indicó un tema, tecnología, enfoque o "
        "problema específico en su instrucción o en el título del proyecto, TODAS las propuestas, temas y párrafos "
        "deben centrarse estrictamente en ese tema (no inventes temas de otras áreas)."
    )
    return "\n".join(reglas)


def _construir_hilo_conductor_tesis(job: AIGenerationJob) -> str:
    """Construye un hilo conductor compacto con decisiones aprobadas y continuidad de capítulos previos."""
    from thesis.models import ChapterDocument, ConsistencyRow
    from mcp_server.prompts.templates.arquitectura_parrafos import obtener_directiva_parrafos_paso

    proyecto = job.project
    perfil = ResearchProfile.objects.filter(project=proyecto).first()
    lineas: list[str] = [
        f"- Título oficial / proyecto: {proyecto.title or proyecto.name}",
    ]
    vars_proyecto = _variables_proyecto_para_prompt(proyecto)
    if vars_proyecto:
        lineas.append(f"- Variables confirmadas: {', '.join(vars_proyecto)}")
    if perfil:
        delims = [x for x in (perfil.unit_of_analysis, perfil.place, perfil.period_text) if str(x or "").strip()]
        if delims:
            lineas.append(f"- Delimitación (unidad / lugar / periodo): {' | '.join(str(x).strip() for x in delims)}")
    fila_general = ConsistencyRow.objects.filter(project=proyecto, ordinal=0).first()
    if fila_general:
        if fila_general.question_text:
            lineas.append(f"- Problema general: {fila_general.question_text}")
        if fila_general.objective_text:
            lineas.append(f"- Objetivo general: {fila_general.objective_text}")
        if fila_general.hypothesis_text:
            lineas.append(f"- Hipótesis general: {fila_general.hypothesis_text}")

    cap_actual = getattr(job.task, "chapter_no", None)
    if cap_actual and int(cap_actual) > 1:
        doc_prev = (
            ChapterDocument.objects.select_related("current_revision")
            .filter(chapter__project=proyecto, chapter__number=int(cap_actual) - 1)
            .first()
        )
        if doc_prev and doc_prev.current_revision and doc_prev.current_revision.content_md:
            extracto = doc_prev.current_revision.content_md.strip()[:600].replace("\n", " ")
            lineas.append(f"- Continuidad narrativa del Capítulo {int(cap_actual) - 1} (no repetir definiciones, enlazar coherentemente): {extracto}")

    directiva_etapa = obtener_directiva_parrafos_paso(job.workflow_task_id)
    return "\n".join(lineas) + f"\n\n{directiva_etapa}"


def _validar_salida_local(task_id: str, content_json: Any, output_schema_used: dict[str, Any]) -> dict[str, Any]:
    if task_id in CONTRACTS:
        contract_cls = CONTRACTS[task_id]
        return contract_cls.model_validate(content_json).model_dump()
    return validar_salida_datos(content_json, output_schema_used)


PASOS_DENSIDAD_NARRATIVA = frozenset({
    "P05", "P07", "P08", "P13", "P17", "P18", "P19",
    "P21", "P22", "P23", "P24", "P25", "P26", "P27", "P28", "P29",
})
MIN_PALABRAS_PARRAFO_NARRATIVO = 130
MIN_PARRAFOS_POR_PASO: dict[str, int] = {
    "P05": 10,
    "P07": 4,
    "P08": 3,
    "P17": 3,
    "P18": 3,
    "P19": 6,
    "P21": 4,
    "P25": 3,
    "P29": 8,
}
_CAMPOS_NARRATIVOS_DENSIDAD = frozenset({
    "contenido_markdown",
    "problema_central",
    "argumento",
    "resumen_ejecutivo",
    "brecha_detectada",
    "aporte_propuesto",
    "vacio_conocimiento_identificado",
    "justificacion_necesidad_estudio",
    "antecedentes_internacionales",
    "antecedentes_nacionales",
    "sintesis_comparativa",
    "fundamentacion",
    "definicion_conceptual",
    "descripcion_relaciones",
    "explicacion",
    "justificacion_diseno",
})


def _extraer_parrafos_narrativos(obj: Any, salida: list[str]) -> None:
    if isinstance(obj, dict):
        for clave, valor in obj.items():
            if clave in _CAMPOS_NARRATIVOS_DENSIDAD and isinstance(valor, str) and valor.strip():
                en_codigo = False
                for bloque in valor.replace("\r\n", "\n").split("\n\n"):
                    limpio = bloque.strip()
                    if not limpio:
                        continue
                    if limpio.startswith("```"):
                        en_codigo = not en_codigo
                        continue
                    if en_codigo or limpio.startswith(("#", "-", "*", ">", "|")):
                        continue
                    if limpio[:1].isdigit() and ". " in limpio[:5]:
                        continue
                    if len(limpio.split()) >= 8:
                        salida.append(limpio)
            elif isinstance(valor, (dict, list)):
                _extraer_parrafos_narrativos(valor, salida)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                _extraer_parrafos_narrativos(item, salida)


def analizar_calidad_sustantiva_propuesta(
    proyecto,
    task_id: str,
    salida: dict[str, Any],
) -> tuple[bool, list[str], dict[str, Any]]:
    """Evalúa calidad sustantiva: concordancia con fuentes verificadas, cobertura de variables y no fragmentación."""
    from thesis.servicios.auditoria_propuestas_ia import construir_diagnostico_concordancia

    parrafos: list[str] = []
    _extraer_parrafos_narrativos(salida, parrafos)
    texto_completo = "\n\n".join(parrafos) if parrafos else json.dumps(salida, ensure_ascii=False)
    concordancia = construir_diagnostico_concordancia(proyecto, texto_completo, task_id=task_id)

    motivos: list[str] = []
    if concordancia["invalid_citation_indices"]:
        motivos.append(
            f"Corrige citas numéricas fuera del catálogo autorizado: {concordancia['invalid_citation_indices']}."
        )
    if concordancia["verified_sources_total"] > 0 and not concordancia["cited_source_indices"]:
        motivos.append(
            "El proyecto cuenta con fuentes verificadas pero el borrador omitió citas [N] respaldadas en sus pasajes."
        )
    if concordancia["variables_missing"] and task_id in {"P05", "P06", "P07", "P08", "P19", "P21", "P25", "P29"}:
        motivos.append(
            f"Desarrolla explícitamente las variables confirmadas faltantes: {', '.join(concordancia['variables_missing'])}."
        )
    if parrafos:
        promedio = sum(len(p.split()) for p in parrafos) / len(parrafos)
        if promedio < 45:
            motivos.append(
                f"El texto resultó telegráfico (promedio {promedio:.0f} palabras/párrafo); desarrolla el análisis crítico con base en la evidencia verificada."
            )
    return bool(motivos), motivos, concordancia


def procesar_trabajo_generacion_ia(job_id: UUID, *, already_claimed: bool = False) -> AIGenerationJob:
    """Procesa un trabajo de generación en cola invocando el adaptador LLM y validando localmente."""
    with transaction.atomic():
        trabajo = AIGenerationJob.objects.select_for_update().filter(pk=job_id).first()
        estado_esperado = AIGenerationJob.Status.RUNNING if already_claimed else AIGenerationJob.Status.QUEUED
        if not trabajo or trabajo.status != estado_esperado:
            return trabajo
        if trabajo.execution_mode != AIGenerationJob.ExecutionMode.SERVER:
            return trabajo

        if not already_claimed:
            trabajo.status = AIGenerationJob.Status.RUNNING
            trabajo.started_at = timezone.now()
            trabajo.attempts += 1
            trabajo.save(update_fields=["status", "started_at", "attempts"])

        # Comprobar la versión fijada antes de hacer una llamada potencialmente costosa.
        perfil = ResearchProfile.objects.select_for_update().get(project=trabajo.project)
        if not _contexto_trabajo_es_actual(trabajo, perfil):
            _fallar_trabajo(
                trabajo,
                "CONTEXT_STALE",
                "El proyecto, el recorrido, el prompt o las fuentes cambiaron tras encolar el trabajo",
            )
            return trabajo

    # Llamar al adaptador LLM
    prov_usado = ""
    mod_usado = ""
    try:
        config_usuario = obtener_config_llm_usuario(trabajo.requested_by)
        if config_usuario is not None:
            prov_u, mod_u, clave_u, base_url_u = config_usuario
            prov_usado = str(prov_u or "")
            mod_usado = str(mod_u or "")
            adapter = obtener_adaptador_llm(prov_u, api_key=clave_u, model=mod_u, base_url=base_url_u)
        else:
            adapter = obtener_adaptador_llm()
        prov_usado = prov_usado or str(
            getattr(adapter, "provider", None)
            or getattr(adapter, "provider_name", None)
            or getattr(settings, "TESISMCP_LLM_PROVIDER", "")
            or ""
        )
        mod_usado = mod_usado or str(
            getattr(adapter, "model", None)
            or getattr(adapter, "model_name", None)
            or ""
        )
        es_mock_inicial = "MOCK" in (prov_usado or "").upper()
        profundidad_raw = (trabajo.input_data or {}).get("generation_depth")
        if profundidad_raw:
            profundidad = str(profundidad_raw).strip().upper()
        elif not es_mock_inicial and trabajo.workflow_task_id in {"P05", "P19", "P29"}:
            profundidad = MODO_GENERACION_EXTENSO
        else:
            profundidad = MODO_GENERACION_ESTANDAR
        evidencia_fuentes = ""
        if profundidad == MODO_GENERACION_EXTENSO and trabajo.workflow_task_id in PASOS_REDACCION_EXTENSA:
            resultado_llm = ejecutar_redaccion_extensa(trabajo, adapter)
        else:
            evidencia_fuentes = construir_evidencia_fuentes_prompt(trabajo, max_pasajes_por_fuente=8)
            reglas_consistencia = _construir_reglas_consistencia_paso(trabajo)
            hilo_conductor = _construir_hilo_conductor_tesis(trabajo)
            bloque_reglas = (
                f"\n\nREGLAS DETERMINISTAS DE CONSISTENCIA ({trabajo.workflow_task_id}):\n{reglas_consistencia}"
                if reglas_consistencia
                else ""
            )
            from mcp_server.prompts.templates.arquitectura_parrafos import TONOS_REDACCION_ACADEMICA

            datos_entrada = dict(trabajo.input_data or {})
            instruccion_tesista = str(datos_entrada.pop("user_instruction", "") or "").strip()
            tono_clave = str(datos_entrada.pop("tone", "") or "").strip().upper()
            foco_extra = str(datos_entrada.pop("focus", "") or "").strip()
            directivas_tesista: list[str] = []
            if tono_clave in TONOS_REDACCION_ACADEMICA:
                directivas_tesista.append(TONOS_REDACCION_ACADEMICA[tono_clave])
            if foco_extra:
                directivas_tesista.append(f"Foco prioritario solicitado: {foco_extra}")
            if instruccion_tesista:
                directivas_tesista.append(instruccion_tesista)
            bloque_tesista = (
                "\n\nCAPA 2 — ENFOQUE Y DIRECTIVAS DEL TESISTA (especializa el contenido, tono, ámbito, fuentes y énfasis dentro de la estructura base):\n"
                + "\n".join(directivas_tesista)
                if directivas_tesista
                else ""
            )
            messages = [
                MensajeLLM(
                    role="system",
                    content=(
                        "Eres el asistente metodológico y de redacción académica avanzada de TesisMCP (estándar UTP Ingeniería de Sistemas e Informática). "
                        "Debes generar únicamente un objeto JSON válido que cumpla estrictamente con el esquema requerido.\n"
                        "Reglas de calidad de tesis universitaria y construcción de párrafos:\n"
                        "1. REDACCIÓN GUIADA POR EVIDENCIA Y PROFUNDIDAD NATURAL (SIN RELLENO): en TODOS los campos narrativos y argumentativos, "
                        "redacta prosa académica continua, cohesionada y sustentada directamente en los pasajes verificados `[N]` del proyecto. "
                        "Articula cada párrafo con oración tópica clara, contraste empírico o teórico con las fuentes verificadas, análisis crítico "
                        "vinculado explícitamente a las variables, dimensiones e indicadores confirmados, y transición fluida. "
                        "NO rellenes con frases genéricas ni impongas repeticiones para inflar extensión: dale a cada sección toda la profundidad "
                        "que respalda la evidencia disponible, y si un subtema carece de respaldo en las fuentes cargadas decláralo con "
                        "`[REQUIERE FUENTE VERIFICADA EN BIBLIOTECA]` o `[COMPLETAR CON DATO EMPÍRICO LOCAL]`.\n"
                        "2. FORMATO LIMPIO Y CERO FRAGMENTACIÓN: usa encabezados Markdown (## y ###) siempre con un espacio limpio entre numeración y título "
                        "(jamás pegues texto con números como `Hipótesis3.1` o `1.1Realidad`), separa párrafos con doble salto de línea (\\n\\n) y evita "
                        "listas con viñetas donde corresponda redacción discursiva continua.\n"
                        "3. CERO ALUCINACIONES Y CITACIÓN VERIFICADA: cita las fuentes verificadas usando estrictamente `[N]` o `[N, p. X]` (en orden del catálogo de fuentes) "
                        "sin duplicar la misma cita en formato `(Autor, Año)` junto al corchete `[N]`, "
                        "basándote exclusivamente en los documentos, páginas físicas y extractos incluidos en el contexto; "
                        "declara explícitamente cualquier brecha cuando falten datos empíricos locales y jamás inventes autores, DOI ni cifras.\n"
                        "4. CARDINALIDAD Y ESQUEMA EXACTO: respeta de forma exacta los límites del esquema (minItems y maxItems, rangos numéricos y sumas exactas como puntaje_total en P02) "
                        "y no repitas encabezados Markdown duplicados de forma consecutiva ni el título externo de un campo dentro de su contenido.\n"
                        "5. COHERENCIA TRANSVERSAL: cumple literalmente el HILO CONDUCTOR DE LA TESIS y las REGLAS DETERMINISTAS DE CONSISTENCIA "
                        "(nombres exactos de variables, dimensiones, indicadores, conteos 1 a 1, verbos Bloom y prohibición de datos piloto inventados).\n"
                        "6. CERO DERIVA TECNOLÓGICA O NORMATIVA: no introduzcas tecnologías, plataformas externas ni normas ISO/estándares "
                        "(como Blockchain, Hyperledger, XAdES, DSpace o ISO 9001/27001/30300) ausentes en el perfil del proyecto, las instrucciones "
                        "del tesista o los extractos fuente verificados; redacta íntegramente en español académico formal."
                    ),
                ),
                MensajeLLM(
                    role="user",
                    content=(
                        f"CAPA 1 — ESTRUCTURA BASE OBLIGATORIA DEL PASO ({trabajo.workflow_task_id}):\n{trabajo.prompt_text_used}"
                        f"{bloque_tesista}\n\n"
                        f"HILO CONDUCTOR DE LA TESIS Y ARQUITECTURA RETÓRICA:\n{hilo_conductor}\n\n"
                        f"DATOS DEL PROYECTO Y DEPENDENCIAS VERIFICADAS:\n{json.dumps(datos_entrada, ensure_ascii=False)}\n"
                        f"{json.dumps(trabajo.context_snapshot, ensure_ascii=False)}"
                        f"{bloque_reglas}\n\n"
                        f"{evidencia_fuentes}"
                    ),
                ),
            ]
            resultado_llm = adapter.generar_estructurado(
                messages=messages,
                output_schema=trabajo.output_schema_used,
                model_config={"max_tokens": 8192},
                timeout=120.0,
            )
    except TrabajoInterrumpidoEnCurso:
        trabajo.refresh_from_db()
        return trabajo
    except ErrorTiempoAgotadoProveedorLLM as e:
        usage_parcial = AIGenerationJob.objects.filter(pk=trabajo.pk).values_list("usage_data", flat=True).first()
        _fallar_trabajo(trabajo, "PROVIDER_TIMEOUT", str(e), provider=prov_usado, model=mod_usado, usage_data=usage_parcial or None)
        return trabajo
    except ErrorLimiteSolicitudesProveedorLLM as e:
        usage_parcial = AIGenerationJob.objects.filter(pk=trabajo.pk).values_list("usage_data", flat=True).first()
        _fallar_trabajo(trabajo, "PROVIDER_RATE_LIMITED", str(e), provider=prov_usado, model=mod_usado, usage_data=usage_parcial or None)
        return trabajo
    except ErrorProveedorLLMNoDisponible as e:
        usage_parcial = AIGenerationJob.objects.filter(pk=trabajo.pk).values_list("usage_data", flat=True).first()
        _fallar_trabajo(trabajo, "PROVIDER_UNAVAILABLE", str(e), provider=prov_usado, model=mod_usado, usage_data=usage_parcial or None)
        return trabajo
    except ErrorSalidaLLMInvalida as e:
        usage_parcial = AIGenerationJob.objects.filter(pk=trabajo.pk).values_list("usage_data", flat=True).first()
        _fallar_trabajo(trabajo, "OUTPUT_INVALID", str(e), provider=prov_usado, model=mod_usado, usage_data=usage_parcial or None)
        return trabajo
    except Exception as e:
        logger.exception("Error inesperado en adaptador LLM para job %s", trabajo.id)
        usage_parcial = AIGenerationJob.objects.filter(pk=trabajo.pk).values_list("usage_data", flat=True).first()
        _fallar_trabajo(trabajo, "PROVIDER_UNAVAILABLE", "Falla inesperada en el proveedor de IA", provider=prov_usado, model=mod_usado, usage_data=usage_parcial or None)
        return trabajo

    # Validación estricta local de la salida estructurada (con 1 reintento automático de auto-reparación)
    try:
        salida_validada = _validar_salida_local(
            trabajo.workflow_task_id, resultado_llm.content_json, trabajo.output_schema_used,
        )
    except ValidationError as exc:
        logger.warning(
            "Validación inicial fallida en job %s (%s); ejecutando 1 reintento de auto-reparación JSON",
            trabajo.id,
            trabajo.workflow_task_id,
        )
        errores_pydantic = str(exc)[:1800]
        json_previo = json.dumps(resultado_llm.content_json, ensure_ascii=False)[:10000]
        mensajes_reparacion = [
            MensajeLLM(
                role="system",
                content=(
                    "Eres un reparador estricto de salidas JSON académicas para TesisMCP. "
                    "Devuelve ÚNICAMENTE el objeto JSON corregido que cumpla al 100% el esquema y los errores reportados. "
                    "Conserva íntegramente el contenido verificado, citas `[N]` y prosa académica del borrador previo; "
                    "corrige exclusivamente los campos, tipos, cardinalidades, longitudes o sumas que fallaron la validación."
                ),
            ),
            MensajeLLM(
                role="user",
                content=(
                    f"Tarea: {trabajo.workflow_task_id}\n\n"
                    f"Errores exactos de validación detectados:\n{errores_pydantic}\n\n"
                    f"JSON previo a corregir:\n{json_previo}\n\n"
                    "Devuelve el JSON completo corregido y válido:"
                ),
            ),
        ]
        try:
            resultado_reparado = adapter.generar_estructurado(
                messages=mensajes_reparacion,
                output_schema=trabajo.output_schema_used,
                model_config={"max_tokens": 8192, "temperature": 0.1},
                timeout=90.0,
            )
            salida_validada = _validar_salida_local(
                trabajo.workflow_task_id, resultado_reparado.content_json, trabajo.output_schema_used,
            )
            resultado_llm = resultado_reparado
        except (ValidationError, ErrorLLM, ErrorDominio) as exc_rep:
            detalle = exc_rep.message if isinstance(exc_rep, ErrorDominio) else str(exc_rep)
            _fallar_trabajo(
                trabajo,
                "OUTPUT_INVALID",
                f"La salida estructurada no cumple el contrato {trabajo.workflow_task_id} tras auto-reparación: {detalle[:500]}",
                provider=resultado_llm.provider or prov_usado,
                model=resultado_llm.model or mod_usado,
                usage_data=resultado_llm.usage or {},
            )
            return trabajo
    except ErrorDominio as exc:
        _fallar_trabajo(
            trabajo,
            exc.code,
            exc.message,
            provider=resultado_llm.provider or prov_usado,
            model=resultado_llm.model or mod_usado,
            usage_data=resultado_llm.usage or {},
        )
        return trabajo

    # Puerta determinista de calidad sustantiva: verifica concordancia con fuentes verificadas,
    # cobertura de variables confirmadas y ausencia de fragmentación telegráfica.
    es_mock = "MOCK" in (prov_usado or "").upper() or "MOCK" in (resultado_llm.provider or "").upper()
    if not es_mock and trabajo.workflow_task_id in PASOS_DENSIDAD_NARRATIVA:
        necesita_refuerzo, motivos_refuerzo, _ = analizar_calidad_sustantiva_propuesta(
            trabajo.project, trabajo.workflow_task_id, salida_validada,
        )
        if necesita_refuerzo:
            logger.info(
                "Puerta sustantiva activada en job %s (%s): %s; ejecutando pase dirigido de concordancia con evidencia",
                trabajo.id,
                trabajo.workflow_task_id,
                " | ".join(motivos_refuerzo),
            )
            evidencia_refuerzo = evidencia_fuentes or construir_evidencia_fuentes_prompt(
                trabajo, max_pasajes_por_fuente=8,
            )
            mensajes_refuerzo = [
                MensajeLLM(
                    role="system",
                    content=(
                        "Eres el auditor metodológico y editor académico de TesisMCP (estándar UTP Ingeniería de Sistemas e Informática). "
                        "Devuelve ÚNICAMENTE el objeto JSON completo cumpliendo estrictamente el mismo esquema requerido. "
                        "Atiende exactamente las observaciones de concordancia con fuentes y cobertura de variables usando EXCLUSIVAMENTE "
                        "los pasajes verificados proporcionados. NO rellenes con generalidades vacías ni inventes cifras, autores ni citas `[N]`."
                    ),
                ),
                MensajeLLM(
                    role="user",
                    content=(
                        f"Tarea: {trabajo.workflow_task_id}\n"
                        f"Observaciones a corregir:\n- " + "\n- ".join(motivos_refuerzo) + "\n\n"
                        f"JSON previo:\n{json.dumps(salida_validada, ensure_ascii=False)[:16000]}\n\n"
                        f"EVIDENCIA VERIFICADA DEL PROYECTO:\n{evidencia_refuerzo[:10000]}\n\n"
                        "Devuelve el JSON corregido y enriquecido con respaldo real:"
                    ),
                ),
            ]
            try:
                resultado_reforzado = adapter.generar_estructurado(
                    messages=mensajes_refuerzo,
                    output_schema=trabajo.output_schema_used,
                    model_config={"max_tokens": 8192, "temperature": 0.2},
                    timeout=110.0,
                )
                salida_reforzada = _validar_salida_local(
                    trabajo.workflow_task_id,
                    resultado_reforzado.content_json,
                    trabajo.output_schema_used,
                )
                _, motivos_despues, _ = analizar_calidad_sustantiva_propuesta(
                    trabajo.project, trabajo.workflow_task_id, salida_reforzada,
                )
                if len(motivos_despues) <= len(motivos_refuerzo):
                    salida_validada = salida_reforzada
                    resultado_llm = resultado_reforzado
            except (ValidationError, ErrorLLM, ErrorDominio) as exc_exp:
                logger.warning(
                    "Pase sustantivo omitido en job %s (%s); se conserva salida validada previa: %s",
                    trabajo.id,
                    trabajo.workflow_task_id,
                    str(exc_exp)[:300],
                )

    hash_salida_sha256 = hashlib.sha256(
        json.dumps(salida_validada, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()

    with transaction.atomic():
        trabajo_vigente = AIGenerationJob.objects.select_for_update().get(pk=job_id)
        perfil = ResearchProfile.objects.select_for_update().get(project=trabajo_vigente.project)
        if trabajo_vigente.status != AIGenerationJob.Status.RUNNING:
            return trabajo_vigente
        if not _contexto_trabajo_es_actual(trabajo_vigente, perfil):
            _fallar_trabajo(
                trabajo_vigente,
                "CONTEXT_STALE",
                "El contexto cambió mientras se generaba la propuesta; vuelve a solicitarla",
                provider=resultado_llm.provider or prov_usado,
                model=resultado_llm.model or mod_usado,
                usage_data=resultado_llm.usage or {},
            )
            return trabajo_vigente
        trabajo_vigente.output_data = salida_validada
        trabajo_vigente.output_sha256 = hash_salida_sha256
        trabajo_vigente.provider = resultado_llm.provider
        trabajo_vigente.model = resultado_llm.model
        trabajo_vigente.usage_data = resultado_llm.usage or {}
        trabajo_vigente.status = AIGenerationJob.Status.SUCCEEDED
        trabajo_vigente.acceptance_status = AIGenerationJob.AcceptanceStatus.PENDING_ACCEPTANCE
        trabajo_vigente.finished_at = timezone.now()
        trabajo_vigente.save(
            update_fields=[
                "output_data", "output_sha256", "provider", "model", "usage_data",
                "status", "acceptance_status", "finished_at",
            ]
        )
    return trabajo_vigente


def obtener_ia_trabajo(actor: Any, project_id: UUID, job_id: UUID) -> dict[str, Any]:
    """Consulta el estado autorizado de un trabajo de generación."""
    proyecto = requerir_proyecto(actor, project_id)
    trabajo = AIGenerationJob.objects.filter(project=proyecto, pk=job_id).first()
    if not trabajo:
        raise ErrorDominio("NOT_FOUND", "Trabajo de generación no encontrado en el proyecto")
    if (trabajo.execution_mode == AIGenerationJob.ExecutionMode.BYOA
            and trabajo.status == AIGenerationJob.Status.RUNNING
            and (trabajo.lease_expires_at is None or trabajo.lease_expires_at <= timezone.now())):
        trabajo.status = AIGenerationJob.Status.FAILED
        trabajo.error_code = "LEASE_EXPIRED"
        trabajo.error_message = "El conector dejó de renovar la tarea; vuelve a solicitarla si aún la necesitas"
        trabajo.finished_at = timezone.now()
        trabajo.lease_expires_at = None
        trabajo.save(update_fields=["status", "error_code", "error_message", "finished_at", "lease_expires_at"])
    return presentar_ia_trabajo(trabajo)




def ejecutar_siguiente_trabajo_ia() -> bool:
    """Reclama el siguiente job IA o síntesis de lote mediante una transacción breve."""
    with transaction.atomic():
        trabajo = (
            AIGenerationJob.objects.select_for_update(skip_locked=True)
            .filter(status=AIGenerationJob.Status.QUEUED, execution_mode=AIGenerationJob.ExecutionMode.SERVER)
            .order_by("created_at")
            .first()
        )
        synthesis = (
            AIGenerationBatchSynthesis.objects.select_for_update(skip_locked=True)
            .filter(status=AIGenerationBatchSynthesis.Status.QUEUED)
            .order_by("created_at")
            .first()
        )
        quality = (ChapterQualityAssessment.objects.select_for_update(skip_locked=True)
                   .filter(status=ChapterQualityAssessment.Status.QUEUED).order_by("created_at").first())
        if not trabajo and not synthesis and not quality:
            return False
        candidatos = [(fila.created_at, tipo) for tipo, fila in (("generation", trabajo), ("synthesis", synthesis), ("quality", quality)) if fila]
        tipo_trabajo = min(candidatos, key=lambda item: item[0])[1]
        if tipo_trabajo == "synthesis":
            synthesis.status = AIGenerationBatchSynthesis.Status.RUNNING
            synthesis.started_at = timezone.now()
            synthesis.attempts += 1
            synthesis.save(update_fields=["status", "started_at", "attempts"])
            synthesis_id = synthesis.id
        elif tipo_trabajo == "quality":
            quality.status = ChapterQualityAssessment.Status.RUNNING
            quality.save(update_fields=["status"])
            quality_id = quality.id
        else:
            trabajo.status = AIGenerationJob.Status.RUNNING
            trabajo.started_at = timezone.now()
            trabajo.attempts += 1
            trabajo.save(update_fields=["status", "started_at", "attempts"])
            job_id = trabajo.id
    if tipo_trabajo == "synthesis":
        from thesis.servicios.sintesis_lotes import procesar_lote_sintesis_trabajo
        procesar_lote_sintesis_trabajo(synthesis_id, already_claimed=True)
    elif tipo_trabajo == "quality":
        from thesis.servicios.calidad_capitulo import procesar_evaluacion_semantica
        procesar_evaluacion_semantica(quality_id)
    else:
        procesar_trabajo_generacion_ia(job_id, already_claimed=True)
    return True


def fallar_trabajos_ia_interrumpidos() -> int:
    """Falla jobs RUNNING abandonados durante el arranque exclusivo del worker.

    No los reencola: una caída tras completar la llamada externa pero antes de
    guardar su respuesta podría causar una segunda llamada facturable.
    El caller debe adquirir antes el advisory lock global del worker.
    """
    cantidad_fallida = 0
    with transaction.atomic():
        for evaluacion in ChapterQualityAssessment.objects.select_for_update().filter(status=ChapterQualityAssessment.Status.RUNNING):
            evaluacion.status = ChapterQualityAssessment.Status.FAILED
            evaluacion.error_code = "WORKER_INTERRUPTED"
            evaluacion.finished_at = timezone.now()
            evaluacion.save(update_fields=["status", "error_code", "finished_at"])
            cantidad_fallida += 1
        interrupted = list(
            AIGenerationJob.objects.select_for_update()
            .filter(status=AIGenerationJob.Status.RUNNING, execution_mode=AIGenerationJob.ExecutionMode.SERVER)
            .order_by("started_at", "created_at")
        )
        for trabajo in interrupted:
            _fallar_trabajo(
                trabajo,
                "WORKER_INTERRUPTED",
                "El trabajador se interrumpió antes de guardar el resultado; solicita una nueva generación si aún la necesitas",
            )
            cantidad_fallida += 1
        interrupted_syntheses = list(
            AIGenerationBatchSynthesis.objects.select_for_update()
            .filter(status=AIGenerationBatchSynthesis.Status.RUNNING)
            .order_by("started_at", "created_at")
        )
        for elemento in interrupted_syntheses:
            elemento.status = AIGenerationBatchSynthesis.Status.FAILED
            elemento.error_code = "WORKER_INTERRUPTED"
            elemento.error_message = "El trabajador se interrumpió antes de guardar la síntesis; solicita una nueva síntesis si aún la necesitas"
            elemento.finished_at = timezone.now()
            elemento.save(update_fields=["status", "error_code", "error_message", "finished_at"])
            cantidad_fallida += 1
    return cantidad_fallida


def cancelar_ia_trabajo(actor: Any, project_id: UUID, job_id: UUID) -> dict[str, Any]:
    """Cancela un trabajo en cola antes de su ejecución."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        trabajo = AIGenerationJob.objects.select_for_update().filter(project=proyecto, pk=job_id).first()
        if not trabajo:
            raise ErrorDominio("NOT_FOUND", "Trabajo de generación no encontrado en el proyecto")
        can_cancel_running_by_agent = (
            trabajo.execution_mode == AIGenerationJob.ExecutionMode.BYOA
            and trabajo.status == AIGenerationJob.Status.RUNNING
        )
        can_cancel_running_extended = (
            trabajo.execution_mode == AIGenerationJob.ExecutionMode.SERVER
            and trabajo.status == AIGenerationJob.Status.RUNNING
            and str((trabajo.input_data or {}).get("generation_depth") or "").strip().upper() == MODO_GENERACION_EXTENSO
        )
        if trabajo.status != AIGenerationJob.Status.QUEUED and not can_cancel_running_by_agent and not can_cancel_running_extended:
            raise ErrorDominio(
                "JOB_NOT_CANCELLABLE",
                f"No se puede cancelar un trabajo en estado '{trabajo.status}'",
            )
        trabajo.status = AIGenerationJob.Status.CANCELLED
        trabajo.finished_at = timezone.now()
        trabajo.lease_expires_at = None
        trabajo.save(update_fields=["status", "finished_at", "lease_expires_at"])
    return presentar_ia_trabajo(trabajo)


def listar_trabajos_generacion_proyecto(actor: Any, project_id: UUID, limit: int = 15) -> list[dict[str, Any]]:
    """Lista los trabajos recientes del proyecto para recuperar progreso o propuestas pendientes."""
    proyecto = requerir_proyecto(actor, project_id)
    tope = max(1, min(int(limit), 50))
    trabajos = AIGenerationJob.objects.filter(project=proyecto).order_by("-created_at")[:tope]
    return [presentar_ia_trabajo(t) for t in trabajos]


def mejorar_instruccion_prompt(
    actor: Any,
    project_id: UUID,
    *,
    raw_instruction: str,
    chapter_no: int | None = None,
    task_id: str = "",
    tone: str = "ACADEMICO_FORMAL",
    depth: str = "STANDARD",
    focus: str = "",
) -> dict[str, Any]:
    """Convierte una instrucción breve o imprecisa del tesista en un prompt académico completo (Prompt Master)."""
    from mcp_server.prompts.templates.arquitectura_parrafos import (
        TONOS_REDACCION_ACADEMICA,
        obtener_directiva_parrafos_paso,
    )
    from thesis.models import Chapter, ConsistencyRow, SourceDocument

    texto_crudo = str(raw_instruction or "").strip()
    if len(texto_crudo) < 2:
        raise ErrorDominio("VALIDATION_ERROR", "La instrucción debe tener al menos 2 caracteres")

    tono_norm = str(tone or "ACADEMICO_FORMAL").strip().upper()
    if tono_norm not in TONOS_REDACCION_ACADEMICA:
        tono_norm = "ACADEMICO_FORMAL"
    prof_norm = str(depth or "STANDARD").strip().upper()
    if prof_norm not in {MODO_GENERACION_ESTANDAR, MODO_GENERACION_EXTENSO}:
        prof_norm = MODO_GENERACION_ESTANDAR
    foco_limpio = str(focus or "").strip()[:400]

    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    perfil = ResearchProfile.objects.filter(project=proyecto).first()
    capitulo = Chapter.objects.filter(project=proyecto, number=chapter_no).first() if chapter_no is not None else None
    tarea_texto = ""
    prompt_base_paso = ""
    campos_esquema: list[str] = []
    if task_id:
        wf = ProjectWorkflow.objects.filter(project=proyecto).order_by("-version_no").first()
        if wf:
            tarea = WorkflowTask.objects.filter(workflow=wf, task_id=task_id).first()
            if tarea:
                tarea_texto = f"{tarea.task_id} — {tarea.title}" + (f": {tarea.description}" if tarea.description else "")
                prompt_rel = getattr(tarea, "prompt", None)
                if prompt_rel and getattr(prompt_rel, "prompt_text", ""):
                    prompt_base_paso = str(prompt_rel.prompt_text).strip()[:1000]
                esquema = getattr(tarea, "output_schema", None)
                if isinstance(esquema, dict) and isinstance(esquema.get("properties"), dict):
                    campos_esquema = [str(k) for k in esquema["properties"].keys()][:12]
    fuentes_verificadas = list(
        SourceDocument.objects.filter(project=proyecto, verification_status="TEXT_CHECKED")
        .order_by("-created_at")
        .values_list("title", flat=True)[:6]
    )
    vars_proyecto = _variables_proyecto_para_prompt(proyecto)
    fila_general = ConsistencyRow.objects.filter(project=proyecto, ordinal=0).first()

    lineas_ctx = [f"Título de la tesis: {proyecto.title}"]
    if vars_proyecto:
        lineas_ctx.append(f"Variables confirmadas: {', '.join(vars_proyecto)}")
    if getattr(proyecto, "citation_style", None):
        lineas_ctx.append(f"Estilo de citación: {proyecto.citation_style}")
    if perfil:
        if getattr(perfil, "unit_of_analysis", ""):
            lineas_ctx.append(f"Unidad de análisis: {perfil.unit_of_analysis}")
        if getattr(perfil, "place", ""):
            lineas_ctx.append(f"Lugar: {perfil.place}")
    if fila_general:
        if fila_general.question_text:
            lineas_ctx.append(f"Pregunta general: {fila_general.question_text}")
        if fila_general.objective_text:
            lineas_ctx.append(f"Objetivo general: {fila_general.objective_text}")
        if fila_general.hypothesis_text:
            lineas_ctx.append(f"Hipótesis general: {fila_general.hypothesis_text}")
    if capitulo:
        lineas_ctx.append(f"Capítulo activo: Cap. {capitulo.number}")
    elif chapter_no is not None:
        lineas_ctx.append(f"Capítulo activo: Cap. {chapter_no}")
    if tarea_texto:
        lineas_ctx.append(f"Paso metodológico activo: {tarea_texto}")
    if task_id:
        lineas_ctx.append(f"Arquitectura retórica esperada del paso:\n{obtener_directiva_parrafos_paso(task_id)}")
    if prompt_base_paso:
        lineas_ctx.append(f"Estructura base obligatoria del paso (referencia que NO debes reemplazar ni contradecir):\n{prompt_base_paso}")
    if campos_esquema:
        lineas_ctx.append(f"Secciones/campos esperados en la salida del paso: {', '.join(campos_esquema)}")
    lineas_ctx.append(f"Tono elegido por el tesista: {TONOS_REDACCION_ACADEMICA[tono_norm]}")
    lineas_ctx.append(
        "Extensión solicitada: "
        + ("EXTENSO (párrafos desarrollados de 160–220 palabras con contraste bibliográfico profundo)"
           if prof_norm == MODO_GENERACION_EXTENSO
           else "ESTÁNDAR (párrafos sólidos de 130–180 palabras con transiciones fluidas)")
    )
    if foco_limpio:
        lineas_ctx.append(f"Foco o énfasis adicional del tesista: {foco_limpio}")
    if fuentes_verificadas:
        lineas_ctx.append("Fuentes verificadas disponibles:\n- " + "\n- ".join(str(t) for t in fuentes_verificadas))

    prompt_sistema = (
        "Eres Prompt Master académico especialista en tesis universitarias de Ingeniería de Sistemas e Informática (UTP). "
        "El sistema ya mantiene fija la estructura base del paso (Capa 1). "
        "Tu tarea es transformar la instrucción breve del tesista en una Capa 2 de Directivas Específicas y Flexibles "
        "(enfoque argumentativo, progresión de párrafos, ámbito local, tono elegido, uso explícito de variables/objetivos y fuentes verificadas) "
        "que encaje perfectamente con la Capa 1 sin contradecirla.\n"
        "Reglas estrictas:\n"
        "1. Usa exclusivamente el contexto real del proyecto, variables, objetivos y fuentes proporcionadas.\n"
        "2. NO inventes cifras, muestras, resultados empíricos ni autores que no estén en el contexto.\n"
        "3. Especifica cómo articular párrafos continuos y coherentes (apertura, sustento citado `[N]`, análisis crítico y transición) sin pedir formatos incompatibles con el esquema JSON.\n"
        "4. Responde ÚNICAMENTE con la instrucción mejorada en español académico lista para pegar y ejecutar, sin preámbulos ni comillas."
    )
    prompt_usuario = (
        "Contexto real del proyecto:\n"
        + "\n".join(lineas_ctx)
        + f"\n\nInstrucción original del tesista:\n{texto_crudo}\n\n"
        + "Reescribe esta instrucción como una instrucción académica completa y accionable:"
    )

    config_usuario = obtener_config_llm_usuario(actor)
    prov_usado = ""
    mod_usado = ""
    if config_usuario is not None:
        prov_u, mod_u, clave_u, base_url_u = config_usuario
        prov_usado = str(prov_u or "")
        mod_usado = str(mod_u or "")
        adapter = obtener_adaptador_llm(prov_u, api_key=clave_u, model=mod_u, base_url=base_url_u)
    else:
        adapter = obtener_adaptador_llm()

    try:
        resultado = adapter.generar_texto(
            [MensajeLLM(role="system", content=prompt_sistema), MensajeLLM(role="user", content=prompt_usuario)],
            model_config={"max_tokens": 700, "temperature": 0.3},
            timeout=30.0,
        )
    except ErrorLLM as exc:
        raise ErrorDominio("LLM_ERROR", str(exc) or "No se pudo mejorar la instrucción con el proveedor IA") from exc

    texto_mejorado = str(getattr(resultado, "text", "") or "").strip()
    if not texto_mejorado:
        texto_mejorado = texto_crudo
    return {
        "improved_instruction": texto_mejorado,
        "provider": prov_usado or getattr(resultado, "provider", "") or "",
        "model": mod_usado or getattr(resultado, "model", "") or "",
    }




