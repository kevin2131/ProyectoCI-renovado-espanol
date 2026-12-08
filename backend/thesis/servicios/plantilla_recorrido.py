"""Plantilla base y utilidades de grafo para recorridos configurables."""

import hashlib
import json
from collections import defaultdict, deque
from typing import Any

from django.db import transaction

from thesis.models import (
    Project,
    ProjectWorkflow,
    WorkflowDependency,
    WorkflowPrompt,
    WorkflowTask,
)
from thesis.catalogo_pasos import CATALOGO_PASOS


PASOS_PROTEGIDOS_PREDETERMINADOS: set[str] = {"P04", "P16", "P20", "P28"}
PILOT_LAST_ACTIVE_STEP = 29  # Cap. 1–6 (P01–P29) activos por defecto; P30–P32 (instrumentos/anexos) activables en /recorrido.

BASE_DEPENDENCIES: list[dict[str, Any]] = [
    {"source": "P02", "target": "P01", "field": "temas_propuestos", "reason": "Requiere temas candidatos para comparar"},
    {"source": "P03", "target": "P02", "field": "tema_ganador_titulo", "reason": "Requiere tema ganador"},
    {"source": "P04", "target": "P03", "field": "ods_principal_nombre", "reason": "Requiere tema alineado a ODS"},
    {"source": "P05", "target": "P04", "field": "titulo_oficial", "reason": "Requiere delimitación y título oficial"},
    {"source": "P06", "target": "P04", "field": "variables_confirmadas", "reason": "Problema debe mencionar variables confirmadas"},
    {"source": "P07", "target": "P06", "field": "pregunta_general", "reason": "Justificación parte del problema central"},
    {"source": "P08", "target": "P06", "field": "pregunta_general", "reason": "Aporte frente al problema planteado"},
    {"source": "P09", "target": "P04", "field": "variables_confirmadas", "reason": "Objetivo general debe mencionar variables confirmadas"},
    {"source": "P09", "target": "P06", "field": "preguntas_especificas", "reason": "Objetivos deben corresponder a preguntas"},
    {"source": "P10", "target": "P09", "field": "objetivos_especificos", "reason": "Preguntas específicas alineadas a objetivos"},
    {"source": "P11", "target": "P04", "field": "variables_confirmadas", "reason": "Hipótesis deben incluir variables de P04"},
    {"source": "P11", "target": "P09", "field": "objetivos_especificos", "reason": "Hipótesis específicas alineadas a objetivos"},
    {"source": "P12", "target": "P11", "field": "variable_independiente", "reason": "Operacionalización requiere variables de P11"},
    {"source": "P14", "target": "P04", "field": "titulo_oficial", "reason": "Inclusión y exclusión según delimitación del tema"},
    {"source": "P15", "target": "P14", "field": "criterios_inclusion", "reason": "Cribado PRISMA aplica criterios de inclusión"},
    {"source": "P16", "target": "P14", "field": "anio_inicio", "reason": "Filtro de años de P14"},
    {"source": "P17", "target": "P16", "field": "estudios", "reason": "Síntesis sobre matriz de literatura"},
    {"source": "P18", "target": "P17", "field": "ejes_tematicos", "reason": "Brecha identificada a partir de ejes temáticos"},
    {"source": "P19", "target": "P16", "field": "estudios", "reason": "Redacción de antecedentes sobre matriz P16"},
    {"source": "P20", "target": "P16", "field": "estudios", "reason": "Referencias sobre estudios de P16"},
    {"source": "P21", "target": "P12", "field": "matriz_operacionalizacion", "reason": "Teorías base según constructos"},
    {"source": "P22", "target": "P11", "field": "variable_independiente", "reason": "Los constructos deben corresponder a variables registradas en P11"},
    {"source": "P22", "target": "P12", "field": "matriz_operacionalizacion", "reason": "Definiciones según variables"},
    {"source": "P23", "target": "P12", "field": "matriz_operacionalizacion", "reason": "Modelo conceptual según variables"},
    {"source": "P24", "target": "P11", "field": "hipotesis_general", "reason": "Proposiciones sustentan hipótesis"},
    {"source": "P24", "target": "P23", "field": "descripcion_relaciones", "reason": "Proposiciones derivadas del modelo conceptual"},
    {"source": "P25", "target": "P11", "field": "tipo_investigacion", "reason": "Diseño metodológico según tipo y alcance"},
    {"source": "P26", "target": "P12", "field": "matriz_operacionalizacion", "reason": "Técnicas según dimensiones e indicadores"},
    {"source": "P27", "target": "P26", "field": "tecnicas_seleccionadas", "reason": "Validez sobre instrumentos previstos"},
    {"source": "P28", "target": "P04", "field": "unidad_analisis_confirmada", "reason": "Ética sobre población y participantes"},
    {"source": "P29", "target": "P25", "field": "enfoque", "reason": "Redacción metodológica integra diseño"},
    {"source": "P29", "target": "P28", "field": "principios_eticos_aplicados", "reason": "Redacción metodológica integra ética"},
    {"source": "P30", "target": "P12", "field": "matriz_operacionalizacion", "reason": "Ítems de cuestionario por dimensión de P12"},
    {"source": "P31", "target": "P12", "field": "matriz_operacionalizacion", "reason": "Guía de entrevista sobre variables de P12"},
    {"source": "P32", "target": "P30", "field": "banco_items", "reason": "Piloto calibra instrumento de P30"},
]


ALIASES_CAMPO_DEPENDENCIA_LEGADOS: dict[tuple[str, str], str] = {
    ("P17", "patrones_metodologicos"): "ejes_tematicos",
    ("P23", "modelo_conceptual"): "descripcion_relaciones",
    ("P26", "tecnicas"): "tecnicas_seleccionadas",
    ("P28", "consentimiento_informado"): "principios_eticos_aplicados",
}


def resolver_campo_requerido_dependencia(
    target_task_id: str,
    required_field: str,
    salida_destino: dict[str, Any],
) -> Any:
    """Resuelve un campo requerido por una dependencia soportando alias legados ya publicados."""
    candidatos = [required_field]
    alias = ALIASES_CAMPO_DEPENDENCIA_LEGADOS.get((target_task_id, required_field))
    if alias and alias not in candidatos:
        candidatos.append(alias)
    for ruta in candidatos:
        valor: Any = salida_destino
        for parte in ruta.split("."):
            if not isinstance(valor, dict) or parte not in valor:
                valor = None
                break
            valor = valor[parte]
        if valor not in (None, "", [], {}):
            return valor
    return None


def detect_recorrido_cycles(task_ids: list[str], dependencies: list[dict[str, Any]]) -> list[str]:
    """Detecta ciclos en el grafo dirigido de dependencias de tareas.
    
    Cada dependencia tiene:
      source: tarea dependiente (necesita al target)
      target: tarea prerrequisito (debe ejecutarse antes)
    Dirección del flujo de ejecución: target -> source
    """
    adj = defaultdict(list)
    for dependencia in dependencies:
        fuente = dependencia["source"]
        destino = dependencia["target"]
        if fuente in task_ids and destino in task_ids:
        # La tarea de destino debe ir después de la tarea de origen.
            adj[destino].append(fuente)

    estado = {t: 0 for t in task_ids}  # 0: UNVISITED, 1: VISITING, 2: VISITED
    ruta = []
    cycle = []

    def dfs(u: str) -> bool:
        estado[u] = 1
        ruta.append(u)
        for v in adj[u]:
            if estado[v] == 1:
                # Cycle found!
                idx = ruta.index(v)
                cycle.extend(ruta[idx:] + [v])
                return True
            elif estado[v] == 0:
                if dfs(v):
                    return True
        ruta.pop()
        estado[u] = 2
        return False

    for t in task_ids:
        if estado[t] == 0:
            if dfs(t):
                return cycle
    return []


def calcular_hash_recorrido(tasks_data: list[dict], deps_data: list[dict], prompts_data: dict[str, Any]) -> str:
    """Calcula un hash SHA-256 determinista del contenido del recorrido."""
    carga_util = {
        "tasks": sorted(tasks_data, key=lambda x: (x.get("order_index", 0), x.get("task_id", ""))),
        "dependencies": sorted(deps_data, key=lambda x: (x.get("source", ""), x.get("target", ""))),
        "prompts": {k: prompts_data[k] for k in sorted(prompts_data.keys())},
    }
    encoded = json.dumps(carga_util, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def recorrido_contenido_dump(workflow: ProjectWorkflow) -> tuple[list[dict], list[dict], dict[str, dict]]:
    """Serializa todos los campos mutables del recorrido para integridad y restauración."""
    tasks = list(workflow.tasks.select_related("prompt").order_by("task_id"))
    datos_tarea_serializados = [{
        "task_id": t.task_id, "legacy_step_code": t.legacy_step_code, "title": t.title,
        "description": t.description, "chapter_no": t.chapter_no, "order_index": t.order_index,
        "is_active": t.is_active, "is_optional": t.is_optional, "is_protected": t.is_protected,
        "contract_name": t.contract_name, "branch_condition": t.branch_condition,
        "output_schema": t.output_schema,
    } for t in tasks]
    prompts_serializados = {
        t.task_id: {
            "text": t.prompt.prompt_text, "version": t.prompt.prompt_version,
            "provenance": t.prompt.provenance, "parameters_schema": t.prompt.parameters_schema,
        }
        for t in tasks if hasattr(t, "prompt") and t.prompt
    }
    dependencias_serializadas = [{
        "source": d.source_task.task_id, "target": d.target_task.task_id,
        "type": d.dependency_type, "required_field": d.required_field,
        "blocking": d.is_blocking, "reason": d.reason,
    } for d in workflow.dependencies.select_related("source_task", "target_task").order_by(
        "source_task__task_id", "target_task__task_id"
    )]
    return datos_tarea_serializados, dependencias_serializadas, prompts_serializados


def initialize_proyecto_recorrido(
    project: Project,
    user: Any,
    base_template_version: str = "catalogo_p01_p32_piloto_p25_v1",
    status: str = ProjectWorkflow.Status.PUBLISHED,
) -> ProjectWorkflow:
    """Crea e inicializa la plantilla base de recorrido para un proyecto."""
    from mcp_server.prompts.templates import TEMPLATES_POR_PASO

    with transaction.atomic():
        # Obtener el número de la siguiente versión
        ultimo = ProjectWorkflow.objects.filter(project=project).order_by("-version_no").first()
        numero_version = (ultimo.version_no + 1) if ultimo else 1

        wf = ProjectWorkflow.objects.create(
            project=project,
            version_no=numero_version,
            status=status,
            base_template_version=base_template_version,
            change_summary="Recorrido piloto P01-P25; catálogo P01-P32 disponible",
            created_by=user,
        )

        registros_tarea = {}
        volcado_tareas = []
        prompts_serializados = {}

        for order, (codigo, info) in enumerate(CATALOGO_PASOS.items(), start=1):
            is_prot = codigo in PASOS_PROTEGIDOS_PREDETERMINADOS
            is_opt = codigo == "P15"  # PRISMA es opcional por defecto en plantilla base
            is_active = int(codigo[1:]) <= PILOT_LAST_ACTIVE_STEP
            t = WorkflowTask.objects.create(
                workflow=wf,
                task_id=codigo,
                legacy_step_code=codigo,
                title=info["nombre"],
                description=info["objetivo"],
                chapter_no=info["capitulo"],
                order_index=order,
                is_active=is_active,
                is_optional=is_opt,
                is_protected=is_prot,
                contract_name=f"{codigo}Output",
            )
            registros_tarea[codigo] = t
            volcado_tareas.append({
                "task_id": codigo,
                "order_index": order,
                "is_active": is_active,
                "is_optional": is_opt,
                "is_protected": is_prot,
            })

# Plantilla del prompt con la guía metodológica completa.
            template_info = TEMPLATES_POR_PASO.get(codigo, {})
            texto_prompt = construir_prompt_base_paso(codigo, info, template_info)
            WorkflowPrompt.objects.create(
                task=t,
                prompt_text=texto_prompt,
                prompt_version=1,
                provenance=WorkflowPrompt.Provenance.BASE_CATALOG,
                parameters_schema={"entradas_requeridas": info.get("entradas_requeridas", [])},
                created_by=user,
            )
            prompts_serializados[codigo] = {
                "text": texto_prompt, "version": 1,
                "provenance": WorkflowPrompt.Provenance.BASE_CATALOG,
                "parameters_schema": {"entradas_requeridas": info.get("entradas_requeridas", [])},
            }

        dependencias_serializadas = []
        for dep_info in BASE_DEPENDENCIES:
            s_code = dep_info["source"]
            t_code = dep_info["target"]
            if s_code in registros_tarea and t_code in registros_tarea:
                WorkflowDependency.objects.create(
                    workflow=wf,
                    source_task=registros_tarea[s_code],
                    target_task=registros_tarea[t_code],
                    dependency_type=WorkflowDependency.Type.DATA_REQUIRED,
                    required_field=dep_info.get("field", ""),
                    is_blocking=True,
                    reason=dep_info.get("reason", ""),
                )
                dependencias_serializadas.append({
                    "source": s_code, "target": t_code,
                    "type": WorkflowDependency.Type.DATA_REQUIRED,
                    "required_field": dep_info.get("field", ""),
                    "blocking": True, "reason": dep_info.get("reason", ""),
                })

        volcado_tareas, dependencias_serializadas, prompts_serializados = recorrido_contenido_dump(wf)
        wf.content_sha256 = calcular_hash_recorrido(volcado_tareas, dependencias_serializadas, prompts_serializados)
        wf.save(update_fields=["content_sha256", "updated_at"])

        return wf


def construir_prompt_base_paso(
    codigo: str,
    info: dict[str, Any],
    template_info: dict[str, Any] | None = None,
) -> str:
    """Compone el prompt metodológico completo del catálogo para un paso."""
    tpl = template_info or {}
    nombre_paso = info.get("nombre", codigo)
    partes = [
        str(tpl.get("titulo") or f"{codigo}: {nombre_paso}"),
    ]
    descripcion = str(tpl.get("descripcion") or info.get("objetivo") or "").strip()
    if descripcion:
        partes.append(f"Objetivo: {descripcion}")
    instrucciones_base = str(tpl.get("instrucciones_base") or "").strip()
    if instrucciones_base:
        partes.append(instrucciones_base)
    guia = str(tpl.get("guia_metodologica") or "").strip()
    if guia:
        partes.append(f"Guía metodológica obligatoria:\n{guia}")
    partes.append(
        "Criterios de rigor y extensión académica:\n"
        "- Desarrolla prosa académica formal, profunda y extensa acorde a una tesis universitaria; evita respuestas telegráficas o párrafos mínimos de relleno.\n"
        "- Cuando existan fuentes verificadas y extractos con página física en el contexto, fundamenta las afirmaciones citando explícitamente autor, año, identificador o página física observada ([N] / (Autor, Año, p. X)).\n"
        "- No inventes autores, DOI, porcentajes, tamaños de muestra ni páginas que no consten en las fuentes verificadas del proyecto."
    )
    return "\n\n".join(partes)


def sincronizar_prompts_catalogo_proyecto(
    workflow: ProjectWorkflow,
    *,
    forzar_catalogo_base: bool = False,
) -> int:
    """Hidrata prompts de plantilla base v1 sin tocar los editados por el usuario."""
    from mcp_server.prompts.templates import TEMPLATES_POR_PASO

    actualizados = 0
    with transaction.atomic():
        for tarea in workflow.tasks.select_related("prompt").all():
            codigo = tarea.legacy_step_code or tarea.task_id
            if codigo not in CATALOGO_PASOS:
                continue
            prompt_obj = getattr(tarea, "prompt", None)
            if prompt_obj is None:
                continue
            if (
                prompt_obj.provenance == WorkflowPrompt.Provenance.BASE_CATALOG
                and prompt_obj.prompt_version == 1
            ):
                nuevo_texto = construir_prompt_base_paso(
                    codigo,
                    CATALOGO_PASOS[codigo],
                    TEMPLATES_POR_PASO.get(codigo, {}),
                )
                es_placeholder = prompt_obj.prompt_text.startswith("Instrucciones metodológicas para ")
                if es_placeholder or (forzar_catalogo_base and prompt_obj.prompt_text != nuevo_texto):
                    prompt_obj.prompt_text = nuevo_texto
                    prompt_obj.save(update_fields=["prompt_text"])
                    actualizados += 1
        if actualizados:
            volcado_tareas, dependencias_serializadas, prompts_serializados = recorrido_contenido_dump(workflow)
            workflow.content_sha256 = calcular_hash_recorrido(
                volcado_tareas, dependencias_serializadas, prompts_serializados,
            )
            workflow.save(update_fields=["content_sha256", "updated_at"])
    return actualizados
