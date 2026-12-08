"""Análisis bibliográfico opcional de PDFs ya incorporados."""

import hashlib
from pathlib import Path

from django.db import transaction

from thesis.integraciones.grobid import analizar_tei, procesar_texto_completo
from thesis.models import DocumentoFuente, SourceGrobidAnalysis
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.almacenamiento_archivos import ErrorIntegridadArchivo, materializar_archivo
from thesis.servicios.lease_documental import exigir_lease_documental_en_transaccion


def _fuente(actor, project_id, source_id, *, owner_only=False):
    proyecto = requerir_proyecto(actor, project_id, owner_only=owner_only)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    return fuente


def _sha256_archivo(ruta: Path) -> str:
    """Calcula el hash de un documento en bloques, sin cargarlo completo en memoria."""
    resumen_hash = hashlib.sha256()
    with ruta.open("rb") as archivo:
        while fragmento := archivo.read(1024 * 1024):
            resumen_hash.update(fragmento)
    return resumen_hash.hexdigest()


def _presentar(analysis: SourceGrobidAnalysis, *, offset=0, limit=20) -> dict:
    referencias = analysis.references_json
    return {
        "source_id": str(analysis.source_id), "input_sha256": analysis.input_sha256,
        "tei_sha256": analysis.tei_sha256,
        "extracted_title": analysis.extracted_title,
        "extracted_authors": analysis.extracted_authors_json,
        "reference_count": len(referencias), "reference_offset": offset,
        "references": referencias[offset:offset + limit],
        "verification_level": "MACHINE_EXTRACTED_UNVERIFIED",
        "cover_metadata_verified": False, "references_verified": False,
    }


def analyze_fuente_grobid(actor, project_id, source_id) -> dict:
    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    if fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED or not fuente.storage_key:
        raise ErrorDominio("VALIDATION_ERROR", "La fuente requiere un PDF con texto antes del análisis GROBID")
    clave_almacenamiento = fuente.derived_storage_key or fuente.storage_key
    expected_sha = fuente.derived_sha256 or fuente.sha256
    existente = SourceGrobidAnalysis.objects.filter(source=fuente, input_sha256=expected_sha).first()
    if existente:
        return {**_presentar(existente), "analysis_status": "ALREADY_ANALYZED"}
    try:
        with materializar_archivo(clave_almacenamiento, sha256_esperado=expected_sha) as ruta:
            tei = procesar_texto_completo(ruta)
    except (ErrorIntegridadArchivo, OSError, ValueError) as exc:
        raise ErrorDominio("PDF_UNREADABLE", "El PDF no está disponible o no coincide con su hash") from exc
    analizado = analizar_tei(tei)
    try:
        xml = tei.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ErrorDominio("GROBID_FAILED", "GROBID devolvió TEI con codificación inválida") from exc
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        analysis, _ = SourceGrobidAnalysis.objects.update_or_create(
            source=fuente,
            defaults={"input_sha256": expected_sha, "tei_sha256": hashlib.sha256(tei).hexdigest(),
                      "tei_xml": xml, "extracted_title": analizado["title"],
                      "extracted_authors_json": analizado["authors"], "references_json": analizado["references"]},
        )
    return {**_presentar(analysis), "analysis_status": "ANALYZED"}


def obtener_fuente_grobid(actor, project_id, source_id, *, offset=0, limit=20) -> dict:
    if offset < 0 or not 1 <= limit <= 50:
        raise ErrorDominio("VALIDATION_ERROR", "Offset o límite inválido")
    fuente = _fuente(actor, project_id, source_id)
    analysis = SourceGrobidAnalysis.objects.filter(source=fuente).first()
    if analysis is None:
        raise ErrorDominio("NOT_FOUND", "Esta fuente aún no tiene análisis GROBID")
    return _presentar(analysis, offset=offset, limit=limit)
