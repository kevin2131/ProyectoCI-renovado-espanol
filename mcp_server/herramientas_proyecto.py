"""Adaptadores MCP: sus reglas viven en thesis.servicios."""

import functools
import inspect
from typing import Any
from uuid import UUID

from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.puente_django import actor_actual, configurar_django
from mcp_server.puente_http import invocar_herramienta_http, usar_modo_http


class _ProxyAppHTTP:
    """Intercepta herramientas registradas cuando el servidor MCP opera en modo HTTP remoto."""

    def __init__(self, app_real):
        self._app_real = app_real

    def tool(self, *t_args, **t_kwargs):
        decorador_real = self._app_real.tool(*t_args, **t_kwargs)

        def envoltorio(fn):
            firma = inspect.signature(fn)

            @functools.wraps(fn)
            def ejecutada(*args, **kwargs):
                if usar_modo_http():
                    vinculados = firma.bind(*args, **kwargs)
                    vinculados.apply_defaults()
                    return invocar_herramienta_http(fn.__name__, dict(vinculados.arguments))
                return fn(*args, **kwargs)

            return decorador_real(ejecutada)

        return envoltorio


def _invocar(operation, *args, **kwargs):
    from django.db import connections
    from thesis.servicios.errores import ErrorDominio

    try:
        return operation(actor_actual(), *args, **kwargs)
    except ErrorDominio as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc
    finally:
        connections.close_all()


def _uuid_proyecto(project_id: str) -> UUID:
    try:
        return UUID(project_id)
    except ValueError as exc:
        raise ToolError("VALIDATION_ERROR: project_id debe ser UUID") from exc


def _uuid_valor(valor: str, nombre: str) -> UUID:
    try:
        return UUID(valor)
    except ValueError as exc:
        raise ToolError(f"VALIDATION_ERROR: {nombre} debe ser UUID") from exc


def _entero_positivo(valor: int | str, nombre: str) -> int:
    if isinstance(valor, bool):
        raise ToolError(f"VALIDATION_ERROR: {nombre} debe ser entero positivo")
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto.isdigit():
            raise ToolError(f"VALIDATION_ERROR: {nombre} debe ser entero positivo")
        numero = int(texto)
    elif isinstance(valor, int):
        numero = valor
    else:
        raise ToolError(f"VALIDATION_ERROR: {nombre} debe ser entero positivo")
    if numero <= 0:
        raise ToolError(f"VALIDATION_ERROR: {nombre} debe ser entero positivo")
    return numero


def registrar_herramientas_proyecto(app) -> None:
    app = _ProxyAppHTTP(app)
    configurar_django()
    from thesis.models import DocumentJob
    from thesis.servicios.trabajos_documentales import (
        ejecutar_bibliografia_bajo_demanda,
        encolar_documento_trabajo,
        obtener_documento_trabajo,
    )
    from thesis.servicios.descubrimiento import busqueda_semantic_scholar
    from thesis.servicios.descubrimiento_peru import busqueda_peru_antecedents
    from thesis.servicios.evidencia import localizar_cita
    from thesis.servicios.vinculos_evidencia import (
        crear_evidencia_vinculo, crear_evidencia_vinculo_desde_pasaje,
        listar_evidencia_vinculos, revisar_evidencia_vinculo,
    )
    from thesis.servicios.exploracion import explorar_idea
    from thesis.servicios.grobid import obtener_fuente_grobid
    from thesis.servicios.manuscritos import listar_manuscrito_citas, listar_manuscritos, leer_manuscrito_seccion
    from thesis.servicios.proyectos import crear_proyecto as crear_proyecto_servicio, obtener_estado_proyecto, registrar_idea as registrar_idea_servicio
    from thesis.servicios.revisiones import agregar_comentario, asignar_asesor as asignar_asesor_servicio, decidir_capitulo as decidir_capitulo_servicio, listar_comentarios, resolver_comentario
    from thesis.servicios.busqueda import buscar_pasajes_fuente
    from thesis.servicios.fuentes import encolar_openalex_fuente, listar_extractos, listar_fuentes as listar_fuentes_servicio
    from thesis.servicios.bibliografia import (
        cotejar_revision_bibliografica,
        crear_revision_bibliografia,
        crear_decision_cotejo_bibliografico,
        listar_cotejos_bibliografia,
        listar_revisiones_bibliografia,
        obtener_fuente_bibliografia,
    )
    from thesis.servicios.pasos import obtener_capitulo, guardar_paso as guardar_paso_servicio, enviar_capitulo

    @app.tool()
    def crear_proyecto(name: str, title: str | None = None) -> dict[str, Any]:
        """Crea un proyecto para el usuario autenticado del cliente MCP."""
        def operation(actor):
            proyecto = crear_proyecto_servicio(actor, name, title)
            return obtener_estado_proyecto(actor, proyecto.id)

        return _invocar(operation)

    @app.tool()
    def obtener_estado(project_id: str) -> dict[str, Any]:
        """Consulta el estado de un proyecto al que pertenece el usuario."""
        return _invocar(obtener_estado_proyecto, _uuid_proyecto(project_id))

    @app.tool()
    def registrar_idea(project_id: str, description: str, expected_version: int) -> dict[str, Any]:
        """Guarda una idea provisional confirmada por el tesista, con control de versión."""
        return _invocar(registrar_idea_servicio, _uuid_proyecto(project_id), description, expected_version)

    @app.tool()
    def explorar_idea(project_id: str) -> dict[str, Any]:
        """Busca literatura sobre la idea guardada; devuelve solo metadatos, no resultados demostrados."""
        return _invocar(explorar_idea, _uuid_proyecto(project_id))

    @app.tool()
    def buscar_semantic_scholar(project_id: str, query: str, limit: int = 5) -> dict[str, Any]:
        """Busca metadatos en Semantic Scholar; no inspecciona ni verifica el texto completo."""
        return _invocar(busqueda_semantic_scholar, _uuid_proyecto(project_id), query, limit)

    @app.tool()
    def buscar_antecedentes_peru(
        project_id: str,
        query: str,
        scope_filter: str = "todos",
        include_articles: bool = True,
        limit: int = 5,
    ) -> dict[str, Any]:
        """Busca tesis en ALICIA y artículos con filiación peruana; no acredita revisión por pares ni inspección del PDF."""
        return _invocar(
            busqueda_peru_antecedents,
            _uuid_proyecto(project_id),
            query,
            scope_filter=scope_filter,
            include_articles=include_articles,
            limit=limit,
        )

    @app.tool()
    def incorporar_fuente_openalex(project_id: str, openalex_id: str) -> dict[str, Any]:
        """Consulta un ID OpenAlex y encola la descarga y extracción del PDF abierto, si existe."""
        return _invocar(encolar_openalex_fuente, _uuid_proyecto(project_id), openalex_id)

    @app.tool()
    def listar_fuentes(project_id: str) -> list[dict[str, Any]]:
        """Lista fichas y nivel real de inspección de las fuentes de un proyecto."""
        return _invocar(listar_fuentes_servicio, _uuid_proyecto(project_id))

    @app.tool()
    def consultar_extractos(project_id: str, source_id: str, page_no: int | None = None, limit: int = 20) -> dict[str, Any]:
        """Devuelve texto extraído y hash con número de página física; no valida afirmaciones científicas."""
        return _invocar(listar_extractos, _uuid_proyecto(project_id), _uuid_proyecto(source_id), page_no=page_no, limit=limit)

    @app.tool()
    def analizar_bibliografia_fuente(project_id: str, source_id: str) -> dict[str, Any]:
        """Ejecuta análisis bibliográfico local bajo demanda (Capa 1) y devuelve el trabajo y análisis resultante."""
        def ejecutar(actor, proyecto_uuid, fuente_uuid):
            trabajo_encolado = encolar_documento_trabajo(
                actor, proyecto_uuid, fuente_uuid, DocumentJob.Kind.BIBLIOGRAPHY,
            )
            trabajo = ejecutar_bibliografia_bajo_demanda(
                actor, proyecto_uuid, trabajo_encolado["job_id"],
            )
            analisis = None
            if trabajo.get("status") == DocumentJob.Status.SUCCEEDED:
                analisis = obtener_fuente_bibliografia(actor, proyecto_uuid, fuente_uuid)
            return {"job": trabajo, "analysis": analisis}

        return _invocar(ejecutar, _uuid_proyecto(project_id), _uuid_proyecto(source_id))

    @app.tool()
    def consultar_bibliografia_fuente(
        project_id: str, source_id: str, offset: int = 0, limit: int = 20,
    ) -> dict[str, Any]:
        """Consulta las referencias extraídas localmente (Capa 1) de una fuente del proyecto."""
        return _invocar(
            obtener_fuente_bibliografia,
            _uuid_proyecto(project_id),
            _uuid_proyecto(source_id),
            offset=offset,
            limit=limit,
        )

    @app.tool()
    def listar_revisiones_referencia_bibliografica(
        project_id: str, source_id: str, input_sha256: str, output_sha256: str,
        offset: int = 0, limit: int = 50,
    ) -> dict[str, Any]:
        """Lista selecciones/correcciones humanas de un análisis autorizado; no valida la referencia científicamente."""
        return _invocar(
            listar_revisiones_bibliografia,
            _uuid_proyecto(project_id),
            _uuid_proyecto(source_id),
            input_sha256=input_sha256,
            output_sha256=output_sha256,
            offset=offset,
            limit=limit,
        )

    @app.tool()
    def guardar_revision_referencia_bibliografica(
        project_id: str, source_id: str, input_sha256: str, output_sha256: str,
        reviewed_text: str, idempotency_key: str, reference_id: str | None = None,
        excerpt_id: int | None = None, excerpt_sha256: str | None = None,
        start_char: int | None = None, end_char: int | None = None,
    ) -> dict[str, Any]:
        """Guarda una selección/corrección del tesista con procedencia; mantiene nivel HUMAN_TEXT_REVIEW_UNVERIFIED."""
        return _invocar(
            crear_revision_bibliografia,
            _uuid_proyecto(project_id),
            _uuid_proyecto(source_id),
            input_sha256=input_sha256,
            output_sha256=output_sha256,
            reference_id=reference_id,
            excerpt_id=excerpt_id,
            excerpt_sha256=excerpt_sha256,
            start_char=start_char,
            end_char=end_char,
            reviewed_text=reviewed_text,
            idempotency_key=_uuid_valor(idempotency_key, "idempotency_key"),
        )

    @app.tool()
    def cotejar_revision_referencia_bibliografica(
        project_id: str, source_id: str, review_id: int | str, idempotency_key: str,
    ) -> dict[str, Any]:
        """Solo tras una petición explícita del tesista, consulta Crossref/DataCite con una revisión seleccionada; no envía el PDF ni verifica la fuente."""
        return _invocar(
            cotejar_revision_bibliografica,
            _uuid_proyecto(project_id),
            _uuid_proyecto(source_id),
            _entero_positivo(review_id, "review_id"),
            idempotency_key=_uuid_valor(idempotency_key, "idempotency_key"),
        )

    @app.tool()
    def listar_cotejos_referencia_bibliografica(
        project_id: str, source_id: str, input_sha256: str, output_sha256: str,
        offset: int = 0, limit: int = 50,
    ) -> dict[str, Any]:
        """Lista resultados Crossref no verificados y decisiones humanas de este análisis de fuente."""
        return _invocar(
            listar_cotejos_bibliografia,
            _uuid_proyecto(project_id), _uuid_proyecto(source_id),
            input_sha256=input_sha256, output_sha256=output_sha256,
            offset=offset, limit=limit,
        )

    @app.tool()
    def decidir_cotejo_referencia_bibliografica(
        project_id: str, source_id: str, lookup_id: str, decision: str,
        idempotency_key: str, candidate_id: str | None = None,
        corrected_metadata: dict[str, Any] | None = None, note: str = "",
    ) -> dict[str, Any]:
        """Registra una decisión explícita del tesista sobre un cotejo; los cambios no alteran la ficha canónica ni verifican la fuente."""
        return _invocar(
            crear_decision_cotejo_bibliografico,
            _uuid_proyecto(project_id), _uuid_proyecto(source_id), _uuid_proyecto(lookup_id),
            decision=decision, candidate_id=candidate_id,
            corrected_metadata=corrected_metadata, note=note,
            idempotency_key=_uuid_valor(idempotency_key, "idempotency_key"),
        )

    @app.tool()
    def procesar_ocr(project_id: str, source_id: str) -> dict[str, Any]:
        """Encola OCR de un PDF escaneado; consulta el resultado mediante job_id."""
        return _invocar(encolar_documento_trabajo, _uuid_proyecto(project_id), _uuid_proyecto(source_id), DocumentJob.Kind.OCR)

    @app.tool()
    def listar_borradores(project_id: str) -> list[dict[str, Any]]:
        """Lista borradores DOCX aportados; sus citas aún no están verificadas contra fuentes."""
        return _invocar(listar_manuscritos, _uuid_proyecto(project_id))

    @app.tool()
    def consultar_borrador(project_id: str, manuscript_id: str, offset: int = 0, limit: int = 5000) -> dict[str, Any]:
        """Devuelve un tramo de Markdown; no infiere páginas físicas ni valida fuentes."""
        return _invocar(leer_manuscrito_seccion, _uuid_proyecto(project_id), _uuid_proyecto(manuscript_id), offset=offset, limit=limit)

    @app.tool()
    def consultar_citas_borrador(project_id: str, manuscript_id: str, offset: int = 0, limit: int = 20) -> dict[str, Any]:
        """Lista campos Word/Zotero por tramos; su contenido no comprueba la fuente externa."""
        return _invocar(listar_manuscrito_citas, _uuid_proyecto(project_id), _uuid_proyecto(manuscript_id), offset=offset, limit=limit)

    @app.tool()
    def analizar_fuente_grobid(project_id: str, source_id: str) -> dict[str, Any]:
        """Encola la extracción GROBID; devuelve job_id para consultar el estado."""
        return _invocar(encolar_documento_trabajo, _uuid_proyecto(project_id), _uuid_proyecto(source_id), DocumentJob.Kind.GROBID)

    @app.tool()
    def consultar_analisis_grobid(project_id: str, source_id: str, offset: int = 0, limit: int = 20) -> dict[str, Any]:
        """Consulta referencias extraídas automáticamente, distinguiéndolas de metadatos comprobados."""
        return _invocar(obtener_fuente_grobid, _uuid_proyecto(project_id), _uuid_proyecto(source_id), offset=offset, limit=limit)

    @app.tool()
    def indexar_fuente(project_id: str, source_id: str) -> dict[str, Any]:
        """Encola la generación de embeddings locales; devuelve job_id."""
        return _invocar(encolar_documento_trabajo, _uuid_proyecto(project_id), _uuid_proyecto(source_id), DocumentJob.Kind.INDEX)

    @app.tool()
    def consultar_trabajo(project_id: str, job_id: str) -> dict[str, Any]:
        """Consulta el estado y resultado de un trabajo documental del proyecto."""
        return _invocar(obtener_documento_trabajo, _uuid_proyecto(project_id), _uuid_proyecto(job_id))

    @app.tool()
    def buscar_pasajes(
        project_id: str,
        query: str,
        limit: int = 5,
        source_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Busca candidatos semánticos en pgvector; no afirma que sostengan una conclusión."""
        fuentes_uuid = (
            [_uuid_valor(valor, "source_ids") for valor in source_ids]
            if source_ids is not None
            else None
        )
        return _invocar(
            buscar_pasajes_fuente,
            _uuid_proyecto(project_id),
            query,
            limit=limit,
            source_ids=fuentes_uuid,
        )

    @app.tool()
    def guardar_paso(project_id: str, step_code: str, content_md: str, output_data: dict[str, Any],
                     expected_version: int, idempotency_key: str) -> dict[str, Any]:
        """Valida P01-P32 (Capítulos 1 al 7) y guarda una revisión completa confirmada por el tesista."""
        return _invocar(guardar_paso_servicio, _uuid_proyecto(project_id), step_code, content_md, output_data,
                       expected_version, idempotency_key)

    @app.tool()
    def consultar_capitulo(project_id: str, chapter_no: int) -> dict[str, Any]:
        """Lee progreso y revisión vigente de un capítulo autorizado."""
        return _invocar(obtener_capitulo, _uuid_proyecto(project_id), chapter_no)

    @app.tool()
    def enviar_capitulo(project_id: str, chapter_no: int) -> dict[str, Any]:
        """Envía al asesor un capítulo cuyos pasos están completos."""
        return _invocar(enviar_capitulo, _uuid_proyecto(project_id), chapter_no)

    @app.tool()
    def asignar_asesor(project_id: str, email: str) -> dict[str, Any]:
        """Asigna un usuario existente como asesor activo del proyecto del tesista."""
        return _invocar(asignar_asesor_servicio, _uuid_proyecto(project_id), email)

    @app.tool()
    def consultar_observaciones(project_id: str, chapter_no: int) -> list[dict[str, Any]]:
        """Lista comentarios anclados a revisiones de un capítulo autorizado."""
        return _invocar(listar_comentarios, _uuid_proyecto(project_id), chapter_no)

    @app.tool()
    def observar_fragmento(project_id: str, chapter_no: int, start_cp: int, end_cp: int,
                           selected_text: str, body: str) -> dict[str, Any]:
        """El asesor comenta un fragmento exacto de la revisión vigente."""
        return _invocar(agregar_comentario, _uuid_proyecto(project_id), chapter_no,
                       start_cp, end_cp, selected_text, body)

    @app.tool()
    def decidir_capitulo(project_id: str, chapter_no: int, action: str, reason: str = "") -> dict[str, Any]:
        """El asesor solicita cambios, aprueba o reabre un capítulo con las guardas del dominio."""
        return _invocar(decidir_capitulo_servicio, _uuid_proyecto(project_id), chapter_no, action, reason)

    @app.tool()
    def resolver_observacion(project_id: str, comment_id: int) -> dict[str, Any]:
        """El asesor marca como resuelta una observación del proyecto."""
        return _invocar(resolver_comentario, _uuid_proyecto(project_id), comment_id)

    @app.tool()
    def cotejar_doi(project_id: str, source_id: str) -> dict[str, Any]:
        """Encola el cotejo de metadatos Crossref; no verifica la portada ni las afirmaciones."""
        return _invocar(encolar_documento_trabajo, _uuid_proyecto(project_id), _uuid_proyecto(source_id), DocumentJob.Kind.DOI_CHECK)

    @app.tool()
    def localizar_frase(project_id: str, source_id: str, quote: str, limit: int = 5) -> dict[str, Any]:
        """Localiza una frase en texto extraído y devuelve candidatos con página física."""
        return _invocar(localizar_cita, _uuid_proyecto(project_id), _uuid_proyecto(source_id), quote, limit=limit)

    @app.tool()
    def vincular_evidencia(project_id: str, excerpt_id: int, claim_text: str, start_char: int,
                           end_char: int, matched_text: str, revision_id: int | None = None) -> dict[str, Any]:
        """Crea un vínculo candidato con texto físico y página; registra canal/conexión MCP y requiere confirmación del asesor."""
        def crear_desde_mcp(actor, proyecto, ext_id, afirmacion, inicio, fin, citado, rev_id):
            return crear_evidencia_vinculo(
                actor, proyecto, ext_id, afirmacion, inicio, fin, citado, rev_id,
                creation_channel="MCP",
                agent_connection_id=getattr(actor, "_tesismcp_agent_connection_id", None),
            )

        return _invocar(
            crear_desde_mcp, _uuid_proyecto(project_id), excerpt_id, claim_text,
            start_char, end_char, matched_text, revision_id,
        )

    @app.tool()
    def vincular_pasaje_a_afirmacion(
        project_id: str, passage_id: int, claim_text: str, idempotency_key: str,
    ) -> dict[str, Any]:
        """Vincula una afirmación del titular a un candidato PDF; registra canal/conexión MCP sin confirmar respaldo."""
        def crear_desde_mcp(actor, proyecto, pasaje_id, afirmacion, idempotencia):
            return crear_evidencia_vinculo_desde_pasaje(
                actor, proyecto, pasaje_id, afirmacion, idempotencia,
                creation_channel="MCP",
                agent_connection_id=getattr(actor, "_tesismcp_agent_connection_id", None),
            )

        return _invocar(
            crear_desde_mcp, _uuid_proyecto(project_id), passage_id,
            claim_text, _uuid_valor(idempotency_key, "idempotency_key"),
        )

    @app.tool()
    def listar_vinculos_evidencia(project_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Lista vínculos, procedencia, página y decisión del asesor."""
        return _invocar(listar_evidencia_vinculos, _uuid_proyecto(project_id), limit=limit)

    @app.tool()
    def revisar_vinculo_evidencia(project_id: str, link_id: int, decision: str, note: str = "") -> dict[str, Any]:
        """El asesor confirma o rechaza un vínculo candidato con la fuente."""
        return _invocar(revisar_evidencia_vinculo, _uuid_proyecto(project_id), link_id, decision, note)
