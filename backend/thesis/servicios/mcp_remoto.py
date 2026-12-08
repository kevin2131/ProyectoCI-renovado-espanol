"""Despachador HTTP seguro de herramientas MCP de solo lectura para BYOA en nube."""

from typing import Any
from uuid import UUID

from ninja.security import HttpBearer

from thesis.servicios.autenticacion_mcp import actor_desde_token
from thesis.servicios.busqueda import buscar_pasajes_fuente
from thesis.servicios.descubrimiento import busqueda_semantic_scholar
from thesis.servicios.descubrimiento_peru import busqueda_peru_antecedents
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.evidencia import localizar_cita
from thesis.servicios.exploracion import explorar_idea
from thesis.servicios.fuentes import listar_extractos, listar_fuentes
from thesis.servicios.grobid import obtener_fuente_grobid
from thesis.servicios.manuscritos import leer_manuscrito_seccion, listar_manuscrito_citas, listar_manuscritos
from thesis.servicios.pasos import enviar_capitulo, guardar_paso, obtener_capitulo
from thesis.servicios.proyectos import obtener_estado_proyecto, registrar_idea
from thesis.servicios.revisiones import agregar_comentario, decidir_capitulo, listar_comentarios, resolver_comentario
from thesis.servicios.trabajos_documentales import obtener_documento_trabajo
from thesis.servicios.vinculos_evidencia import listar_evidencia_vinculos


class MCPTokenBearer(HttpBearer):
    def authenticate(self, request, token):
        if not token:
            return None
        try:
            return actor_desde_token(token)
        except ErrorDominio:
            return None


mcp_token_bearer = MCPTokenBearer()


def _uuid(valor: Any, nombre: str) -> UUID:
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorDominio("VALIDATION_ERROR", f"{nombre} debe ser UUID")
    try:
        return UUID(valor.strip())
    except ValueError as exc:
        raise ErrorDominio("VALIDATION_ERROR", f"{nombre} debe ser UUID") from exc


def ejecutar_herramienta_mcp_remota(actor, tool: str, arguments: dict[str, Any] | None = None) -> Any:
    args = arguments or {}
    if not isinstance(args, dict):
        raise ErrorDominio("VALIDATION_ERROR", "arguments debe ser un objeto JSON")

    if tool == "obtener_estado":
        return obtener_estado_proyecto(actor, _uuid(args.get("project_id"), "project_id"))
    if tool == "explorar_idea":
        return explorar_idea(actor, _uuid(args.get("project_id"), "project_id"))
    if tool == "buscar_semantic_scholar":
        return busqueda_semantic_scholar(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            str(args.get("query") or ""),
            int(args.get("limit", 5)),
        )
    if tool == "buscar_antecedentes_peru":
        return busqueda_peru_antecedents(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            str(args.get("query") or ""),
            scope_filter=str(args.get("scope_filter", "todos")),
            include_articles=bool(args.get("include_articles", True)),
            limit=int(args.get("limit", 5)),
        )
    if tool == "listar_fuentes":
        return listar_fuentes(
            actor,
            _uuid(args.get("project_id"), "project_id"),
        )
    if tool == "consultar_extractos":
        page_no = args.get("page_no")
        return listar_extractos(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            _uuid(args.get("source_id"), "source_id"),
            page_no=int(page_no) if page_no is not None else None,
            limit=int(args.get("limit", 20)),
        )
    if tool == "buscar_pasajes":
        raw_source_ids = args.get("source_ids")
        src = args.get("source_id")
        source_ids = (
            [_uuid(s, "source_ids") for s in raw_source_ids]
            if isinstance(raw_source_ids, list)
            else ([_uuid(src, "source_id")] if src else None)
        )
        return buscar_pasajes_fuente(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            str(args.get("query") or ""),
            limit=int(args.get("limit", 5)),
            source_ids=source_ids,
        )
    if tool == "consultar_capitulo":
        return obtener_capitulo(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            int(args.get("chapter_no", args.get("chapter_number", 1))),
        )
    if tool == "consultar_observaciones":
        chap = args.get("chapter_no", args.get("chapter_number"))
        snapshot_raw = args.get("snapshot_id")
        return listar_comentarios(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            int(chap) if chap is not None else 1,
            snapshot_id=_uuid(snapshot_raw, "snapshot_id") if snapshot_raw else None,
        )
    if tool == "listar_borradores":
        return listar_manuscritos(
            actor,
            _uuid(args.get("project_id"), "project_id"),
        )
    if tool == "consultar_borrador":
        mid = args.get("manuscript_id") or args.get("draft_id")
        return leer_manuscrito_seccion(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            _uuid(mid, "manuscript_id"),
            offset=int(args.get("offset", 0)),
            limit=int(args.get("limit", 5000)),
        )
    if tool == "consultar_citas_borrador":
        mid = args.get("manuscript_id") or args.get("draft_id")
        return listar_manuscrito_citas(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            _uuid(mid, "manuscript_id"),
            offset=int(args.get("offset", 0)),
            limit=int(args.get("limit", 20)),
        )
    if tool == "consultar_analisis_grobid":
        return obtener_fuente_grobid(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            _uuid(args.get("source_id"), "source_id"),
            offset=int(args.get("offset", 0)),
            limit=int(args.get("limit", 20)),
        )
    if tool == "consultar_trabajo":
        return obtener_documento_trabajo(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            _uuid(args.get("job_id"), "job_id"),
        )
    if tool == "localizar_frase":
        return localizar_cita(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            _uuid(args.get("source_id"), "source_id"),
            str(args.get("quote", args.get("text")) or ""),
            limit=int(args.get("limit", args.get("max_matches", 5))),
        )
    if tool == "listar_vinculos_evidencia":
        return listar_evidencia_vinculos(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            limit=int(args.get("limit", 50)),
        )

    # Escritura controlada (protegida por permisos de proyecto, versión optimista e idempotencia)
    if tool == "registrar_idea":
        return registrar_idea(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            str(args.get("description") or ""),
            int(args.get("expected_version")),
        )
    if tool == "guardar_paso":
        output_data = args.get("output_data")
        if not isinstance(output_data, dict):
            raise ErrorDominio("VALIDATION_ERROR", "output_data debe ser un objeto JSON")
        return guardar_paso(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            str(args.get("step_code") or ""),
            str(args.get("content_md") or ""),
            output_data,
            int(args.get("expected_version")),
            str(args.get("idempotency_key") or ""),
        )
    if tool == "enviar_capitulo":
        return enviar_capitulo(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            int(args.get("chapter_no", args.get("chapter_number", 1))),
        )
    if tool == "observar_fragmento":
        snapshot_raw = args.get("snapshot_id")
        anchor_block_raw = args.get("anchor_block_id")
        anchor_seg = args.get("anchor_segment_index")
        anchor_start = args.get("anchor_start_cp")
        anchor_end = args.get("anchor_end_cp")
        return agregar_comentario(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            int(args.get("chapter_no", args.get("chapter_number", 1))),
            int(args.get("start_cp")),
            int(args.get("end_cp")),
            str(args.get("selected_text") or ""),
            str(args.get("body") or ""),
            snapshot_id=_uuid(snapshot_raw, "snapshot_id") if snapshot_raw else None,
            anchor_block_id=_uuid(anchor_block_raw, "anchor_block_id") if anchor_block_raw else None,
            anchor_segment_index=int(anchor_seg) if anchor_seg is not None else None,
            anchor_start_cp=int(anchor_start) if anchor_start is not None else None,
            anchor_end_cp=int(anchor_end) if anchor_end is not None else None,
        )
    if tool == "decidir_capitulo":
        return decidir_capitulo(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            int(args.get("chapter_no", args.get("chapter_number", 1))),
            str(args.get("action") or ""),
            str(args.get("reason") or ""),
        )
    if tool == "resolver_observacion":
        return resolver_comentario(
            actor,
            _uuid(args.get("project_id"), "project_id"),
            int(args.get("comment_id")),
        )

    raise ErrorDominio("FORBIDDEN", f"Herramienta '{tool}' no permitida en modo MCP remoto")
