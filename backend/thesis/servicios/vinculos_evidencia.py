"""Vincula afirmaciones y pasajes; solo el asesor puede confirmar respaldo."""

import hashlib
import json

from django.db import transaction
from django.utils import timezone

from thesis.models import AgentConnection, ChapterRevision, EvidenceLink, ProjectParticipant, ExtractoFuente, SourcePassage
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio


def _presentar(link: EvidenceLink, *, idempotent_replay: bool = False) -> dict:
    return {"evidence_link_id": link.pk, "project_id": str(link.project_id),
            "revision_id": link.revision_id, "source_id": str(link.excerpt.source_id),
            "source_title": link.excerpt.source.title, "physical_page": link.excerpt.page_no,
            "excerpt_id": link.excerpt_id, "passage_id": link.passage_id,
            "claim_text": link.claim_text, "matched_text": link.matched_text,
            "start_char": link.start_char, "end_char": link.end_char,
            "excerpt_sha256": link.excerpt_sha256,
            "source_sha256": link.source_sha256,
            "extraction_sha256": link.extraction_sha256,
            "passage_sha256": link.passage_sha256,
            "creation_channel": link.creation_channel,
            "agent_connection_id": str(link.agent_connection_id) if link.agent_connection_id else None,
            "status": link.status,
            "created_by_id": link.created_by_id,
            "created_at": link.created_at.isoformat() if link.created_at else None,
            "reviewed_by_id": link.reviewed_by_id, "review_note": link.review_note,
            "reviewed_at": link.reviewed_at.isoformat() if link.reviewed_at else None,
            "automatically_verified": False, "idempotent_replay": idempotent_replay}


def _hash_peticion_evidencia(payload: dict) -> str:
    serializado = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def _reproducir_vinculo_idempotente(actor, proyecto, idempotency_key, request_sha256):
    if idempotency_key is None:
        return None
    previo = EvidenceLink.objects.filter(
        project=proyecto, created_by=actor, idempotency_key=idempotency_key,
    ).select_related("excerpt__source").first()
    if previo is None:
        return None
    if previo.request_sha256 != request_sha256:
        raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La clave de idempotencia ya se usó con otro vínculo")
    return _presentar(previo, idempotent_replay=True)


def _crear_vinculo(
    *, actor, proyecto, revision, extracto, passage, claim_text, start_char, end_char,
    matched_text, excerpt_sha256, source_sha256, extraction_sha256, passage_sha256=None,
    creation_channel=EvidenceLink.CreationChannel.WEB, agent_connection=None,
    idempotency_key=None, request_sha256=None,
):
    valores = {
        "revision": revision, "excerpt": extracto, "passage": passage,
        "claim_text": claim_text, "start_char": start_char, "end_char": end_char,
        "matched_text": matched_text, "excerpt_sha256": excerpt_sha256,
        "source_sha256": source_sha256, "extraction_sha256": extraction_sha256,
        "passage_sha256": passage_sha256,
        "creation_channel": creation_channel, "agent_connection": agent_connection,
        "idempotency_key": idempotency_key, "request_sha256": request_sha256,
    }
    if idempotency_key is None:
        vinculo = EvidenceLink.objects.create(project=proyecto, created_by=actor, **valores)
        return _presentar(vinculo)

    with transaction.atomic():
        vinculo, creado = EvidenceLink.objects.get_or_create(
            project=proyecto, created_by=actor, idempotency_key=idempotency_key,
            defaults=valores,
        )
    if not creado and vinculo.request_sha256 != request_sha256:
        raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La clave de idempotencia ya se usó con otro vínculo")
    return _presentar(vinculo, idempotent_replay=not creado)


def _validar_canal_creacion(proyecto, actor, creation_channel, agent_connection_id):
    if creation_channel not in EvidenceLink.CreationChannel.values:
        raise ErrorDominio("VALIDATION_ERROR", "Canal de creación inválido")
    conexion_agente = None
    if creation_channel == EvidenceLink.CreationChannel.MCP and agent_connection_id is None:
        raise ErrorDominio("AGENT_CONNECTION_REQUIRED", "La vinculación MCP requiere una conexión BYOA activa")
    if agent_connection_id is not None:
        if creation_channel != EvidenceLink.CreationChannel.MCP:
            raise ErrorDominio("VALIDATION_ERROR", "Solo MCP puede registrar una conexión de agente")
        conexion_agente = AgentConnection.objects.filter(
            pk=agent_connection_id, user=actor, project=proyecto,
        ).first()
        if conexion_agente is None or not conexion_agente.esta_activa:
            raise ErrorDominio("NOT_FOUND", "Conexión de agente no disponible para este proyecto")
    return conexion_agente


def crear_evidencia_vinculo(actor, project_id, excerpt_id: int, claim_text: str,
                         start_char: int, end_char: int, matched_text: str,
                         revision_id: int | None = None, idempotency_key=None, *,
                         creation_channel=EvidenceLink.CreationChannel.WEB,
                         agent_connection_id=None) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    conexion_agente = _validar_canal_creacion(proyecto, actor, creation_channel, agent_connection_id)
    claim_text = claim_text.strip()
    if not 10 <= len(claim_text) <= 1000:
        raise ErrorDominio("VALIDATION_ERROR", "La afirmación debe tener entre 10 y 1000 caracteres")
    request_sha256 = None
    if idempotency_key is not None:
        request_sha256 = _hash_peticion_evidencia({
            "excerpt_id": excerpt_id, "claim_text": claim_text, "start_char": start_char,
            "end_char": end_char, "matched_text": matched_text, "revision_id": revision_id,
            "creation_channel": creation_channel,
            "agent_connection_id": str(conexion_agente.pk) if conexion_agente else None,
        })
        previo = _reproducir_vinculo_idempotente(actor, proyecto, idempotency_key, request_sha256)
        if previo is not None:
            return previo
    extracto = ExtractoFuente.objects.select_related("source").filter(source__project=proyecto, pk=excerpt_id).first()
    if extracto is None or extracto.source.verification_status != extracto.source.Status.TEXT_CHECKED:
        raise ErrorDominio("NOT_FOUND", "Extracto no disponible")
    resumen_hash = hashlib.sha256(extracto.text.encode("utf-8")).hexdigest()
    if resumen_hash != extracto.text_sha256 or start_char < 0 or end_char <= start_char or extracto.text[start_char:end_char] != matched_text:
        raise ErrorDominio("VALIDATION_ERROR", "El pasaje no coincide con el extracto y su hash")
    revision = None
    if revision_id is not None:
        revision = ChapterRevision.objects.filter(chapter__project=proyecto, pk=revision_id).first()
        if revision is None or claim_text not in revision.content_md:
            raise ErrorDominio("VALIDATION_ERROR", "La afirmación no figura en la revisión indicada")
    hash_fuente = extracto.source.sha256
    hash_extraccion = extracto.source.derived_sha256 or hash_fuente
    return _crear_vinculo(
        actor=actor, proyecto=proyecto, revision=revision, extracto=extracto, passage=None,
        claim_text=claim_text, start_char=start_char, end_char=end_char, matched_text=matched_text,
        excerpt_sha256=resumen_hash, source_sha256=hash_fuente, extraction_sha256=hash_extraccion,
        passage_sha256=None,
        creation_channel=creation_channel, agent_connection=conexion_agente,
        idempotency_key=idempotency_key, request_sha256=request_sha256,
    )


def crear_evidencia_vinculo_desde_pasaje(
    actor, project_id, passage_id: int, claim_text: str, idempotency_key, *,
    creation_channel=EvidenceLink.CreationChannel.WEB, agent_connection_id=None,
) -> dict:
    """Vincula una afirmación del titular a un pasaje de PDF conservando hashes y página física."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    conexion_agente = _validar_canal_creacion(proyecto, actor, creation_channel, agent_connection_id)
    claim_text = claim_text.strip()
    if not 10 <= len(claim_text) <= 1000:
        raise ErrorDominio("VALIDATION_ERROR", "La afirmación debe tener entre 10 y 1000 caracteres")
    request_sha256 = _hash_peticion_evidencia({
        "passage_id": passage_id,
        "claim_text": claim_text,
        "creation_channel": creation_channel,
        "agent_connection_id": str(conexion_agente.pk) if conexion_agente else None,
    })
    previo = _reproducir_vinculo_idempotente(actor, proyecto, idempotency_key, request_sha256)
    if previo is not None:
        return previo

    pasaje = SourcePassage.objects.select_related(
        "excerpt__source", "segment__source",
    ).filter(pk=passage_id).first()
    if pasaje is None or pasaje.excerpt_id is None:
        raise ErrorDominio("PHYSICAL_PAGE_REQUIRED", "El vínculo inicial requiere un pasaje PDF con página física")
    extracto = pasaje.excerpt
    fuente = extracto.source
    if fuente.project_id != proyecto.pk:
        raise ErrorDominio("NOT_FOUND", "Pasaje no disponible en una fuente del proyecto")
    if fuente.verification_status != fuente.Status.TEXT_CHECKED:
        raise ErrorDominio("VALIDATION_ERROR", "La fuente aún no tiene texto procesado disponible para vincular. Completa el OCR o la extracción y vuelve a indexar los pasajes.")
    es_pdf = (fuente.mime_type or "").lower() == "application/pdf" or fuente.original_filename.lower().endswith(".pdf")
    if not es_pdf:
        raise ErrorDominio("PHYSICAL_PAGE_REQUIRED", "C4 solo vincula páginas físicas de PDF en este corte")
    if extracto.page_no < 1 or (fuente.page_count and extracto.page_no > fuente.page_count):
        raise ErrorDominio("INTEGRITY_ERROR", "La página física del pasaje no es válida para esta fuente")

    hash_extracto = hashlib.sha256(extracto.text.encode("utf-8")).hexdigest()
    hash_pasaje = hashlib.sha256(pasaje.text.encode("utf-8")).hexdigest()
    hash_fuente = fuente.sha256
    hash_extraccion = fuente.derived_sha256 or hash_fuente
    if (hash_extracto != extracto.text_sha256 or hash_pasaje != pasaje.text_sha256
            or not hash_fuente or not hash_extraccion):
        raise ErrorDominio("INTEGRITY_ERROR", "Los hashes del original, extracción o pasaje no son válidos")
    start_char = extracto.text.find(pasaje.text, pasaje.start_char)
    if start_char < 0 or start_char - pasaje.start_char > 500:
        raise ErrorDominio("VERSION_CONFLICT", "El pasaje indexado ya no se localiza en el extracto guardado")
    end_char = start_char + len(pasaje.text)
    return _crear_vinculo(
        actor=actor, proyecto=proyecto, revision=None, extracto=extracto, passage=pasaje,
        claim_text=claim_text, start_char=start_char, end_char=end_char,
        matched_text=pasaje.text, excerpt_sha256=hash_extracto,
        source_sha256=hash_fuente, extraction_sha256=hash_extraccion, passage_sha256=hash_pasaje,
        creation_channel=creation_channel, agent_connection=conexion_agente,
        idempotency_key=idempotency_key, request_sha256=request_sha256,
    )


def listar_evidencia_vinculos(actor, project_id, *, limit: int = 50) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id)
    if not 1 <= limit <= 100:
        raise ErrorDominio("VALIDATION_ERROR", "Límite inválido")
    return [_presentar(vinculo) for vinculo in EvidenceLink.objects.filter(project=proyecto)
            .select_related("excerpt__source", "passage").order_by("-created_at", "-id")[:limit]]


def revisar_evidencia_vinculo(actor, project_id, link_id: int, decision: str, note: str = "") -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    if not ProjectParticipant.objects.filter(project=proyecto, user=actor, active=True,
                                             role=ProjectParticipant.Role.ADVISOR).exists():
        raise ErrorDominio("NOT_FOUND", "Proyecto no encontrado")
    if decision not in (EvidenceLink.Status.CONFIRMED, EvidenceLink.Status.REJECTED):
        raise ErrorDominio("VALIDATION_ERROR", "Decisión inválida")
    with transaction.atomic():
        vinculo = EvidenceLink.objects.select_for_update().select_related("excerpt__source").filter(project=proyecto, pk=link_id).first()
        if vinculo is None:
            raise ErrorDominio("NOT_FOUND", "Vínculo de evidencia no encontrado")
        if vinculo.status != EvidenceLink.Status.CANDIDATE:
            raise ErrorDominio("VERSION_CONFLICT", "El vínculo ya fue revisado")
        fuente = vinculo.excerpt.source
        texto_citado = vinculo.excerpt.text[vinculo.start_char:vinculo.end_char]
        hash_pasaje_fijado = hashlib.sha256(vinculo.matched_text.encode("utf-8")).hexdigest()
        if (fuente.verification_status != fuente.Status.TEXT_CHECKED
                or hashlib.sha256(vinculo.excerpt.text.encode("utf-8")).hexdigest() != vinculo.excerpt_sha256
                or texto_citado != vinculo.matched_text
                or (vinculo.passage_sha256 and hash_pasaje_fijado != vinculo.passage_sha256)
                or (vinculo.source_sha256 and fuente.sha256 != vinculo.source_sha256)
                or (vinculo.extraction_sha256 and (fuente.derived_sha256 or fuente.sha256) != vinculo.extraction_sha256)):
            raise ErrorDominio("VERSION_CONFLICT", "El texto extraído cambió después de crear el vínculo")
        vinculo.status = decision
        vinculo.reviewed_by = actor
        vinculo.reviewed_at = timezone.now()
        vinculo.review_note = note.strip()[:2000]
        vinculo.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note"])
    return _presentar(vinculo)
