"""Casos de uso versionados para estrategias y ejecuciones manuales de búsqueda."""

import hashlib
import json
from datetime import date
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from django.db import IntegrityError, transaction
from django.db.models import F, OuterRef, Subquery
from django.utils import timezone

from thesis.models import Project, SearchExecution, SearchStrategy
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio


CAMPOS_ESTRATEGIA_BUSQUEDA = ("provider", "title", "topic", "query_text", "search_equation", "concepts", "filters", "search_url")


def _hash_datos(payload: dict) -> str:
    canonical = {clave: payload.get(clave) for clave in CAMPOS_ESTRATEGIA_BUSQUEDA}
    blob = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _normalizar_estrategia(payload: dict) -> dict:
    proveedor = str(payload.get("provider", "")).strip().upper()
    if proveedor not in SearchStrategy.Provider.values:
        raise ErrorDominio("VALIDATION_ERROR", "Proveedor no admitido para una estrategia de búsqueda")
    titulo = str(payload.get("title", "")).strip()
    topic = str(payload.get("topic", "")).strip()
    texto_consulta = str(payload.get("query_text", "")).strip()
    equation = str(payload.get("search_equation", "")).strip()
    if not 2 <= len(titulo) <= 160 or not 3 <= len(topic) <= 1000 or not 3 <= len(texto_consulta) <= 2000:
        raise ErrorDominio("VALIDATION_ERROR", "Título, tema o consulta están vacíos o exceden sus límites")
    if len(equation) > 5000:
        raise ErrorDominio("VALIDATION_ERROR", "La ecuación supera 5000 caracteres")

    concepts = payload.get("concepts", [])
    if not isinstance(concepts, list) or len(concepts) > 30:
        raise ErrorDominio("VALIDATION_ERROR", "concepts debe ser una lista de hasta 30 términos")
    conceptos_normalizados = []
    for concept in concepts:
        if not isinstance(concept, str) or not 1 <= len(concept.strip()) <= 160:
            raise ErrorDominio("VALIDATION_ERROR", "Cada concepto debe tener entre 1 y 160 caracteres")
        valor = concept.strip()
        if valor not in conceptos_normalizados:
            conceptos_normalizados.append(valor)

    filtros = payload.get("filters", {})
    if not isinstance(filtros, dict):
        raise ErrorDominio("VALIDATION_ERROR", "filters debe ser un objeto JSON")
    try:
        filters_blob = json.dumps(filtros, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "filters contiene valores no válidos para JSON") from exc
    if len(filters_blob.encode("utf-8")) > 20_000:
        raise ErrorDominio("VALIDATION_ERROR", "filters supera 20 KiB")

    search_url = str(payload.get("search_url", "")).strip()
    if search_url:
        analizado = urlsplit(search_url)
        if analizado.scheme != "https" or not analizado.hostname:
            raise ErrorDominio("VALIDATION_ERROR", "search_url debe usar HTTPS")
        host = analizado.hostname.lower().rstrip(".")
        allowed_suffix = {
            SearchStrategy.Provider.SCOPUS: "scopus.com",
            SearchStrategy.Provider.WEB_OF_SCIENCE: "webofscience.com",
        }.get(proveedor)
        if allowed_suffix and host != allowed_suffix and not host.endswith(f".{allowed_suffix}"):
            raise ErrorDominio("VALIDATION_ERROR", "La URL no pertenece al sitio oficial de la base seleccionada")
        if len(search_url) > 2048:
            raise ErrorDominio("VALIDATION_ERROR", "search_url supera 2048 caracteres")

    return {
        "provider": proveedor,
        "title": titulo,
        "topic": topic,
        "query_text": texto_consulta,
        "search_equation": equation,
        "concepts_json": conceptos_normalizados,
        "filters_json": filtros,
        "search_url": search_url,
    }


def _serializar_estrategia(strategy: SearchStrategy) -> dict:
    return {
        "strategy_id": str(strategy.id),
        "series_id": str(strategy.series_id),
        "version_no": strategy.version_no,
        "supersedes_strategy_id": str(strategy.supersedes_id) if strategy.supersedes_id else None,
        "provider": strategy.provider,
        "title": strategy.title,
        "topic": strategy.topic,
        "query_text": strategy.query_text,
        "search_equation": strategy.search_equation,
        "concepts": strategy.concepts_json,
        "filters": strategy.filters_json,
        "search_url": strategy.search_url,
        "content_sha256": strategy.content_sha256,
        "created_by_id": strategy.created_by_id,
        "created_at": strategy.created_at.isoformat(),
    }


def _estrategia_por_id(actor, project_id, strategy_id, *, lock=False) -> SearchStrategy:
    requerir_proyecto(actor, project_id)
    consulta = SearchStrategy.objects.filter(project_id=project_id, pk=strategy_id)
    if lock:
        consulta = consulta.select_for_update()
    strategy = consulta.first()
    if strategy is None:
        raise ErrorDominio("NOT_FOUND", "Estrategia de búsqueda no encontrada")
    return strategy


def crear_busqueda_estrategia(actor, project_id, payload: dict) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    datos = _normalizar_estrategia(payload)
    resumen_hash = _hash_datos({
        "provider": datos["provider"], "title": datos["title"], "topic": datos["topic"],
        "query_text": datos["query_text"], "search_equation": datos["search_equation"],
        "concepts": datos["concepts_json"], "filters": datos["filters_json"], "search_url": datos["search_url"],
    })
    clave = payload.get("idempotency_key")
    if not clave:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key es obligatorio")
    try:
        clave = UUID(str(clave))
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc

    with transaction.atomic():
        prior = SearchStrategy.objects.filter(project=proyecto, idempotency_key=clave).first()
        if prior:
            if prior.created_by_id != actor.pk or prior.content_sha256 != resumen_hash:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó con otra estrategia")
            return _serializar_estrategia(prior)
        try:
            strategy = SearchStrategy.objects.create(
                project=proyecto, series_id=uuid4(), version_no=1, content_sha256=resumen_hash,
                idempotency_key=clave, created_by=actor, **datos,
            )
        except IntegrityError as exc:
            raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La estrategia colisionó con una escritura concurrente") from exc
    return _serializar_estrategia(strategy)


def revise_busqueda_estrategia(actor, project_id, strategy_id, expected_version: int, payload: dict) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    datos = _normalizar_estrategia(payload)
    resumen_hash = _hash_datos({
        "provider": datos["provider"], "title": datos["title"], "topic": datos["topic"],
        "query_text": datos["query_text"], "search_equation": datos["search_equation"],
        "concepts": datos["concepts_json"], "filters": datos["filters_json"], "search_url": datos["search_url"],
    })
    clave = payload.get("idempotency_key")
    if not clave:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key es obligatorio")
    try:
        clave = UUID(str(clave))
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc

    with transaction.atomic():
        prior = SearchStrategy.objects.filter(project=proyecto, idempotency_key=clave).first()
        if prior:
            if prior.created_by_id != actor.pk or prior.content_sha256 != resumen_hash:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó con otra revisión")
            return _serializar_estrategia(prior)
        Project.objects.select_for_update().get(pk=proyecto.pk)
        base = SearchStrategy.objects.select_for_update().filter(project=proyecto, pk=strategy_id).first()
        if base is None:
            raise ErrorDominio("NOT_FOUND", "Estrategia de búsqueda no encontrada")
        ultimo_numero = SearchStrategy.objects.filter(project=proyecto, series_id=base.series_id).order_by("-version_no").values_list("version_no", flat=True).first()
        if expected_version != base.version_no or ultimo_numero != base.version_no:
            raise ErrorDominio("VERSION_CONFLICT", "La estrategia cambió; carga la última versión antes de revisarla")
        try:
            revised = SearchStrategy.objects.create(
                project=proyecto, series_id=base.series_id, version_no=base.version_no + 1,
                supersedes=base, content_sha256=resumen_hash, idempotency_key=clave,
                created_by=actor, **datos,
            )
        except IntegrityError as exc:
            raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La revisión colisionó con una escritura concurrente") from exc
    return _serializar_estrategia(revised)


def listar_estrategias_busqueda(actor, project_id) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id)
    ultimo = SearchStrategy.objects.filter(project_id=OuterRef("project_id"), series_id=OuterRef("series_id")) \
        .order_by("-version_no").values("version_no")[:1]
    filas = SearchStrategy.objects.filter(project=proyecto).annotate(latest_version=Subquery(ultimo)) \
        .filter(version_no=F("latest_version")).order_by("-created_at")
    return [_serializar_estrategia(fila) for fila in filas]


def obtener_busqueda_estrategia_historial(actor, project_id, strategy_id) -> list[dict]:
    seleccionado = _estrategia_por_id(actor, project_id, strategy_id)
    filas = SearchStrategy.objects.filter(project_id=project_id, series_id=seleccionado.series_id).order_by("version_no")
    return [_serializar_estrategia(fila) for fila in filas]


def registrar_ejecucion_busqueda_manual(actor, project_id, strategy_id, execution_date: date,
                                   reported_result_count: int | None, notes: str, idempotency_key) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    try:
        clave = UUID(str(idempotency_key))
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc
    if not isinstance(execution_date, date):
        raise ErrorDominio("VALIDATION_ERROR", "execution_date debe ser una fecha")
    if execution_date > timezone.localdate():
        raise ErrorDominio("VALIDATION_ERROR", "execution_date no puede ser futura")
    if reported_result_count is not None and not 0 <= reported_result_count <= 1_000_000:
        raise ErrorDominio("VALIDATION_ERROR", "reported_result_count debe estar entre 0 y 1000000")
    notes = str(notes or "").strip()
    if len(notes) > 2000:
        raise ErrorDominio("VALIDATION_ERROR", "notes supera 2000 caracteres")
    with transaction.atomic():
        strategy = _estrategia_por_id(actor, proyecto.id, strategy_id, lock=True)
        prior = SearchExecution.objects.filter(strategy=strategy, idempotency_key=clave).first()
        if prior:
            same = (prior.executed_by_id == actor.pk and prior.execution_date == execution_date
                    and prior.reported_result_count == reported_result_count and prior.notes == notes)
            if not same:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó con otra ejecución")
            return _serializar_ejecucion(prior)
        try:
            ejecucion = SearchExecution.objects.create(
                strategy=strategy, executed_by=actor, execution_date=execution_date,
                reported_result_count=reported_result_count, notes=notes, idempotency_key=clave,
            )
        except IntegrityError as exc:
            raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La ejecución colisionó con una escritura concurrente") from exc
    return _serializar_ejecucion(ejecucion)


def _serializar_ejecucion(execution: SearchExecution) -> dict:
    return {
        "execution_id": str(execution.id),
        "strategy_id": str(execution.strategy_id),
        "strategy_version_no": execution.strategy.version_no,
        "execution_mode": "MANUAL_USER_DECLARED",
        "execution_date": execution.execution_date.isoformat(),
        "recorded_at": execution.recorded_at.isoformat(),
        "executed_by_id": execution.executed_by_id,
        "reported_result_count": execution.reported_result_count,
        "notes": execution.notes,
    }


def listar_ejecuciones_busqueda_manual(actor, project_id, strategy_id) -> list[dict]:
    strategy = _estrategia_por_id(actor, project_id, strategy_id)
    return [_serializar_ejecucion(fila) for fila in strategy.manual_executions.select_related("strategy").order_by("-recorded_at")]
