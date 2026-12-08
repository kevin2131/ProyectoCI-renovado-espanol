"""I/O de binarios mediante la Storage API de Django, sin exigir MEDIA_ROOT."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path, PurePosixPath
import tempfile

from django.core.files import File
from django.core.files.storage import default_storage, storages


TAMANO_FRAGMENTO = 1024 * 1024


class ErrorIntegridadArchivo(ValueError):
    """Los bytes leídos no coinciden con la versión registrada."""


def validar_clave_storage(clave: str) -> str:
    """Acepta claves relativas del dominio y rechaza rutas locales/escapes."""
    if not isinstance(clave, str) or not clave or "\x00" in clave or "\\" in clave:
        raise ValueError("Clave de almacenamiento inválida")
    ruta = PurePosixPath(clave)
    if ruta.is_absolute() or any(parte in {"", ".", ".."} for parte in ruta.parts):
        raise ValueError("Clave de almacenamiento inválida")
    return ruta.as_posix()


def _almacenamiento(almacenamiento=None):
    return almacenamiento if almacenamiento is not None else default_storage


def almacenamiento_s3(almacenamiento=None):
    """Devuelve un backend S3 real o falla cerrado para operaciones firmadas."""
    actual = almacenamiento if almacenamiento is not None else storages["default"]
    from storages.backends.s3 import S3Storage

    if not isinstance(actual, S3Storage):
        raise RuntimeError("El almacenamiento predeterminado no está configurado como S3")
    if not actual.bucket_name:
        raise RuntimeError("Falta TESISMCP_S3_BUCKET para habilitar cargas directas")
    return actual


def abrir_archivo(clave: str, modo: str = "rb", *, almacenamiento=None):
    return _almacenamiento(almacenamiento).open(validar_clave_storage(clave), modo)


def eliminar_archivo(clave: str, *, almacenamiento=None) -> None:
    nombre = validar_clave_storage(clave)
    backend = _almacenamiento(almacenamiento)
    if backend.exists(nombre):
        backend.delete(nombre)


def guardar_archivo_desde_ruta(clave: str, ruta: str | Path, *, almacenamiento=None) -> str:
    nombre = validar_clave_storage(clave)
    ruta = Path(ruta)
    with ruta.open("rb") as entrada:
        guardado = _almacenamiento(almacenamiento).save(
            nombre, File(entrada, name=PurePosixPath(nombre).name),
        )
    return validar_clave_storage(guardado)


def guardar_bytes(clave: str, contenido: bytes, *, almacenamiento=None) -> str:
    nombre = validar_clave_storage(clave)
    from django.core.files.base import ContentFile

    return validar_clave_storage(_almacenamiento(almacenamiento).save(nombre, ContentFile(contenido)))


def hash_archivo(clave: str, *, almacenamiento=None) -> tuple[str, int]:
    resumen = hashlib.sha256()
    tamano = 0
    with abrir_archivo(clave, almacenamiento=almacenamiento) as archivo:
        for fragmento in iter(lambda: archivo.read(TAMANO_FRAGMENTO), b""):
            resumen.update(fragmento)
            tamano += len(fragmento)
    return resumen.hexdigest(), tamano


def claves_archivo_referenciadas():
    """Lista todas las claves persistentes referenciadas por registros de dominio."""
    from thesis.models import (
        DocumentoFuente,
        ManuscriptDocument,
        ResearchDatasetVersion,
        ResearchFigureVersion,
    )

    claves = set()
    for modelo, campos in (
        (DocumentoFuente, ("storage_key", "derived_storage_key")),
        (ManuscriptDocument, ("storage_key",)),
        (ResearchDatasetVersion, ("storage_key",)),
        (ResearchFigureVersion, ("storage_key",)),
    ):
        campos_reales = [campo for campo in campos if campo in {f.name for f in modelo._meta.fields}]
        for registro in modelo.objects.only(*campos_reales).iterator(chunk_size=200):
            claves.update(clave for campo in campos_reales if (clave := getattr(registro, campo, None)))
    return sorted(claves)


@contextmanager
def materializar_archivo(
    clave: str, *, sha256_esperado=None, tamano_esperado=None, almacenamiento=None,
):
    """Copia temporalmente un objeto para librerías que requieren una ruta POSIX."""
    nombre = validar_clave_storage(clave)
    extension = PurePosixPath(nombre).suffix
    descriptor, ruta_temporal = tempfile.mkstemp(prefix="tesismcp-", suffix=extension)
    try:
        resumen = hashlib.sha256()
        tamano = 0
        with os.fdopen(descriptor, "wb") as salida, abrir_archivo(
            nombre, almacenamiento=almacenamiento,
        ) as entrada:
            for fragmento in iter(lambda: entrada.read(TAMANO_FRAGMENTO), b""):
                salida.write(fragmento)
                resumen.update(fragmento)
                tamano += len(fragmento)
        if ((sha256_esperado is not None and resumen.hexdigest() != sha256_esperado)
                or (tamano_esperado is not None and tamano != tamano_esperado)):
            raise ErrorIntegridadArchivo("El archivo no coincide con el hash o tamaño registrado")
        yield Path(ruta_temporal)
    finally:
        try:
            os.unlink(ruta_temporal)
        except FileNotFoundError:
            pass


def guardar_subida(
    uploaded_file, clave: str, *, max_bytes: int | None = None, almacenamiento=None,
) -> tuple[str, str, int]:
    """Copia una carga por fragmentos, calcula hash/tamaño y guarda vía Storage."""
    nombre = validar_clave_storage(clave)
    resumen = hashlib.sha256()
    tamano = 0
    guardado = None
    with tempfile.NamedTemporaryFile(prefix="tesismcp-upload-", suffix=PurePosixPath(nombre).suffix) as temporal:
        try:
            for fragmento in uploaded_file.chunks(TAMANO_FRAGMENTO):
                tamano += len(fragmento)
                if max_bytes is not None and tamano > max_bytes:
                    raise ValueError("El archivo excede el límite configurado")
                resumen.update(fragmento)
                temporal.write(fragmento)
            temporal.flush()
            temporal.seek(0)
            guardado = validar_clave_storage(
                _almacenamiento(almacenamiento).save(nombre, File(temporal, name=PurePosixPath(nombre).name))
            )
            return guardado, resumen.hexdigest(), tamano
        except Exception:
            if guardado:
                eliminar_archivo(guardado, almacenamiento=almacenamiento)
            raise


def generar_url_subida_s3(
    clave: str, content_type: str, ttl: int, *, size_bytes: int, almacenamiento=None,
) -> str:
    """Genera una URL PUT temporal. La clave debe ser de staging y no de dominio."""
    from urllib.parse import urlparse

    import boto3
    from botocore.config import Config
    from django.conf import settings

    backend = almacenamiento_s3(almacenamiento)
    objeto = validar_clave_storage(clave)
    ttl = min(max(int(ttl), 60), 900)
    publico = getattr(settings, "TESISMCP_S3_PUBLIC_ENDPOINT_URL", None)
    endpoint_interno = backend.endpoint_url
    if not publico or publico.rstrip("/") == (endpoint_interno or "").rstrip("/"):
        cliente = backend.connection.meta.client
    else:
        # La URL debe firmarse para el Host visible al navegador. El cliente de
        # storage conserva su endpoint interno para HEAD/copy/get desde Django.
        credenciales = backend.connection.meta.client._request_signer._credentials
        if credenciales is None:
            raise RuntimeError("No se pudieron resolver credenciales S3 para firmar el PUT")
        credenciales = credenciales.get_frozen_credentials()
        sesion = boto3.session.Session(
            aws_access_key_id=credenciales.access_key,
            aws_secret_access_key=credenciales.secret_key,
            aws_session_token=credenciales.token,
        )
        esquema = urlparse(publico).scheme
        cliente = sesion.client(
            "s3", endpoint_url=publico, region_name=backend.region_name,
            use_ssl=(esquema == "https"), verify=backend.verify,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": backend.addressing_style or "path"},
            ),
        )
    return cliente.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": backend.bucket_name,
            "Key": objeto,
            "ContentType": content_type,
            "ContentLength": int(size_bytes),
        },
        ExpiresIn=ttl,
        HttpMethod="PUT",
    )


def copiar_objeto_s3(origen: str, destino: str, *, almacenamiento=None) -> None:
    """Copia un objeto dentro del mismo bucket sin exponer el destino al cliente."""
    backend = almacenamiento_s3(almacenamiento)
    origen = validar_clave_storage(origen)
    destino = validar_clave_storage(destino)
    if origen == destino:
        raise ValueError("La clave de staging y la clave final deben ser distintas")
    backend.connection.meta.client.copy_object(
        Bucket=backend.bucket_name,
        Key=destino,
        CopySource={"Bucket": backend.bucket_name, "Key": origen},
        MetadataDirective="COPY",
    )


def claves_sesion_s3_unicas(*, extension="", almacenamiento=None, uuid_factory=None) -> tuple[str, str]:
    """Reserva claves aleatorias, comprobando colisiones observables en el bucket."""
    import uuid

    backend = almacenamiento_s3(almacenamiento)
    crear_uuid = uuid_factory or uuid.uuid4
    for _ in range(5):
        sufijo = crear_uuid().hex
        staging = f"upload-staging/{sufijo[:2]}/{sufijo}.part"
        final = f"uploads/{sufijo[:2]}/{sufijo}{extension}"
        if not backend.exists(staging) and not backend.exists(final):
            return validar_clave_storage(staging), validar_clave_storage(final)
    raise RuntimeError("No se pudo reservar una clave de objeto S3 libre")
