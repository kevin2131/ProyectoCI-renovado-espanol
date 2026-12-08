"""Enlace trazable entre una cita, la afirmación y un pasaje; sin evaluación semántica automática."""

import hashlib
from uuid import UUID

from django.db import transaction

from thesis.models import (
    ChapterCitationOccurrence, CitationEvidenceReview, ProjectParticipant,
    ExtractoFuente, SourceMetadataCheck,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio


def _huella(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _presentar(review: CitationEvidenceReview) -> dict:
    fuente = review.occurrence.source
    return {
        "review_id": str(review.id),
        "occurrence_id": str(review.occurrence_id),
        "source_id": str(fuente.id),
        "source_identity": "CROSSREF_CHECKED" if SourceMetadataCheck.objects.filter(source=fuente).exists()
        else "NOT_CHECKED",
        "source_text_status": fuente.verification_status,
        "automated_semantic_assessment": "NOT_PERFORMED",
        "chapter_document_revision_id": str(review.occurrence.document_revision_id),
        "claim_text": review.claim_text,
        "claim_sha256": review.claim_sha256,
        "claim_range": {"start": review.claim_start, "end": review.claim_end},
        "excerpt_id": review.excerpt_id,
        "physical_page": review.excerpt.page_no,
        "matched_text": review.matched_text,
        "excerpt_range": {"start": review.excerpt_start, "end": review.excerpt_end},
        "excerpt_sha256": review.excerpt_sha256,
        "status": review.status,
        "review_version": review.review_version,
        "previous_review_id": str(review.previous_review_id) if review.previous_review_id else None,
        "review_note": review.review_note,
        "created_by_id": review.created_by_id,
        "created_at": review.created_at.isoformat(),
    }


def _obtener_aparicion(project, chapter_no: int, occurrence_id) -> ChapterCitationOccurrence:
    try:
        id_normalizado = UUID(str(occurrence_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "occurrence_id debe ser UUID") from exc
    aparicion = ChapterCitationOccurrence.objects.select_related(
        "source", "document_revision__document__chapter",
    ).filter(
        pk=id_normalizado,
        document_revision__document__chapter__project=project,
        document_revision__document__chapter__number=chapter_no,
    ).first()
    if aparicion is None:
        raise ErrorDominio("NOT_FOUND", "Ocurrencia de cita no encontrada")
    return aparicion


def crear_cita_evidencia_candidato(
    actor, project_id, chapter_no: int, occurrence_id, excerpt_id: int,
    claim_start: int, claim_end: int, excerpt_start: int, excerpt_end: int,
    idempotency_key,
) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    aparicion = _obtener_aparicion(proyecto, chapter_no, occurrence_id)
    try:
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc
    bloque = next((elemento for elemento in aparicion.document_revision.content_tree.get("blocks", [])
                  if elemento.get("id") == str(aparicion.block_id)), None)
    if not bloque or bloque.get("type") != "paragraph":
        raise ErrorDominio("VERSION_CONFLICT", "El bloque citado ya no se puede localizar en su revisión")
    texto = bloque["text"]
    if (type(claim_start) is not int or type(claim_end) is not int or claim_start < 0
            or claim_end > len(texto) or claim_end <= claim_start
            or not claim_start <= aparicion.char_offset <= claim_end):
        raise ErrorDominio("VALIDATION_ERROR", "El rango de afirmación debe incluir el ancla de la cita")
    texto_afirmacion = texto[claim_start:claim_end]
    if not 10 <= len(texto_afirmacion.strip()) <= 1000:
        raise ErrorDominio("VALIDATION_ERROR", "La afirmación seleccionada debe tener entre 10 y 1000 caracteres")

    extracto = ExtractoFuente.objects.select_related("source").filter(
        source__project=proyecto, pk=excerpt_id,
    ).first()
    if extracto is None or extracto.source_id != aparicion.source_id:
        raise ErrorDominio("NOT_FOUND", "El pasaje no pertenece a la fuente citada")
    if extracto.source.verification_status != extracto.source.Status.TEXT_CHECKED:
        raise ErrorDominio("INSUFFICIENT_ACCESS", "La fuente aún no tiene texto extraído y verificable")
    if _huella(extracto.text) != extracto.text_sha256:
        raise ErrorDominio("VERSION_CONFLICT", "El hash del pasaje no coincide con el texto almacenado")
    if (type(excerpt_start) is not int or type(excerpt_end) is not int or excerpt_start < 0
            or excerpt_end > len(extracto.text) or excerpt_end <= excerpt_start):
        raise ErrorDominio("VALIDATION_ERROR", "Rango del pasaje inválido")

    with transaction.atomic():
        prior = CitationEvidenceReview.objects.filter(occurrence=aparicion).order_by("-review_version").first()
        version_local = prior.review_version + 1 if prior else 1
        existente = CitationEvidenceReview.objects.filter(occurrence=aparicion, idempotency_key=clave).first()
        if existente:
            if (existente.excerpt_id != extracto.id or existente.claim_start != claim_start
                    or existente.claim_end != claim_end or existente.excerpt_start != excerpt_start
                    or existente.excerpt_end != excerpt_end):
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó con otro pasaje")
            return _presentar(existente) | {"idempotent": True}
        texto_coincidente = extracto.text[excerpt_start:excerpt_end]
        if not texto_coincidente.strip():
            raise ErrorDominio("VALIDATION_ERROR", "El rango del pasaje no puede estar vacío")
        review = CitationEvidenceReview.objects.create(
            occurrence=aparicion, excerpt=extracto, claim_text=texto_afirmacion,
            claim_start=claim_start, claim_end=claim_end, claim_sha256=_huella(texto_afirmacion),
            excerpt_start=excerpt_start, excerpt_end=excerpt_end, matched_text=texto_coincidente,
            excerpt_sha256=extracto.text_sha256, status=CitationEvidenceReview.Status.CANDIDATE,
            review_version=version_local, previous_review=prior, idempotency_key=clave, created_by=actor,
        )
    return _presentar(review) | {"idempotent": False}


def revisar_cita_evidencia(actor, project_id, chapter_no: int, review_id, status: str,
                             expected_version: int, idempotency_key, note: str = "") -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    if not ProjectParticipant.objects.filter(
        project=proyecto, user=actor, active=True, role=ProjectParticipant.Role.ADVISOR,
    ).exists():
        raise ErrorDominio("NOT_FOUND", "Proyecto no encontrado")
    if status not in {
        CitationEvidenceReview.Status.SUPPORTS, CitationEvidenceReview.Status.CONTRADICTS,
        CitationEvidenceReview.Status.UNRELATED, CitationEvidenceReview.Status.INSUFFICIENT,
    }:
        raise ErrorDominio("VALIDATION_ERROR", "La decisión del asesor no está admitida")
    try:
        id_normalizado = UUID(str(review_id))
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "review_id e idempotency_key deben ser UUID") from exc

    with transaction.atomic():
        prior = CitationEvidenceReview.objects.select_for_update().filter(
            occurrence__document_revision__document__chapter__project=proyecto,
            occurrence__document_revision__document__chapter__number=chapter_no,
            pk=id_normalizado,
        ).select_related("occurrence__source", "excerpt", "occurrence").first()
        if prior is None:
            raise ErrorDominio("NOT_FOUND", "Revisión de evidencia no encontrada")
        ultimo = CitationEvidenceReview.objects.select_for_update().filter(
            occurrence=prior.occurrence,
        ).order_by("-review_version").first()
        existente = CitationEvidenceReview.objects.filter(occurrence=prior.occurrence, idempotency_key=clave).first()
        if existente:
            if (existente.status != status or existente.previous_review_id != prior.id
                    or existente.review_note != note.strip()[:2000]):
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó con otra decisión")
            return _presentar(existente) | {"idempotent": True}
        if ultimo.pk != prior.pk or prior.review_version != expected_version:
            raise ErrorDominio("VERSION_CONFLICT", "La evaluación cambió; carga el historial vigente")
        if hashlib.sha256(prior.excerpt.text.encode("utf-8")).hexdigest() != prior.excerpt_sha256:
            raise ErrorDominio("VERSION_CONFLICT", "El pasaje cambió después de crear la evaluación")
        review = CitationEvidenceReview.objects.create(
            occurrence=prior.occurrence, excerpt=prior.excerpt, claim_text=prior.claim_text,
            claim_start=prior.claim_start, claim_end=prior.claim_end, claim_sha256=prior.claim_sha256,
            excerpt_start=prior.excerpt_start, excerpt_end=prior.excerpt_end,
            matched_text=prior.matched_text, excerpt_sha256=prior.excerpt_sha256,
            status=status, review_version=prior.review_version + 1, previous_review=prior,
            idempotency_key=clave, review_note=note.strip()[:2000], created_by=actor,
        )
    return _presentar(review) | {"idempotent": False}


def listar_cita_evidencia(actor, project_id, chapter_no: int, occurrence_id) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id)
    aparicion = _obtener_aparicion(proyecto, chapter_no, occurrence_id)
    return [_presentar(fila) for fila in CitationEvidenceReview.objects.filter(
        occurrence=aparicion,
    ).select_related("occurrence__source", "excerpt", "previous_review", "created_by").order_by("review_version")]
