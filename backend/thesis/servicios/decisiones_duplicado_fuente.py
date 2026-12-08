"""Casos de uso para decisiones humanas, versionadas, sobre duplicados candidatos."""

from uuid import UUID

from django.db import transaction
from django.db.models import Max

from thesis.models import Project, DocumentoFuente, SourceDuplicateDecision
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.duplicados_fuentes import coincidencia_duplicado


def _uuid(value, field: str) -> UUID:
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", f"{field} debe ser UUID") from exc


def _presentar(row: SourceDuplicateDecision, *, is_current: bool) -> dict:
    return {
        "decision_id": str(row.id), "project_id": str(row.project_id),
        "source_a_id": str(row.source_a_id), "source_b_id": str(row.source_b_id),
        "decision_no": row.decision_no, "match_basis": row.match_basis, "decision": row.decision,
        "primary_source_id": str(row.primary_source_id) if row.primary_source_id else None, "note": row.note,
        "created_by_id": row.created_by_id, "idempotency_key": str(row.idempotency_key),
        "created_at": row.created_at.isoformat(), "is_current": is_current,
    }


def decidir_fuente_duplicado(actor, project_id, source_id, other_source_id, decision: str,
                            note: str = "", idempotency_key=None, primary_source_id=None) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    uuid_fuente = _uuid(source_id, "source_id")
    other_uuid = _uuid(other_source_id, "other_source_id")
    clave = _uuid(idempotency_key, "idempotency_key")
    primary_uuid = _uuid(primary_source_id, "primary_source_id") if primary_source_id else None
    if uuid_fuente == other_uuid:
        raise ErrorDominio("VALIDATION_ERROR", "Se requieren dos fuentes diferentes")
    try:
        valor_decision = SourceDuplicateDecision.Decision(decision)
    except ValueError as exc:
        raise ErrorDominio("VALIDATION_ERROR", "decision no es una opción admitida") from exc
    if (valor_decision == SourceDuplicateDecision.Decision.SET_PRIMARY) != (primary_uuid is not None):
        raise ErrorDominio("VALIDATION_ERROR", "SET_PRIMARY requiere primary_source_id; las otras decisiones no lo admiten")
    if primary_uuid and primary_uuid not in {uuid_fuente, other_uuid}:
        raise ErrorDominio("VALIDATION_ERROR", "primary_source_id debe ser una de las dos fuentes")
    note = str(note or "").strip()
    if len(note) > 2000:
        raise ErrorDominio("VALIDATION_ERROR", "note supera 2000 caracteres")

    with transaction.atomic():
        # El bloqueo por proyecto serializa el número de versión y la idempotencia.
        Project.objects.select_for_update().get(pk=proyecto.pk)
        clave_existente = SourceDuplicateDecision.objects.filter(project=proyecto, idempotency_key=clave).first()
        if clave_existente:
            same_pair = {clave_existente.source_a_id, clave_existente.source_b_id} == {uuid_fuente, other_uuid}
            if (not same_pair or clave_existente.decision != valor_decision or clave_existente.note != note
                    or clave_existente.primary_source_id != primary_uuid):
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "idempotency_key ya se usó para otra decisión")
            ultimo_numero = SourceDuplicateDecision.objects.filter(
                project=proyecto, source_a_id=clave_existente.source_a_id, source_b_id=clave_existente.source_b_id,
            ).aggregate(value=Max("decision_no"))["value"]
            return {**_presentar(clave_existente, is_current=clave_existente.decision_no == ultimo_numero),
                    "created": False, "match": clave_existente.match_basis}

        fuentes = {
            fuente.id: fuente for fuente in DocumentoFuente.objects.select_for_update().filter(
                project=proyecto, pk__in=[uuid_fuente, other_uuid], kind=DocumentoFuente.Kind.EXTERNAL,
            )
        }
        if len(fuentes) != 2:
            raise ErrorDominio("NOT_FOUND", "Fuentes externas no encontradas en este proyecto")
        fuente_a, fuente_b = sorted(fuentes.values(), key=lambda item: str(item.id))
        coincidencia = coincidencia_duplicado(fuente_a, fuente_b)
        if coincidencia is None:
            raise ErrorDominio("VALIDATION_ERROR", "Las fuentes no coinciden por DOI ni por título normalizado")

        decision_no = (SourceDuplicateDecision.objects.filter(
            project=proyecto, source_a=fuente_a, source_b=fuente_b,
        ).aggregate(value=Max("decision_no"))["value"] or 0) + 1
        fila = SourceDuplicateDecision.objects.create(
            project=proyecto, source_a=fuente_a, source_b=fuente_b, decision_no=decision_no, match_basis=coincidencia,
            decision=valor_decision, primary_source_id=primary_uuid, note=note,
            created_by=actor, idempotency_key=clave,
        )
        return {**_presentar(fila, is_current=True), "created": True, "match": coincidencia}


def listar_fuente_duplicado_decisiones(actor, project_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    filas = list(SourceDuplicateDecision.objects.filter(project=proyecto).select_related(
        "source_a", "source_b",
    ).order_by("source_a_id", "source_b_id", "decision_no"))
    actual = {(fila.source_a_id, fila.source_b_id): fila.decision_no for fila in filas}
    return {
        "project_id": str(proyecto.id),
        "decisions": [
            {**_presentar(fila, is_current=fila.decision_no == actual[(fila.source_a_id, fila.source_b_id)]),
             "source_a_title": fila.source_a.title, "source_b_title": fila.source_b.title}
            for fila in filas
        ],
    }
