"""Presentación de datos de dominio; sin cambios de persistencia."""

from thesis.models import DocumentoFuente
from thesis.integraciones.ocr import MAX_PAGINAS_OCR_POR_TRABAJO
from thesis.integraciones.disposicion_pdf import MAX_PAGINAS_MAQUETACION_POR_TRABAJO, disposicion_pdf_disponible


def _presentar(source: DocumentoFuente, *, download_status: str | None = None) -> dict:
    excerpt_count = getattr(source, "_excerpt_count", None)
    segment_count = getattr(source, "_segment_count", None)
    bibliografia_confirmada = bool(
        (source.extraction_details_json or {}).get("confirmed_bibliography", {}).get("confirmed")
    )
    autores_visibles = [str(a).strip() for a in (source.authors_json or []) if str(a).strip()]
    resultado = {
        "source_id": str(source.id), "project_id": str(source.project_id),
        "kind": source.kind,
        "openalex_id": source.openalex_id,
        "record_provider": source.record_provider,
        "provider_record_id": source.provider_record_id,
        "imported_file_sha256": source.imported_file_sha256,
        "title": source.title if (source.kind == DocumentoFuente.Kind.EXTERNAL or bibliografia_confirmada) else None,
        "abstract": source.abstract or None,
        "publication_venue": source.publication_venue or None,
        "display_label": source.title,
        "original_filename": source.original_filename or None,
        "metadata_origin": source.metadata_origin if source.kind == DocumentoFuente.Kind.EXTERNAL else source.metadata_origin,
        "title_verified_against_cover": False,
        "authors": autores_visibles if (source.kind == DocumentoFuente.Kind.EXTERNAL or bibliografia_confirmada or autores_visibles) else None,
        "publication_year": source.publication_year,
        "doi": source.doi,
        "authors_from_openalex": source.authors_json if source.record_provider == DocumentoFuente.RecordProvider.OPENALEX else None,
        "publication_year_from_openalex": source.publication_year if source.record_provider == DocumentoFuente.RecordProvider.OPENALEX else None,
        "doi_from_openalex": source.doi if source.record_provider == DocumentoFuente.RecordProvider.OPENALEX else None,
        "record_url": source.openalex_id or source.url,
        "landing_page_url": source.url, "pdf_url": source.pdf_url,
        "openalex_retracted": source.openalex_retracted,
        "verification_status": source.verification_status,
        "physical_page_count": source.page_count,
        "ocr_page_limit": MAX_PAGINAS_OCR_POR_TRABAJO,
        "pdf_layout_page_limit": MAX_PAGINAS_MAQUETACION_POR_TRABAJO,
        "pdf_layout_available": disposicion_pdf_disponible(),
        "text_extraction_method": source.extraction_method,
        "extraction_state": source.extraction_state,
        "extraction_details": source.extraction_details_json,
        "ocr_quality": (source.extraction_details_json or {}).get("ocr_execution", {}).get("quality_metric", "NOT_MEASURED"),
        "ocr_low_confidence_pages": (source.extraction_details_json or {}).get("ocr_execution", {}).get("low_confidence_pages", []),
        "cover_metadata_missing": [campo for campo, faltante in (
            ("title", not bool(source.title and (source.kind == DocumentoFuente.Kind.EXTERNAL or bibliografia_confirmada))),
            ("authors", not bool(autores_visibles)),
            ("publication_year", source.publication_year is None),
        ) if faltante],
        "ocr_derived_sha256": source.derived_sha256,
        "full_text_extracted": (source.verification_status == DocumentoFuente.Status.TEXT_CHECKED
                                and source.extraction_state not in {"NO_TEXT", "PARTIAL"}),
        "bibliography_confirmed": bibliografia_confirmada,
        "confirmed_bibliography": (source.extraction_details_json or {}).get("confirmed_bibliography"),
        "has_original_pdf": bool(
            source.storage_key
            and (source.mime_type == "application/pdf" or (source.original_filename or "").lower().endswith(".pdf"))
        ),
        "verification_level": (
            "USER_UPLOADED_DOCUMENT" if source.kind == DocumentoFuente.Kind.UPLOAD else
            "METADATA_ONLY" if source.metadata_origin == DocumentoFuente.MetadataOrigin.PROVIDER_API else
            "USER_SUPPLIED_METADATA_UNVERIFIED"
        ),
        "cover_metadata_verified": False,
        "scientific_claims_verified": False,
        "excerpt_count": source.excerpts.count() if excerpt_count is None else excerpt_count,
        "segment_count": source.segments.count() if segment_count is None else segment_count,
    }
    if download_status:
        resultado["download_status"] = download_status
    return resultado
