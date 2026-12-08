"""Cargas directas PUT a S3 con sesión, verificación e idempotencia."""

from contextlib import contextmanager
from datetime import timedelta
import hashlib
import re
import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.files import File
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from thesis.integraciones.docx import MAX_DOCX_BYTES
from thesis.integraciones.pdf import MAX_PDF_BYTES
from thesis.models import (
    DocumentoFuente,
    ManuscriptDocument,
    ResearchDatasetVersion,
    SesionCargaArchivo,
)
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.almacenamiento_archivos import (
    almacenamiento_s3,
    claves_sesion_s3_unicas,
    copiar_objeto_s3,
    eliminar_archivo,
    generar_url_subida_s3,
    hash_archivo,
    materializar_archivo,
)
from thesis.servicios.errores import ErrorDominio


_LEASE_SEGUNDOS = 3600
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_FORMATOS = {
    SesionCargaArchivo.Purpose.SOURCE: {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
    SesionCargaArchivo.Purpose.MANUSCRIPT: {
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
    SesionCargaArchivo.Purpose.DATASET: {
        ".csv": "text/csv",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
    SesionCargaArchivo.Purpose.DATASET_VERSION: {
        ".csv": "text/csv",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
}


def _error(codigo, mensaje):
    return ErrorDominio(codigo, mensaje)


def _validar_metadata(actor, proyecto, purpose, metadata):
    if not isinstance(metadata, dict):
        raise _error("VALIDATION_ERROR", "metadata debe ser un objeto JSON")
    campos_por_proposito = {
        SesionCargaArchivo.Purpose.SOURCE: {"label", "pdf_text_mode", "pdf_layout_pages"},
        SesionCargaArchivo.Purpose.MANUSCRIPT: {"label"},
        SesionCargaArchivo.Purpose.DATASET: {"name", "description", "idempotency_key", "sheet_name"},
        SesionCargaArchivo.Purpose.DATASET_VERSION: {
            "dataset_id", "expected_version", "idempotency_key", "sheet_name",
        },
    }
    permitidos = campos_por_proposito[purpose]
    if set(metadata) - permitidos:
        raise _error("VALIDATION_ERROR", "metadata contiene campos no admitidos")
    normalizada = {k: v for k, v in metadata.items() if v not in (None, "")}
    if purpose in {SesionCargaArchivo.Purpose.SOURCE, SesionCargaArchivo.Purpose.MANUSCRIPT}:
        label = normalizada.get("label")
        limite = 300
        if not isinstance(label, str) or not label.strip() or len(label.strip()) > limite:
            raise _error("VALIDATION_ERROR", "label debe tener entre 1 y 300 caracteres")
        normalizada["label"] = label.strip()
    if purpose == SesionCargaArchivo.Purpose.SOURCE:
        modo = normalizada.get("pdf_text_mode", "READING_ORDER")
        paginas = normalizada.get("pdf_layout_pages", "")
        if modo not in {"READING_ORDER", "LAYOUT"} or not isinstance(paginas, str):
            raise _error("VALIDATION_ERROR", "La configuración de extracción no es válida")
        normalizada.update({"pdf_text_mode": modo, "pdf_layout_pages": paginas})
    if purpose == SesionCargaArchivo.Purpose.DATASET:
        name = normalizada.get("name")
        description = normalizada.get("description", "")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
            raise _error("VALIDATION_ERROR", "name debe tener entre 1 y 160 caracteres")
        if not isinstance(description, str) or len(description) > 4000:
            raise _error("VALIDATION_ERROR", "description supera los 4000 caracteres")
        normalizada.update({"name": name.strip(), "description": description.strip()})
    if purpose in {SesionCargaArchivo.Purpose.DATASET, SesionCargaArchivo.Purpose.DATASET_VERSION}:
        try:
            normalizada["idempotency_key"] = str(uuid.UUID(str(normalizada["idempotency_key"])))
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise _error("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc
        hoja = normalizada.get("sheet_name", "")
        if not isinstance(hoja, str) or len(hoja) > 31:
            raise _error("VALIDATION_ERROR", "sheet_name no es válido")
        normalizada["sheet_name"] = hoja
    if purpose == SesionCargaArchivo.Purpose.DATASET_VERSION:
        try:
            expected_version = normalizada["expected_version"]
            dataset_id = uuid.UUID(str(normalizada["dataset_id"]))
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise _error("VALIDATION_ERROR", "dataset_id y expected_version son obligatorios") from exc
        if type(expected_version) is not int or expected_version < 1:
            raise _error("VALIDATION_ERROR", "expected_version debe ser la versión actual positiva")
        if not proyecto.research_datasets.filter(pk=dataset_id).exists():
            raise _error("NOT_FOUND", "Dataset no encontrado")
        normalizada["dataset_id"] = str(dataset_id)
    return normalizada


def _metadatos_archivo(actor, proyecto, purpose, filename, size_bytes, content_type, metadata):
    try:
        purpose = SesionCargaArchivo.Purpose(purpose)
    except ValueError as exc:
        raise _error("VALIDATION_ERROR", "purpose no está admitido") from exc
    if not isinstance(filename, str) or not filename.strip() or len(filename) > 1024:
        raise _error("VALIDATION_ERROR", "filename no es válido")
    # El nombre no participa en las claves S3; se conserva solo como metadato.
    filename = filename.replace("\\", "/").split("/")[-1].strip()
    if not filename or len(filename) > 255 or filename in {".", ".."}:
        raise _error("VALIDATION_ERROR", "filename no es válido")
    extension = PurePath(filename).suffix.lower()
    tipos = _FORMATOS[purpose]
    if extension not in tipos:
        raise _error("UNSUPPORTED_FORMAT", "La extensión no está admitida para este tipo de archivo")
    mime = tipos[extension]
    if content_type not in (None, "", "application/octet-stream", mime):
        raise _error("VALIDATION_ERROR", "Content-Type no corresponde a la extensión")
    limites = {
        SesionCargaArchivo.Purpose.SOURCE: MAX_PDF_BYTES,
        SesionCargaArchivo.Purpose.MANUSCRIPT: MAX_DOCX_BYTES,
        SesionCargaArchivo.Purpose.DATASET: 30 * 1024 * 1024,
        SesionCargaArchivo.Purpose.DATASET_VERSION: 30 * 1024 * 1024,
    }
    if type(size_bytes) is not int or size_bytes <= 0:
        raise _error("VALIDATION_ERROR", "size_bytes debe ser entero positivo")
    if size_bytes > limites[purpose]:
        raise _error("UPLOAD_TOO_LARGE", "El archivo supera el límite de carga para este formato")
    normalizada = _validar_metadata(actor, proyecto, purpose, metadata)
    return purpose, filename, mime, normalizada


def _representar_sesion(sesion, url):
    return {
        "upload_id": str(sesion.pk),
        "method": "PUT",
        "upload_url": url,
        "headers": {"Content-Type": sesion.content_type},
        "upload_url_expires_at": sesion.upload_url_expires_at.isoformat(),
        "expires_at": sesion.expires_at.isoformat(),
    }


def iniciar_sesion_carga(actor, project_id, purpose, filename, size_bytes, content_type, metadata):
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    try:
        backend = almacenamiento_s3()
    except (RuntimeError, ImportError) as exc:
        raise _error("STORAGE_NOT_CONFIGURED", "La carga directa requiere un Storage S3 configurado") from exc
    purpose, filename, mime, metadata = _metadatos_archivo(
        actor, proyecto, purpose, filename, size_bytes, content_type, metadata,
    )
    extension = PurePath(filename).suffix.lower()
    ahora = timezone.now()
    url_ttl = min(max(settings.TESISMCP_S3_UPLOAD_URL_TTL_SECONDS, 60), 900)
    session_ttl = min(max(settings.TESISMCP_UPLOAD_SESSION_TTL_SECONDS, url_ttl), 86400)
    with transaction.atomic():
        for _ in range(5):
            staging_key, final_key = claves_sesion_s3_unicas(
                extension=extension, almacenamiento=backend,
            )
            if not backend.exists(final_key):
                break
        else:
            raise _error("STORAGE_UNAVAILABLE", "No se pudo reservar una clave S3 libre")
        sesion = SesionCargaArchivo.objects.create(
            project=proyecto,
            user=actor,
            purpose=purpose,
            original_filename=filename,
            content_type=mime,
            size_bytes=size_bytes,
            metadata_json=metadata,
            staging_storage_key=staging_key,
            final_storage_key=final_key,
            upload_url_expires_at=ahora + timedelta(seconds=url_ttl),
            expires_at=ahora + timedelta(seconds=session_ttl),
        )
        try:
            url = generar_url_subida_s3(
                staging_key, mime, url_ttl, size_bytes=size_bytes, almacenamiento=backend,
            )
        except Exception as exc:
            sesion.delete()
            raise _error("STORAGE_UNAVAILABLE", "No se pudo firmar la URL de carga") from exc
    return _representar_sesion(sesion, url)


def renovar_url_carga(actor, project_id, upload_id):
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    backend = almacenamiento_s3()
    ttl = min(max(settings.TESISMCP_S3_UPLOAD_URL_TTL_SECONDS, 60), 900)
    with transaction.atomic():
        sesion = SesionCargaArchivo.objects.select_for_update().filter(
            pk=upload_id, project=proyecto, user=actor,
        ).first()
        if sesion is None:
            raise _error("NOT_FOUND", "Sesión de carga no encontrada")
        if sesion.status != SesionCargaArchivo.Status.PENDING:
            raise _error("UPLOAD_NOT_PENDING", "La sesión ya no admite una carga PUT")
        ahora = timezone.now()
        if sesion.expires_at <= ahora:
            raise _error("UPLOAD_EXPIRED", "La sesión de carga expiró")
        if not sesion.staging_storage_key or not sesion.final_storage_key:
            extension = PurePath(sesion.original_filename).suffix.lower()
            sesion.staging_storage_key, sesion.final_storage_key = claves_sesion_s3_unicas(
                extension=extension, almacenamiento=backend,
            )
        url = generar_url_subida_s3(
            sesion.staging_storage_key, sesion.content_type, ttl,
            size_bytes=sesion.size_bytes, almacenamiento=backend,
        )
        sesion.upload_url_expires_at = ahora + timedelta(seconds=ttl)
        sesion.save(update_fields=[
            "staging_storage_key", "final_storage_key", "upload_url_expires_at", "updated_at",
        ])
    return _representar_sesion(sesion, url)


def _reclamar_sesion(actor, project_id, upload_id, sha256):
    if not isinstance(sha256, str) or not _SHA256_RE.fullmatch(sha256):
        raise _error("VALIDATION_ERROR", "sha256 debe ser hexadecimal minúsculo de 64 caracteres")
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    ahora = timezone.now()
    with transaction.atomic():
        sesion = SesionCargaArchivo.objects.select_for_update().filter(
            pk=upload_id, project=proyecto, user=actor,
        ).first()
        if sesion is None:
            raise _error("NOT_FOUND", "Sesión de carga no encontrada")
        if sesion.status == SesionCargaArchivo.Status.CONFIRMED:
            if sesion.sha256 != sha256:
                raise _error("IDEMPOTENCY_CONFLICT", "La sesión se confirmó con otro hash")
            return sesion, None
        if sesion.status in {SesionCargaArchivo.Status.FAILED, SesionCargaArchivo.Status.EXPIRED}:
            raise _error("UPLOAD_NOT_PENDING", "La sesión ya es terminal")
        if sesion.expires_at <= ahora:
            sesion.status = SesionCargaArchivo.Status.EXPIRED
            sesion.error_code = "UPLOAD_EXPIRED"
            sesion.lease_token = None
            sesion.lease_expires_at = None
            sesion.save(update_fields=["status", "error_code", "lease_token", "lease_expires_at", "updated_at"])
            raise _error("UPLOAD_EXPIRED", "La sesión de carga expiró")
        if (sesion.status == SesionCargaArchivo.Status.PROCESSING
                and sesion.lease_expires_at and sesion.lease_expires_at > ahora):
            raise _error("UPLOAD_IN_PROGRESS", "La confirmación de esta sesión sigue en curso")
        token = uuid.uuid4()
        sesion.status = SesionCargaArchivo.Status.PROCESSING
        sesion.lease_token = token
        sesion.lease_expires_at = ahora + timedelta(seconds=_LEASE_SEGUNDOS)
        sesion.error_code = ""
        sesion.save(update_fields=["status", "lease_token", "lease_expires_at", "error_code", "updated_at"])
        return sesion, token


def _liberar_sesion(sesion_id, token, *, status=SesionCargaArchivo.Status.PENDING, error_code=""):
    return SesionCargaArchivo.objects.filter(
        pk=sesion_id, status=SesionCargaArchivo.Status.PROCESSING, lease_token=token,
    ).update(
        status=status, lease_token=None, lease_expires_at=None, error_code=error_code,
        updated_at=timezone.now(),
    )


def _error_head(error):
    response = getattr(error, "response", {})
    return str((response.get("Error") or {}).get("Code", ""))


def _validar_objeto(backend, clave, sesion):
    try:
        head = backend.connection.meta.client.head_object(Bucket=backend.bucket_name, Key=clave)
    except Exception as exc:
        if _error_head(exc) in {"404", "NoSuchKey", "NotFound"}:
            raise _error("UPLOAD_INCOMPLETE", "El PUT no dejó un objeto completo; puede reintentarse") from exc
        raise
    tamano = int(head.get("ContentLength", -1))
    if tamano != sesion.size_bytes:
        raise _error("UPLOAD_SIZE_MISMATCH", "El tamaño recibido no coincide con el anunciado")
    if head.get("ContentType") and head["ContentType"] != sesion.content_type:
        raise _error("UPLOAD_CONTENT_TYPE_MISMATCH", "Content-Type recibido no coincide con la sesión")
    digest, bytes_leidos = hash_archivo(clave, almacenamiento=backend)
    if bytes_leidos != sesion.size_bytes:
        raise _error("UPLOAD_SIZE_MISMATCH", "El tamaño leído no coincide con el anunciado")
    return digest


@contextmanager
def _archivo_para_servicio(sesion, clave, backend):
    with materializar_archivo(
        clave, sha256_esperado=sesion.sha256, tamano_esperado=sesion.size_bytes,
        almacenamiento=backend,
    ) as ruta:
        with ruta.open("rb") as flujo:
            yield File(flujo, name=sesion.original_filename)


def _crear_registro(actor, sesion, backend):
    from thesis.servicios.datos_investigacion import agregar_version_conjunto_datos, crear_conjunto_datos
    from thesis.servicios.fuentes import subir_fuente_pendiente
    from thesis.servicios.manuscritos import subir_docx_pendiente

    meta = sesion.metadata_json
    with _archivo_para_servicio(sesion, sesion.final_storage_key, backend) as archivo:
        if sesion.purpose == SesionCargaArchivo.Purpose.SOURCE:
            return subir_fuente_pendiente(
                actor, sesion.project_id, meta["label"], archivo,
                pdf_text_mode=meta.get("pdf_text_mode", "READING_ORDER"),
                pdf_layout_pages=meta.get("pdf_layout_pages", ""),
                storage_key_verificado=sesion.final_storage_key,
            )
        if sesion.purpose == SesionCargaArchivo.Purpose.MANUSCRIPT:
            return subir_docx_pendiente(
                actor, sesion.project_id, meta["label"], archivo,
                storage_key_verificado=sesion.final_storage_key,
            )
        if sesion.purpose == SesionCargaArchivo.Purpose.DATASET:
            return crear_conjunto_datos(
                actor, sesion.project_id, meta["name"], archivo, meta["idempotency_key"],
                description=meta.get("description", ""), sheet_name=meta.get("sheet_name") or None,
                storage_key_verificado=sesion.final_storage_key,
            )
        if sesion.purpose == SesionCargaArchivo.Purpose.DATASET_VERSION:
            return agregar_version_conjunto_datos(
                actor, sesion.project_id, meta["dataset_id"], archivo, meta["idempotency_key"],
                meta["expected_version"], sheet_name=meta.get("sheet_name") or None,
                storage_key_verificado=sesion.final_storage_key,
            )
    raise _error("VALIDATION_ERROR", "purpose no está admitido")


def _clave_resultado(sesion, resultado):
    if sesion.purpose == SesionCargaArchivo.Purpose.SOURCE:
        registro = DocumentoFuente.objects.filter(pk=resultado.get("source_id")).only("storage_key").first()
        return registro.storage_key if registro else None
    if sesion.purpose == SesionCargaArchivo.Purpose.MANUSCRIPT:
        registro = ManuscriptDocument.objects.filter(pk=resultado.get("manuscript_id")).only("storage_key").first()
        return registro.storage_key if registro else None
    datos_version = resultado.get("version") or {}
    if sesion.purpose == SesionCargaArchivo.Purpose.DATASET:
        dataset_id = (resultado.get("dataset") or {}).get("id")
    else:
        dataset_id = (resultado.get("dataset") or {}).get("id") or sesion.metadata_json.get("dataset_id")
    registro = ResearchDatasetVersion.objects.filter(
        dataset_id=dataset_id, version_no=datos_version.get("version_no"),
    ).only("storage_key").first()
    return registro.storage_key if registro else None


def confirmar_sesion_carga(actor, project_id, upload_id, sha256):
    sesion, token = _reclamar_sesion(actor, project_id, upload_id, sha256)
    if token is None:
        return dict(sesion.result_json)
    backend = almacenamiento_s3()
    terminal = False
    try:
        if not sesion.staging_storage_key or not sesion.final_storage_key:
            raise _error("UPLOAD_INCOMPLETE", "Renueva la URL PUT antes de confirmar la sesión")
        digest = _validar_objeto(backend, sesion.staging_storage_key, sesion)
        if digest != sha256:
            raise _error("UPLOAD_HASH_MISMATCH", "SHA-256 recibido no coincide con los bytes del objeto")
        sesion.sha256 = digest
        # El navegador solo puede escribir a staging. El destino final no aparece
        # en la URL PUT, así que una URL aún vigente no puede alterar el registro.
        if backend.exists(sesion.final_storage_key):
            digest_final, size_final = hash_archivo(sesion.final_storage_key, almacenamiento=backend)
            if size_final != sesion.size_bytes or digest_final != digest:
                raise _error("STORAGE_COLLISION", "La clave final ya existe con contenido distinto")
        else:
            copiar_objeto_s3(sesion.staging_storage_key, sesion.final_storage_key, almacenamiento=backend)
        digest_final = _validar_objeto(backend, sesion.final_storage_key, sesion)
        if digest_final != digest:
            raise _error("STORAGE_COPY_MISMATCH", "La copia final no conserva el hash de origen")
        resultado = _crear_registro(actor, sesion, backend)
        if not isinstance(resultado, dict):
            raise _error("UPLOAD_ACTIVATION_FAILED", "El servicio de dominio no devolvió el registro")
        clave_registro = _clave_resultado(sesion, resultado)
        with transaction.atomic():
            guardada = SesionCargaArchivo.objects.select_for_update().filter(
                pk=sesion.pk, status=SesionCargaArchivo.Status.PROCESSING, lease_token=token,
            ).first()
            if guardada is None:
                raise _error("UPLOAD_LEASE_EXPIRED", "La sesión cambió durante la confirmación")
            guardada.status = SesionCargaArchivo.Status.CONFIRMED
            guardada.sha256 = digest
            guardada.result_json = resultado
            guardada.error_code = ""
            guardada.lease_token = None
            guardada.lease_expires_at = None
            guardada.confirmed_at = timezone.now()
            guardada.save(update_fields=[
                "status", "sha256", "result_json", "error_code", "lease_token",
                "lease_expires_at", "confirmed_at", "updated_at",
            ])
        if clave_registro != sesion.final_storage_key:
            eliminar_archivo(sesion.final_storage_key, almacenamiento=backend)
        # Se conserva la clave de staging hasta expirar la URL PUT: una petición
        # ya iniciada puede finalizar tras la confirmación y recrear el objeto.
        return resultado
    except ErrorDominio as exc:
        recuperables = {
            "UPLOAD_INCOMPLETE", "UPLOAD_SIZE_MISMATCH", "UPLOAD_HASH_MISMATCH",
            "UPLOAD_CONTENT_TYPE_MISMATCH", "STORAGE_UNAVAILABLE", "STORAGE_COPY_MISMATCH", "STORAGE_COLLISION",
            "UPLOAD_LEASE_EXPIRED",
        }
        terminal = exc.code not in recuperables
        _liberar_sesion(
            sesion.pk, token,
            status=SesionCargaArchivo.Status.FAILED if terminal else SesionCargaArchivo.Status.PENDING,
            error_code=exc.code,
        )
        if terminal:
            eliminar_archivo(sesion.staging_storage_key, almacenamiento=backend)
            if not _clave_usada(sesion.final_storage_key):
                eliminar_archivo(sesion.final_storage_key, almacenamiento=backend)
        raise
    except Exception:
        _liberar_sesion(sesion.pk, token, error_code="RETRYABLE_FAILURE")
        raise


def _clave_usada(clave):
    if not clave:
        return False
    return (
        DocumentoFuente.objects.filter(Q(storage_key=clave) | Q(derived_storage_key=clave)).exists()
        or ManuscriptDocument.objects.filter(storage_key=clave).exists()
        or ResearchDatasetVersion.objects.filter(storage_key=clave).exists()
    )


def limpiar_sesiones_carga_expiradas(*, ahora=None, limite=200):
    """Retira staging no confirmado y recupera objetos de sesiones abandonadas."""
    ahora = ahora or timezone.now()
    candidatas = list(SesionCargaArchivo.objects.filter(
        Q(status__in=[SesionCargaArchivo.Status.PENDING, SesionCargaArchivo.Status.FAILED], expires_at__lte=ahora)
        | Q(status=SesionCargaArchivo.Status.PROCESSING, lease_expires_at__lte=ahora)
        | Q(status=SesionCargaArchivo.Status.EXPIRED, staging_storage_key__isnull=False,
            upload_url_expires_at__lte=ahora)
        | Q(status=SesionCargaArchivo.Status.CONFIRMED, upload_url_expires_at__lte=ahora,
            staging_storage_key__isnull=False),
    ).order_by("created_at").values_list("pk", flat=True)[:limite])
    if not candidatas:
        return {"expired": 0, "deleted_objects": 0}
    backend = almacenamiento_s3()
    vencidas = 0
    borradas = 0
    for session_id in candidatas:
        with transaction.atomic():
            sesion = SesionCargaArchivo.objects.select_for_update().filter(pk=session_id).first()
            if sesion is None:
                continue
            if (sesion.status == SesionCargaArchivo.Status.PROCESSING
                    and sesion.lease_expires_at and sesion.lease_expires_at > ahora):
                continue
            if sesion.status in {SesionCargaArchivo.Status.PENDING, SesionCargaArchivo.Status.FAILED}:
                if sesion.expires_at > ahora:
                    continue
                sesion.status = SesionCargaArchivo.Status.EXPIRED
                sesion.error_code = sesion.error_code or "UPLOAD_EXPIRED"
                vencidas += 1
            if sesion.staging_storage_key and sesion.upload_url_expires_at <= ahora:
                eliminar_archivo(sesion.staging_storage_key, almacenamiento=backend)
                sesion.staging_storage_key = None
                borradas += 1
            if sesion.final_storage_key and not _clave_usada(sesion.final_storage_key):
                if sesion.status != SesionCargaArchivo.Status.PROCESSING or sesion.lease_expires_at <= ahora:
                    eliminar_archivo(sesion.final_storage_key, almacenamiento=backend)
                    sesion.final_storage_key = None
                    borradas += 1
            if sesion.status == SesionCargaArchivo.Status.PROCESSING and sesion.lease_expires_at <= ahora:
                sesion.status = (
                    SesionCargaArchivo.Status.EXPIRED
                    if sesion.expires_at <= ahora else SesionCargaArchivo.Status.PENDING
                )
                if sesion.status == SesionCargaArchivo.Status.EXPIRED:
                    sesion.error_code = "UPLOAD_EXPIRED"
                    vencidas += 1
                else:
                    sesion.error_code = sesion.error_code or "RETRYABLE_FAILURE"
                sesion.lease_token = None
                sesion.lease_expires_at = None
            campos_actualizar = [
                "status", "staging_storage_key", "final_storage_key", "lease_token",
                "lease_expires_at", "error_code", "updated_at",
            ]
            sesion.save(update_fields=campos_actualizar)
    return {"expired": vencidas, "deleted_objects": borradas}
