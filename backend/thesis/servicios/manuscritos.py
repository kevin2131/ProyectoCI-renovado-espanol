"""Borradores DOCX: original, texto convertido y campos de cita declarados."""

import hashlib
import tempfile
import uuid
from pathlib import Path

from django.db import transaction

from thesis.integraciones.docx import MAX_DOCX_BYTES, convertir_docx, inspeccionar_docx
from thesis.models import ManuscriptCitation, ManuscriptDocument
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.lease_documental import exigir_lease_documental_en_transaccion
from thesis.servicios.almacenamiento_archivos import (
    ErrorIntegridadArchivo,
    eliminar_archivo,
    guardar_archivo_desde_ruta,
    materializar_archivo,
    validar_clave_storage,
)


def _presentar(manuscript: ManuscriptDocument, *, include_text: bool = False) -> dict:
    resultado = {
        "manuscript_id": str(manuscript.id), "project_id": str(manuscript.project_id),
        "label": manuscript.label, "sha256": manuscript.sha256,
        "format": "DOCX", "citation_count": manuscript.citations.count(),
        "processing_status": manuscript.processing_status,
        "citation_verification": "FIELDS_ONLY_UNVERIFIED", "created_at": manuscript.created_at.isoformat(),
    }
    if include_text:
        resultado["markdown"] = manuscript.markdown
        resultado["citations"] = [
            {"kind": cita.kind, "part_name": cita.part_name,
             "paragraph_index": cita.paragraph_index, "display_text": cita.display_text,
             "field_code": cita.field_code, "citation_items": cita.citation_items,
             "verified_against_source": False}
            for cita in manuscript.citations.order_by("id")
        ]
    return resultado


def subir_docx_pendiente(actor, project_id, label: str, uploaded_file, *, storage_key_verificado=None) -> dict:
    """Guarda bytes y encola la conversión sin cargar Docling en la petición."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    label = label.strip()
    if not label or len(label) > 300:
        raise ErrorDominio("VALIDATION_ERROR", "La etiqueta del borrador debe tener entre 1 y 300 caracteres")
    carpeta = Path(tempfile.gettempdir()) / "tesismcp-manuscripts"
    carpeta.mkdir(parents=True, exist_ok=True)
    temporal = carpeta / f"upload-{uuid.uuid4().hex}.part"
    resumen_hash = hashlib.sha256()
    tamano = 0
    try:
        with temporal.open("wb") as salida:
            for fragmento in uploaded_file.chunks():
                tamano += len(fragmento)
                if tamano > MAX_DOCX_BYTES:
                    raise ErrorDominio("VALIDATION_ERROR", "El DOCX supera el límite local de carga")
                salida.write(fragmento)
                resumen_hash.update(fragmento)
        with temporal.open("rb") as saved:
            encabezado = saved.read(4)
        if not tamano or encabezado != b"PK\x03\x04":
            raise ErrorDominio("DOCX_UNREADABLE", "El archivo no tiene cabecera DOCX válida")
        duplicado = ManuscriptDocument.objects.filter(project=proyecto, sha256=resumen_hash.hexdigest()).first()
        if duplicado:
            if duplicado.processing_status == ManuscriptDocument.ProcessingStatus.READY:
                return {**_presentar(duplicado), "upload_status": "DUPLICATE_DOCX"}
            from thesis.servicios.trabajos_documentales import encolar_manuscrito_trabajo
            return {**_presentar(duplicado), "upload_status": "DOCX_QUEUED",
                    "job": encolar_manuscrito_trabajo(actor, proyecto.id, duplicado.id)}
        manuscrito = ManuscriptDocument(project=proyecto, label=label, sha256=resumen_hash.hexdigest(), markdown="",
                                        processing_status=ManuscriptDocument.ProcessingStatus.QUEUED)
        clave = f"manuscripts/{proyecto.id}/{manuscrito.id}.docx"
        storage_key = (
            validar_clave_storage(storage_key_verificado)
            if storage_key_verificado else guardar_archivo_desde_ruta(clave, temporal)
        )
        manuscrito.storage_key = storage_key
        try:
            with transaction.atomic():
                manuscrito.save()
                from thesis.servicios.trabajos_documentales import encolar_manuscrito_trabajo
                trabajo = encolar_manuscrito_trabajo(actor, proyecto.id, manuscrito.id)
        except Exception:
            eliminar_archivo(storage_key)
            raise
        return {**_presentar(manuscrito), "upload_status": "DOCX_QUEUED", "job": trabajo}
    finally:
        temporal.unlink(missing_ok=True)


def procesar_pendiente_docx(actor, project_id, manuscript_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    manuscrito = ManuscriptDocument.objects.filter(project=proyecto, pk=manuscript_id).first()
    if manuscrito is None:
        raise ErrorDominio("NOT_FOUND", "Borrador no encontrado")
    if manuscrito.processing_status == ManuscriptDocument.ProcessingStatus.READY:
        return {**_presentar(manuscrito), "processing_status": "READY"}
    if manuscrito.processing_status != ManuscriptDocument.ProcessingStatus.QUEUED:
        raise ErrorDominio("VERSION_CONFLICT", "El borrador no está pendiente de conversión")
    try:
        with materializar_archivo(manuscrito.storage_key, sha256_esperado=manuscrito.sha256) as ruta:
            citas = inspeccionar_docx(ruta)
            markdown = convertir_docx(ruta)
    except (ErrorIntegridadArchivo, OSError, ValueError) as exc:
        raise ErrorDominio("DOCX_UNREADABLE", "El borrador no está disponible o cambió") from exc
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        manuscrito = ManuscriptDocument.objects.select_for_update().get(pk=manuscrito.pk)
        if manuscrito.processing_status == ManuscriptDocument.ProcessingStatus.READY:
            return {**_presentar(manuscrito), "processing_status": "READY"}
        if manuscrito.processing_status != ManuscriptDocument.ProcessingStatus.QUEUED:
            raise ErrorDominio("VERSION_CONFLICT", "El borrador ya fue convertido")
        manuscrito.markdown = markdown
        manuscrito.processing_status = ManuscriptDocument.ProcessingStatus.READY
        manuscrito.save(update_fields=["markdown", "processing_status"])
        ManuscriptCitation.objects.bulk_create([ManuscriptCitation(manuscript=manuscrito, **elemento) for elemento in citas])
    return {**_presentar(manuscrito), "processing_status": "READY"}


def listar_manuscritos(actor, project_id) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id)
    return [_presentar(elemento) for elemento in ManuscriptDocument.objects.filter(project=proyecto).order_by("-created_at")]


def obtener_manuscrito(actor, project_id, manuscript_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    manuscrito = ManuscriptDocument.objects.filter(project=proyecto, pk=manuscript_id).first()
    if manuscrito is None:
        raise ErrorDominio("NOT_FOUND", "Borrador no encontrado")
    return _presentar(manuscrito, include_text=True)


def leer_manuscrito_seccion(actor, project_id, manuscript_id, *, offset: int = 0, limit: int = 5000) -> dict:
    if offset < 0 or not 1 <= limit <= 20000:
        raise ErrorDominio("VALIDATION_ERROR", "Offset o límite inválido")
    proyecto = requerir_proyecto(actor, project_id)
    manuscrito = ManuscriptDocument.objects.filter(project=proyecto, pk=manuscript_id).first()
    if manuscrito is None:
        raise ErrorDominio("NOT_FOUND", "Borrador no encontrado")
    return {
        **_presentar(manuscrito), "markdown": manuscrito.markdown[offset:offset + limit],
        "offset": offset, "next_offset": min(offset + limit, len(manuscrito.markdown)),
        "total_characters": len(manuscrito.markdown),
    }


def listar_manuscrito_citas(actor, project_id, manuscript_id, *, offset: int = 0, limit: int = 20) -> dict:
    if offset < 0 or not 1 <= limit <= 50:
        raise ErrorDominio("VALIDATION_ERROR", "Offset o límite inválido")
    proyecto = requerir_proyecto(actor, project_id)
    manuscrito = ManuscriptDocument.objects.filter(project=proyecto, pk=manuscript_id).first()
    if manuscrito is None:
        raise ErrorDominio("NOT_FOUND", "Borrador no encontrado")
    consulta = manuscrito.citations.order_by("id")
    return {
        "manuscript_id": str(manuscrito.id), "total_citations": consulta.count(),
        "offset": offset,
        "citations": [{
            "kind": cita.kind, "part_name": cita.part_name,
            "paragraph_index": cita.paragraph_index, "display_text": cita.display_text,
            "field_code": cita.field_code, "citation_items": cita.citation_items,
            "verified_against_source": False,
        } for cita in consulta[offset:offset + limit]],
    }
