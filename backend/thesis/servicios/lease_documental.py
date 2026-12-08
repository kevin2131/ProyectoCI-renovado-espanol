"""Contexto y cercas de escritura para ejecuciones documentales con lease."""

from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from thesis.models import DocumentJob
from thesis.servicios.almacenamiento_archivos import eliminar_archivo


_ejecucion_actual: ContextVar[tuple[UUID, UUID] | None] = ContextVar(
    "ejecucion_documental_actual", default=None,
)


class LeaseDocumentoPerdido(RuntimeError):
    """La ejecución perdió su lease y ya no puede confirmar efectos."""


@contextmanager
def contexto_ejecucion_documental(job_id, token):
    marca = _ejecucion_actual.set((job_id, token))
    try:
        yield
    finally:
        _ejecucion_actual.reset(marca)


def token_ejecucion_documental():
    actual = _ejecucion_actual.get()
    return actual[1] if actual else None


def exigir_lease_documental_en_transaccion() -> None:
    """Frena escrituras de un trabajador viejo; servicios directos no requieren lease."""
    actual = _ejecucion_actual.get()
    if actual is None:
        return
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("La cerca del lease requiere una transacción atómica")
    job_id, token = actual
    trabajo = DocumentJob.objects.select_for_update().filter(
        pk=job_id, status=DocumentJob.Status.RUNNING, lease_token=token,
        lease_expires_at__gt=timezone.now(),
    ).only("pk").first()
    if trabajo is None:
        raise LeaseDocumentoPerdido("El lease documental venció o cambió de trabajador")


def registrar_salida_documental(storage_key: str) -> None:
    """Registra la clave antes de subir bytes para poder limpiar una caída/reintento."""
    actual = _ejecucion_actual.get()
    if actual is None:
        return
    job_id, token = actual
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        trabajo = DocumentJob.objects.select_for_update().get(pk=job_id)
        pendientes = list(trabajo.pending_storage_keys_json or [])
        entrada = {"token": str(token), "storage_key": storage_key}
        if entrada not in pendientes:
            pendientes.append(entrada)
            trabajo.pending_storage_keys_json = pendientes
            trabajo.save(update_fields=["pending_storage_keys_json"])


def limpiar_salidas_documentales(job_id, token, keys: list[str]) -> None:
    """Elimina salidas de un intento vencido si ningún registro de dominio las usa."""
    token_texto = str(token) if token else None
    retiradas = set()
    for key in set(keys):
        if _clave_referenciada(key):
            retiradas.add(key)
            continue
        try:
            eliminar_archivo(key)
            retiradas.add(key)
        except Exception:
            # Mantener la clave registrada permite que una recuperación posterior reintente.
            continue
    if not retiradas:
        return
    with transaction.atomic():
        trabajo = DocumentJob.objects.select_for_update().filter(pk=job_id).first()
        if trabajo is None:
            return
        trabajo.pending_storage_keys_json = [
            item for item in (trabajo.pending_storage_keys_json or [])
            if not (item.get("storage_key") in retiradas and
                    (token_texto is None or item.get("token") == token_texto))
        ]
        trabajo.save(update_fields=["pending_storage_keys_json"])


def limpiar_salidas_trabajo_documental(job_id) -> None:
    """Reintenta limpieza de salidas registradas por este y los intentos vencidos."""
    trabajo = DocumentJob.objects.filter(pk=job_id).only("pending_storage_keys_json").first()
    if trabajo is None:
        return
    por_token = {}
    for item in (trabajo.pending_storage_keys_json or []):
        if item.get("storage_key"):
            por_token.setdefault(item.get("token"), []).append(item["storage_key"])
    for token_anterior, keys in por_token.items():
        limpiar_salidas_documentales(job_id, token_anterior, keys)


def eliminar_salida_documental_segura(storage_key: str) -> None:
    """No elimina un objeto si una transacción ya lo enlazó al dominio."""
    if not _clave_referenciada(storage_key):
        eliminar_archivo(storage_key)


def _clave_referenciada(key: str) -> bool:
    from thesis.models import (
        DocumentoFuente,
        ManuscriptDocument,
        ResearchDatasetVersion,
        ResearchFigureVersion,
    )

    return any((
        DocumentoFuente.objects.filter(storage_key=key).exists(),
        DocumentoFuente.objects.filter(derived_storage_key=key).exists(),
        ManuscriptDocument.objects.filter(storage_key=key).exists(),
        ResearchDatasetVersion.objects.filter(storage_key=key).exists(),
        ResearchFigureVersion.objects.filter(storage_key=key).exists(),
    ))
