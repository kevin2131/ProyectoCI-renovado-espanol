"""Síntesis IA trazable de outputs exitosos de un lote B6.1."""

import hashlib
import json
import logging
from typing import Any
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from thesis.integraciones.llm import (
    ErrorLLM, MensajeLLM, ErrorSalidaLLMInvalida, obtener_adaptador_llm,
)
from thesis.models import (
    AIGenerationBatch, AIGenerationBatchItem, AIGenerationBatchSynthesis,
    AIGenerationJob,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio

logger = logging.getLogger(__name__)
VERSION_PROMPT_SINTESIS = 1
SYNTHESIS_PROMPT = (
    "Sintetiza comparativamente las salidas JSON que se te proporcionan. No escribas capítulos ni "
    "conviertas propuestas en hechos. Cada acuerdo, diferencia y recomendación debe citar los task_id "
    "de las salidas que lo sustentan. No inventes tareas, fuentes, datos o consenso. Si la evidencia "
    "no permite concluir algo, decláralo en gaps. Devuelve solo el objeto JSON del esquema."
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SynthesisAgreement(_StrictModel):
    claim: str = Field(min_length=1, max_length=1200)
    source_task_ids: list[str] = Field(min_length=1, max_length=8)


class SynthesisObservation(_StrictModel):
    task_id: str = Field(min_length=1, max_length=50)
    observation: str = Field(min_length=1, max_length=1200)


class SynthesisDifference(_StrictModel):
    topic: str = Field(min_length=1, max_length=300)
    observations: list[SynthesisObservation] = Field(min_length=1, max_length=8)


class SynthesisGap(_StrictModel):
    description: str = Field(min_length=1, max_length=1200)
    related_task_ids: list[str] = Field(default_factory=list, max_length=8)


class SynthesisRecommendation(_StrictModel):
    recommendation: str = Field(min_length=1, max_length=1200)
    rationale: str = Field(min_length=1, max_length=1200)
    source_task_ids: list[str] = Field(min_length=1, max_length=8)


class BatchSynthesisOutput(_StrictModel):
    summary: str = Field(min_length=1, max_length=3000)
    summary_source_task_ids: list[str] = Field(min_length=1, max_length=8)
    agreements: list[SynthesisAgreement] = Field(default_factory=list, max_length=12)
    differences: list[SynthesisDifference] = Field(default_factory=list, max_length=12)
    gaps: list[SynthesisGap] = Field(default_factory=list, max_length=12)
    recommendations: list[SynthesisRecommendation] = Field(default_factory=list, max_length=12)


def _calcular_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _hash_salida_fuente(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _presentar_sintesis(item: AIGenerationBatchSynthesis) -> dict:
    if _calcular_hash(item.source_snapshot) != item.source_snapshot_sha256:
        raise ErrorDominio("OUTPUT_INVALID", "El snapshot de fuentes de la síntesis no coincide con su hash")
    if item.status == AIGenerationBatchSynthesis.Status.SUCCEEDED and (
        not item.output_sha256 or _calcular_hash(item.output_data) != item.output_sha256
    ):
        raise ErrorDominio("OUTPUT_INVALID", "El output de síntesis no coincide con su hash")
    fuentes = [
        {
            "job_id": fuente.get("job_id"),
            "task_id": fuente.get("task_id"),
            "output_sha256": fuente.get("output_sha256"),
            "acceptance_status_at_snapshot": fuente.get("acceptance_status"),
        }
        for fuente in item.source_snapshot
    ]
    return {
        "synthesis_id": str(item.id),
        "batch_id": str(item.batch_id),
        "project_id": str(item.batch.project_id),
        "status": item.status,
        "decision_status": item.decision_status,
        "request_sha256": item.request_sha256,
        "source_snapshot_sha256": item.source_snapshot_sha256,
        "sources": fuentes,
        "output_data": item.output_data if item.status == AIGenerationBatchSynthesis.Status.SUCCEEDED else None,
        "output_sha256": item.output_sha256 if item.status == AIGenerationBatchSynthesis.Status.SUCCEEDED else "",
        "provider": item.provider or None,
        "model": item.model or None,
        "usage": item.usage_data,
        "error_code": item.error_code or None,
        "error_message": item.error_message or None,
        "decision_reason": item.decision_reason or None,
        "attempts": item.attempts,
        "created_at": item.created_at.isoformat(),
        "started_at": item.started_at.isoformat() if item.started_at else None,
        "finished_at": item.finished_at.isoformat() if item.finished_at else None,
        "decision_at": item.decision_at.isoformat() if item.decision_at else None,
    }


def _crear_fuente_instantanea(batch: AIGenerationBatch, requested_ids: list[UUID]) -> tuple[list[dict], list[str]]:
    elementos = list(
        AIGenerationBatchItem.objects.filter(batch=batch, job_id__in=requested_ids)
        .select_related("job").order_by("item_order")
    )
    if len(elementos) != len(requested_ids):
        raise ErrorDominio("NOT_FOUND", "Uno o más jobs no pertenecen a este lote")
    fuentes = []
    ids_tareas = []
    for elemento in elementos:
        trabajo = elemento.job
        if trabajo.status != AIGenerationJob.Status.SUCCEEDED or not isinstance(trabajo.output_data, dict):
            raise ErrorDominio("BATCH_SYNTHESIS_NOT_READY", "Todos los outputs seleccionados deben estar SUCCEEDED")
        if not trabajo.output_sha256 or _hash_salida_fuente(trabajo.output_data) != trabajo.output_sha256:
            raise ErrorDominio("OUTPUT_INVALID", f"El output persistido de '{trabajo.workflow_task_id}' no coincide con su hash")
        fuentes.append({
            "job_id": str(trabajo.id),
            "task_id": elemento.task_id,
            "output_sha256": trabajo.output_sha256,
            "acceptance_status": trabajo.acceptance_status,
            "output_data": trabajo.output_data,
        })
        ids_tareas.append(elemento.task_id)
    return fuentes, ids_tareas


def crear_lote_sintesis(
    actor: Any, project_id: UUID, batch_id: UUID, job_ids: list[UUID], idempotency_key: UUID,
) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if not isinstance(job_ids, list) or not 2 <= len(job_ids) <= 8 or len(set(job_ids)) != len(job_ids):
        raise ErrorDominio("VALIDATION_ERROR", "job_ids debe contener de 2 a 8 IDs distintos")
    datos_solicitud = {"batch_id": str(batch_id), "job_ids": sorted(str(valor) for valor in job_ids)}
    hash_solicitud = _calcular_hash(datos_solicitud)
    with transaction.atomic():
        lote = AIGenerationBatch.objects.select_for_update().filter(project=proyecto, pk=batch_id).first()
        if lote is None:
            raise ErrorDominio("NOT_FOUND", "Lote de generación no encontrado")
        existente = AIGenerationBatchSynthesis.objects.filter(batch=lote, idempotency_key=idempotency_key).first()
        if existente:
            if existente.request_sha256 != hash_solicitud:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "La clave ya fue usada para otra selección de síntesis")
            return _presentar_sintesis(existente)
        fuentes, ids_tareas = _crear_fuente_instantanea(lote, job_ids)
        if len(set(ids_tareas)) != len(ids_tareas):
            raise ErrorDominio("VALIDATION_ERROR", "La síntesis requiere tareas distintas")
        hash_fuente = _calcular_hash(fuentes)
        solicitud = AIGenerationBatchSynthesis.objects.create(
            batch=lote,
            requested_by=actor,
            idempotency_key=idempotency_key,
            request_data=datos_solicitud,
            request_sha256=hash_solicitud,
            source_snapshot=fuentes,
            source_snapshot_sha256=hash_fuente,
            prompt_text_used=SYNTHESIS_PROMPT,
            prompt_version_used=VERSION_PROMPT_SINTESIS,
            output_schema_used=BatchSynthesisOutput.model_json_schema(),
            status=AIGenerationBatchSynthesis.Status.QUEUED,
        )
        return _presentar_sintesis(solicitud)


def obtener_lote_sintesis(actor: Any, project_id: UUID, batch_id: UUID, synthesis_id: UUID) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    elemento = AIGenerationBatchSynthesis.objects.select_related("batch").filter(
        batch__project=proyecto, batch_id=batch_id, pk=synthesis_id,
    ).first()
    if elemento is None:
        raise ErrorDominio("NOT_FOUND", "Síntesis de lote no encontrada")
    return _presentar_sintesis(elemento)


def listar_sintesis_lote(actor: Any, project_id: UUID, batch_id: UUID) -> list[dict]:
    proyecto = requerir_proyecto(actor, project_id)
    lote = AIGenerationBatch.objects.filter(project=proyecto, pk=batch_id).first()
    if lote is None:
        raise ErrorDominio("NOT_FOUND", "Lote de generación no encontrado")
    return [
        _presentar_sintesis(elemento)
        for elemento in AIGenerationBatchSynthesis.objects.filter(batch=lote).select_related("batch")[:50]
    ]


def cancelar_lote_sintesis(actor: Any, project_id: UUID, batch_id: UUID, synthesis_id: UUID) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    with transaction.atomic():
        elemento = AIGenerationBatchSynthesis.objects.select_for_update().select_related("batch").filter(
            batch__project=proyecto, batch_id=batch_id, pk=synthesis_id,
        ).first()
        if elemento is None:
            raise ErrorDominio("NOT_FOUND", "Síntesis de lote no encontrada")
        if elemento.status != AIGenerationBatchSynthesis.Status.QUEUED:
            raise ErrorDominio("JOB_NOT_CANCELLABLE", "Solo se puede cancelar una síntesis que sigue QUEUED")
        elemento.status = AIGenerationBatchSynthesis.Status.CANCELLED
        elemento.finished_at = timezone.now()
        elemento.save(update_fields=["status", "finished_at"])
    return _presentar_sintesis(elemento)


def decidir_lote_sintesis(
    actor: Any, project_id: UUID, batch_id: UUID, synthesis_id: UUID,
    decision: str, decision_key: UUID, reason: str = "",
) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if decision not in {"ACCEPTED", "REJECTED"}:
        raise ErrorDominio("VALIDATION_ERROR", "decision debe ser ACCEPTED o REJECTED")
    reason = reason.strip()
    if len(reason) > 1000:
        raise ErrorDominio("VALIDATION_ERROR", "reason no puede superar 1000 caracteres")
    with transaction.atomic():
        elemento = AIGenerationBatchSynthesis.objects.select_for_update().select_related("batch").filter(
            batch__project=proyecto, batch_id=batch_id, pk=synthesis_id,
        ).first()
        if elemento is None:
            raise ErrorDominio("NOT_FOUND", "Síntesis de lote no encontrada")
        if elemento.status != AIGenerationBatchSynthesis.Status.SUCCEEDED:
            raise ErrorDominio("VERSION_CONFLICT", "Solo se puede revisar una síntesis SUCCEEDED")
        if elemento.decision_status != AIGenerationBatchSynthesis.DecisionStatus.PENDING_REVIEW:
            if elemento.decision_key == decision_key and elemento.decision_status == decision and elemento.decision_reason == reason:
                return _presentar_sintesis(elemento)
            raise ErrorDominio("VERSION_CONFLICT", "La síntesis ya recibió una decisión final")
        elemento.decision_status = decision
        elemento.decision_by = actor
        elemento.decision_key = decision_key
        elemento.decision_reason = reason
        elemento.decision_at = timezone.now()
        elemento.save(update_fields=["decision_status", "decision_by", "decision_key", "decision_reason", "decision_at"])
    return _presentar_sintesis(elemento)


def _fallar_sintesis(item: AIGenerationBatchSynthesis, error_code: str, error_message: str) -> None:
    item.status = AIGenerationBatchSynthesis.Status.FAILED
    item.error_code = error_code[:50]
    item.error_message = error_message[:2000]
    item.finished_at = timezone.now()
    item.save(update_fields=["status", "error_code", "error_message", "finished_at"])


def procesar_lote_sintesis_trabajo(synthesis_id: UUID, *, already_claimed: bool = False) -> AIGenerationBatchSynthesis | None:
    with transaction.atomic():
        elemento = AIGenerationBatchSynthesis.objects.select_for_update().select_related("batch").filter(pk=synthesis_id).first()
        esperado = AIGenerationBatchSynthesis.Status.RUNNING if already_claimed else AIGenerationBatchSynthesis.Status.QUEUED
        if elemento is None or elemento.status != esperado:
            return elemento
        if not already_claimed:
            elemento.status = AIGenerationBatchSynthesis.Status.RUNNING
            elemento.started_at = timezone.now()
            elemento.attempts += 1
            elemento.save(update_fields=["status", "started_at", "attempts"])
        if _calcular_hash(elemento.source_snapshot) != elemento.source_snapshot_sha256:
            _fallar_sintesis(elemento, "OUTPUT_INVALID", "El snapshot de entradas de síntesis no coincide con su hash")
            return elemento
        fuentes = elemento.source_snapshot

    try:
        adapter = obtener_adaptador_llm()
        resultado = adapter.generar_estructurado(
            messages=[
                MensajeLLM(role="system", content=elemento.prompt_text_used),
                MensajeLLM(
                    role="user",
                    content=(
                        "Integra solo estas propuestas de tareas independientes. Conserva las referencias "
                        "a task_id y distingue acuerdos, diferencias, vacíos y recomendaciones.\n\n"
                        + json.dumps(fuentes, ensure_ascii=False)
                    ),
                ),
            ],
            output_schema=elemento.output_schema_used,
            timeout=30.0,
        )
        salida = BatchSynthesisOutput.model_validate(resultado.content_json).model_dump()
        ids_tareas_permitidos = {fuente["task_id"] for fuente in fuentes}
        referenced = set(salida["summary_source_task_ids"])
        for group in (salida["agreements"], salida["recommendations"]):
            for entrada in group:
                referenced.update(entrada["source_task_ids"])
        for difference in salida["differences"]:
            referenced.update(observation["task_id"] for observation in difference["observations"])
        for gap in salida["gaps"]:
            referenced.update(gap["related_task_ids"])
        if not referenced.issubset(ids_tareas_permitidos):
            raise ErrorSalidaLLMInvalida("La síntesis refiere task_id que no forma parte del snapshot")
        if not referenced:
            raise ErrorSalidaLLMInvalida("La síntesis no conserva referencias a los outputs seleccionados")
    except ErrorLLM as exc:
        with transaction.atomic():
            actual = AIGenerationBatchSynthesis.objects.select_for_update().get(pk=synthesis_id)
            if actual.status == AIGenerationBatchSynthesis.Status.RUNNING:
                _fallar_sintesis(actual, exc.code, str(exc))
            return actual
    except (ValidationError, ValueError, TypeError) as exc:
        with transaction.atomic():
            actual = AIGenerationBatchSynthesis.objects.select_for_update().get(pk=synthesis_id)
            if actual.status == AIGenerationBatchSynthesis.Status.RUNNING:
                _fallar_sintesis(actual, "OUTPUT_INVALID", str(exc))
            return actual
    except Exception:
        logger.exception("Falla inesperada al sintetizar lote %s", synthesis_id)
        with transaction.atomic():
            actual = AIGenerationBatchSynthesis.objects.select_for_update().get(pk=synthesis_id)
            if actual.status == AIGenerationBatchSynthesis.Status.RUNNING:
                _fallar_sintesis(actual, "PROVIDER_UNAVAILABLE", "Falla inesperada en el proveedor de IA")
            return actual

    hash_salida = _calcular_hash(salida)
    with transaction.atomic():
        actual = AIGenerationBatchSynthesis.objects.select_for_update().get(pk=synthesis_id)
        if actual.status != AIGenerationBatchSynthesis.Status.RUNNING:
            return actual
        actual.output_data = salida
        actual.output_sha256 = hash_salida
        actual.provider = resultado.provider
        actual.model = resultado.model
        actual.usage_data = resultado.usage or {}
        actual.status = AIGenerationBatchSynthesis.Status.SUCCEEDED
        actual.finished_at = timezone.now()
        actual.save(update_fields=["output_data", "output_sha256", "provider", "model", "usage_data", "status", "finished_at"])
    return actual
