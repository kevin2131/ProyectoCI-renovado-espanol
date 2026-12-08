"""Incorporación de registros OpenAlex y evidencia textual localizada."""

import hashlib
from contextlib import ExitStack
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path

from django.db import transaction
from django.db.models import Count, Max

from thesis.integraciones.openalex import obtener_trabajo
from thesis.integraciones.ocr import MAX_PAGINAS_OCR_POR_TRABAJO, crear_pdf_con_busqueda, medir_confianza_ocr
from thesis.integraciones.pdf import (
    MAX_PDF_BYTES,
    descargar_pdf,
    extraer_paginas,
    inspeccionar_paginas_escaneadas_y_blancas,
)
from thesis.integraciones.disposicion_pdf import (
    MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
    _version_docling,
    extraer_paginas_pdf_estructuradas,
    disposicion_pdf_disponible,
)
from thesis.models import DocumentJob, DocumentoFuente, ExtractoFuente, SegmentoFuente
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.serializacion_fuentes import _presentar
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.almacenamiento_archivos import (
    ErrorIntegridadArchivo,
    abrir_archivo,
    eliminar_archivo,
    guardar_archivo_desde_ruta,
    hash_archivo,
    materializar_archivo,
    validar_clave_storage,
)
from thesis.servicios.lease_documental import (
    eliminar_salida_documental_segura,
    exigir_lease_documental_en_transaccion,
    registrar_salida_documental,
    token_ejecucion_documental,
)


def _sha256_archivo(path: Path) -> str:
    resumen_hash = hashlib.sha256()
    with path.open("rb") as archivo_fuente:
        for fragmento in iter(lambda: archivo_fuente.read(1024 * 1024), b""):
            resumen_hash.update(fragmento)
    return resumen_hash.hexdigest()


def _analizar_fisico_pagina_seleccion(value: str | None, *, limit: int, label: str) -> list[int]:
    if not value or not value.strip():
        raise ErrorDominio("VALIDATION_ERROR", f"Seleccione al menos una página física para {label}")
    paginas: set[int] = set()
    for token in value.split(","):
        token = token.strip()
        if not token:
            continue
        partes = token.split("-", maxsplit=1)
        try:
            inicio = int(partes[0].strip())
            fin = int(partes[1].strip()) if len(partes) == 2 else inicio
        except ValueError as exc:
            raise ErrorDominio("VALIDATION_ERROR", f"Formato inválido de páginas para {label}") from exc
        if inicio < 1 or fin < inicio or fin - inicio >= limit:
            raise ErrorDominio("VALIDATION_ERROR", f"La selección de {label} debe tener como máximo {limit} páginas")
        paginas.update(range(inicio, fin + 1))
        if len(paginas) > limit:
            raise ErrorDominio("VALIDATION_ERROR", f"La selección de {label} debe tener como máximo {limit} páginas")
    if not paginas:
        raise ErrorDominio("VALIDATION_ERROR", f"Seleccione al menos una página física para {label}")
    return sorted(paginas)


def _actualizar_fuente_progreso(source_id, key: str, progress: dict) -> None:
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        fuente = DocumentoFuente.objects.select_for_update().filter(pk=source_id).first()
        if fuente is None:
            return
        details = dict(fuente.extraction_details_json or {})
        details[key] = progress
        fuente.extraction_details_json = details
        fuente.save(update_fields=["extraction_details_json"])


def _actualizar_progreso_disposicion_ocr(source_id, progress: dict) -> None:
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        fuente = DocumentoFuente.objects.select_for_update().filter(pk=source_id).first()
        if fuente is None:
            return
        details = dict(fuente.extraction_details_json or {})
        progreso_ocr = dict(details.get("ocr_progress") or {})
        progreso_ocr.update({
            "stage": progress.get("stage", "STRUCTURING_LAYOUT"),
            "engine": "Docling CPU",
            "structure_completed_count": progress.get("completed_count", 0),
            "structure_total_count": progress.get("requested_count", 0),
            "table_count": progress.get("table_count", 0),
        })
        details["ocr_progress"] = progreso_ocr
        details["pdf_layout_progress"] = progress
        fuente.extraction_details_json = details
        fuente.save(update_fields=["extraction_details_json"])




def _extracto_filas(fuente: DocumentoFuente, paginas: list[tuple[int, str]]) -> Iterator[ExtractoFuente]:
    numero_fragmento = 0
    for numero_pagina, texto_pagina in paginas:
        for desplazamiento in range(0, len(texto_pagina), 4000):
            contenido = texto_pagina[desplazamiento:desplazamiento + 4000].strip()
            if contenido:
                numero_fragmento += 1
                yield ExtractoFuente(
                    source=fuente, chunk_no=numero_fragmento, page_no=numero_pagina,
                    text=contenido, text_sha256=hashlib.sha256(contenido.encode("utf-8")).hexdigest(),
                )


def _crear_extractos_en_lotes(fuente: DocumentoFuente, paginas: list[tuple[int, str]], *, tamano_lote: int = 500) -> None:
    lote = []
    for extracto in _extracto_filas(fuente, paginas):
        lote.append(extracto)
        if len(lote) == tamano_lote:
            ExtractoFuente.objects.bulk_create(lote, batch_size=tamano_lote)
            lote.clear()
    if lote:
        ExtractoFuente.objects.bulk_create(lote, batch_size=tamano_lote)


def _registrar_trabajo_openalex(project, work: dict) -> DocumentoFuente:
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        fuente, creado = DocumentoFuente.objects.get_or_create(
            project=project, openalex_id=work["openalex_id"],
            defaults={
                "record_provider": DocumentoFuente.RecordProvider.OPENALEX,
                "metadata_origin": DocumentoFuente.MetadataOrigin.PROVIDER_API,
                "provider_record_id": work["openalex_id"].rsplit("/", 1)[-1],
                "title": work["title"], "authors_json": work["authors"],
                "publication_year": work["publication_year"], "doi": work["doi"],
                "url": work["landing_page_url"], "pdf_url": work["pdf_url"],
                "openalex_retracted": work.get("openalex_retracted"),
                "verification_status": DocumentoFuente.Status.REJECTED if work.get("openalex_retracted") is True else DocumentoFuente.Status.METADATA_CHECKED,
            },
        )
        if not creado and fuente.openalex_retracted != work.get("openalex_retracted"):
            fuente.openalex_retracted = work.get("openalex_retracted")
            if fuente.openalex_retracted is True:
                fuente.verification_status = DocumentoFuente.Status.REJECTED
            fuente.save(update_fields=["openalex_retracted", "verification_status"])
    return fuente


def encolar_openalex_fuente(actor, project_id, openalex_id: str) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    work = obtener_trabajo(openalex_id)
    fuente = _registrar_trabajo_openalex(proyecto, work)
    if fuente.openalex_retracted is True:
        return _presentar(fuente, download_status="RETRACTED_IN_OPENALEX")
    if fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED:
        return _presentar(fuente, download_status="ALREADY_EXTRACTED")
    if fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED:
        return _presentar(fuente, download_status="OCR_REQUIRED")
    if not fuente.pdf_url:
        return _presentar(fuente, download_status="NO_PDF_LINK")
    from thesis.servicios.trabajos_documentales import encolar_documento_trabajo
    trabajo = encolar_documento_trabajo(actor, proyecto.id, fuente.id, "OPENALEX_PDF")
    return {**_presentar(fuente, download_status="PDF_QUEUED"), "job": trabajo}


def importar_openalex_fuente(actor, project_id, openalex_id: str) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    trabajo = obtener_trabajo(openalex_id)
    fuente = _registrar_trabajo_openalex(proyecto, trabajo)
    if fuente.openalex_retracted is True:
        return _presentar(fuente, download_status="RETRACTED_IN_OPENALEX")
    if fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED:
        return _presentar(fuente, download_status="ALREADY_EXTRACTED")
    if fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED:
        return _presentar(fuente, download_status="OCR_REQUIRED")
    if not fuente.pdf_url:
        return _presentar(fuente, download_status="NO_PDF_LINK")

    temporal = Path(tempfile.gettempdir()) / f"tesismcp-openalex-{fuente.id}-{uuid.uuid4().hex}.pdf"
    storage_key = None
    guardado = False
    try:
        resumen_hash = descargar_pdf(fuente.pdf_url, temporal)
        cantidad, paginas = extraer_paginas(temporal)
        if not paginas:
            return _presentar(fuente, download_status="PDF_WITHOUT_EXTRACTABLE_TEXT")
        duplicado = DocumentoFuente.objects.filter(project=proyecto, sha256=resumen_hash).exclude(pk=fuente.pk).first()
        if duplicado:
            return _presentar(fuente, download_status=f"DUPLICATE_PDF:{duplicado.id}")
        token = token_ejecucion_documental()
        storage_key_solicitado = (f"sources/{proyecto.id}/{fuente.id}.{token}.openalex.pdf"
                                  if token else f"sources/{proyecto.id}/{fuente.id}.pdf")
        registrar_salida_documental(storage_key_solicitado)
        storage_key = guardar_archivo_desde_ruta(storage_key_solicitado, temporal)
        guardado = True
        try:
            with transaction.atomic():
                exigir_lease_documental_en_transaccion()
                fuente.storage_key = storage_key
                fuente.sha256 = resumen_hash
                fuente.mime_type = "application/pdf"
                fuente.page_count = cantidad
                fuente.verification_status = DocumentoFuente.Status.TEXT_CHECKED
                fuente.extraction_state = DocumentoFuente.ExtractionState.EXTRACTED
                fuente.extraction_method = DocumentoFuente.ExtractionMethod.POPPLER
                fuente.extraction_details_json = {
                    "parser": "Poppler", "pages_with_digital_text": [pagina for pagina, _ in paginas],
                    "physical_page_count": cantidad, "ocr_required_pages": cantidad - len(paginas),
                    "selective_ocr": len(paginas) < cantidad, "original_preserved": True,
                }
                if len(paginas) < cantidad:
                    fuente.verification_status = DocumentoFuente.Status.OCR_REQUIRED
                    fuente.extraction_state = DocumentoFuente.ExtractionState.OCR_REQUIRED
                fuente.save(update_fields=["storage_key", "sha256", "mime_type", "page_count", "verification_status",
                                           "extraction_method", "extraction_state", "extraction_details_json"])
                fuente.excerpts.all().delete()
                _crear_extractos_en_lotes(fuente, paginas)
        except Exception:
            eliminar_salida_documental_segura(storage_key)
            raise
        return _presentar(fuente, download_status="OCR_REQUIRED" if fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED else "PDF_EXTRACTED")
    except ErrorDominio as exc:
        return _presentar(fuente, download_status=f"{exc.code}: {exc.message}")
    finally:
        if guardado and storage_key and token_ejecucion_documental():
            # Un error posterior al commit no debe borrar un objeto ya enlazado.
            eliminar_salida_documental_segura(storage_key)
        temporal.unlink(missing_ok=True)


def _validar_modo_pdf(
    pdf_text_mode: str, pdf_layout_pages: str | list[int] | None, *, es_pdf: bool,
) -> tuple[str, list[int]]:
    if pdf_text_mode not in {"READING_ORDER", "LAYOUT"} or (not es_pdf and pdf_text_mode != "READING_ORDER"):
        raise ErrorDominio("VALIDATION_ERROR", "El modo de extracción PDF no es válido para este archivo")
    if pdf_text_mode == "LAYOUT":
        if not disposicion_pdf_disponible():
            raise ErrorDominio("PDF_LAYOUT_UNAVAILABLE", "El worker no tiene habilitado Docling para extracción estructural")
        if isinstance(pdf_layout_pages, list):
            if (not pdf_layout_pages
                    or any(isinstance(p, bool) or not isinstance(p, int) or p < 1 for p in pdf_layout_pages)):
                raise ErrorDominio("VALIDATION_ERROR", "Formato inválido de páginas para análisis estructural")
            seleccion = sorted(set(pdf_layout_pages))
            if len(seleccion) > MAX_PAGINAS_MAQUETACION_POR_TRABAJO:
                raise ErrorDominio(
                    "VALIDATION_ERROR",
                    f"La selección de análisis estructural debe tener como máximo {MAX_PAGINAS_MAQUETACION_POR_TRABAJO} páginas",
                )
            return "LAYOUT", seleccion
        return "LAYOUT", _analizar_fisico_pagina_seleccion(
            pdf_layout_pages, limit=MAX_PAGINAS_MAQUETACION_POR_TRABAJO, label="análisis estructural",
        )
    has_layout_pages = (
        bool(pdf_layout_pages) if isinstance(pdf_layout_pages, list)
        else bool(pdf_layout_pages and pdf_layout_pages.strip())
    )
    if has_layout_pages:
        raise ErrorDominio("VALIDATION_ERROR", "Solo seleccione páginas estructurales cuando elija el modo LAYOUT")
    return "READING_ORDER", []


def _detalles_iniciales_extraccion(extension: str, pdf_text_mode: str, paginas_maquetadas: list[int] | None) -> dict:
    if extension != ".pdf":
        return {"pdf_text_mode": None, "pdf_layout_pages_requested": [], "pdf_progress": None, "pdf_layout_progress": None}
    return {
        "pdf_text_mode": pdf_text_mode,
        "pdf_layout_pages_requested": paginas_maquetadas or [],
        "pdf_progress": {
            "stage": "QUEUED",
            "completed_count": 0,
            "requested_count": len(paginas_maquetadas) if paginas_maquetadas else None,
            "engine": "Poppler" if not paginas_maquetadas else "Poppler + Docling CPU",
            "requested_pages": paginas_maquetadas or [],
        },
        "pdf_layout_progress": (
            {
                "stage": "QUEUED",
                "requested_pages": paginas_maquetadas,
                "requested_count": len(paginas_maquetadas),
                "completed_count": 0,
                "table_count": 0,
                "page_limit": MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
                "engine": "Docling CPU",
            }
            if paginas_maquetadas
            else None
        ),
    }


def subir_fuente_pendiente(
    actor, project_id, label: str, uploaded_file, *,
    pdf_text_mode: str = "READING_ORDER", pdf_layout_pages: str | None = None,
    storage_key_verificado: str | None = None,
) -> dict:
    """Conserva un PDF/DOCX/PPTX/XLSX original; extracción estructural va al worker."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    label = label.strip()
    if not label or len(label) > 300:
        raise ErrorDominio("VALIDATION_ERROR", "La etiqueta debe tener entre 1 y 300 caracteres")
    nombre_archivo = Path(getattr(uploaded_file, "name", "")).name
    extension = Path(nombre_archivo).suffix.lower()
    mime_by_extension = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    if extension not in mime_by_extension:
        raise ErrorDominio("UNSUPPORTED_FORMAT", "Solo se admiten archivos PDF, DOCX, PPTX y XLSX")
    pdf_text_mode, paginas_maquetadas_lista = _validar_modo_pdf(
        pdf_text_mode, pdf_layout_pages, es_pdf=(extension == ".pdf"),
    )
    paginas_maquetadas = paginas_maquetadas_lista or None
    tipo_trabajo = DocumentJob.Kind.PDF_EXTRACT if extension == ".pdf" else DocumentJob.Kind.FORMAT_EXTRACT
    carpeta = Path(tempfile.gettempdir()) / "tesismcp-sources"
    carpeta.mkdir(parents=True, exist_ok=True)
    temporal = carpeta / f"upload-{uuid.uuid4().hex}.part"
    resumen_hash = hashlib.sha256()
    tamano = 0
    try:
        with temporal.open("wb") as salida:
            for fragmento in uploaded_file.chunks():
                tamano += len(fragmento)
                if tamano > MAX_PDF_BYTES:
                    max_mib = max(1, MAX_PDF_BYTES // (1024 * 1024))
                    raise ErrorDominio("VALIDATION_ERROR", f"El archivo supera el límite local configurado de {max_mib} MiB")
                salida.write(fragmento)
                resumen_hash.update(fragmento)
        with temporal.open("rb") as saved:
            encabezado = saved.read(5)
        if extension == ".pdf" and encabezado != b"%PDF-":
            raise ErrorDominio("VALIDATION_ERROR", "El archivo no tiene cabecera PDF")
        if extension != ".pdf" and encabezado[:2] != b"PK":
            raise ErrorDominio("INVALID_DOCUMENT", "El archivo Office debe ser un paquete OOXML ZIP")
        duplicado = DocumentoFuente.objects.filter(project=proyecto, sha256=resumen_hash.hexdigest()).first()
        if duplicado:
            if duplicado.verification_status == DocumentoFuente.Status.PENDING_EXTRACTION:
                from thesis.servicios.trabajos_documentales import encolar_documento_trabajo

                with transaction.atomic():
                    duplicado_bloqueado = DocumentoFuente.objects.select_for_update().get(pk=duplicado.pk)
                    if duplicado_bloqueado.verification_status == DocumentoFuente.Status.PENDING_EXTRACTION:
                        trabajo_activo = DocumentJob.objects.filter(
                            source=duplicado_bloqueado,
                            kind=tipo_trabajo,
                            status__in=[DocumentJob.Status.QUEUED, DocumentJob.Status.RUNNING],
                        ).exists()
                        if not trabajo_activo:
                            detalles_actualizados = dict(duplicado_bloqueado.extraction_details_json or {})
                            detalles_actualizados.pop("last_error_code", None)
                            detalles_actualizados.pop("last_error_message", None)
                            detalles_actualizados.update(
                                _detalles_iniciales_extraccion(extension, pdf_text_mode, paginas_maquetadas)
                            )
                            duplicado_bloqueado.title = label or duplicado_bloqueado.title
                            duplicado_bloqueado.extraction_state = DocumentoFuente.ExtractionState.QUEUED
                            duplicado_bloqueado.extraction_details_json = detalles_actualizados
                            duplicado_bloqueado.save(
                                update_fields=["title", "extraction_state", "extraction_details_json"]
                            )
                        duplicado = duplicado_bloqueado
                trabajo = encolar_documento_trabajo(actor, proyecto.id, duplicado.id, tipo_trabajo)
                duplicado.refresh_from_db()
                return {
                    **_presentar(duplicado),
                    "upload_status": "PDF_QUEUED" if extension == ".pdf" else "EXTRACTION_QUEUED",
                    "job": trabajo,
                }
            resultado = _presentar(duplicado)
            resultado["upload_status"] = "DUPLICATE_FILE"
            return resultado
        fuente = DocumentoFuente(project=proyecto, kind=DocumentoFuente.Kind.UPLOAD, record_provider="",
                                metadata_origin=DocumentoFuente.MetadataOrigin.USER_UPLOADED_FILE, title=label,
                                authors_json=[], storage_key="", sha256=resumen_hash.hexdigest(),
                                original_filename=nombre_archivo,
                                mime_type=mime_by_extension[extension], verification_status=DocumentoFuente.Status.PENDING_EXTRACTION,
                                extraction_state="QUEUED")
        fuente.extraction_details_json = _detalles_iniciales_extraccion(
            extension, pdf_text_mode, paginas_maquetadas,
        )
        clave_storage = f"sources/{proyecto.id}/{fuente.id}{extension}"
        storage_key = (
            validar_clave_storage(storage_key_verificado)
            if storage_key_verificado else guardar_archivo_desde_ruta(clave_storage, temporal)
        )
        fuente.storage_key = storage_key
        try:
            with transaction.atomic():
                fuente.save()
                from thesis.servicios.trabajos_documentales import encolar_documento_trabajo
                trabajo = encolar_documento_trabajo(actor, proyecto.id, fuente.id, tipo_trabajo)
        except Exception:
            eliminar_archivo(storage_key)
            raise
        return {**_presentar(fuente),
                "upload_status": "PDF_QUEUED" if extension == ".pdf" else "EXTRACTION_QUEUED",
                "job": trabajo}
    finally:
        temporal.unlink(missing_ok=True)


def subir_pdf_pendiente(actor, project_id, label: str, uploaded_file) -> dict:
    """Compatibilidad del nombre histórico; ahora el endpoint admite los cuatro formatos."""
    return subir_fuente_pendiente(actor, project_id, label, uploaded_file)


def obtener_pdf_original(actor, project_id, source_id):
    """Abre el PDF original solo después de verificar proyecto y SHA-256 persistido."""
    proyecto = requerir_proyecto(actor, project_id)
    fuente = DocumentoFuente.objects.filter(
        project=proyecto, pk=source_id,
        kind__in=[DocumentoFuente.Kind.UPLOAD, DocumentoFuente.Kind.EXTERNAL],
        mime_type="application/pdf",
    ).first()
    if fuente is None or not fuente.storage_key or not fuente.sha256:
        raise ErrorDominio("NOT_FOUND", "PDF original no encontrado")

    try:
        sha256_actual, _ = hash_archivo(fuente.storage_key)
        if sha256_actual != fuente.sha256:
            raise ErrorDominio("PDF_UNREADABLE", "El PDF original no está disponible o su integridad cambió")
        archivo = abrir_archivo(fuente.storage_key)
    except ErrorDominio:
        raise
    except Exception as exc:
        raise ErrorDominio("PDF_UNREADABLE", "El PDF original no está disponible o su integridad cambió") from exc

    nombre_original = (fuente.original_filename or "").replace("\\", "/")
    nombre_archivo = Path(nombre_original).name if nombre_original else f"fuente-{fuente.id}.pdf"
    return archivo, nombre_archivo


def extraer_pendiente_pdf(actor, project_id, source_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    detalles = fuente.extraction_details_json or {}
    es_layout_incremental = bool(detalles.get("pdf_layout_incremental")) and fuente.verification_status in (
        DocumentoFuente.Status.TEXT_CHECKED,
        DocumentoFuente.Status.OCR_REQUIRED,
    )
    if not es_layout_incremental and fuente.verification_status in (
        DocumentoFuente.Status.TEXT_CHECKED,
        DocumentoFuente.Status.OCR_REQUIRED,
    ):
        return _presentar(
            fuente,
            upload_status="OCR_REQUIRED"
            if fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED
            else "PDF_EXTRACTED",
        )
    if not es_layout_incremental and fuente.verification_status != DocumentoFuente.Status.PENDING_EXTRACTION:
        raise ErrorDominio("VERSION_CONFLICT", "El PDF ya fue procesado")
    try:
        with materializar_archivo(fuente.storage_key, sha256_esperado=fuente.sha256) as ruta:
            return _extraer_pendiente_pdf_materializado(fuente, ruta)
    except (ErrorIntegridadArchivo, OSError, ValueError) as exc:
        raise ErrorDominio("PDF_UNREADABLE", "El PDF original no está disponible o cambió") from exc


def _enriquecer_pdf_layout_incremental(fuente, ruta: Path, details: dict) -> dict:
    """Enriquece páginas específicas con Docling sin borrar extractos, OCR ni citas existentes."""
    cantidad = int(fuente.page_count or details.get("physical_page_count") or 0)
    if cantidad <= 0:
        cantidad, _ = extraer_paginas(ruta)
    disposicion_solicitada = sorted(set(details.get("pdf_layout_pages_requested") or []))
    if not disposicion_solicitada or any(page_no < 1 or page_no > cantidad for page_no in disposicion_solicitada):
        raise ErrorDominio("VALIDATION_ERROR", "La selección estructural contiene una página fuera del PDF")

    paginas_digitales = set(details.get("pages_with_digital_text") or [])
    if not paginas_digitales:
        paginas_digitales = set(fuente.excerpts.values_list("page_no", flat=True))
    layout_skipped = sorted(set(disposicion_solicitada) - paginas_digitales)
    paginas_de_maquetacion = sorted(set(disposicion_solicitada) & paginas_digitales)

    segmentos_tabla: list[dict] = []
    paginas_disposicion_fallidas: list[int] = []
    layout_processed: list[int] = []
    textos_nuevos: dict[int, str] = {}

    if paginas_de_maquetacion:
        estructurado = extraer_paginas_pdf_estructuradas(
            ruta,
            paginas_de_maquetacion,
            max_document_pages=cantidad,
            on_progress=lambda progress: _actualizar_fuente_progreso(
                fuente.id, "pdf_progress", progress,
            ),
        )
        textos_nuevos = {page_no: texto for page_no, texto in estructurado["pages"].items() if texto}
        segmentos_tabla = estructurado["table_segments"]
        paginas_disposicion_fallidas = estructurado["failed_pages"]
        layout_processed = sorted(set(paginas_de_maquetacion) - set(paginas_disposicion_fallidas))
        progreso_disposicion = estructurado["progress"]
    else:
        progreso_disposicion = {
            "stage": "SKIPPED_NO_DIGITAL_TEXT",
            "requested_pages": disposicion_solicitada,
            "requested_count": len(disposicion_solicitada),
            "completed_count": 0,
            "table_count": 0,
            "failed_pages": [],
            "page_limit": MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
            "engine": "Docling CPU",
        }
        _actualizar_fuente_progreso(fuente.id, "pdf_progress", progreso_disposicion)

    estado_previo = details.get("pdf_layout_previous_status") or fuente.verification_status
    extraccion_previa = details.get("pdf_layout_previous_state") or (
        DocumentoFuente.ExtractionState.OCR_REQUIRED
        if estado_previo == DocumentoFuente.Status.OCR_REQUIRED
        else DocumentoFuente.ExtractionState.EXTRACTED
    )
    metodo_previo = details.get("pdf_layout_previous_method") or fuente.extraction_method

    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        fuente = DocumentoFuente.objects.select_for_update().get(pk=fuente.pk)
        paginas_objetivo = set(disposicion_solicitada)

        # Actualizar los extractos de las páginas analizadas in situ solo si no tienen vínculos de evidencia.
        max_chunk_no = fuente.excerpts.aggregate(Max("chunk_no"))["chunk_no__max"] or 0
        for page_no, texto_docling in textos_nuevos.items():
            extractos_pag = list(fuente.excerpts.filter(page_no=page_no).order_by("chunk_no"))
            tiene_vinculos = any(
                ex.evidence_links.exists() or ex.passages.filter(evidence_links__isnull=False).exists()
                for ex in extractos_pag
            )
            if tiene_vinculos:
                continue
            fragmentos = [
                texto_docling[idx:idx + 4000].strip()
                for idx in range(0, len(texto_docling), 4000)
                if texto_docling[idx:idx + 4000].strip()
            ]
            if not fragmentos:
                continue
            for idx, contenido in enumerate(fragmentos):
                sha = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
                if idx < len(extractos_pag):
                    ex = extractos_pag[idx]
                    ex.text = contenido
                    ex.text_sha256 = sha
                    ex.save(update_fields=["text", "text_sha256"])
                else:
                    max_chunk_no += 1
                    ExtractoFuente.objects.create(
                        source=fuente,
                        chunk_no=max_chunk_no,
                        page_no=page_no,
                        text=contenido,
                        text_sha256=sha,
                    )
            if len(extractos_pag) > len(fragmentos):
                sobrantes_ids = [ex.id for ex in extractos_pag[len(fragmentos):]]
                ExtractoFuente.objects.filter(pk__in=sobrantes_ids).delete()

        # Reemplazar únicamente los segmentos de las páginas reanalizadas, preservando las demás páginas Docling.
        ids_a_reemplazar = [
            seg.id
            for seg in fuente.segments.all()
            if (seg.locator_json or {}).get("physical_page") in paginas_objetivo
        ]
        if ids_a_reemplazar:
            SegmentoFuente.objects.filter(pk__in=ids_a_reemplazar).delete()

        max_seq = fuente.segments.aggregate(Max("sequence_no"))["sequence_no__max"] or 0
        nuevos_segmentos = []
        for offset, segmento in enumerate(segmentos_tabla, start=1):
            datos_seg = {**segmento, "sequence_no": max_seq + offset}
            nuevos_segmentos.append(SegmentoFuente(source=fuente, **datos_seg))
        if nuevos_segmentos:
            SegmentoFuente.objects.bulk_create(nuevos_segmentos, batch_size=200)

        detalles_actualizados = dict(fuente.extraction_details_json or {})
        detalles_actualizados.pop("pdf_layout_incremental", None)
        detalles_actualizados.pop("pdf_layout_previous_status", None)
        detalles_actualizados.pop("pdf_layout_previous_state", None)
        detalles_actualizados.pop("pdf_layout_previous_method", None)
        ordenamiento_previo = dict(detalles_actualizados.get("text_ordering") or {})
        paginas_estructuradas_acum = sorted(
            set(ordenamiento_previo.get("structured_pages") or []) | set(layout_processed)
        )
        total_tablas_actual = fuente.segments.filter(kind="TABLE").count()
        detalles_actualizados.update({
            "pdf_text_mode": "LAYOUT",
            "pdf_layout_pages_requested": disposicion_solicitada,
            "pdf_layout_pages_skipped_without_digital_text": layout_skipped,
            "pdf_layout_pages_failed": paginas_disposicion_fallidas,
            "pdf_layout_progress": progreso_disposicion,
            "pdf_progress": {
                **progreso_disposicion,
                "requires_visual_review": True,
            },
            "pdf_layout_engine": f"Docling {_version_docling()} CPU",
            "layout_model_used": bool(paginas_estructuradas_acum),
            "table_structure_reconstructed": total_tablas_actual > 0,
            "table_structure_count": total_tablas_actual,
            "text_ordering": {
                "structured_pages": paginas_estructuradas_acum,
                "other_digital_pages": "POPPLER_DEFAULT",
                "requires_visual_review": True,
                "semantic_support_verified": False,
            },
        })
        fuente.verification_status = estado_previo
        fuente.extraction_state = extraccion_previa
        fuente.extraction_method = metodo_previo
        fuente.extraction_details_json = detalles_actualizados
        fuente.save(update_fields=[
            "verification_status", "extraction_state", "extraction_method", "extraction_details_json",
        ])

    return {
        **_presentar(fuente),
        "upload_status": "OCR_REQUIRED"
        if fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED
        else "PDF_EXTRACTED",
    }


def _extraer_pendiente_pdf_materializado(fuente, ruta: Path) -> dict:
    details = fuente.extraction_details_json or {}
    if details.get("pdf_layout_incremental") and fuente.verification_status in (
        DocumentoFuente.Status.TEXT_CHECKED,
        DocumentoFuente.Status.OCR_REQUIRED,
    ):
        return _enriquecer_pdf_layout_incremental(fuente, ruta, details)
    modo_texto_pdf = details.get("pdf_text_mode", "READING_ORDER")
    _actualizar_fuente_progreso(fuente.id, "pdf_progress", {
        "stage": "EXTRACTING_TEXT", "completed_count": 0,
        "requested_count": None, "engine": "Poppler",
        "requested_pages": [],
    })
    cantidad, paginas = extraer_paginas(ruta)
    paginas_por_numero = dict(paginas)
    segmentos_tabla: list[dict] = []
    progreso_disposicion = details.get("pdf_layout_progress")
    disposicion_solicitada = sorted(set(details.get("pdf_layout_pages_requested") or []))
    layout_skipped = []
    paginas_disposicion_fallidas = []
    layout_processed = []
    _actualizar_fuente_progreso(fuente.id, "pdf_progress", {
        "stage": "EXTRACTING_TEXT", "completed_count": cantidad,
        "requested_count": cantidad, "total_count": cantidad,
        "engine": "Poppler", "pages_with_text": len(paginas),
        "requested_pages": list(range(1, cantidad + 1)),
    })
    if modo_texto_pdf == "LAYOUT":
        if any(page_no < 1 or page_no > cantidad for page_no in disposicion_solicitada):
            raise ErrorDominio("VALIDATION_ERROR", "La selección estructural contiene una página fuera del PDF")
        paginas_digitales = set(paginas_por_numero)
        layout_skipped = sorted(set(disposicion_solicitada) - paginas_digitales)
        paginas_de_maquetacion = sorted(set(disposicion_solicitada) & paginas_digitales)
        if paginas_de_maquetacion:
            estructurado = extraer_paginas_pdf_estructuradas(
                ruta,
                paginas_de_maquetacion,
                max_document_pages=cantidad,
                on_progress=lambda progress: _actualizar_fuente_progreso(
                    fuente.id, "pdf_progress", progress,
                ),
            )
            paginas_por_numero.update({page_no: texto for page_no, texto in estructurado["pages"].items() if texto})
            segmentos_tabla = estructurado["table_segments"]
            paginas_disposicion_fallidas = estructurado["failed_pages"]
            layout_processed = sorted(set(paginas_de_maquetacion) - set(paginas_disposicion_fallidas))
            progreso_disposicion = estructurado["progress"]
        else:
            progreso_disposicion = {
                "stage": "SKIPPED_NO_DIGITAL_TEXT",
                "requested_pages": disposicion_solicitada,
                "requested_count": len(disposicion_solicitada),
                "completed_count": 0,
                "table_count": 0,
                "failed_pages": [],
                "page_limit": MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
                "engine": "Docling CPU",
            }
            _actualizar_fuente_progreso(fuente.id, "pdf_progress", progreso_disposicion)
    if modo_texto_pdf != "LAYOUT":
        progreso_disposicion = None
    diagnostico_paginas = inspeccionar_paginas_escaneadas_y_blancas(ruta, paginas_por_numero, cantidad)
    paginas_en_blanco = diagnostico_paginas["blank_pages"]
    paginas_escaneadas_minimo = diagnostico_paginas["scanned_pages_with_minimal_text"]
    paginas_digitales_reales = sorted(set(paginas_por_numero) - set(paginas_escaneadas_minimo))
    paginas_que_requieren_ocr = sorted(
        (set(range(1, cantidad + 1)) - set(paginas_digitales_reales) - set(paginas_en_blanco))
        | set(paginas_escaneadas_minimo)
    )
    for indice_seg, segmento in enumerate(segmentos_tabla, start=1):
        segmento["sequence_no"] = indice_seg
    paginas = sorted(paginas_por_numero.items())
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        fuente = DocumentoFuente.objects.select_for_update().get(pk=fuente.pk)
        if fuente.verification_status != DocumentoFuente.Status.PENDING_EXTRACTION:
            raise ErrorDominio("VERSION_CONFLICT", "El PDF ya fue procesado")
        fuente.page_count = cantidad
        needs_ocr = bool(paginas_que_requieren_ocr)
        fuente.verification_status = (DocumentoFuente.Status.OCR_REQUIRED if needs_ocr
                                      else DocumentoFuente.Status.TEXT_CHECKED)
        fuente.extraction_state = (DocumentoFuente.ExtractionState.OCR_REQUIRED if needs_ocr
                                   else DocumentoFuente.ExtractionState.EXTRACTED)
        fuente.extraction_method = DocumentoFuente.ExtractionMethod.POPPLER if paginas else None
        fuente.extraction_details_json = {
            "parser": "Poppler", "pages_with_digital_text": paginas_digitales_reales,
            "blank_pages": paginas_en_blanco,
            "scanned_pages_with_minimal_text": paginas_escaneadas_minimo,
            "pages_requiring_ocr": paginas_que_requieren_ocr,
            "physical_page_count": cantidad, "ocr_required_pages": len(paginas_que_requieren_ocr),
            "selective_ocr": needs_ocr, "original_preserved": True,
            "pdf_text_mode": modo_texto_pdf,
            "pdf_layout_pages_requested": disposicion_solicitada,
            "pdf_layout_pages_skipped_without_digital_text": layout_skipped,
            "pdf_layout_pages_failed": paginas_disposicion_fallidas,
            "pdf_layout_progress": progreso_disposicion,
            "pdf_progress": ({
                **progreso_disposicion,
                "requires_visual_review": True,
            } if modo_texto_pdf == "LAYOUT" and progreso_disposicion else {
                "stage": "COMPLETED", "completed_count": cantidad,
                "requested_count": cantidad, "total_count": cantidad,
                "engine": "Poppler", "pages_with_text": len(paginas),
                "structure_mode": "TEXT_ONLY",
                "requested_pages": list(range(1, cantidad + 1)),
            }),
            "pdf_layout_engine": f"Docling {_version_docling()} CPU" if modo_texto_pdf == "LAYOUT" else None,
            "layout_model_used": bool(layout_processed),
            "table_structure_reconstructed": bool(segmentos_tabla),
            "table_structure_count": len(segmentos_tabla),
            "text_ordering": {
                "structured_pages": layout_processed,
                "other_digital_pages": "POPPLER_DEFAULT",
                "requires_visual_review": modo_texto_pdf == "LAYOUT",
                "semantic_support_verified": False,
            },
        }
        fuente.save(update_fields=["page_count", "verification_status", "extraction_method", "extraction_state",
                                   "extraction_details_json"])
        if fuente.excerpts.exists():
            fuente.excerpts.all().delete()
        _crear_extractos_en_lotes(fuente, paginas)
        fuente.segments.all().delete()
        SegmentoFuente.objects.bulk_create(
            [SegmentoFuente(source=fuente, **segmento) for segmento in segmentos_tabla],
            batch_size=200,
        )
    return {**_presentar(fuente), "upload_status": "OCR_REQUIRED" if needs_ocr else "PDF_EXTRACTED"}


def reintentar_extraccion_fuente(
    actor,
    project_id,
    source_id,
    *,
    pdf_text_mode: str | None = None,
    pdf_layout_pages: list[int] | str | None = None,
) -> dict:
    """Reencola extracción de una fuente permitiendo cambiar modo PDF (p. ej. LAYOUT a READING_ORDER)."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        fuente = DocumentoFuente.objects.select_for_update().filter(project=proyecto, pk=source_id).first()
        if fuente is None:
            raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
        if fuente.verification_status == DocumentoFuente.Status.REJECTED:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente está rechazada y no puede reextraerse")
        if not fuente.storage_key or not fuente.sha256:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente no tiene un archivo almacenado para extraer")
        mime_office = {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
        es_pdf = fuente.mime_type == "application/pdf"
        if not es_pdf and fuente.mime_type not in mime_office:
            raise ErrorDominio("UNSUPPORTED_FORMAT", "La fuente no corresponde a un formato extraíble soportado")
        if DocumentJob.objects.filter(
            source=fuente,
            kind__in=[DocumentJob.Kind.PDF_EXTRACT, DocumentJob.Kind.FORMAT_EXTRACT, DocumentJob.Kind.OCR],
            status__in=[DocumentJob.Status.QUEUED, DocumentJob.Status.RUNNING],
        ).exists():
            raise ErrorDominio("CONFLICT", "Ya existe una extracción o procesamiento activo para esta fuente")

        detalles = dict(fuente.extraction_details_json or {})
        detalles.pop("last_error_code", None)
        detalles.pop("last_error_message", None)
        modo_objetivo = (pdf_text_mode or detalles.get("pdf_text_mode") or "READING_ORDER").strip() if es_pdf else "READING_ORDER"
        es_layout_incremental = bool(
            es_pdf
            and modo_objetivo == "LAYOUT"
            and fuente.verification_status in (
                DocumentoFuente.Status.TEXT_CHECKED,
                DocumentoFuente.Status.OCR_REQUIRED,
            )
            and fuente.excerpts.exists()
        )
        if not es_layout_incremental and (
            fuente.excerpts.filter(evidence_links__isnull=False).exists()
            or fuente.excerpts.filter(passages__evidence_links__isnull=False).exists()
        ):
            raise ErrorDominio(
                "CONFLICT",
                "La fuente ya tiene vínculos de evidencia asociados a sus extractos y no puede reextraerse",
            )

        if es_pdf:
            paginas_entrada = (
                pdf_layout_pages if pdf_layout_pages is not None
                else (detalles.get("pdf_layout_pages_requested") if modo_objetivo == "LAYOUT" else None)
            )
            modo_validado, paginas_layout = _validar_modo_pdf(modo_objetivo, paginas_entrada, es_pdf=True)
            detalles.update({
                "pdf_text_mode": modo_validado,
                "pdf_layout_pages_requested": paginas_layout,
                "pdf_progress": {
                    "stage": "QUEUED",
                    "completed_count": 0,
                    "requested_count": len(paginas_layout) if paginas_layout else None,
                    "engine": "Docling CPU" if es_layout_incremental else ("Poppler" if not paginas_layout else "Poppler + Docling CPU"),
                    "requested_pages": paginas_layout,
                },
                "pdf_layout_progress": ({
                    "stage": "QUEUED",
                    "requested_pages": paginas_layout,
                    "requested_count": len(paginas_layout),
                    "completed_count": 0,
                    "table_count": 0,
                    "page_limit": MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
                    "engine": "Docling CPU",
                } if paginas_layout else None),
            })
            if es_layout_incremental:
                detalles["pdf_layout_incremental"] = True
                detalles["pdf_layout_previous_status"] = fuente.verification_status
                detalles["pdf_layout_previous_state"] = fuente.extraction_state
                detalles["pdf_layout_previous_method"] = fuente.extraction_method
            else:
                detalles.pop("pdf_layout_incremental", None)
                detalles.pop("pdf_layout_previous_status", None)
                detalles.pop("pdf_layout_previous_state", None)
                detalles.pop("pdf_layout_previous_method", None)
            tipo_trabajo = DocumentJob.Kind.PDF_EXTRACT
        else:
            _validar_modo_pdf(pdf_text_mode or "READING_ORDER", pdf_layout_pages, es_pdf=False)
            detalles.pop("error_code", None)
            detalles.pop("error_message", None)
            detalles.pop("pdf_layout_incremental", None)
            tipo_trabajo = DocumentJob.Kind.FORMAT_EXTRACT

        if es_layout_incremental:
            fuente.extraction_state = DocumentoFuente.ExtractionState.QUEUED
            fuente.extraction_details_json = detalles
            fuente.save(update_fields=["extraction_state", "extraction_details_json"])
        else:
            fuente.verification_status = DocumentoFuente.Status.PENDING_EXTRACTION
            fuente.extraction_state = DocumentoFuente.ExtractionState.QUEUED
            fuente.extraction_details_json = detalles
            fuente.save(update_fields=["verification_status", "extraction_state", "extraction_details_json"])
        from thesis.servicios.trabajos_documentales import encolar_documento_trabajo
        trabajo = encolar_documento_trabajo(actor, proyecto.id, fuente.id, tipo_trabajo)
    return {
        **_presentar(fuente),
        "upload_status": "PDF_QUEUED" if es_pdf else "EXTRACTION_QUEUED",
        "job": trabajo,
    }


def procesar_fuente_ocr(actor, project_id, source_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    if fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED:
        return _presentar(fuente, download_status="OCR_EXTRACTED")
    if fuente.verification_status != DocumentoFuente.Status.OCR_REQUIRED or not fuente.storage_key:
        raise ErrorDominio("VALIDATION_ERROR", "La fuente no está pendiente de OCR")

    details = fuente.extraction_details_json or {}
    progreso_guardado = details.get("ocr_progress") or {}
    if ((progreso_guardado.get("stage") == "PARTIAL" or progreso_guardado.get("effect_committed"))
            and not details.get("ocr_requested_pages")):
        # El commit de páginas ya ocurrió antes de una caída del worker. No amplía el
        # alcance original del job a las demás páginas faltantes en un retry.
        return _presentar(fuente, download_status="OCR_PARTIAL")

    try:
        hash_original, _ = hash_archivo(fuente.storage_key)
    except (OSError, ValueError) as exc:
        raise ErrorDominio("PDF_UNREADABLE", "El PDF original no está disponible") from exc
    if hash_original != fuente.sha256:
        raise ErrorDominio("PDF_UNREADABLE", "El PDF original no coincide con su hash registrado")

    cantidad_paginas = fuente.page_count or 0
    paginas_nativas = {int(p) for p in (details.get("pages_with_digital_text") or [])}
    paginas_con_texto_previo = {int(p) for p in (details.get("pages_with_text_after_ocr") or [])}
    paginas_vacias_previas = {
        int(p) for p in (details.get("ocr_empty_pages") or [])
        if isinstance(p, int) or str(p).isdigit()
    }
    paginas_en_blanco_previas = {
        int(p) for p in (details.get("blank_pages") or [])
        if isinstance(p, int) or str(p).isdigit()
    }
    paginas_faltantes = (
        set(range(1, cantidad_paginas + 1))
        - paginas_nativas
        - paginas_con_texto_previo
        - paginas_vacias_previas
        - paginas_en_blanco_previas
    )
    paginas_solicitadas = details.get("ocr_requested_pages")
    if paginas_solicitadas:
        candidatas_explicitas = (
            set(range(1, cantidad_paginas + 1))
            - paginas_nativas
            - paginas_con_texto_previo
            - paginas_en_blanco_previas
        )
        paginas_seleccionadas = sorted({int(p) for p in paginas_solicitadas} & candidatas_explicitas)
    else:
        paginas_seleccionadas = sorted(paginas_faltantes)
    if not paginas_seleccionadas:
        raise ErrorDominio("VALIDATION_ERROR", "No quedan páginas pendientes de OCR")
    if len(paginas_seleccionadas) > MAX_PAGINAS_OCR_POR_TRABAJO:
        raise ErrorDominio("VALIDATION_ERROR", f"Cada solicitud de OCR admite hasta {MAX_PAGINAS_OCR_POR_TRABAJO} páginas escaneadas")

    derivado_anterior_key = fuente.derived_storage_key
    directorio_temporal = tempfile.TemporaryDirectory(prefix="tesismcp-ocr-")
    stack = ExitStack()
    temporal = None
    storage_key_nuevo = None
    placed = False
    db_committed = False
    try:
        original = stack.enter_context(
            materializar_archivo(fuente.storage_key, sha256_esperado=fuente.sha256)
        )
        pdf_entrada = original
        if derivado_anterior_key:
            try:
                pdf_entrada = stack.enter_context(
                    materializar_archivo(
                        derivado_anterior_key,
                        sha256_esperado=fuente.derived_sha256,
                    )
                )
            except (ErrorIntegridadArchivo, OSError, ValueError) as exc:
                raise ErrorDominio(
                    "PDF_UNREADABLE",
                    "La copia parcial OCR no está disponible o no coincide con su hash",
                ) from exc
        destino = Path(directorio_temporal.name) / f"{fuente.id}.{uuid.uuid4().hex}.ocr.pdf"
        temporal = destino.with_name(f"{fuente.id}.{uuid.uuid4().hex}.ocr.part.pdf")
        _actualizar_fuente_progreso(fuente.id, "ocr_progress", {
            "stage": "OCR_ENGINE_RUNNING", "requested_pages": paginas_seleccionadas,
            "requested_count": len(paginas_seleccionadas), "completed_count": 0,
            "remaining_count": len(paginas_faltantes), "page_limit": MAX_PAGINAS_OCR_POR_TRABAJO,
            "engine": "OCRmyPDF/Tesseract",
        })
        ocr_details = crear_pdf_con_busqueda(pdf_entrada, temporal, pages=paginas_seleccionadas)
        ocr_details.update(medir_confianza_ocr(temporal, paginas_seleccionadas))
        ocr_details["pages_requested"] = paginas_seleccionadas
        ocr_details["pages_requested_count"] = len(paginas_seleccionadas)
        paginas_con_texto_digital = paginas_nativas
        paginas_orden_ocr = set(range(1, cantidad_paginas + 1)) - paginas_con_texto_digital
        _actualizar_fuente_progreso(fuente.id, "ocr_progress", {
            "stage": "EXTRACTING_TEXT", "requested_pages": paginas_seleccionadas,
            "requested_count": len(paginas_seleccionadas), "completed_count": 0,
            "remaining_count": len(paginas_faltantes), "page_limit": MAX_PAGINAS_OCR_POR_TRABAJO,
            "engine": "Poppler",
        })
        cantidad, paginas = extraer_paginas(
            temporal, paginas_orden_original=paginas_orden_ocr,
        )
        if cantidad != cantidad_paginas:
            raise ErrorDominio("OCR_FAILED", "El OCR no conservó el número de páginas del original")
        paginas_con_texto = {pagina for pagina, _ in paginas}
        textos_paginas = dict(paginas)
        disposicion_solicitada = sorted(set(details.get("pdf_layout_pages_requested") or []))
        paginas_maquetadas = sorted(set(disposicion_solicitada) & paginas_con_texto)
        segmentos_tabla: list[dict] = []
        progreso_disposicion = details.get("pdf_layout_progress")
        paginas_disposicion_fallidas = []
        if details.get("pdf_text_mode") == "LAYOUT" and paginas_maquetadas:
            _actualizar_fuente_progreso(fuente.id, "ocr_progress", {
                "stage": "STRUCTURING_LAYOUT", "requested_pages": paginas_seleccionadas,
                "requested_count": len(paginas_seleccionadas),
                "completed_count": len(set(paginas_seleccionadas) & paginas_con_texto),
                "remaining_count": len(paginas_faltantes), "page_limit": MAX_PAGINAS_OCR_POR_TRABAJO,
                "engine": "Docling CPU",
            })
            estructurado = extraer_paginas_pdf_estructuradas(
                temporal,
                paginas_maquetadas,
                max_document_pages=cantidad,
                on_progress=lambda progress: _actualizar_progreso_disposicion_ocr(fuente.id, progress),
            )
            textos_paginas.update({page_no: texto for page_no, texto in estructurado["pages"].items() if texto})
            segmentos_tabla = estructurado["table_segments"]
            paginas_disposicion_fallidas = estructurado["failed_pages"]
            progreso_disposicion = estructurado["progress"]
            paginas = sorted(textos_paginas.items())
            paginas_con_texto = set(textos_paginas)
        _actualizar_fuente_progreso(fuente.id, "ocr_progress", {
            "stage": "SAVING_RESULTS", "requested_pages": paginas_seleccionadas,
            "requested_count": len(paginas_seleccionadas),
            "completed_count": len(set(paginas_seleccionadas) & paginas_con_texto),
            "remaining_count": len(paginas_faltantes), "page_limit": MAX_PAGINAS_OCR_POR_TRABAJO,
            "engine": "TesisMCP",
        })
        resumen_hash = _sha256_archivo(temporal)
        paginas_ocr_completadas = paginas_con_texto - paginas_nativas
        nuevas_vacias = set(paginas_seleccionadas) - paginas_con_texto
        paginas_vacias_ocr = sorted((paginas_vacias_previas - paginas_con_texto) | nuevas_vacias)
        paginas_restantes = sorted(
            set(range(1, cantidad + 1))
            - paginas_con_texto
            - set(paginas_vacias_ocr)
            - paginas_en_blanco_previas
        )
        storage_key_solicitado = f"sources/{proyecto.id}/{fuente.id}.{uuid.uuid4().hex}.ocr.pdf"
        registrar_salida_documental(storage_key_solicitado)
        storage_key_nuevo = guardar_archivo_desde_ruta(storage_key_solicitado, temporal)
        placed = True
        if derivado_anterior_key and derivado_anterior_key != storage_key_nuevo:
            # Si el commit cambia el puntero, la clave anterior queda registrada para
            # limpiarla tras confirmar o al recuperar este lease.
            registrar_salida_documental(derivado_anterior_key)
        with transaction.atomic():
            exigir_lease_documental_en_transaccion()
            fuente = DocumentoFuente.objects.select_for_update().get(pk=fuente.pk)
            if fuente.verification_status != DocumentoFuente.Status.OCR_REQUIRED:
                raise ErrorDominio("VERSION_CONFLICT", "La fuente ya fue procesada por otro trabajo")
            fuente.derived_storage_key = storage_key_nuevo
            fuente.derived_sha256 = resumen_hash
            fuente.extraction_method = DocumentoFuente.ExtractionMethod.OCR
            if not paginas_restantes:
                if paginas_con_texto:
                    fuente.verification_status = DocumentoFuente.Status.TEXT_CHECKED
                    fuente.extraction_state = DocumentoFuente.ExtractionState.EXTRACTED
                    estado_ocr = "SUCCEEDED"
                else:
                    fuente.verification_status = DocumentoFuente.Status.OCR_REQUIRED
                    fuente.extraction_state = DocumentoFuente.ExtractionState.NO_TEXT
                    estado_ocr = "NO_TEXT"
            else:
                fuente.verification_status = DocumentoFuente.Status.OCR_REQUIRED
                fuente.extraction_state = DocumentoFuente.ExtractionState.OCR_REQUIRED
                estado_ocr = "PARTIAL"
            detalles_actualizados = dict(fuente.extraction_details_json or {})
            detalles_actualizados.pop("last_error_code", None)
            detalles_actualizados.pop("last_error_message", None)
            fuente.extraction_details_json = {
                **detalles_actualizados,
                "ocr_execution": ocr_details,
                "ocr_requested_pages": [],
                "scanned_pages_with_minimal_text": [
                    p for p in (detalles_actualizados.get("scanned_pages_with_minimal_text") or [])
                    if p not in paginas_ocr_completadas and p not in paginas_vacias_ocr
                ],
                "pages_requiring_ocr": paginas_restantes,
                "pages_with_text_after_ocr": sorted(paginas_con_texto),
                "pages_with_text_after_ocr_count": len(paginas_con_texto),
                "ocr_pages_completed": sorted(paginas_ocr_completadas),
                "ocr_empty_pages": paginas_vacias_ocr,
                "ocr_empty_pages_count": len(paginas_vacias_ocr),
                "ocr_pages_remaining": paginas_restantes,
                "ocr_pages_remaining_count": len(paginas_restantes),
                "ocr_required_pages": len(paginas_restantes),
                "ocr_complete_by_page": not paginas_restantes,
                "ocr_progress": {
                    "stage": estado_ocr,
                    "effect_committed": True,
                    "requested_pages": paginas_seleccionadas,
                    "requested_count": len(paginas_seleccionadas),
                    "completed_count": len(set(paginas_seleccionadas) & paginas_con_texto),
                    "empty_pages": paginas_vacias_ocr,
                    "total_count": cantidad - len(paginas_nativas),
                    "remaining_count": len(paginas_restantes),
                    "table_count": len(segmentos_tabla),
                    "page_limit": MAX_PAGINAS_OCR_POR_TRABAJO,
                    "engine": "OCRmyPDF/Tesseract",
                },
                "text_ordering": {
                    "native_pages": "DOCLING" if details.get("pdf_text_mode") == "LAYOUT" else "POPPLER_DEFAULT",
                    "ocr_pages": "POPPLER_CONTENT_STREAM",
                    "ocr_order_pages": sorted(paginas_orden_ocr),
                    "layout_model_used": bool(paginas_maquetadas),
                    "table_structure_reconstructed": bool(segmentos_tabla),
                },
                "pdf_layout_progress": progreso_disposicion,
                "pdf_layout_pages_failed": paginas_disposicion_fallidas,
                "table_structure_count": len(segmentos_tabla) or fuente.extraction_details_json.get("table_structure_count", 0),
                "selective_ocr": True,
            }
            fuente.save(update_fields=["derived_storage_key", "derived_sha256", "extraction_method",
                                       "verification_status", "extraction_state", "extraction_details_json"])
            if paginas:
                fuente.excerpts.all().delete()
                _crear_extractos_en_lotes(fuente, paginas)
            elif fuente.excerpts.exists():
                fuente.excerpts.all().delete()
            if paginas_maquetadas:
                identificadores_tablas_seleccionadas = [
                    segmento_fuente.pk for segmento_fuente in fuente.segments.filter(kind=SegmentoFuente.Kind.TABLE)
                    if segmento_fuente.locator_json.get("physical_page") in paginas_maquetadas
                ]
                if identificadores_tablas_seleccionadas:
                    fuente.segments.filter(pk__in=identificadores_tablas_seleccionadas).delete()
                next_sequence = (fuente.segments.order_by("-sequence_no").values_list("sequence_no", flat=True).first() or 0) + 1
                new_segments = []
                for segmento in segmentos_tabla:
                    valores = {**segmento, "sequence_no": next_sequence + len(new_segments)}
                    new_segments.append(SegmentoFuente(source=fuente, **valores))
                SegmentoFuente.objects.bulk_create(new_segments, batch_size=200)
        db_committed = True
        if (derivado_anterior_key and derivado_anterior_key != storage_key_nuevo
                and token_ejecucion_documental() is None):
            eliminar_salida_documental_segura(derivado_anterior_key)
        fuente.refresh_from_db()
        download_status = (
            "OCR_EXTRACTED" if fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED
            else ("OCR_NO_TEXT" if not paginas_con_texto and not paginas_restantes else "OCR_PARTIAL")
        )
        return _presentar(fuente, download_status=download_status)
    except Exception:
        if placed and not db_committed:
            eliminar_salida_documental_segura(storage_key_nuevo)
        raise
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)
        stack.close()
        directorio_temporal.cleanup()


def listar_fuentes(actor, project_id) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id)
    fuentes = list(DocumentoFuente.objects.filter(project=proyecto).order_by("-created_at"))
    if not fuentes:
        return []
    ids = [fuente.pk for fuente in fuentes]
    conteos_extractos = dict(
        ExtractoFuente.objects.filter(source_id__in=ids).values("source_id")
        .annotate(total=Count("pk")).values_list("source_id", "total")
    )
    conteos_segmentos = dict(
        SegmentoFuente.objects.filter(source_id__in=ids).values("source_id")
        .annotate(total=Count("pk")).values_list("source_id", "total")
    )
    for fuente in fuentes:
        fuente._excerpt_count = conteos_extractos.get(fuente.pk, 0)
        fuente._segment_count = conteos_segmentos.get(fuente.pk, 0)
    return [_presentar(fuente) for fuente in fuentes]


def listar_extractos(actor, project_id, source_id, *, page_no: int | None = None, limit: int = 20) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    if fuente.verification_status == DocumentoFuente.Status.REJECTED:
        return {"source": _presentar(fuente), "excerpts": []}
    if not 1 <= limit <= 50 or (page_no is not None and page_no < 1):
        raise ErrorDominio("VALIDATION_ERROR", "Página o límite inválido")
    consulta = fuente.excerpts.order_by("chunk_no")
    if page_no is not None:
        consulta = consulta.filter(page_no=page_no)
    return {
        "source": _presentar(fuente),
        "excerpts": [{
            "excerpt_id": extracto.id, "physical_page": extracto.page_no,
            "text": extracto.text, "text_sha256": extracto.text_sha256,
        } for extracto in consulta[:limit]],
    }


def extraer_pendiente_multiformat(actor, project_id, source_id) -> dict:
    """Extrae estructuras Office conservando original/hash y localizadores nativos."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    if fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED:
        return {**_presentar(fuente), "upload_status": fuente.extraction_state,
                "segment_count": fuente.segments.count(),
                "extraction_details": fuente.extraction_details_json}
    if fuente.kind != DocumentoFuente.Kind.UPLOAD or fuente.verification_status != DocumentoFuente.Status.PENDING_EXTRACTION:
        raise ErrorDominio("VERSION_CONFLICT", "La fuente no está pendiente de extracción")
    try:
        with materializar_archivo(fuente.storage_key, sha256_esperado=fuente.sha256) as original:
            return _extraer_pendiente_multiformat_materializado(fuente, original)
    except (ErrorIntegridadArchivo, OSError, ValueError) as exc:
        raise ErrorDominio("DOCUMENT_UNREADABLE", "El archivo original no está disponible o no coincide con su hash") from exc


def _extraer_pendiente_multiformat_materializado(fuente, original: Path) -> dict:
    from thesis.integraciones.multiformato import extraer_documento_ofimatica
    extension = original.suffix.lower()
    segmentos, details = extraer_documento_ofimatica(original, extension)
    method_by_extension = {
        ".docx": DocumentoFuente.ExtractionMethod.PYTHON_DOCX,
        ".pptx": DocumentoFuente.ExtractionMethod.PYTHON_PPTX,
        ".xlsx": DocumentoFuente.ExtractionMethod.OPENPYXL,
    }
    resumen_hash = fuente.sha256
    filas = [SegmentoFuente(source=fuente, **segmento) for segmento in segmentos]
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        fuente = DocumentoFuente.objects.select_for_update().get(pk=fuente.pk)
        if fuente.verification_status != DocumentoFuente.Status.PENDING_EXTRACTION:
            raise ErrorDominio("VERSION_CONFLICT", "La fuente ya fue procesada por otro trabajo")
        fuente.verification_status = DocumentoFuente.Status.TEXT_CHECKED
        fuente.extraction_state = details["extraction_state"]
        fuente.extraction_method = method_by_extension[extension]
        fuente.extraction_details_json = {**details, "input_sha256": resumen_hash,
                                          "original_preserved": True,
                                          "claims_verified": False}
        fuente.save(update_fields=["verification_status", "extraction_state", "extraction_method",
                                   "extraction_details_json"])
        fuente.segments.all().delete()
        SegmentoFuente.objects.bulk_create(filas, batch_size=500)
    return {**_presentar(fuente), "upload_status": details["extraction_state"],
            "segment_count": len(filas), "extraction_details": fuente.extraction_details_json}


def listar_segmentos_fuente(actor, project_id, source_id, *, offset: int = 0, limit: int = 50) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    if not 0 <= offset <= 100_000 or not 1 <= limit <= 100:
        raise ErrorDominio("VALIDATION_ERROR", "Offset o límite inválido")
    consulta = fuente.segments.order_by("sequence_no")
    total = consulta.count()
    return {"source": _presentar(fuente), "offset": offset, "limit": limit,
            "total": total, "segments": [{
                "segment_id": elemento.id, "sequence_no": elemento.sequence_no,
                "kind": elemento.kind, "locator": elemento.locator_json,
                "text": elemento.text, "text_sha256": elemento.text_sha256,
                "extraction_method": elemento.extraction_method,
                "extraction_version": elemento.extraction_version,
                "metadata": elemento.metadata_json,
            } for elemento in consulta[offset:offset + limit]]}
