"""Restaura el bundle verificado de objetos sin extraer rutas del tar al disco."""

import hashlib
import json
import re
import tarfile
import tempfile
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.core.files.storage import storages

from thesis.servicios.almacenamiento_archivos import hash_archivo, validar_clave_storage


MANIFIESTO = "__tesismcp_manifest__.json"
FRAGMENTO = 1024 * 1024


def _validar_hash_y_tamano(archivo, expected_hash, expected_size):
    resumen = hashlib.sha256()
    size = 0
    for bloque in iter(lambda: archivo.read(FRAGMENTO), b""):
        resumen.update(bloque)
        size += len(bloque)
    return size == expected_size and resumen.hexdigest() == expected_hash


class Command(BaseCommand):
    help = "Restaura objetos de un bundle tras restaurar su dump PostgreSQL correspondiente."

    def add_arguments(self, parser):
        parser.add_argument("--input", required=True)
        parser.add_argument("--storage-alias", default="default")

    def handle(self, *args, **options):
        storage = storages[options["storage_alias"]]
        path = Path(options["input"]).expanduser()
        restaurados = 0
        existentes = 0
        try:
            with tarfile.open(path, mode="r:gz") as archivo_tar:
                miembros = {miembro.name: miembro for miembro in archivo_tar.getmembers()}
                manifiesto_miembro = miembros.get(MANIFIESTO)
                if manifiesto_miembro is None or not manifiesto_miembro.isfile():
                    raise CommandError("Falta el manifiesto del bundle")
                manejador = archivo_tar.extractfile(manifiesto_miembro)
                manifiesto = json.load(manejador)
                if manifiesto.get("format") != 1 or not isinstance(manifiesto.get("objects"), list):
                    raise CommandError("Formato de manifiesto no admitido")
                permitidos = {MANIFIESTO}
                objetos = manifiesto["objects"]
                for elemento in objetos:
                    clave = validar_clave_storage(elemento["key"])
                    if clave in permitidos:
                        raise CommandError("El manifiesto contiene claves duplicadas")
                    permitidos.add(clave)
                    size = elemento.get("size_bytes")
                    digest = elemento.get("sha256")
                    if (type(size) is not int or size < 0 or not isinstance(digest, str)
                            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                        raise CommandError(f"Metadatos inválidos para {clave!r}")
                    miembro = miembros.get(clave)
                    if miembro is None or not miembro.isfile() or miembro.size != size:
                        raise CommandError(f"Falta objeto o tamaño incorrecto para {clave!r}")
                    if storage.exists(clave):
                        hash_existente, size_existente = hash_archivo(clave, almacenamiento=storage)
                        if (hash_existente, size_existente) != (digest, size):
                            raise CommandError(f"Colisión con contenido distinto para {clave!r}")
                        existentes += 1
                        continue
                    contenido = archivo_tar.extractfile(miembro)
                    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as temporal:
                        while bloque := contenido.read(FRAGMENTO):
                            temporal.write(bloque)
                        temporal.seek(0)
                        if not _validar_hash_y_tamano(temporal, digest, size):
                            raise CommandError(f"SHA-256 incorrecto para {clave!r}")
                        temporal.seek(0)
                        nombre = storage.save(clave, File(temporal, name=clave.rsplit("/", 1)[-1]))
                    if nombre != clave:
                        storage.delete(nombre)
                        raise CommandError(f"Storage renombró {clave!r}; restauración cancelada")
                    hash_restaurado, size_restaurado = hash_archivo(clave, almacenamiento=storage)
                    if (hash_restaurado, size_restaurado) != (digest, size):
                        storage.delete(clave)
                        raise CommandError(f"La restauración no conserva SHA-256/tamaño para {clave!r}")
                    restaurados += 1
                if set(miembros) != permitidos:
                    raise CommandError("El bundle contiene miembros no enumerados en su manifiesto")
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError("No se pudo leer o validar el bundle de objetos") from exc
        self.stdout.write(self.style.SUCCESS(
            f"restored={restaurados} verified_existing={existentes}; database_restore_is_separate=true"
        ))
