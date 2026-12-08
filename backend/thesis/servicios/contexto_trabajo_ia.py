"""Construcción y verificación del contexto congelado de trabajos de IA."""
import hashlib
import json
from typing import Any
from pgvector.django import CosineDistance
from thesis.integraciones.incrustaciones import NOMBRE_MODELO_INCRUSTACION, incrustar_textos
from thesis.models import (
    AIGenerationJob,
    EvidenceLink,
    ExtractoFuente,
    ProjectWorkflow,
    ResearchProfile,
    SourceDocument,
    SourcePassage,
    StepProgress,
    WorkflowTaskExecution,
)
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.contratos_pasos import CONTRACTS
from thesis.servicios.plantilla_recorrido import calcular_hash_recorrido, recorrido_contenido_dump


def _resolver_referencias_contexto_secuencial(project, context_refs):
    """Conserva la precedencia de errores para referencias que no admiten lote."""
    resolved_refs = []
    for ref in context_refs:
        if not isinstance(ref, dict) or set(ref) - {"kind", "id"}:
            raise ErrorDominio("VALIDATION_ERROR", "Cada context_ref debe contener únicamente kind e id")
        if ref.get("kind") != "source_excerpt" or not ref.get("id"):
            raise ErrorDominio("VALIDATION_ERROR", "Tipo de context_ref no admitido; se requiere source_excerpt")
        extracto = ExtractoFuente.objects.filter(source__project=project, pk=ref["id"]).first()
        if not extracto:
            raise ErrorDominio("NOT_FOUND", f"Extracto de evidencia '{ref['id']}' no encontrado en el proyecto")
        resolved_refs.append({
            "kind": "source_excerpt",
            "id": str(extracto.id),
            "page_no": extracto.page_no,
            "text": extracto.text,
            "text_sha256": extracto.text_sha256,
        })
    return resolved_refs


def _construir_contexto_instantanea(project, profile, workflow, task, context_refs):
    """Reconstruye el contexto actual desde registros autorizados del proyecto."""
    instantanea: dict[str, Any] = {
        "approach": profile.approach,
        "ods_code": profile.ods_code,
        "unit_of_analysis": profile.unit_of_analysis,
        "place": profile.place,
        "period_text": profile.period_text,
        "problem_statement": profile.problem_statement,
        "dependency_outputs": {},
    }
    dependencias = list(task.prerequisite_dependencies.all().select_related("target_task"))
    tareas_personalizadas = {
        dependencia.target_task_id
        for dependencia in dependencias
        if dependencia.target_task.task_id.startswith("USR_")
    }
    codigos_paso = {
        dependencia.target_task.task_id
        for dependencia in dependencias
        if not dependencia.target_task.task_id.startswith("USR_")
    }

    ejecuciones_por_tarea = {}
    if tareas_personalizadas:
        ejecuciones = WorkflowTaskExecution.objects.filter(
            task_id__in=tareas_personalizadas, workflow=workflow,
        ).order_by("task_id", "-revision_no")
        for ejecucion in ejecuciones:
            ejecuciones_por_tarea.setdefault(ejecucion.task_id, ejecucion)

    progresos_por_codigo = {}
    if codigos_paso:
        progresos = StepProgress.objects.filter(
            project=project, step_code__in=codigos_paso,
            workflow=workflow, workflow_version_no=workflow.version_no,
        ).values_list("step_code", "output_json")
        progresos_por_codigo = dict(progresos)

    for dependencia in dependencias:
        destino = dependencia.target_task
        if destino.task_id.startswith("USR_"):
            ejecucion = ejecuciones_por_tarea.get(dependencia.target_task_id)
            if ejecucion:
                instantanea["dependency_outputs"][destino.task_id] = ejecucion.output_json
        else:
            salida = progresos_por_codigo.get(destino.task_id)
            if salida:
                instantanea["dependency_outputs"][destino.task_id] = salida

    refs = list(context_refs or [])
    identificadores = []
    for ref in refs:
        if not isinstance(ref, dict) or set(ref) - {"kind", "id"}:
            resolved_refs = _resolver_referencias_contexto_secuencial(project, refs)
            instantanea["context_refs"] = resolved_refs
            return instantanea
        if ref.get("kind") != "source_excerpt" or not ref.get("id"):
            resolved_refs = _resolver_referencias_contexto_secuencial(project, refs)
            instantanea["context_refs"] = resolved_refs
            return instantanea
        try:
            identificadores.append(ExtractoFuente._meta.pk.to_python(ref["id"]))
        except Exception:
            # La ruta anterior conserva tipo y precedencia de errores de clave primaria inválida.
            resolved_refs = _resolver_referencias_contexto_secuencial(project, refs)
            instantanea["context_refs"] = resolved_refs
            return instantanea

    extractos_por_id = (
        ExtractoFuente.objects.filter(
            source__project=project, pk__in=identificadores,
        ).in_bulk()
        if identificadores else {}
    )
    resolved_refs = []
    for ref, identificador in zip(refs, identificadores):
        extracto = extractos_por_id.get(identificador)
        if not extracto:
            raise ErrorDominio("NOT_FOUND", f"Extracto de evidencia '{ref['id']}' no encontrado en el proyecto")
        resolved_refs.append({
            "kind": "source_excerpt",
            "id": str(extracto.id),
            "page_no": extracto.page_no,
            "text": extracto.text,
            "text_sha256": extracto.text_sha256,
        })
    instantanea["context_refs"] = resolved_refs
    return instantanea

def _contexto_trabajo_es_actual(job: AIGenerationJob, profile: ResearchProfile) -> bool:
    """Comprueba que perfil, workflow, prompt, esquema y referencias aún coinciden."""
    if job.state_version_at_request is None or profile.lock_version != job.state_version_at_request:
        return False
    recorrido_activo = profile.active_workflow
    if recorrido_activo is None:
        recorrido_activo = (
            ProjectWorkflow.objects.filter(project=profile.project, status=ProjectWorkflow.Status.PUBLISHED)
            .order_by("-version_no")
            .first()
        )
    if not recorrido_activo or recorrido_activo.pk != job.workflow_id:
        return False
    volcado_tareas, dependencias_serializadas, prompts_serializados = recorrido_contenido_dump(job.workflow)
    if not job.workflow.content_sha256 or calcular_hash_recorrido(volcado_tareas, dependencias_serializadas, prompts_serializados) != job.workflow.content_sha256:
        return False
    prompt = getattr(job.task, "prompt", None)
    if (prompt.prompt_text if prompt else "") != job.prompt_text_used:
        return False
    if (prompt.prompt_version if prompt else 1) != job.prompt_version_used:
        return False
    esquema_actual = CONTRACTS[job.workflow_task_id].model_json_schema() if job.workflow_task_id in CONTRACTS else job.task.output_schema
    if esquema_actual != job.output_schema_used:
        return False
    refs = [
        {"kind": ref.get("kind"), "id": ref.get("id")}
        for ref in job.context_snapshot.get("context_refs", [])
    ]
    try:
        instantanea_actual = _construir_contexto_instantanea(job.project, profile, job.workflow, job.task, refs)
    except ErrorDominio:
        return False
    hash_actual = hashlib.sha256(
        json.dumps(instantanea_actual, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return hash_actual == job.context_sha256


def _metadatos_fuente(fuente: SourceDocument) -> dict[str, Any]:
    """Combina ficha confirmada Capa 3 (si existe) con metadatos base del documento fuente."""
    detalles = fuente.extraction_details_json or {}
    ficha = detalles.get("confirmed_bibliography") if isinstance(detalles, dict) else None
    confirmada = isinstance(ficha, dict) and bool(ficha.get("confirmed"))
    titulo = (
        (ficha.get("title") if confirmada else None)
        or fuente.title
        or fuente.original_filename
        or str(fuente.id)
    )
    autores_raw = (ficha.get("authors") if confirmada else None) or fuente.authors_json or []
    autores = [str(a).strip() for a in autores_raw if str(a).strip()]
    anio = (ficha.get("publication_year") if confirmada else None) or fuente.publication_year
    doi = (ficha.get("doi") if confirmada else None) or fuente.doi or ""
    revista = (ficha.get("publication_venue") if confirmada else None) or fuente.publication_venue or ""
    return {
        "source_id": str(fuente.id),
        "titulo": str(titulo).strip(),
        "autores": autores,
        "anio": anio,
        "doi": str(doi).strip(),
        "revista": str(revista).strip(),
        "capa3_confirmada": confirmada,
        "paginas_totales": fuente.page_count,
    }


def _construir_consulta_semantica_trabajo(
    job: AIGenerationJob,
    consulta_personalizada: str | None = None,
) -> str:
    """Arma consulta semántica breve desde subtítulo/instrucción personalizada, tarea y perfil."""
    partes: list[str] = []
    if consulta_personalizada and consulta_personalizada.strip():
        partes.append(consulta_personalizada.strip())
    else:
        titulo_tarea = str(getattr(job.task, "title", "") or "").strip()
        if titulo_tarea:
            partes.append(f"{job.workflow_task_id} {titulo_tarea}")
        elif job.workflow_task_id:
            partes.append(str(job.workflow_task_id))

        if isinstance(job.input_data, dict):
            for clave in ("user_instruction", "instrucciones", "enfoque", "tema", "pregunta"):
                valor = str(job.input_data.get(clave) or "").strip()
                if valor:
                    partes.append(valor)

    perfil = ResearchProfile.objects.filter(project=job.project).first()
    if job.project.title and job.project.title.strip() != "Título por definir":
        partes.append(job.project.title.strip())
    if perfil and perfil.problem_statement:
        partes.append(perfil.problem_statement.strip())
    return " | ".join(p for p in partes if p)[:450]


def _pasajes_rag_por_fuente(
    job: AIGenerationJob,
    fuentes: list[SourceDocument],
    *,
    consulta_personalizada: str | None = None,
    max_pasajes_por_fuente: int = 5,
) -> dict[Any, list[SourcePassage]]:
    """Recupera hasta N pasajes semánticos por fuente priorizando páginas interiores (>3) en textos largos."""
    if not fuentes:
        return {}
    if not SourcePassage.objects.filter(
        embedding_model=NOMBRE_MODELO_INCRUSTACION,
        excerpt__source__in=fuentes,
    ).exists():
        return {}
    consulta = _construir_consulta_semantica_trabajo(job, consulta_personalizada=consulta_personalizada)
    if not consulta:
        return {}
    try:
        vector = incrustar_textos([consulta])[0]
    except Exception:
        return {}

    limite_pasajes = max(1, int(max_pasajes_por_fuente))
    globales = list(
        SourcePassage.objects.filter(
            embedding_model=NOMBRE_MODELO_INCRUSTACION,
            excerpt__source__in=fuentes,
        )
        .select_related("excerpt")
        .annotate(distance=CosineDistance("embedding", vector))
        .order_by("distance", "pk")[:max(32, len(fuentes) * limite_pasajes * 2)]
    )

    por_fuente_global: dict[Any, list[SourcePassage]] = {}
    for pasaje in globales:
        if pasaje.excerpt_id:
            por_fuente_global.setdefault(pasaje.excerpt.source_id, []).append(pasaje)

    seleccionados: dict[Any, list[SourcePassage]] = {}
    for fuente in fuentes:
        preferir_interior = (fuente.page_count or 0) > 10
        candidatos = list(por_fuente_global.get(fuente.id, []))
        interiores = [p for p in candidatos if p.excerpt.page_no > 3]
        if preferir_interior and len({p.excerpt.page_no for p in interiores}) < limite_pasajes:
            extra_int = list(
                SourcePassage.objects.filter(
                    embedding_model=NOMBRE_MODELO_INCRUSTACION,
                    excerpt__source=fuente,
                    excerpt__page_no__gt=3,
                )
                .select_related("excerpt")
                .annotate(distance=CosineDistance("embedding", vector))
                .order_by("distance", "pk")[:max(12, limite_pasajes * 2)]
            )
            ids_extra = {p.id for p in extra_int}
            interiores = extra_int + [p for p in interiores if p.id not in ids_extra]

        if not interiores and not candidatos:
            candidatos = list(
                SourcePassage.objects.filter(
                    embedding_model=NOMBRE_MODELO_INCRUSTACION,
                    excerpt__source=fuente,
                )
                .select_related("excerpt")
                .annotate(distance=CosineDistance("embedding", vector))
                .order_by("distance", "pk")[:max(6, limite_pasajes)]
            )

        pool_principal = interiores if (preferir_interior and interiores) else candidatos
        elegidos: list[SourcePassage] = []
        paginas_vistas: set[int] = set()
        ids_elegidos: set[Any] = set()

        for pasaje in pool_principal:
            pag = pasaje.excerpt.page_no
            if pag in paginas_vistas:
                continue
            elegidos.append(pasaje)
            paginas_vistas.add(pag)
            ids_elegidos.add(pasaje.id)
            if len(elegidos) >= limite_pasajes:
                break

        if len(elegidos) < limite_pasajes:
            for pasaje in pool_principal:
                if pasaje.id in ids_elegidos:
                    continue
                elegidos.append(pasaje)
                ids_elegidos.add(pasaje.id)
                if len(elegidos) >= limite_pasajes:
                    break

        if elegidos:
            seleccionados[fuente.id] = elegidos
    return seleccionados


def resolver_fuentes_ordenadas_trabajo(job: AIGenerationJob) -> list[SourceDocument]:
    """Resuelve el catálogo ordenado [1]..[K] compartido entre el prompt IA y la extracción de citas."""
    refs = job.context_snapshot.get("context_refs", []) if isinstance(job.context_snapshot, dict) else []
    ids_extractos_ctx = [int(r["id"]) for r in refs if isinstance(r, dict) and str(r.get("id", "")).isdigit()]
    extractos_ctx = {
        e.id: e
        for e in ExtractoFuente.objects.filter(source__project=job.project, pk__in=ids_extractos_ctx).select_related("source")
    } if ids_extractos_ctx else {}

    ids_preferidos = []
    if isinstance(job.input_data, dict) and isinstance(job.input_data.get("source_ids"), list):
        ids_preferidos = [str(s) for s in job.input_data["source_ids"] if s]

    fuentes_qs = SourceDocument.objects.filter(
        project=job.project,
        verification_status=SourceDocument.Status.TEXT_CHECKED,
    ).order_by("-created_at")
    fuentes = list(fuentes_qs[:12])
    if ids_preferidos:
        prioritarias = [f for f in fuentes if str(f.id) in set(ids_preferidos)]
        restantes = [f for f in fuentes if str(f.id) not in set(ids_preferidos)]
        fuentes = (prioritarias + restantes)[:10]

    for ext in extractos_ctx.values():
        if all(f.id != ext.source_id for f in fuentes):
            fuentes.append(ext.source)
    return fuentes


def construir_evidencia_fuentes_prompt(
    job: AIGenerationJob,
    *,
    consulta_personalizada: str | None = None,
    max_pasajes_por_fuente: int = 5,
    max_chars_pasaje: int = 850,
) -> str:
    """Construye catálogo verificado de fuentes, fichas Capa 3, pasajes RAG/extractos y vínculos C4 para el LLM."""
    refs = job.context_snapshot.get("context_refs", []) if isinstance(job.context_snapshot, dict) else []
    ids_extractos_ctx = [int(r["id"]) for r in refs if isinstance(r, dict) and str(r.get("id", "")).isdigit()]
    extractos_ctx = {
        e.id: e
        for e in ExtractoFuente.objects.filter(source__project=job.project, pk__in=ids_extractos_ctx).select_related("source")
    } if ids_extractos_ctx else {}

    fuentes = resolver_fuentes_ordenadas_trabajo(job)

    if not fuentes and not refs:
        return "No hay fuentes documentales verificadas registradas aún en este proyecto."

    lineas: list[str] = [
        "Catálogo de fuentes documentales del proyecto (usa únicamente estas fuentes y páginas físicas al citar):",
        "Nota de lectura crítica: distingue estrictamente portada, actas de jurado/calificación y declaratorias de originalidad (páginas preliminares) de la metodología, muestra y resultados empíricos del cuerpo interior de cada estudio.",
    ]
    limite_pasajes = max(1, int(max_pasajes_por_fuente))
    pasajes_rag = _pasajes_rag_por_fuente(
        job,
        fuentes,
        consulta_personalizada=consulta_personalizada,
        max_pasajes_por_fuente=limite_pasajes,
    )
    extractos_por_fuente: dict[Any, list[ExtractoFuente]] = {}
    if fuentes:
        for ext in ExtractoFuente.objects.filter(
            source__in=fuentes,
        ).order_by("source_id", "page_no", "chunk_no"):
            lista = extractos_por_fuente.setdefault(ext.source_id, [])
            if len(lista) < 3:
                lista.append(ext)

    for idx, fuente in enumerate(fuentes, start=1):
        meta = _metadatos_fuente(fuente)
        autores_txt = ", ".join(meta["autores"]) if meta["autores"] else "Autor no especificado en metadatos"
        anio_txt = str(meta["anio"]) if meta["anio"] else "s. f."
        doi_txt = f" | DOI: {meta['doi']}" if meta["doi"] else ""
        revista_txt = f" | {meta['revista']}" if meta["revista"] else ""
        capa3_txt = " [Ficha Capa 3 confirmada]" if meta["capa3_confirmada"] else ""
        pags_txt = f" | {meta['paginas_totales']} págs. físicas" if meta["paginas_totales"] else ""
        lineas.append(
            f"[{idx}] {autores_txt} ({anio_txt}). \"{meta['titulo']}\"{revista_txt}{doi_txt}{pags_txt}{capa3_txt} (source_id={meta['source_id']})"
        )
        muestras_rag = pasajes_rag.get(fuente.id, [])
        refs_fuente = [
            extractos_ctx[eid]
            for eid in ids_extractos_ctx
            if eid in extractos_ctx and extractos_ctx[eid].source_id == fuente.id
        ]
        if muestras_rag:
            paginas_cubiertas: set[int] = set()
            for pas in muestras_rag[:limite_pasajes]:
                fragmento = " ".join(pas.text.split())[:max_chars_pasaje]
                lineas.append(
                    f"    - Extracto Semántico RAG (excerpt_id={pas.excerpt_id}, página física {pas.excerpt.page_no}): «{fragmento}»"
                )
                paginas_cubiertas.add(pas.excerpt.page_no)
            extra_bib = next((e for e in refs_fuente if e.page_no not in paginas_cubiertas), None)
            if extra_bib is None and len(muestras_rag) < limite_pasajes:
                extra_bib = next(
                    (e for e in extractos_por_fuente.get(fuente.id, []) if e.page_no == 1 and e.page_no not in paginas_cubiertas),
                    None,
                )
            if extra_bib is not None:
                fragmento_bib = " ".join(extra_bib.text.split())[:500]
                lineas.append(
                    f"    - Referencia Bibliográfica Inicial (excerpt_id={extra_bib.id}, página física {extra_bib.page_no}): «{fragmento_bib}»"
                )
        else:
            muestras = refs_fuente or extractos_por_fuente.get(fuente.id, [])
            for ext in muestras[:3]:
                fragmento = " ".join(ext.text.split())[:max_chars_pasaje]
                lineas.append(
                    f"    - Extracto Verificado (excerpt_id={ext.id}, página física {ext.page_no}): «{fragmento}»"
                )

    vinculos = list(
        EvidenceLink.objects.filter(project=job.project)
        .exclude(status=EvidenceLink.Status.REJECTED)
        .select_related("excerpt__source")
        .order_by("-created_at")[:12]
    )
    if vinculos:
        lineas.append("\nVínculos de evidencia C4 registrados:")
        for v in vinculos:
            meta_v = _metadatos_fuente(v.excerpt.source)
            lineas.append(
                f"  * Afirmación: «{v.claim_text}» | Respaldo en \"{meta_v['titulo']}\" (pág. física {v.excerpt.page_no}, excerpt_id={v.excerpt_id}, estado={v.status}): «{' '.join(v.matched_text.split())[:320]}»"
            )

    return "\n".join(lineas)
