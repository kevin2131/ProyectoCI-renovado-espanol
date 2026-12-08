"""Claim, heartbeat y cierre seguro de jobs ejecutados por conectores BYOA."""

import hashlib
import json
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError

from thesis.models import AIGenerationJob, AgentConnection, ResearchProfile
from thesis.servicios.contexto_trabajo_ia import _contexto_trabajo_es_actual
from thesis.servicios.serializacion_trabajo_ia import presentar_ia_trabajo
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.esquemas_salida import validar_salida_datos
from thesis.servicios.contratos_pasos import CONTRACTS

LEASE_SECONDS = 300
MAX_AGENT_EVENTS = 100
MAX_BYTES_EVENTO = 4096
MAX_PROVENANCE_BYTES = 16_000
SAFE_FAILURE_CODES = {
    "RUNTIME_UNAVAILABLE", "RUNTIME_TIMEOUT", "RUNTIME_FAILED", "OUTPUT_INVALID",
    "CONNECTION_REVOKED", "LEASE_EXPIRED", "TOOL_PERMISSION_DENIED",
}


def _propio_trabajo(connection: AgentConnection, job_id: UUID, *, lock=False) -> AIGenerationJob:
    qs = AIGenerationJob.objects.select_related("project", "workflow", "task").filter(
        pk=job_id,
        project_id=connection.project_id,
        agent_connection=connection,
        execution_mode=AIGenerationJob.ExecutionMode.BYOA,
    )
    if lock:
        qs = qs.select_for_update()
    trabajo = qs.first()
    if trabajo is None:
        raise ErrorDominio("NOT_FOUND", "Trabajo BYOA no encontrado")
    return trabajo


def reclamar_siguiente_trabajo_byoa(connection: AgentConnection) -> dict | None:
    now = timezone.now()
    with transaction.atomic():
        vencido = list(
            AIGenerationJob.objects.select_for_update(skip_locked=True).filter(
                agent_connection=connection,
                execution_mode=AIGenerationJob.ExecutionMode.BYOA,
                status=AIGenerationJob.Status.RUNNING,
                lease_expires_at__lte=now,
            )
        )
        for trabajo in vencido:
            trabajo.status = AIGenerationJob.Status.FAILED
            trabajo.error_code = "LEASE_EXPIRED"
            trabajo.error_message = "El conector dejó de renovar la tarea; vuelve a solicitarla si aún la necesitas"
            trabajo.finished_at = now
            trabajo.lease_expires_at = None
            trabajo.save(update_fields=["status", "error_code", "error_message", "finished_at", "lease_expires_at"])

        trabajo = (
            AIGenerationJob.objects.select_for_update(skip_locked=True)
            .select_related("project", "workflow", "task")
            .filter(
                agent_connection=connection,
                execution_mode=AIGenerationJob.ExecutionMode.BYOA,
                status=AIGenerationJob.Status.QUEUED,
                project__status="ACTIVE",
            )
            .order_by("created_at")
            .first()
        )
        if trabajo is None:
            return None
        trabajo.status = AIGenerationJob.Status.RUNNING
        trabajo.started_at = now
        trabajo.attempts += 1
        trabajo.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
        trabajo.save(update_fields=["status", "started_at", "attempts", "lease_expires_at"])
        return {
            "protocol_version": "1",
            "runtime": connection.runtime,
            "job_id": str(trabajo.pk),
            "correlation_id": str(trabajo.pk),
            "lease_expires_at": trabajo.lease_expires_at.isoformat(),
            "task": {
                "project_id": str(trabajo.project_id),
                "task_id": trabajo.workflow_task_id,
                "prompt_text": trabajo.prompt_text_used,
                "prompt_version": trabajo.prompt_version_used,
                "input_data": trabajo.input_data,
                "context_snapshot": trabajo.context_snapshot,
                "context_sha256": trabajo.context_sha256,
                "output_schema": trabajo.output_schema_used,
            },
        }


def heartbeat_byoa_trabajo(connection: AgentConnection, job_id: UUID) -> dict:
    now = timezone.now()
    with transaction.atomic():
        trabajo = _propio_trabajo(connection, job_id, lock=True)
        if trabajo.status == AIGenerationJob.Status.CANCELLED:
            return {"job_id": str(trabajo.pk), "status": trabajo.status, "cancelled": True}
        if trabajo.status != AIGenerationJob.Status.RUNNING:
            raise ErrorDominio("JOB_NOT_CANCELLABLE", "El trabajo ya no está en ejecución")
        if trabajo.lease_expires_at is None or trabajo.lease_expires_at <= now:
            trabajo.status = AIGenerationJob.Status.FAILED
            trabajo.error_code = "LEASE_EXPIRED"
            trabajo.error_message = "El lease de ejecución venció"
            trabajo.finished_at = now
            trabajo.lease_expires_at = None
            trabajo.save(update_fields=["status", "error_code", "error_message", "finished_at", "lease_expires_at"])
            return {"job_id": str(trabajo.pk), "status": trabajo.status, "cancelled": False, "error_code": trabajo.error_code}
        trabajo.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
        trabajo.save(update_fields=["lease_expires_at"])
        return {"job_id": str(trabajo.pk), "status": trabajo.status, "cancelled": False, "lease_expires_at": trabajo.lease_expires_at.isoformat()}


def agregar_evento_byoa(connection: AgentConnection, job_id: UUID, *, event_type: str, payload: dict) -> dict:
    if event_type not in {"progress", "tool_activity"} or not isinstance(payload, dict):
        raise ErrorDominio("INVALID_EVENT", "Evento de progreso no válido")
    if event_type == "progress":
        mensaje = payload.get("message")
        if not isinstance(mensaje, str) or len(mensaje) > 300:
            raise ErrorDominio("INVALID_EVENT", "El mensaje de progreso debe tener hasta 300 caracteres")
        carga_util_segura = {"message": mensaje}
    else:
        nombre_herramienta = payload.get("tool_name")
        if not isinstance(nombre_herramienta, str) or len(nombre_herramienta) > 80:
            raise ErrorDominio("INVALID_EVENT", "tool_name debe ser texto de hasta 80 caracteres")
        carga_util_segura = {"tool_name": nombre_herramienta}
    if len(json.dumps(carga_util_segura, ensure_ascii=False).encode("utf-8")) > MAX_BYTES_EVENTO:
        raise ErrorDominio("INVALID_EVENT", "El evento excede el tamaño permitido")
    with transaction.atomic():
        trabajo = _propio_trabajo(connection, job_id, lock=True)
        if trabajo.status != AIGenerationJob.Status.RUNNING or not trabajo.lease_expires_at or trabajo.lease_expires_at <= timezone.now():
            raise ErrorDominio("LEASE_EXPIRED", "El trabajo no tiene un lease de ejecución vigente")
        events = list(trabajo.agent_events or [])
        evento = {
            "event_id": str(uuid4()),
            "sequence": max((int(elemento.get("sequence", 0)) for elemento in events), default=0) + 1,
            "type": event_type,
            "created_at": timezone.now().isoformat(),
            "payload": carga_util_segura,
        }
        events.append(evento)
        trabajo.agent_events = events[-MAX_AGENT_EVENTS:]
        trabajo.save(update_fields=["agent_events"])
        return evento


def completar_byoa_trabajo(
    connection: AgentConnection,
    job_id: UUID,
    *,
    output_data: Any,
    provenance: dict | None = None,
    usage_data: dict | None = None,
) -> dict:
    if not isinstance(provenance or {}, dict) or not isinstance(usage_data or {}, dict):
        raise ErrorDominio("VALIDATION_ERROR", "provenance y usage deben ser objetos")
    provenance = provenance or {}
    usage_data = usage_data or {}
    for nombre, valor in (("provenance", provenance), ("usage_data", usage_data)):
        try:
            encoded = json.dumps(valor, ensure_ascii=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ErrorDominio("VALIDATION_ERROR", f"{nombre} debe ser JSON") from exc
        if len(encoded) > MAX_PROVENANCE_BYTES:
            raise ErrorDominio("OUTPUT_TOO_LARGE", f"{nombre} excede el tamaño permitido")
    trabajo = _propio_trabajo(connection, job_id)
    try:
        if trabajo.workflow_task_id in CONTRACTS:
            salida_validada = CONTRACTS[trabajo.workflow_task_id].model_validate(output_data).model_dump()
        else:
            salida_validada = validar_salida_datos(output_data, trabajo.output_schema_used)
    except ValidationError as exc:
        raise ErrorDominio("OUTPUT_INVALID", f"La propuesta no cumple el contrato {trabajo.workflow_task_id}: {str(exc)[:400]}") from exc
    except ErrorDominio:
        raise
    hash_salida = hashlib.sha256(
        json.dumps(salida_validada, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    now = timezone.now()
    with transaction.atomic():
        trabajo = _propio_trabajo(connection, job_id, lock=True)
        if trabajo.status == AIGenerationJob.Status.SUCCEEDED and trabajo.output_sha256 == hash_salida:
            return presentar_ia_trabajo(trabajo)
        if trabajo.status != AIGenerationJob.Status.RUNNING or not trabajo.lease_expires_at or trabajo.lease_expires_at <= now:
            raise ErrorDominio("LEASE_EXPIRED", "El trabajo no está en ejecución con un lease vigente")
        perfil = ResearchProfile.objects.select_for_update().get(project=trabajo.project)
        if not _contexto_trabajo_es_actual(trabajo, perfil):
            trabajo.status = AIGenerationJob.Status.FAILED
            trabajo.error_code = "CONTEXT_STALE"
            trabajo.error_message = "El contexto cambió mientras se generaba la propuesta; vuelve a solicitarla"
            trabajo.finished_at = now
            trabajo.lease_expires_at = None
            trabajo.save(update_fields=["status", "error_code", "error_message", "finished_at", "lease_expires_at"])
            return presentar_ia_trabajo(trabajo)
        trabajo.output_data = salida_validada
        trabajo.output_sha256 = hash_salida
        trabajo.provider = connection.runtime
        trabajo.model = str(provenance.get("model") or "")[:100]
        trabajo.usage_data = usage_data
        trabajo.agent_provenance = {
            "runtime": connection.runtime,
            "model": trabajo.model or None,
            "conversation_id": str(provenance.get("conversation_id") or "")[:200] or None,
        }
        trabajo.status = AIGenerationJob.Status.SUCCEEDED
        trabajo.acceptance_status = AIGenerationJob.AcceptanceStatus.PENDING_ACCEPTANCE
        trabajo.finished_at = now
        trabajo.lease_expires_at = None
        trabajo.save(update_fields=[
            "output_data", "output_sha256", "provider", "model", "usage_data", "agent_provenance",
            "status", "acceptance_status", "finished_at", "lease_expires_at",
        ])
    return presentar_ia_trabajo(trabajo)


def fallar_byoa_trabajo(connection: AgentConnection, job_id: UUID, *, error_code: str, message: str) -> dict:
    if error_code not in SAFE_FAILURE_CODES:
        error_code = "RUNTIME_FAILED"
    mensaje_seguro = message.strip()[:500] if isinstance(message, str) else "La ejecución del agente falló"
    with transaction.atomic():
        trabajo = _propio_trabajo(connection, job_id, lock=True)
        if trabajo.status != AIGenerationJob.Status.RUNNING:
            raise ErrorDominio("JOB_NOT_CANCELLABLE", "El trabajo ya no está en ejecución")
        if not trabajo.lease_expires_at or trabajo.lease_expires_at <= timezone.now():
            raise ErrorDominio("LEASE_EXPIRED", "El lease de ejecución venció")
        trabajo.status = AIGenerationJob.Status.FAILED
        trabajo.error_code = error_code
        trabajo.error_message = mensaje_seguro or "La ejecución del agente falló"
        trabajo.finished_at = timezone.now()
        trabajo.lease_expires_at = None
        trabajo.save(update_fields=["status", "error_code", "error_message", "finished_at", "lease_expires_at"])
    return presentar_ia_trabajo(trabajo)
