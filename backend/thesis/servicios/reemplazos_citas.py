"""Propuestas trazables de sustitución de fuente con aceptación explícita y revisión nueva."""

import hashlib
import json
from uuid import UUID, uuid5

from django.db import transaction

from thesis.models import (
    ChapterCitationOccurrence, ChapterDocument, CitationReplacementDecision,
    CitationReplacementProposal, ProjectParticipant, DocumentoFuente,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.documentos_capitulo import guardar_capitulo_documento
from thesis.servicios.apariciones_citas import frozen_referencia, listar_cita_marcas
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.citas_ieee import construir_ieee_cita_view


def _calcular_hash(value: dict) -> str:
    carga_util = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(carga_util).hexdigest()


def _presentar(proposal: CitationReplacementProposal, decision=None, *, idempotent=False) -> dict:
    return {
        "proposal_id": str(proposal.id),
        "occurrence_id": str(proposal.occurrence_id),
        "document_revision_id": str(proposal.document_revision_id),
        "expected_document_version": proposal.expected_document_version,
        "replacement_source_id": str(proposal.replacement_source_id),
        "previous_reference": proposal.previous_reference_snapshot,
        "replacement_reference": proposal.replacement_reference_snapshot,
        "previous_reference_sha256": proposal.previous_reference_sha256,
        "replacement_reference_sha256": proposal.replacement_reference_sha256,
        "rationale": proposal.rationale,
        "decision": ({
            "status": decision.status,
            "resulting_document_revision_id": str(decision.resulting_document_revision_id)
            if decision.resulting_document_revision_id else None,
            "decided_by_id": decision.decided_by_id,
            "decided_at": decision.decided_at.isoformat(),
            "reason": decision.reason,
        } if decision else None),
        "idempotent": idempotent,
    }


def _requerir_proyecto_participante(actor, project, *, owner_only=False):
    roles = [ProjectParticipant.Role.OWNER] if owner_only else [
        ProjectParticipant.Role.OWNER, ProjectParticipant.Role.ADVISOR,
    ]
    if not ProjectParticipant.objects.filter(project=project, user=actor, active=True, role__in=roles).exists():
        raise ErrorDominio("NOT_FOUND", "Proyecto no encontrado")


def crear_cita_reemplazo_propuesta(
    actor, project_id, chapter_no: int, occurrence_id, replacement_source_id,
    rationale: str, idempotency_key,
) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    _requerir_proyecto_participante(actor, proyecto)
    try:
        occurrence_uuid, uuid_fuente, clave = map(UUID, map(str, (occurrence_id, replacement_source_id, idempotency_key)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "Los IDs deben ser UUID") from exc
    rationale = rationale.strip()
    if not 10 <= len(rationale) <= 2000:
        raise ErrorDominio("VALIDATION_ERROR", "La justificación debe tener entre 10 y 2000 caracteres")

    with transaction.atomic():
        documento = ChapterDocument.objects.select_for_update().filter(
            chapter__project=proyecto, chapter__number=chapter_no,
        ).first()
        aparicion = ChapterCitationOccurrence.objects.select_related(
            "document_revision", "source",
        ).filter(
            pk=occurrence_uuid,
            document_revision__document__chapter__project=proyecto,
            document_revision__document__chapter__number=chapter_no,
        ).first()
        if documento is None or documento.current_revision is None or aparicion is None:
            raise ErrorDominio("NOT_FOUND", "Documento u ocurrencia de cita no encontrados")
        if aparicion.document_revision_id != documento.current_revision_id:
            raise ErrorDominio("VERSION_CONFLICT", "La cita pertenece a una revisión anterior; actualiza el documento")
        replacement = DocumentoFuente.objects.filter(project=proyecto, pk=uuid_fuente).first()
        if replacement is None:
            raise ErrorDominio("NOT_FOUND", "Fuente de reemplazo no encontrada en este proyecto")
        if replacement.id == aparicion.source_id:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente de reemplazo debe ser diferente")
        prior = CitationReplacementProposal.objects.filter(occurrence=aparicion, idempotency_key=clave).first()
        if prior:
            if prior.replacement_source_id != replacement.id or prior.rationale != rationale:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó con otra propuesta")
            return _presentar(prior, prior.decisions.first(), idempotent=True)

        referencia_anterior = aparicion.reference_snapshot
        referencia_reemplazo = frozen_referencia(replacement)
        proposal = CitationReplacementProposal.objects.create(
            occurrence=aparicion, document_revision=documento.current_revision,
            expected_document_version=documento.lock_version, replacement_source=replacement,
            previous_reference_snapshot=referencia_anterior,
            replacement_reference_snapshot=referencia_reemplazo,
            previous_reference_sha256=aparicion.reference_sha256,
            replacement_reference_sha256=_calcular_hash(referencia_reemplazo),
            rationale=rationale, idempotency_key=clave, created_by=actor,
        )
    return _presentar(proposal)


def decidir_cita_reemplazo(actor, project_id, chapter_no: int, proposal_id, action: str,
                                expected_document_version: int, idempotency_key, reason: str = "") -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    try:
        proposal_uuid, clave = UUID(str(proposal_id)), UUID(str(idempotency_key))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "proposal_id e idempotency_key deben ser UUID") from exc
    if action not in (CitationReplacementDecision.Status.ACCEPTED, CitationReplacementDecision.Status.REJECTED):
        raise ErrorDominio("VALIDATION_ERROR", "La decisión debe ser ACCEPTED o REJECTED")

    with transaction.atomic():
        proposal = CitationReplacementProposal.objects.select_for_update().select_related(
            "occurrence", "document_revision", "replacement_source",
        ).filter(
            pk=proposal_uuid,
            occurrence__document_revision__document__chapter__project=proyecto,
            occurrence__document_revision__document__chapter__number=chapter_no,
        ).first()
        if proposal is None:
            raise ErrorDominio("NOT_FOUND", "Propuesta de sustitución no encontrada")
        prior_decision = proposal.decisions.select_related("resulting_document_revision").first()
        if prior_decision:
            if (prior_decision.idempotency_key == clave and prior_decision.status == action
                    and prior_decision.reason == reason.strip()[:2000]):
                return _presentar(proposal, prior_decision, idempotent=True)
            raise ErrorDominio("VERSION_CONFLICT", "La propuesta ya tiene una decisión registrada")

        documento = ChapterDocument.objects.select_for_update().get(
            chapter=proposal.occurrence.document_revision.document.chapter,
        )
        if (documento.current_revision_id != proposal.document_revision_id
                or documento.lock_version != proposal.expected_document_version
                or expected_document_version != proposal.expected_document_version):
            raise ErrorDominio("VERSION_CONFLICT", "El documento cambió; vuelve a comparar la propuesta")
        if action == CitationReplacementDecision.Status.REJECTED:
            decision = CitationReplacementDecision.objects.create(
                proposal=proposal, status=action, expected_document_version=expected_document_version,
                resulting_document_revision=None, reason=reason.strip()[:2000], idempotency_key=clave,
                decided_by=actor,
            )
            return _presentar(proposal, decision)

        if _calcular_hash(frozen_referencia(proposal.replacement_source)) != proposal.replacement_reference_sha256:
            raise ErrorDominio("VERSION_CONFLICT", "Los metadatos de reemplazo cambiaron; genera una propuesta nueva")
        marcas = listar_cita_marcas(documento.current_revision)
        objetivo_encontrado = False
        entradas_cita = []
        for marca in marcas:
            elementos_fuente = []
            for elemento_fuente in marca["sources"]:
                id_fuente = elemento_fuente["source_id"]
                if marca["group_id"] == str(proposal.occurrence.group_id) and id_fuente == str(proposal.occurrence.source_id):
                    id_fuente = str(proposal.replacement_source_id)
                    objetivo_encontrado = True
                elementos_fuente.append({"source_id": id_fuente, "locator": elemento_fuente["locator"]})
            if len({elemento["source_id"] for elemento in elementos_fuente}) != len(elementos_fuente):
                raise ErrorDominio("VALIDATION_ERROR", "La fuente de reemplazo ya aparece en este grupo de cita")
            entradas_cita.append({
                "group_id": marca["group_id"], "block_id": marca["block_id"],
                "position": marca["position"], "sources": elementos_fuente,
            })
        if not objetivo_encontrado:
            raise ErrorDominio("VERSION_CONFLICT", "La cita propuesta no figura en la revisión vigente")
        replacement_revision = guardar_capitulo_documento(
            actor, proyecto.id, chapter_no, documento.current_revision.content_tree,
            documento.lock_version, str(uuid5(proposal.id, "accept-citation-replacement")),
            citations=entradas_cita,
        )
        from thesis.models import ChapterDocumentRevision

        resulting_revision = ChapterDocumentRevision.objects.get(pk=replacement_revision["revision_id"])
        decision = CitationReplacementDecision.objects.create(
            proposal=proposal, status=action, expected_document_version=expected_document_version,
            resulting_document_revision=resulting_revision, reason=reason.strip()[:2000],
            idempotency_key=clave, decided_by=actor,
        )
    return _presentar(proposal, decision)


def vista_previa_cita_reemplazo(actor, project_id, chapter_no: int, proposal_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    try:
        proposal_uuid = UUID(str(proposal_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "proposal_id debe ser UUID") from exc
    proposal = CitationReplacementProposal.objects.select_related("document_revision").filter(
        pk=proposal_uuid,
        occurrence__document_revision__document__chapter__project=proyecto,
        occurrence__document_revision__document__chapter__number=chapter_no,
    ).first()
    if proposal is None:
        raise ErrorDominio("NOT_FOUND", "Propuesta de sustitución no encontrada")
    return _presentar(proposal, proposal.decisions.first()) | {
        "preview": {
            "from": proposal.previous_reference_snapshot,
            "to": proposal.replacement_reference_snapshot,
            "current_ieee_view": construir_ieee_cita_view(proposal.document_revision),
            "requires_explicit_acceptance": True,
        },
    }
