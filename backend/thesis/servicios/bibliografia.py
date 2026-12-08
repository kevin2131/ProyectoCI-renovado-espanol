"""Orquesta extracción local y cotejo bibliográfico sin convertir candidatos en verdad."""

import hashlib
import json
import re
import time
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

from django.db import transaction
from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from rapidfuzz import fuzz

from thesis.integraciones.llm import (
    ErrorLLM,
    ErrorLimiteSolicitudesProveedorLLM,
    ErrorProveedorLLMNoDisponible,
    ErrorSalidaLLMInvalida,
    ErrorTiempoAgotadoProveedorLLM,
    MensajeLLM,
    asegurar_proveedor_llm_disponible,
    obtener_adaptador_llm,
)
from thesis.integraciones.bibliografia_local import analizar_paginas_bibliografia
from thesis.integraciones.crossref import (
    MAX_CROSSREF_BIBLIOGRAPHIC_QUERY_CHARS,
    buscar_registros_bibliograficos,
    obtener_registro_datacite,
    obtener_registro_doi,
)
from thesis.integraciones.importacion_bibliografica import MAX_IMPORT_BYTES, analizar_bibliografia
from thesis.models import (
    DocumentoFuente, ExtractoFuente, SearchExecution, SearchExecutionSource,
    SourceBibliographyAnalysis, SourceBibliographyReview,
    SourceBibliographyLookup, SourceBibliographyDecision,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.almacenamiento_archivos import ErrorIntegridadArchivo, materializar_archivo
from thesis.servicios.credenciales_llm import obtener_config_llm_usuario
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.lease_documental import exigir_lease_documental_en_transaccion
from thesis.servicios.duplicados_fuentes import candidato_duplicates


MAX_CONSULTAS_CROSSREF_POR_DOCUMENTO = 10
MIN_SIMILITUD_CROSSREF = 80
ESPERA_ENTRE_CONSULTAS_SEGUNDOS = 0.25
DURACION_LEASE_CROSSREF_SEGUNDOS = 30
MAX_NOTA_DECISION_BIBLIOGRAFICA = 1000
MAX_CANDIDATOS_CROSSREF = 3
MAX_PAGINAS_IA_BIBLIOGRAFIA = 3
MAX_CARACTERES_IA_PAGINAS_BIBLIOGRAFIA = 18_000
PATRON_DOI_EN_REFERENCIA = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)?(10\.\d{4,9}/[^\s<>\"{}|\\^`]+)",
    re.IGNORECASE,
)

MAPA_PROVEEDORES = {
    "SCOPUS": DocumentoFuente.RecordProvider.SCOPUS,
    "WOS": DocumentoFuente.RecordProvider.WEB_OF_SCIENCE,
    "WEB_OF_SCIENCE": DocumentoFuente.RecordProvider.WEB_OF_SCIENCE,
    "OTHER": DocumentoFuente.RecordProvider.OTHER,
}


def importar_bibliografia(actor, project_id, uploaded_file, provider: str, execution_id=None) -> dict:
    """Importa metadatos exportados por el usuario, sin afirmar que fueron verificados."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    ejecucion = None
    if execution_id:
        try:
            uuid_ejecucion = UUID(str(execution_id))
        except (TypeError, ValueError) as exc:
            raise ErrorDominio("VALIDATION_ERROR", "execution_id debe ser UUID") from exc
        ejecucion = SearchExecution.objects.filter(
            pk=uuid_ejecucion, strategy__project=proyecto,
        ).select_related("strategy").first()
        if ejecucion is None:
            raise ErrorDominio("NOT_FOUND", "Ejecución manual no encontrada en este proyecto")
    clave_proveedor = provider.strip().upper().replace(" ", "_")
    proveedor_registro = MAPA_PROVEEDORES.get(clave_proveedor)
    if proveedor_registro is None:
        raise ErrorDominio("VALIDATION_ERROR", "provider debe ser SCOPUS, WOS o OTHER")
    nombre_archivo = Path(getattr(uploaded_file, "name", "")).name
    extension = Path(nombre_archivo).suffix.lower().lstrip(".")
    if not extension:
        raise ErrorDominio("VALIDATION_ERROR", "El archivo necesita extensión .ris, .bib, .bibtex o .csv")
    contenido = uploaded_file.read(MAX_IMPORT_BYTES + 1)
    if len(contenido) > MAX_IMPORT_BYTES:
        raise ErrorDominio("VALIDATION_ERROR", "El archivo excede el límite de 5 MiB")
    filas = analizar_bibliografia(contenido, extension)
    if not filas:
        raise ErrorDominio("VALIDATION_ERROR", "No se encontraron registros bibliográficos con título")
    hash_archivo_sha256 = hashlib.sha256(contenido).hexdigest()
    importado = []
    ya_presente = 0
    duplicate_candidates = 0
    fuentes_vinculadas = 0
    with transaction.atomic():
        for numero_fila, fila in enumerate(filas, start=1):
            identificador_registro = fila["record_id"] or f"{hash_archivo_sha256}:{numero_fila}"
            filas_duplicadas = candidato_duplicates(
                proyecto, title=fila["title"], doi=fila.get("doi"),
                record_provider=proveedor_registro, provider_record_id=identificador_registro,
            )
            duplicate_candidates += bool(filas_duplicadas)
            fuente, creado = DocumentoFuente.objects.get_or_create(
                project=proyecto,
                record_provider=proveedor_registro,
                provider_record_id=identificador_registro,
                defaults={
                    "kind": DocumentoFuente.Kind.EXTERNAL,
                    "imported_file_sha256": hash_archivo_sha256,
                    "imported_by": actor,
                    "metadata_origin": DocumentoFuente.MetadataOrigin.USER_FILE_IMPORT,
                    "title": fila["title"],
                    "authors_json": fila["authors"],
                    "publication_year": fila["year"],
                    "doi": fila["doi"],
                    "url": fila["url"],
                    "abstract": fila["abstract"],
                    "publication_venue": fila["venue"],
                    "verification_status": DocumentoFuente.Status.UNVERIFIED_METADATA,
                },
            )
            if not creado:
                ya_presente += 1
            if ejecucion:
                _, vinculo_creado = SearchExecutionSource.objects.get_or_create(
                    execution=ejecucion, source=fuente,
                    link_kind=SearchExecutionSource.LinkKind.BIBLIOGRAPHY_IMPORT,
                    imported_file_sha256=hash_archivo_sha256,
                    defaults={"created_by": actor},
                )
                fuentes_vinculadas += int(vinculo_creado)
            importado.append({
                "source_id": str(fuente.id), "created": creado, "title": fuente.title,
                "provider_record_id": fuente.provider_record_id, "possible_duplicates": filas_duplicadas,
                "verification_level": "IMPORTED_METADATA_UNVERIFIED", "full_text_inspected": False,
            })
    return {
        "project_id": str(proyecto.id), "provider": proveedor_registro, "filename": nombre_archivo,
        "file_sha256": hash_archivo_sha256, "records_seen": len(filas),
        "records_created": len(filas) - ya_presente, "records_already_imported": ya_presente,
        "records_with_possible_duplicates": duplicate_candidates,
        "search_execution_id": str(ejecucion.id) if ejecucion else None,
        "sources_linked_to_execution": fuentes_vinculadas, "results": importado,
        "notice": "El usuario exportó/importó estos metadatos. TesisMCP no ejecutó la búsqueda en la base ni inspeccionó los textos completos.",
    }


def _fuente(actor, project_id, source_id, *, owner_only=False):
    proyecto = requerir_proyecto(actor, project_id, owner_only=owner_only)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    return fuente


def _sha256_archivo(ruta: Path) -> str:
    resumen_hash = hashlib.sha256()
    with ruta.open("rb") as archivo:
        while fragmento := archivo.read(1024 * 1024):
            resumen_hash.update(fragmento)
    return resumen_hash.hexdigest()


def _sha256_json(valor: dict) -> str:
    serializado = json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def _paginas_desde_extractos(fuente: DocumentoFuente) -> tuple[list[tuple[int, str]], str, str, int]:
    """Reconstruye texto por página desde extractos persistidos y verifica cada hash."""
    filas = list(
        ExtractoFuente.objects.filter(source=fuente)
        .order_by("page_no", "chunk_no")
        .values_list("page_no", "chunk_no", "text", "text_sha256")
    )
    if not filas:
        return [], "", "", 0
    paginas: dict[int, list[str]] = {}
    manifiesto = []
    for pagina, fragmento, texto, sha_guardado in filas:
        sha_real = hashlib.sha256(texto.encode("utf-8")).hexdigest()
        if sha_real != sha_guardado:
            raise ErrorDominio("INTEGRITY_ERROR", "El hash de un extracto de texto no coincide")
        paginas.setdefault(pagina, []).append(texto)
        manifiesto.append({"page": pagina, "chunk": fragmento, "text_sha256": sha_guardado})
    texto_paginas = [(pagina, "\n".join(fragmentos)) for pagina, fragmentos in sorted(paginas.items())]
    texto_reconstruido = "\n".join(texto for _, texto in texto_paginas)
    hash_texto = hashlib.sha256(texto_reconstruido.encode("utf-8")).hexdigest()
    hash_manifiesto = _sha256_json({"source_id": str(fuente.pk), "excerpts": manifiesto})
    return texto_paginas, hash_texto, hash_manifiesto, len(filas)


def _normalizar_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    normalizado = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.IGNORECASE)
    return normalizado.rstrip(".,;:)]}") or None


def _titulo_registro(registro: dict) -> str:
    titulos = registro.get("title") or []
    return str(titulos[0]).strip() if titulos and isinstance(titulos[0], str) else ""


def _autores_registro(registro: dict) -> list[str]:
    resultado = []
    for autor in registro.get("author") or []:
        if not isinstance(autor, dict):
            continue
        nombre = " ".join(str(autor.get(parte, "")).strip() for parte in ("given", "family") if autor.get(parte))
        if not nombre:
            nombre = str(autor.get("name", "")).strip()
        if nombre:
            resultado.append(nombre)
    return resultado


def _dato_enviado(proveedor: str, tipo: str, consulta: str, *, status: str, resultados: int = 0) -> dict:
    consulta_bytes = consulta.encode("utf-8")
    return {
        "provider": proveedor,
        "query_type": tipo,
        "query_sha256": hashlib.sha256(consulta_bytes).hexdigest(),
        "query_characters": len(consulta),
        "sent_pdf": False,
        "status": status,
        "candidate_count": resultados,
        "requested_at": timezone.now().isoformat(),
    }


def _cotejar_referencias_crossref(referencias: list[dict]) -> tuple[list[dict], list[dict]]:
    consultas = 0
    solicitudes = []
    actualizadas = []
    for referencia in referencias:
        actualizada = dict(referencia)
        if actualizada.get("doi"):
            consulta = _normalizar_doi(actualizada.get("doi")) or ""
        else:
            consulta = " ".join(actualizada.get("raw_text", "").split())[:MAX_CROSSREF_BIBLIOGRAPHIC_QUERY_CHARS]
        if consultas >= MAX_CONSULTAS_CROSSREF_POR_DOCUMENTO:
            actualizada["registry_match"] = {"status": "SKIPPED_QUERY_LIMIT", "provider": "Crossref", "verified": False}
            actualizadas.append(actualizada)
            continue
        if not actualizada.get("doi") and len(consulta) < 20:
            actualizada["registry_match"] = {"status": "INSUFFICIENT_TEXT", "provider": "Crossref", "verified": False}
            actualizadas.append(actualizada)
            continue
        if consultas:
            time.sleep(ESPERA_ENTRE_CONSULTAS_SEGUNDOS)
        consultas += 1
        proveedor = "Crossref"
        tipo_consulta = "doi_or_reference_text"
        try:
            if actualizada.get("doi"):
                registro = obtener_registro_doi(actualizada["doi"])
                registros = [registro]
                tipo_consulta = "exact_doi"
            else:
                registros = buscar_registros_bibliograficos(actualizada["raw_text"], cantidad=3)
                tipo_consulta = "bibliographic_reference_text"
            solicitud = _dato_enviado("Crossref", tipo_consulta, consulta, status="OK", resultados=len(registros))
        except ErrorDominio as exc:
            if actualizada.get("doi") and exc.code == "NOT_FOUND":
                solicitudes.append(_dato_enviado("Crossref", "exact_doi", consulta, status="NOT_FOUND"))
                proveedor = "DataCite"
                try:
                    registro = obtener_registro_datacite(actualizada["doi"])
                    registros = [registro]
                    solicitud = _dato_enviado("DataCite", "exact_doi", consulta, status="OK", resultados=1)
                except ErrorDominio as error_datacite:
                    registros = []
                    solicitud = _dato_enviado(
                        "DataCite", "exact_doi", consulta,
                        status="NOT_FOUND" if error_datacite.code == "NOT_FOUND" else "UNAVAILABLE",
                    )
            else:
                registros = []
                solicitud = _dato_enviado(
                    "Crossref", tipo_consulta, consulta,
                    status="NOT_FOUND" if exc.code == "NOT_FOUND" else "UNAVAILABLE",
                )
        solicitudes.append(solicitud)
        mejor = None
        mejor_puntaje = 0
        for registro in registros:
            titulo = _titulo_registro(registro)
            base_comparacion = actualizada.get("title") or actualizada.get("raw_text", "")
            comparacion = titulo or ""
            if not comparacion:
                continue
            puntaje = fuzz.token_set_ratio(base_comparacion, comparacion)
            doi_registro = _normalizar_doi(str(registro.get("DOI", "")))
            doi_referencia = _normalizar_doi(actualizada.get("doi"))
            if doi_registro and doi_referencia and doi_registro.casefold() == doi_referencia.casefold():
                puntaje = 100
            if puntaje > mejor_puntaje:
                mejor, mejor_puntaje = registro, puntaje
        if mejor is None:
            estado = "UNAVAILABLE" if solicitud["status"] == "UNAVAILABLE" else "NO_MATCH"
            actualizada["registry_match"] = {"status": estado, "provider": proveedor, "verified": False}
        else:
            estado = "CANDIDATE" if mejor_puntaje >= MIN_SIMILITUD_CROSSREF else "LOW_SCORE_CANDIDATE"
            actualizada["registry_match"] = {
                "status": estado,
                "provider": str(mejor.get("registry") or proveedor),
                "doi": _normalizar_doi(str(mejor.get("DOI", ""))) or None,
                "title": _titulo_registro(mejor),
                "authors": _autores_registro(mejor),
                "similarity_score": round(mejor_puntaje, 2),
                "verified": False,
            }
        actualizadas.append(actualizada)
    return actualizadas, solicitudes


def _presentar(analisis: SourceBibliographyAnalysis, *, offset=0, limit=20, status="ALREADY_ANALYZED") -> dict:
    referencias = analisis.references_json
    return {
        "source_id": str(analisis.source_id),
        "engine": analisis.engine,
        "engine_version": analisis.engine_version,
        "input_sha256": analisis.input_sha256,
        "output_sha256": analisis.output_sha256,
        "extracted_title": analisis.extracted_title,
        "extracted_authors": analisis.extracted_authors_json,
        "metadata_origin": analisis.metadata_origin,
        "analysis_details": analisis.analysis_details_json,
        "reference_count": len(referencias),
        "reference_offset": offset,
        "references": referencias[offset:offset + limit],
        "api_requests": analisis.api_requests_json,
        "verification_level": "MACHINE_EXTRACTED_UNVERIFIED",
        "cover_metadata_verified": False,
        "references_verified": False,
        "analysis_status": status,
    }


def analizar_fuente_bibliografia(actor, project_id, source_id) -> dict:
    from thesis.integraciones.bibliografia_local import MOTOR_BIBLIOGRAFICO, VERSION_MOTOR_BIBLIOGRAFICO

    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    if fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED or not fuente.storage_key:
        if (fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED
                or fuente.extraction_state in {
                    DocumentoFuente.ExtractionState.OCR_REQUIRED,
                    DocumentoFuente.ExtractionState.PARTIAL,
                    DocumentoFuente.ExtractionState.NO_TEXT,
                }):
            raise ErrorDominio("OCR_REQUIRED", "El PDF no tiene texto completo; ejecute OCR antes de analizar referencias")
        raise ErrorDominio("VALIDATION_ERROR", "La fuente requiere un PDF con texto extraído")
    if fuente.mime_type != "application/pdf":
        raise ErrorDominio("VALIDATION_ERROR", "El análisis bibliográfico requiere un PDF")
    clave_almacenamiento = fuente.derived_storage_key or fuente.storage_key
    sha_entrada = fuente.derived_sha256 or fuente.sha256
    paginas, hash_texto_extraido, hash_manifiesto_extractos, cantidad_extractos = _paginas_desde_extractos(fuente)
    if not paginas:
        if fuente.extraction_state in {
            DocumentoFuente.ExtractionState.OCR_REQUIRED,
            DocumentoFuente.ExtractionState.PARTIAL,
            DocumentoFuente.ExtractionState.NO_TEXT,
        }:
            raise ErrorDominio("OCR_REQUIRED", "El PDF no tiene páginas con texto; ejecute OCR antes de analizar referencias")
        raise ErrorDominio("NO_EXTRACTED_TEXT", "La fuente no contiene extractos de texto persistidos")
    try:
        with materializar_archivo(clave_almacenamiento, sha256_esperado=sha_entrada) as ruta:
            if _sha256_archivo(ruta) != sha_entrada:
                raise ErrorIntegridadArchivo("El hash del PDF no coincide")
            existente = SourceBibliographyAnalysis.objects.filter(
                source=fuente, input_sha256=sha_entrada, engine=MOTOR_BIBLIOGRAFICO,
                engine_version=VERSION_MOTOR_BIBLIOGRAFICO,
            ).first()
            if existente:
                detalles = existente.analysis_details_json or {}
                if (
                    detalles.get("extracted_text_sha256") != hash_texto_extraido
                    or detalles.get("extracted_excerpt_manifest_sha256") != hash_manifiesto_extractos
                    or detalles.get("extracted_excerpt_count") != cantidad_extractos
                ):
                    raise ErrorDominio(
                        "INTEGRITY_ERROR",
                        "El texto extraído ya no coincide con la procedencia del análisis guardado",
                    )
                return _presentar(existente)
            salida = analizar_paginas_bibliografia(ruta, paginas, fuente.page_count or len(paginas))
    except (ErrorIntegridadArchivo, OSError, ValueError) as exc:
        raise ErrorDominio("PDF_UNREADABLE", "El PDF no está disponible o no coincide con su hash") from exc

    # El corte 2 solo detecta y presenta texto local. El cotejo externo queda reservado
    # para una acción explícita por referencia en el corte 3; no depende de una variable.
    solicitudes = []
    salida["api_requests"] = []
    detalles_analisis = {
        "physical_page_count": salida["physical_page_count"],
        "section_found": salida["section_found"],
        "section_start_page": salida["section_start_page"],
        "warnings": salida["warnings"],
        "extracted_text_sha256": hash_texto_extraido,
        "extracted_excerpt_manifest_sha256": hash_manifiesto_extractos,
        "extracted_excerpt_count": cantidad_extractos,
    }
    salida["analysis_details"] = detalles_analisis
    salida_hash = _sha256_json(salida)
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        analisis, _ = SourceBibliographyAnalysis.objects.get_or_create(
            source=fuente,
            input_sha256=sha_entrada,
            engine=MOTOR_BIBLIOGRAFICO,
            engine_version=VERSION_MOTOR_BIBLIOGRAFICO,
            defaults={
                "output_sha256": salida_hash,
                "extracted_title": salida["extracted_title"],
                "extracted_authors_json": salida["extracted_authors"],
                "metadata_origin": salida["metadata_origin"],
                "analysis_details_json": detalles_analisis,
                "references_json": salida["references"],
                "api_requests_json": solicitudes,
            },
        )
    estado = "ANALYZED" if salida["references"] else "NO_REFERENCES_FOUND"
    return _presentar(analisis, status=estado)


def _presentar_revision_bibliografia(revision: SourceBibliographyReview) -> dict:
    return {
        "review_id": str(revision.pk),
        "reference_id": revision.reference_id or None,
        "excerpt_id": revision.excerpt_id,
        "excerpt_sha256": revision.excerpt_sha256 or None,
        "physical_page": revision.physical_page,
        "physical_pages": revision.physical_pages_json,
        "start_char": revision.start_char,
        "end_char": revision.end_char,
        "input_sha256": revision.input_sha256,
        "output_sha256": revision.output_sha256,
        "original_text": revision.original_text,
        "reviewed_text": revision.reviewed_text,
        "decision": revision.decision,
        "verification_level": "HUMAN_TEXT_REVIEW_UNVERIFIED",
        "created_at": revision.created_at.isoformat(),
    }


def _valor_anio_crossref(registro: dict) -> int | None:
    for campo in ("published-print", "published-online", "issued"):
        fecha = registro.get(campo)
        partes = fecha.get("date-parts") if isinstance(fecha, dict) else None
        if partes and isinstance(partes[0], list) and partes[0]:
            try:
                return int(partes[0][0])
            except (TypeError, ValueError):
                continue
    return None


def _normalizar_para_comparacion(valor) -> str:
    if isinstance(valor, list):
        valor = " ".join(str(parte) for parte in valor)
    return re.sub(r"[^\w]+", "", str(valor or "").casefold(), flags=re.UNICODE)


def _diferencias_metadatos_referencia(referencia: dict, candidato: dict) -> list[dict]:
    doi_referencia = _normalizar_doi(referencia.get("doi"))
    if not doi_referencia and not referencia.get("reference_id") and referencia.get("raw_text"):
        coincidencia_doi = PATRON_DOI_EN_REFERENCIA.search(str(referencia.get("raw_text") or ""))
        doi_referencia = _normalizar_doi(coincidencia_doi.group(1)) if coincidencia_doi else None
    doi_candidato = _normalizar_doi(candidato.get("doi"))
    origen = {
        "title": referencia.get("title"),
        "authors": referencia.get("authors"),
        "year": referencia.get("year"),
        "doi": doi_referencia,
    }
    destino = {
        "title": candidato.get("title"),
        "authors": candidato.get("authors"),
        "year": candidato.get("year"),
        "doi": doi_candidato,
    }
    diferencias = []
    for campo, valor_origen in origen.items():
        valor_destino = destino[campo]
        normalizado_origen = _normalizar_para_comparacion(valor_origen)
        normalizado_destino = _normalizar_para_comparacion(valor_destino)
        if not normalizado_origen:
            estado = "MISSING_FROM_EXTRACTED_REFERENCE"
        elif not normalizado_destino:
            estado = "MISSING_FROM_CROSSREF"
        elif normalizado_origen == normalizado_destino:
            estado = "SAME_LITERAL_VALUE"
        else:
            estado = "DIFFERENT_LITERAL_VALUE"
        if estado != "SAME_LITERAL_VALUE":
            diferencias.append({
                "field": campo,
                "status": estado,
                "extracted_value": valor_origen,
                "crossref_value": valor_destino,
            })
    return diferencias


def _normalizar_candidato_crossref(registro: dict, referencia: dict) -> dict | None:
    doi = _normalizar_doi(str(registro.get("DOI", "")))
    titulo = _titulo_registro(registro)
    if not doi:
        return None
    autores = _autores_registro(registro)
    venues = registro.get("container-title") or []
    url = str(registro.get("URL") or "")
    nivel_verificacion = (
        "DATACITE_CANDIDATE_UNVERIFIED"
        if str(registro.get("registry") or "").upper() == "DATACITE"
        else "CROSSREF_CANDIDATE_UNVERIFIED"
    )
    candidato = {
        "doi": doi,
        "title": titulo,
        "authors": autores,
        "year": _valor_anio_crossref(registro),
        "publication_venue": str(venues[0]) if venues and isinstance(venues[0], str) else "",
        "url": url,
        "type": str(registro.get("type") or ""),
        "verified": False,
        "verification_level": nivel_verificacion,
    }
    candidato["candidate_id"] = _sha256_json({
        campo: candidato[campo]
        for campo in ("doi", "title", "authors", "year", "publication_venue", "url", "type")
    })[:32]
    candidato["differences"] = _diferencias_metadatos_referencia(referencia, candidato)
    return candidato


def _presentar_decision_bibliografica(decision: SourceBibliographyDecision) -> dict:
    return {
        "decision_id": str(decision.pk),
        "lookup_id": str(decision.lookup_id),
        "decision": decision.decision,
        "candidate_id": decision.candidate_id or None,
        "corrected_metadata": decision.corrected_metadata_json,
        "note": decision.note,
        "actor_id": decision.actor_id,
        "request_sha256": decision.request_sha256,
        "verification_level": "HUMAN_DECISION_UNVERIFIED",
        "created_at": decision.created_at.isoformat(),
    }


def _presentar_cotejo_bibliografico(cotejo: SourceBibliographyLookup, *, idempotent_replay=False) -> dict:
    decisiones = [
        _presentar_decision_bibliografica(decision)
        for decision in cotejo.decisions.order_by("created_at", "pk")
    ]
    return {
        "lookup_id": str(cotejo.pk),
        "review_id": str(cotejo.review_id),
        "analysis_input_sha256": cotejo.review.input_sha256,
        "analysis_output_sha256": cotejo.review.output_sha256,
        "provider": cotejo.provider,
        "query_kind": cotejo.query_kind,
        "query_sha256": cotejo.query_sha256,
        "query_characters": cotejo.query_characters,
        "sent_pdf": False,
        "status": cotejo.status,
        "error_code": cotejo.error_code or None,
        "candidates": cotejo.candidates_json,
        "decisions": decisiones,
        "verification_level": "EXTERNAL_METADATA_CANDIDATES_UNVERIFIED",
        "verified": False,
        "idempotent_replay": idempotent_replay,
        "requested_at": cotejo.requested_at.isoformat(),
        "completed_at": cotejo.completed_at.isoformat() if cotejo.completed_at else None,
    }


def _obtener_revision_para_cotejo(actor, project_id, source_id, review_id):
    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    hash_actual = fuente.derived_sha256 or fuente.sha256
    if fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED or not hash_actual:
        raise ErrorDominio("OCR_REQUIRED", "Se requiere texto extraído vigente para cotejar una referencia")
    revision = SourceBibliographyReview.objects.filter(
        pk=review_id, source=fuente, actor=actor,
    ).select_related("analysis").first()
    if revision is None:
        raise ErrorDominio("NOT_FOUND", "Revisión humana no encontrada en esta fuente")
    if revision.input_sha256 != hash_actual or revision.analysis.input_sha256 != hash_actual:
        raise ErrorDominio("VERSION_CONFLICT", "El PDF cambió; vuelve a analizar y seleccionar la referencia")
    if revision.output_sha256 != revision.analysis.output_sha256:
        raise ErrorDominio("VERSION_CONFLICT", "La revisión no coincide con el hash del análisis guardado")
    if revision.reference_id == "":
        if not revision.excerpt_id or not revision.excerpt_sha256 or not revision.reviewed_text.strip():
            raise ErrorDominio("VALIDATION_ERROR", "La revisión manual requiere extracto, hash y texto válido")
        extracto = ExtractoFuente.objects.filter(
            source=fuente, pk=revision.excerpt_id, page_no=revision.physical_page,
        ).first()
        if extracto is None:
            raise ErrorDominio("VERSION_CONFLICT", "El extracto manual ya no pertenece a esta fuente")
        if extracto.text_sha256 != revision.excerpt_sha256:
            raise ErrorDominio("VERSION_CONFLICT", "El extracto cambió; vuelve a seleccionar el texto")
        texto_revisado_limpio = " ".join(revision.reviewed_text.split())
        coincidencia_doi_rev = PATRON_DOI_EN_REFERENCIA.search(texto_revisado_limpio)
        doi_rev = _normalizar_doi(coincidencia_doi_rev.group(1)) if coincidencia_doi_rev else None
        coincidencia_anio_rev = re.search(
            r"(?:\(\s*((?:18|19|20|21)\d{2}[a-z]?)\s*\)|[,;.\s]((?:18|19|20|21)\d{2}[a-z]?)(?=[.;,\s)]|$))",
            texto_revisado_limpio,
            re.IGNORECASE,
        )
        anio_rev = (coincidencia_anio_rev.group(1) or coincidencia_anio_rev.group(2)) if coincidencia_anio_rev else None
        referencia = {
            "reference_id": "",
            "physical_page": revision.physical_page,
            "physical_pages": list(revision.physical_pages_json or [revision.physical_page]),
            "raw_text": revision.reviewed_text,
            "title": None,
            "authors": [],
            "year": anio_rev,
            "doi": doi_rev,
        }
    else:
        referencia = next(
            (item for item in revision.analysis.references_json if item.get("reference_id") == revision.reference_id),
            None,
        )
        if referencia is None or not referencia.get("raw_text"):
            raise ErrorDominio("VERSION_CONFLICT", "La referencia ya no pertenece al análisis guardado")
    if revision.physical_page < 1 or (
        fuente.page_count and any(pagina < 1 or pagina > fuente.page_count for pagina in revision.physical_pages_json)
    ):
        raise ErrorDominio("INTEGRITY_ERROR", "La referencia no conserva páginas físicas válidas")
    texto = " ".join(revision.reviewed_text.split())
    coincidencia_doi = PATRON_DOI_EN_REFERENCIA.search(texto)
    doi = _normalizar_doi(coincidencia_doi.group(1)) if coincidencia_doi else None
    consulta = doi or texto[:MAX_CROSSREF_BIBLIOGRAPHIC_QUERY_CHARS]
    if not doi and len(consulta) < 20:
        raise ErrorDominio("VALIDATION_ERROR", "La referencia seleccionada es demasiado breve para buscar en Crossref")
    tipo_consulta = "exact_doi" if doi else "bibliographic_reference_text"
    return fuente, revision, referencia, consulta, tipo_consulta


def _reservar_cotejo_bibliografico(actor, revision, idempotency_key, request_sha256, consulta, tipo_consulta):
    ahora = timezone.now()
    token = uuid4()
    with transaction.atomic():
        revision = SourceBibliographyReview.objects.select_for_update().get(pk=revision.pk)
        existente = SourceBibliographyLookup.objects.filter(
            review=revision, actor=actor, idempotency_key=idempotency_key,
        ).first()
        if existente:
            if existente.request_sha256 != request_sha256:
                raise ErrorDominio("VERSION_CONFLICT", "La clave de idempotencia ya se usó con otra consulta")
            if existente.status != SourceBibliographyLookup.Status.PENDING:
                return existente, None, True
            if existente.lease_expires_at and existente.lease_expires_at > ahora:
                return existente, None, False
            existente.lease_token = token
            existente.lease_expires_at = ahora + timedelta(seconds=DURACION_LEASE_CROSSREF_SEGUNDOS)
            existente.requested_at = ahora
            existente.updated_at = ahora
            existente.save(update_fields=["lease_token", "lease_expires_at", "requested_at", "updated_at"])
            return existente, token, False

        pendiente = SourceBibliographyLookup.objects.select_for_update().filter(
            review=revision, status=SourceBibliographyLookup.Status.PENDING,
        ).first()
        if pendiente and pendiente.lease_expires_at and pendiente.lease_expires_at > ahora:
            return pendiente, None, False
        if pendiente:
            pendiente.status = SourceBibliographyLookup.Status.SUPERSEDED
            pendiente.error_code = "LEASE_EXPIRED"
            pendiente.lease_token = None
            pendiente.lease_expires_at = None
            pendiente.completed_at = ahora
            pendiente.save(update_fields=[
                "status", "error_code", "lease_token", "lease_expires_at", "completed_at", "updated_at",
            ])

        cotejo = SourceBibliographyLookup.objects.create(
            review=revision, actor=actor, idempotency_key=idempotency_key,
            request_sha256=request_sha256,
            query_sha256=hashlib.sha256(consulta.encode("utf-8")).hexdigest(),
            query_characters=len(consulta), query_kind=tipo_consulta,
            status=SourceBibliographyLookup.Status.PENDING,
            lease_token=token,
            lease_expires_at=ahora + timedelta(seconds=DURACION_LEASE_CROSSREF_SEGUNDOS),
            requested_at=ahora,
        )
    return cotejo, token, False


def _finalizar_cotejo_bibliografico(cotejo, token, *, status, candidatos=None, error_code="", provider=None):
    ahora = timezone.now()
    with transaction.atomic():
        guardado = SourceBibliographyLookup.objects.select_for_update().filter(
            pk=cotejo.pk, status=SourceBibliographyLookup.Status.PENDING,
        ).first()
        if guardado is None:
            vigente = SourceBibliographyLookup.objects.get(pk=cotejo.pk)
            return _presentar_cotejo_bibliografico(vigente)
        if guardado.lease_token != token:
            return _presentar_cotejo_bibliografico(guardado)
        if not guardado.lease_expires_at or guardado.lease_expires_at <= ahora:
            guardado.status = SourceBibliographyLookup.Status.SUPERSEDED
            guardado.error_code = "LEASE_EXPIRED"
            guardado.lease_token = None
            guardado.lease_expires_at = None
            guardado.completed_at = ahora
            guardado.updated_at = ahora
            guardado.save(update_fields=[
                "status", "error_code", "lease_token", "lease_expires_at", "completed_at", "updated_at",
            ])
            return _presentar_cotejo_bibliografico(guardado)
        guardado.status = status
        guardado.candidates_json = candidatos or []
        guardado.error_code = error_code
        guardado.lease_token = None
        guardado.lease_expires_at = None
        guardado.completed_at = ahora
        guardado.updated_at = ahora
        campos = [
            "status", "candidates_json", "error_code", "lease_token", "lease_expires_at",
            "completed_at", "updated_at",
        ]
        if provider:
            guardado.provider = provider
            campos.append("provider")
        guardado.save(update_fields=campos)
        return _presentar_cotejo_bibliografico(guardado)


def cotejar_revision_bibliografica(actor, project_id, source_id, review_id, *, idempotency_key) -> dict:
    """Consulta Crossref (y DataCite como respaldo por DOI) sin alterar metadatos canónicos."""
    fuente, revision, referencia, consulta, tipo_consulta = _obtener_revision_para_cotejo(
        actor, project_id, source_id, review_id,
    )
    request_sha256 = _sha256_json({
        "review_id": str(revision.pk), "input_sha256": revision.input_sha256,
        "output_sha256": revision.output_sha256,
        "reviewed_text_sha256": hashlib.sha256(revision.reviewed_text.encode("utf-8")).hexdigest(),
        "query_sha256": hashlib.sha256(consulta.encode("utf-8")).hexdigest(),
        "query_kind": tipo_consulta,
    })
    cotejo, token, idempotente = _reservar_cotejo_bibliografico(
        actor, revision, idempotency_key, request_sha256, consulta, tipo_consulta,
    )
    if token is None:
        resultado = _presentar_cotejo_bibliografico(cotejo, idempotent_replay=idempotente)
        resultado["coalesced"] = cotejo.status == SourceBibliographyLookup.Status.PENDING
        return resultado

    proveedor_usado = "CROSSREF"
    try:
        if tipo_consulta == "exact_doi":
            try:
                registros = [obtener_registro_doi(consulta)]
            except ErrorDominio as exc_doi:
                if exc_doi.code != "NOT_FOUND":
                    raise
                proveedor_usado = "DATACITE"
                registros = [obtener_registro_datacite(consulta)]
        else:
            registros = buscar_registros_bibliograficos(consulta, cantidad=MAX_CANDIDATOS_CROSSREF)
        candidatos = [
            candidato for registro in registros
            if (candidato := _normalizar_candidato_crossref(registro, referencia)) is not None
        ]
        estado = (
            SourceBibliographyLookup.Status.COMPLETED if candidatos
            else SourceBibliographyLookup.Status.NO_MATCH
        )
        return _finalizar_cotejo_bibliografico(
            cotejo, token, status=estado, candidatos=candidatos, provider=proveedor_usado,
        )
    except ErrorDominio as exc:
        if exc.code == "NOT_FOUND":
            estado = SourceBibliographyLookup.Status.NOT_FOUND
        elif exc.code == "REGISTRY_UNAVAILABLE":
            estado = SourceBibliographyLookup.Status.UNAVAILABLE
        else:
            _finalizar_cotejo_bibliografico(
                cotejo, token, status=SourceBibliographyLookup.Status.FAILED,
                error_code=exc.code, provider=proveedor_usado,
            )
            raise
        return _finalizar_cotejo_bibliografico(
            cotejo, token, status=estado, error_code=exc.code, provider=proveedor_usado,
        )
    except Exception:
        _finalizar_cotejo_bibliografico(
            cotejo, token, status=SourceBibliographyLookup.Status.FAILED,
            error_code="UNEXPECTED_ERROR", provider=proveedor_usado,
        )
        raise


def listar_cotejos_bibliografia(
    actor, project_id, source_id, *, input_sha256: str, output_sha256: str, offset=0, limit=50,
):
    if (offset < 0 or offset > 100_000 or not 1 <= limit <= 50
            or not re.fullmatch(r"[0-9a-f]{64}", input_sha256)
            or not re.fullmatch(r"[0-9a-f]{64}", output_sha256)):
        raise ErrorDominio("VALIDATION_ERROR", "Hashes, offset o límite inválidos")
    fuente = _fuente(actor, project_id, source_id)
    analisis = SourceBibliographyAnalysis.objects.filter(
        source=fuente, input_sha256=input_sha256, output_sha256=output_sha256,
    ).first()
    if analisis is None:
        raise ErrorDominio("NOT_FOUND", "Análisis bibliográfico no encontrado para esos hashes")
    consulta = SourceBibliographyLookup.objects.filter(review__analysis=analisis).select_related(
        "review",
    ).prefetch_related("decisions").order_by("created_at", "pk")
    return {
        "source_id": str(fuente.pk), "input_sha256": input_sha256, "output_sha256": output_sha256,
        "offset": offset, "limit": limit, "total": consulta.count(),
        "lookups": [_presentar_cotejo_bibliografico(cotejo) for cotejo in consulta[offset:offset + limit]],
        "warning": "Las coincidencias literales son pistas de comparación; no verifican la referencia ni su contenido.",
    }


def crear_decision_cotejo_bibliografico(
    actor, project_id, source_id, lookup_id, *, decision: str, candidate_id: str | None,
    corrected_metadata: dict | None, note: str, idempotency_key,
) -> dict:
    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    if not isinstance(note, str) or len(note) > MAX_NOTA_DECISION_BIBLIOGRAFICA:
        raise ErrorDominio("VALIDATION_ERROR", "La nota no puede superar 1000 caracteres")
    metadatos_entrada = corrected_metadata or {}
    campos_permitidos = {"title", "authors", "year", "doi", "publication_venue", "url"}
    if not isinstance(metadatos_entrada, dict) or set(metadatos_entrada) - campos_permitidos:
        raise ErrorDominio("VALIDATION_ERROR", "Los metadatos corregidos contienen campos no permitidos")
    metadatos = {}
    for campo, valor in metadatos_entrada.items():
        if campo == "authors":
            if (not isinstance(valor, list) or len(valor) > 100
                    or any(not isinstance(item, str) or len(item) > 500 for item in valor)):
                raise ErrorDominio("VALIDATION_ERROR", "authors debe ser una lista válida de hasta 100 autores")
            metadatos["authors"] = [item.strip() for item in valor if item.strip()]
        elif campo == "year":
            if isinstance(valor, bool) or not isinstance(valor, (str, int)):
                raise ErrorDominio("VALIDATION_ERROR", "El campo year debe ser texto o entero de cuatro cifras")
            anio_txt = str(valor).strip()
            if len(anio_txt) > 20:
                raise ErrorDominio("VALIDATION_ERROR", "El campo year supera el límite permitido")
            if anio_txt and not re.fullmatch(r"(?:18|19|20|21)\d{2}[a-z]?", anio_txt, re.IGNORECASE):
                raise ErrorDominio("VALIDATION_ERROR", "El año corregido debe tener cuatro cifras y sufijo opcional")
            metadatos["year"] = anio_txt
        elif campo == "doi":
            if not isinstance(valor, str) or len(valor) > 2000:
                raise ErrorDominio("VALIDATION_ERROR", "El campo doi debe ser texto y respetar el límite")
            doi_txt = valor.strip()
            if doi_txt:
                if not re.fullmatch(
                    r"(?:doi\s*:\s*)?(?:https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/\S+",
                    doi_txt, re.IGNORECASE,
                ):
                    raise ErrorDominio("VALIDATION_ERROR", "El DOI corregido no tiene un formato reconocido")
                doi_limpio = _normalizar_doi(re.sub(r"^doi\s*:\s*", "", doi_txt, flags=re.IGNORECASE))
                if not doi_limpio:
                    raise ErrorDominio("VALIDATION_ERROR", "El DOI corregido no tiene un formato reconocido")
                metadatos["doi"] = doi_limpio
            else:
                metadatos["doi"] = ""
        else:
            if not isinstance(valor, str) or len(valor) > (2048 if campo == "url" else 2000):
                raise ErrorDominio("VALIDATION_ERROR", f"El campo {campo} debe ser texto y respetar el límite")
            metadatos[campo] = valor.strip()
    try:
        tipo_decision = SourceBibliographyDecision.Decision(decision)
    except ValueError as exc:
        raise ErrorDominio("VALIDATION_ERROR", "decision debe ser ACCEPT_CANDIDATE, REJECT_CANDIDATES o CORRECT_METADATA") from exc
    if tipo_decision == SourceBibliographyDecision.Decision.ACCEPT_CANDIDATE:
        if not candidate_id or metadatos:
            raise ErrorDominio("VALIDATION_ERROR", "Elegir candidato requiere candidate_id y no admite metadatos corregidos")
    elif tipo_decision == SourceBibliographyDecision.Decision.REJECT_CANDIDATES:
        if candidate_id or metadatos:
            raise ErrorDominio("VALIDATION_ERROR", "Rechazar candidatos no admite candidate_id ni correcciones")
    elif not any(bool(valor) for valor in metadatos.values()):
        raise ErrorDominio("VALIDATION_ERROR", "La decisión de corregir requiere al menos un campo de metadatos no vacío")

    huella = _sha256_json({
        "lookup_id": str(lookup_id), "decision": tipo_decision,
        "candidate_id": candidate_id or "", "corrected_metadata": metadatos, "note": note,
    })
    with transaction.atomic():
        cotejo = SourceBibliographyLookup.objects.select_for_update().filter(
            pk=lookup_id, review__source=fuente, review__actor=actor,
        ).select_related("review", "review__analysis").first()
        if cotejo is None:
            raise ErrorDominio("NOT_FOUND", "Cotejo bibliográfico no encontrado en esta fuente")
        hash_actual = fuente.derived_sha256 or fuente.sha256
        if (fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED
                or cotejo.review.input_sha256 != hash_actual
                or cotejo.review.analysis.output_sha256 != cotejo.review.output_sha256):
            raise ErrorDominio("VERSION_CONFLICT", "El PDF o análisis cambió; vuelve a cotejar la referencia")
        if cotejo.status not in {
            SourceBibliographyLookup.Status.COMPLETED,
            SourceBibliographyLookup.Status.NO_MATCH,
            SourceBibliographyLookup.Status.NOT_FOUND,
        }:
            raise ErrorDominio("CONFLICT", "El cotejo aún no tiene un resultado utilizable para decidir")
        if candidate_id and not any(candidato.get("candidate_id") == candidate_id for candidato in cotejo.candidates_json):
            raise ErrorDominio("NOT_FOUND", "El candidato no pertenece a este cotejo")
        existente = SourceBibliographyDecision.objects.filter(
            lookup=cotejo, actor=actor, idempotency_key=idempotency_key,
        ).first()
        if existente:
            if existente.request_sha256 != huella:
                raise ErrorDominio("VERSION_CONFLICT", "La clave de idempotencia ya se usó con otra decisión")
            return {**_presentar_decision_bibliografica(existente), "idempotent_replay": True}
        guardada = SourceBibliographyDecision.objects.create(
            lookup=cotejo, actor=actor, decision=tipo_decision,
            candidate_id=candidate_id or "", corrected_metadata_json=metadatos,
            note=note, idempotency_key=idempotency_key, request_sha256=huella,
        )
    return {**_presentar_decision_bibliografica(guardada), "idempotent_replay": False}


def listar_revisiones_bibliografia(
    actor, project_id, source_id, *, input_sha256: str, output_sha256: str, offset=0, limit=50,
) -> dict:
    if (offset < 0 or offset > 100_000 or not 1 <= limit <= 50
            or not re.fullmatch(r"[0-9a-f]{64}", input_sha256)
            or not re.fullmatch(r"[0-9a-f]{64}", output_sha256)):
        raise ErrorDominio("VALIDATION_ERROR", "Hashes, offset o límite inválidos")
    fuente = _fuente(actor, project_id, source_id)
    analisis = SourceBibliographyAnalysis.objects.filter(
        source=fuente, input_sha256=input_sha256, output_sha256=output_sha256,
    ).first()
    if analisis is None:
        raise ErrorDominio("NOT_FOUND", "Análisis bibliográfico no encontrado para esos hashes")
    consulta = SourceBibliographyReview.objects.filter(analysis=analisis).order_by("created_at", "pk")
    total = consulta.count()
    return {
        "source_id": str(fuente.pk), "input_sha256": input_sha256, "output_sha256": output_sha256,
        "offset": offset, "limit": limit, "total": total,
        "reviews": [_presentar_revision_bibliografia(revision) for revision in consulta[offset:offset + limit]],
    }


def crear_revision_bibliografia(
    actor, project_id, source_id, *, input_sha256: str, output_sha256: str,
    reference_id: str | None, excerpt_id: int | None, excerpt_sha256: str | None,
    start_char: int | None, end_char: int | None, reviewed_text: str, idempotency_key,
) -> dict:
    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    if fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED:
        raise ErrorDominio("OCR_REQUIRED", "Se requiere texto extraído completo para revisar una referencia")
    hash_actual = fuente.derived_sha256 or fuente.sha256
    if input_sha256 != hash_actual:
        raise ErrorDominio("VERSION_CONFLICT", "El PDF cambió; vuelve a analizar antes de guardar la revisión")
    if (not re.fullmatch(r"[0-9a-f]{64}", input_sha256)
            or not re.fullmatch(r"[0-9a-f]{64}", output_sha256)):
        raise ErrorDominio("VALIDATION_ERROR", "Los hashes de análisis deben ser SHA-256 en minúsculas")
    analisis = SourceBibliographyAnalysis.objects.filter(
        source=fuente, input_sha256=input_sha256, output_sha256=output_sha256,
    ).first()
    if analisis is None:
        raise ErrorDominio("VERSION_CONFLICT", "El análisis ya no coincide con el PDF o no existe")
    if not reviewed_text.strip() or len(reviewed_text) > 20_000:
        raise ErrorDominio("VALIDATION_ERROR", "El texto revisado debe contener de 1 a 20000 caracteres")

    if bool(reference_id) == bool(excerpt_id):
        raise ErrorDominio("VALIDATION_ERROR", "Indica una sugerencia o un extracto manual, pero no ambos")

    excerpt = None
    reference_id_normalizado = ""
    excerpt_hash_guardado = ""
    inicio_guardado = None
    fin_guardado = None
    if reference_id:
        if any(value is not None for value in (excerpt_sha256, start_char, end_char)):
            raise ErrorDominio("VALIDATION_ERROR", "Una sugerencia no admite offsets de extracto")
        referencia = next(
            (item for item in analisis.references_json if item.get("reference_id") == reference_id), None,
        )
        if referencia is None:
            raise ErrorDominio("NOT_FOUND", "La sugerencia no pertenece a este análisis")
        original_text = str(referencia.get("raw_text") or "")
        pagina_fisica = int(referencia.get("physical_page") or 0)
        paginas_fisicas = sorted(set(referencia.get("physical_pages") or [pagina_fisica]))
        reference_id_normalizado = reference_id
        if not original_text or pagina_fisica < 1:
            raise ErrorDominio("INTEGRITY_ERROR", "La sugerencia no tiene texto o página física válidos")
    else:
        if not excerpt_id or not excerpt_sha256 or start_char is None or end_char is None:
            raise ErrorDominio("VALIDATION_ERROR", "La selección manual requiere extracto, hash y rango")
        if any(value is not None for value in (reference_id,)):
            raise ErrorDominio("VALIDATION_ERROR", "La selección manual no admite reference_id")
        excerpt = ExtractoFuente.objects.filter(source=fuente, pk=excerpt_id).first()
        if excerpt is None:
            raise ErrorDominio("NOT_FOUND", "Extracto no encontrado en esta fuente")
        if excerpt.text_sha256 != excerpt_sha256:
            raise ErrorDominio("VERSION_CONFLICT", "El extracto cambió; vuelve a seleccionarlo")
        if (start_char < 0 or end_char <= start_char or end_char > len(excerpt.text)
                or excerpt.page_no < 1 or (fuente.page_count and excerpt.page_no > fuente.page_count)):
            raise ErrorDominio("VALIDATION_ERROR", "Rango o página física inválidos")
        original_text = excerpt.text[start_char:end_char]
        if not original_text.strip():
            raise ErrorDominio("VALIDATION_ERROR", "La selección manual no puede estar vacía")
        pagina_fisica = excerpt.page_no
        paginas_fisicas = [pagina_fisica]
        excerpt_hash_guardado = excerpt.text_sha256
        inicio_guardado = start_char
        fin_guardado = end_char

    if (fuente.page_count and any(pagina < 1 or pagina > fuente.page_count for pagina in paginas_fisicas)):
        raise ErrorDominio("INTEGRITY_ERROR", "La sugerencia referencia una página física fuera del PDF")
    decision = (
        SourceBibliographyReview.Decision.SELECTED
        if reviewed_text == original_text else SourceBibliographyReview.Decision.CORRECTED
    )
    huella_solicitud = _sha256_json({
        "input_sha256": input_sha256, "output_sha256": output_sha256,
        "reference_id": reference_id_normalizado, "excerpt_id": excerpt_id,
        "excerpt_sha256": excerpt_hash_guardado, "physical_page": pagina_fisica,
        "physical_pages": paginas_fisicas, "start_char": inicio_guardado,
        "end_char": fin_guardado, "original_text": original_text,
        "reviewed_text": reviewed_text,
    })
    with transaction.atomic():
        revision, creada = SourceBibliographyReview.objects.get_or_create(
            source=fuente, actor=actor, idempotency_key=idempotency_key,
            defaults={
                "analysis": analisis, "input_sha256": input_sha256, "output_sha256": output_sha256,
                "reference_id": reference_id_normalizado, "excerpt_id": excerpt_id,
                "excerpt_sha256": excerpt_hash_guardado, "physical_page": pagina_fisica,
                "physical_pages_json": paginas_fisicas, "start_char": inicio_guardado,
                "end_char": fin_guardado, "original_text": original_text,
                "reviewed_text": reviewed_text, "decision": decision,
                "request_sha256": huella_solicitud,
            },
        )
        if not creada and revision.request_sha256 != huella_solicitud:
            raise ErrorDominio("VERSION_CONFLICT", "La clave de idempotencia ya se usó con otra revisión")
    return {**_presentar_revision_bibliografia(revision), "idempotent_replay": not creada}


def obtener_fuente_bibliografia(actor, project_id, source_id, *, offset=0, limit=20) -> dict:
    if offset < 0 or not 1 <= limit <= 50:
        raise ErrorDominio("VALIDATION_ERROR", "Offset o límite inválido")
    fuente = _fuente(actor, project_id, source_id)
    analisis = SourceBibliographyAnalysis.objects.filter(source=fuente).order_by("-created_at").first()
    if analisis is None:
        raise ErrorDominio("NOT_FOUND", "Esta fuente aún no tiene análisis bibliográfico local")
    return _presentar(analisis, offset=offset, limit=limit)


def confirmar_ficha_bibliografica_fuente(actor, project_id, source_id, payload: dict) -> dict:
    """Cierre humano (Capa 3): confirma los metadatos bibliográficos canónicos del documento fuente."""
    from thesis.servicios.serializacion_fuentes import _presentar as _presentar_fuente

    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    if (
        fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED
        and not fuente.excerpts.exclude(text="").exists()
        and not fuente.segments.exclude(text="").exists()
    ):
        raise ErrorDominio(
            "OCR_REQUIRED",
            "Se requiere texto extraído antes de confirmar la ficha bibliográfica de la fuente",
        )
    if not isinstance(payload, dict):
        raise ErrorDominio("VALIDATION_ERROR", "El cuerpo de confirmación bibliográfica debe ser un objeto")

    titulo = str(payload.get("title") or "").strip()
    if not titulo or len(titulo) > 500:
        raise ErrorDominio("VALIDATION_ERROR", "El título confirmado debe tener entre 1 y 500 caracteres")

    autores_brutos = payload.get("authors")
    if autores_brutos is None:
        autores_brutos = []
    if (
        not isinstance(autores_brutos, list)
        or len(autores_brutos) > 100
        or any(not isinstance(item, str) or len(item) > 500 for item in autores_brutos)
    ):
        raise ErrorDominio("VALIDATION_ERROR", "authors debe ser una lista válida de hasta 100 autores")
    autores = [item.strip() for item in autores_brutos if item.strip()]

    anio_bruto = payload.get("publication_year")
    anio: int | None = None
    if anio_bruto not in (None, ""):
        if isinstance(anio_bruto, bool) or not isinstance(anio_bruto, (int, str)):
            raise ErrorDominio("VALIDATION_ERROR", "publication_year debe ser un año numérico de cuatro cifras")
        anio_txt = str(anio_bruto).strip()
        if not re.fullmatch(r"(?:18|19|20|21)\d{2}", anio_txt):
            raise ErrorDominio("VALIDATION_ERROR", "publication_year debe estar entre 1800 y 2199")
        anio = int(anio_txt)

    doi_bruto = str(payload.get("doi") or "").strip()
    doi: str | None = None
    if doi_bruto:
        if not re.fullmatch(
            r"(?:doi\s*:\s*)?(?:https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/\S+",
            doi_bruto, re.IGNORECASE,
        ):
            raise ErrorDominio("VALIDATION_ERROR", "El DOI confirmado no tiene un formato reconocido")
        doi = _normalizar_doi(re.sub(r"^doi\s*:\s*", "", doi_bruto, flags=re.IGNORECASE))
        if not doi or len(doi) > 255:
            raise ErrorDominio("VALIDATION_ERROR", "El DOI confirmado excede el límite o no es válido")

    venue = str(payload.get("publication_venue") or "").strip()
    if len(venue) > 255:
        raise ErrorDominio("VALIDATION_ERROR", "publication_venue no puede superar 255 caracteres")

    url_bruta = str(payload.get("landing_page_url") or "").strip()
    if url_bruta:
        if len(url_bruta) > 2048 or not re.match(r"^https?://", url_bruta, flags=re.IGNORECASE):
            raise ErrorDominio("VALIDATION_ERROR", "landing_page_url debe ser una URL http/https válida")

    resumen = str(payload.get("abstract") or "").strip()
    if len(resumen) > 10_000:
        raise ErrorDominio("VALIDATION_ERROR", "abstract no puede superar 10000 caracteres")

    origen = str(payload.get("confirmation_origin") or "MANUAL").strip().upper()
    if origen not in {"MANUAL", "PDF_EXTRACT", "EXTERNAL_LOOKUP"}:
        raise ErrorDominio("VALIDATION_ERROR", "confirmation_origin debe ser MANUAL, PDF_EXTRACT o EXTERNAL_LOOKUP")

    lookup_id = payload.get("lookup_id")
    if lookup_id is not None:
        if isinstance(lookup_id, bool) or not isinstance(lookup_id, int):
            raise ErrorDominio("VALIDATION_ERROR", "lookup_id debe ser un identificador entero válido")
        if not SourceBibliographyLookup.objects.filter(pk=lookup_id, review__source=fuente).exists():
            raise ErrorDominio("NOT_FOUND", "El cotejo indicado no pertenece a esta fuente")

    nota = str(payload.get("note") or "").strip()
    if len(nota) > MAX_NOTA_DECISION_BIBLIOGRAFICA:
        raise ErrorDominio("VALIDATION_ERROR", "La nota de confirmación no puede superar 1000 caracteres")

    with transaction.atomic():
        bloqueada = DocumentoFuente.objects.select_for_update().get(pk=fuente.pk)
        if doi and DocumentoFuente.objects.filter(
            project=bloqueada.project, doi__iexact=doi,
        ).exclude(pk=bloqueada.pk).exists():
            raise ErrorDominio("CONFLICT", "Ya existe otra fuente en este proyecto con ese DOI")
        detalles = dict(bloqueada.extraction_details_json or {})
        url_final = url_bruta or bloqueada.url or ""
        resumen_final = resumen if "abstract" in payload else (bloqueada.abstract or "")
        ficha = {
            "confirmed": True,
            "title": titulo,
            "authors": autores,
            "publication_year": anio,
            "doi": doi or "",
            "publication_venue": venue,
            "landing_page_url": url_final,
            "abstract": resumen_final,
            "confirmation_origin": origen,
            "lookup_id": lookup_id,
            "note": nota,
            "input_sha256": bloqueada.derived_sha256 or bloqueada.sha256 or "",
            "confirmed_by_id": actor.id,
            "confirmed_at": timezone.now().isoformat(),
        }
        detalles["confirmed_bibliography"] = ficha
        bloqueada.title = titulo
        bloqueada.authors_json = autores
        bloqueada.publication_year = anio
        bloqueada.doi = doi
        bloqueada.publication_venue = venue
        if url_bruta:
            bloqueada.url = url_bruta
        if "abstract" in payload:
            bloqueada.abstract = resumen
        bloqueada.extraction_details_json = detalles
        bloqueada.save(update_fields=[
            "title", "authors_json", "publication_year", "doi",
            "publication_venue", "url", "abstract", "extraction_details_json",
        ])
    return _presentar_fuente(bloqueada)


class ReferenciaBibliograficaIAItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_text: str = Field(min_length=5, max_length=4000)
    title: str = Field(default="", max_length=600)
    authors: list[str] = Field(default_factory=list, max_length=100)
    year: str | None = Field(default=None, max_length=20)
    doi: str | None = Field(default=None, max_length=255)
    publication_venue: str | None = Field(default=None, max_length=300)
    physical_page: int = Field(ge=1, le=2000)

    @field_validator("year", mode="before")
    @classmethod
    def _coercer_anio(cls, valor):
        if valor is None or isinstance(valor, bool):
            return None
        if isinstance(valor, (int, float)):
            return str(int(valor))
        if isinstance(valor, str):
            limpio = valor.strip()
            return limpio or None
        return valor

    @field_validator("title", mode="before")
    @classmethod
    def _coercer_titulo(cls, valor):
        if valor is None:
            return ""
        if isinstance(valor, str):
            return valor.strip()
        return valor

    @field_validator("doi", "publication_venue", mode="before")
    @classmethod
    def _coercer_texto_opcional(cls, valor):
        if valor is None or isinstance(valor, bool):
            return None
        if isinstance(valor, (int, float)):
            return str(valor)
        if isinstance(valor, str):
            limpio = valor.strip()
            return limpio or None
        return valor

    @field_validator("authors", mode="before")
    @classmethod
    def _coercer_autores(cls, valor):
        if valor is None:
            return []
        if isinstance(valor, str):
            return [parte.strip() for parte in re.split(r"[;\n]+", valor) if parte.strip()]
        if isinstance(valor, list):
            return [str(item).strip() for item in valor if item is not None and str(item).strip()]
        return valor

    @field_validator("physical_page", mode="before")
    @classmethod
    def _coercer_pagina_fisica(cls, valor):
        if isinstance(valor, str) and valor.strip().isdigit():
            return int(valor.strip())
        return valor


class ResultadoAsistenciaBibliografiaIA(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ReferenciaBibliograficaIAItem] = Field(default_factory=list, max_length=80)


def _obtener_adaptador_llm_actor(actor):
    config_personal = obtener_config_llm_usuario(actor)
    try:
        if config_personal is not None:
            provider, model, api_key, base_url = config_personal
            return obtener_adaptador_llm(
                provider_name=provider, api_key=api_key, model=model, base_url=base_url,
            )
        asegurar_proveedor_llm_disponible(actor)
        return obtener_adaptador_llm()
    except ErrorProveedorLLMNoDisponible as exc:
        raise ErrorDominio("PROVIDER_UNAVAILABLE", str(exc)) from exc


def _invocar_extraccion_bibliografica_ia(actor, mensajes: list[MensajeLLM]) -> tuple[ResultadoAsistenciaBibliografiaIA, dict]:
    adaptador = _obtener_adaptador_llm_actor(actor)
    try:
        resultado = adaptador.generar_estructurado(
            mensajes,
            ResultadoAsistenciaBibliografiaIA.model_json_schema(),
            timeout=45.0,
        )
        validado = ResultadoAsistenciaBibliografiaIA.model_validate(resultado.content_json)
    except ErrorLimiteSolicitudesProveedorLLM as exc:
        raise ErrorDominio("PROVIDER_RATE_LIMITED", str(exc)) from exc
    except ErrorTiempoAgotadoProveedorLLM as exc:
        raise ErrorDominio("PROVIDER_TIMEOUT", str(exc)) from exc
    except ErrorProveedorLLMNoDisponible as exc:
        raise ErrorDominio("PROVIDER_UNAVAILABLE", str(exc)) from exc
    except (ErrorSalidaLLMInvalida, ValidationError) as exc:
        raise ErrorDominio("OUTPUT_INVALID", f"La salida estructurada de IA no es válida: {exc}") from exc
    except ErrorLLM as exc:
        raise ErrorDominio("PROVIDER_ERROR", str(exc)) from exc
    return validado, {
        "provider": resultado.provider,
        "model": resultado.model,
        "usage": dict(resultado.usage or {}),
    }


def _serializar_items_ia(items: list[ReferenciaBibliograficaIAItem], *, paginas_permitidas: set[int]) -> list[dict]:
    serializados = []
    pagina_unica = next(iter(paginas_permitidas)) if len(paginas_permitidas) == 1 else None
    for item in items:
        pagina_fisica = pagina_unica if pagina_unica is not None else item.physical_page
        if pagina_fisica not in paginas_permitidas:
            raise ErrorDominio(
                "OUTPUT_INVALID",
                f"La IA reportó la página física {pagina_fisica}, fuera del rango analizado {sorted(paginas_permitidas)}",
            )
        raw_limpio = " ".join(item.raw_text.split()).strip()
        if not raw_limpio:
            continue
        anio_limpio = str(item.year).strip() if item.year else None
        if anio_limpio and not re.fullmatch(r"(?:18|19|20|21)\d{2}[a-z]?", anio_limpio, re.IGNORECASE):
            anio_limpio = None
        doi_limpio = _normalizar_doi(item.doi) if item.doi else None
        if not doi_limpio:
            m_doi = PATRON_DOI_EN_REFERENCIA.search(raw_limpio)
            doi_limpio = _normalizar_doi(m_doi.group(1)) if m_doi else None
        serializados.append({
            "raw_text": raw_limpio,
            "title": item.title.strip(),
            "authors": [a.strip() for a in item.authors if a and a.strip()],
            "year": anio_limpio,
            "doi": doi_limpio,
            "publication_venue": (item.publication_venue or "").strip(),
            "physical_page": pagina_fisica,
            "verified": False,
            "verification_level": "AI_ASSISTED_CANDIDATE_UNVERIFIED",
        })
    return serializados


def _validar_analisis_vigente_para_ia(actor, project_id, source_id, input_sha256: str, output_sha256: str):
    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    if fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED:
        raise ErrorDominio("OCR_REQUIRED", "La fuente requiere texto extraído completo antes de usar asistencia IA")
    hash_actual = fuente.derived_sha256 or fuente.sha256
    if input_sha256 != hash_actual:
        raise ErrorDominio("VERSION_CONFLICT", "El PDF cambió; vuelve a analizar la bibliografía antes de usar IA")
    analisis = SourceBibliographyAnalysis.objects.filter(
        source=fuente, input_sha256=input_sha256, output_sha256=output_sha256,
    ).first()
    if analisis is None:
        raise ErrorDominio("NOT_FOUND", "Análisis bibliográfico no encontrado para los hashes indicados")
    return fuente, analisis


def asistir_referencia_bibliografia_ia(
    actor,
    project_id,
    source_id,
    *,
    input_sha256: str,
    output_sha256: str,
    reference_id: str | None,
    raw_text: str,
    physical_page: int,
) -> dict:
    """Usa el LLM configurado del usuario para separar y estructurar un fragmento puntual."""
    fuente, _analisis = _validar_analisis_vigente_para_ia(
        actor, project_id, source_id, input_sha256, output_sha256,
    )
    if fuente.page_count and not 1 <= physical_page <= fuente.page_count:
        raise ErrorDominio("VALIDATION_ERROR", "La página física está fuera del PDF")
    texto_limpio = " ".join(raw_text.split()).strip()
    if len(texto_limpio) < 10:
        raise ErrorDominio("VALIDATION_ERROR", "El fragmento de referencia es demasiado corto")

    mensajes = [
        MensajeLLM(
            role="system",
            content=(
                "Eres un extractor bibliográfico estricto para TesisMCP. "
                "Tu tarea es limpiar, separar (si el fragmento contiene más de una referencia fusionada) "
                "y estructurar referencias bibliográficas ÚNICAMENTE a partir del texto entregado. "
                "Reglas inviolables: "
                "1) Prohibido inventar títulos, autores, años o DOIs que no aparezcan literalmente en el texto. "
                "2) Si un campo no aparece en el texto, déjalo vacío ('' o [] o null). "
                "3) Mantén exactamente physical_page igual a la página entregada."
            ),
        ),
        MensajeLLM(
            role="user",
            content=(
                f"[Página física {physical_page}]\n"
                f"Fragmento bibliográfico a separar y estructurar:\n{raw_text.strip()}"
            ),
        ),
    ]
    validado, meta_llm = _invocar_extraccion_bibliografica_ia(actor, mensajes)
    items = _serializar_items_ia(validado.items, paginas_permitidas={physical_page})
    return {
        "source_id": str(fuente.pk),
        "input_sha256": input_sha256,
        "output_sha256": output_sha256,
        "reference_id": reference_id,
        "mode": "SINGLE_REFERENCE",
        "pages_analyzed": [physical_page],
        "provider": meta_llm["provider"],
        "model": meta_llm["model"],
        "usage": meta_llm["usage"],
        "verification_level": "AI_ASSISTED_CANDIDATE_UNVERIFIED",
        "verified": False,
        "items": items,
    }


def asistir_paginas_bibliografia_ia(
    actor,
    project_id,
    source_id,
    *,
    input_sha256: str,
    output_sha256: str,
    pages: list[int],
) -> dict:
    """Extrae y estructura referencias de hasta 3 páginas físicas persistidas usando el LLM del usuario."""
    fuente, _analisis = _validar_analisis_vigente_para_ia(
        actor, project_id, source_id, input_sha256, output_sha256,
    )
    paginas_ordenadas = sorted(set(pages))
    if not 1 <= len(paginas_ordenadas) <= MAX_PAGINAS_IA_BIBLIOGRAFIA:
        raise ErrorDominio(
            "VALIDATION_ERROR",
            f"El análisis bibliográfico asistido por lote admite entre 1 y {MAX_PAGINAS_IA_BIBLIOGRAFIA} páginas físicas",
        )
    if fuente.page_count and any(p < 1 or p > fuente.page_count for p in paginas_ordenadas):
        raise ErrorDominio("VALIDATION_ERROR", "Una o más páginas físicas están fuera del PDF")

    extractos = list(
        ExtractoFuente.objects.filter(source=fuente, page_no__in=paginas_ordenadas)
        .order_by("page_no", "chunk_no")
    )
    if not extractos:
        raise ErrorDominio("NOT_FOUND", "No hay extractos de texto para las páginas seleccionadas")

    bloques_por_pagina: dict[int, list[str]] = {}
    for ex in extractos:
        if hashlib.sha256(ex.text.encode("utf-8")).hexdigest() != ex.text_sha256:
            raise ErrorDominio("INTEGRITY_ERROR", "El hash de un extracto no coincide con el texto persistido")
        bloques_por_pagina.setdefault(ex.page_no, []).append(ex.text)

    paginas_presentes = sorted(bloques_por_pagina)
    contenido_paginas = "\n\n".join(
        f"[Página física {pf}]\n" + "\n".join(bloques_por_pagina[pf])
        for pf in paginas_presentes
    )[:MAX_CARACTERES_IA_PAGINAS_BIBLIOGRAFIA]

    mensajes = [
        MensajeLLM(
            role="system",
            content=(
                "Eres un extractor bibliográfico estricto para TesisMCP. "
                "Extrae las referencias bibliográficas presentes en las páginas entregadas, una por elemento en 'items'. "
                "Reglas inviolables: "
                "1) Ignora párrafos del cuerpo principal si hubiera, subtítulos de categoría ('Libros', 'Tesis', etc.), encabezados o pies de página. "
                "2) Prohibido inventar títulos, autores, años o DOIs que no figuren en el texto entregado. "
                "3) Asigna a cada referencia la physical_page exacta del bloque [Página física N] donde inicia."
            ),
        ),
        MensajeLLM(
            role="user",
            content=f"Páginas físicas seleccionadas ({paginas_presentes}):\n\n{contenido_paginas}",
        ),
    ]
    validado, meta_llm = _invocar_extraccion_bibliografica_ia(actor, mensajes)
    items = _serializar_items_ia(validado.items, paginas_permitidas=set(paginas_presentes))
    return {
        "source_id": str(fuente.pk),
        "input_sha256": input_sha256,
        "output_sha256": output_sha256,
        "reference_id": None,
        "mode": "PAGE_BATCH",
        "pages_analyzed": paginas_presentes,
        "provider": meta_llm["provider"],
        "model": meta_llm["model"],
        "usage": meta_llm["usage"],
        "verification_level": "AI_ASSISTED_CANDIDATE_UNVERIFIED",
        "verified": False,
        "items": items,
    }
