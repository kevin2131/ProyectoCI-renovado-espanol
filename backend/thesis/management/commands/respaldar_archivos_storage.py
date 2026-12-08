"""Empaqueta en streaming los objetos de dominio referenciados."""

import json
import os
import tarfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.core.files.base import File
from django.core.files.storage import storages

from thesis.servicios.almacenamiento_archivos import (
    claves_archivo_referenciadas,
    hash_archivo,
    validar_clave_storage,
)


MANIFIESTO = "__tesismcp_manifest__.json"


class Command(BaseCommand):
    help = "Crea un tar gzip de objetos referenciados; conservar con el dump PostgreSQL de la misma ventana."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True)
        parser.add_argument("--storage-alias", default="default")

    def handle(self, *args, **options):
        storage = storages[options["storage_alias"]]
        salida = Path(options["output"]).expanduser()
        manifiesto = []
        for clave in claves_archivo_referenciadas():
            try:
                clave = validar_clave_storage(clave)
                digest, size = hash_archivo(clave, almacenamiento=storage)
            except Exception as exc:
                raise CommandError(f"No se pudo verificar el objeto referenciado {clave!r}") from exc
            if clave == MANIFIESTO:
                raise CommandError(f"Clave reservada para manifiesto: {MANIFIESTO}")
            manifiesto.append({"key": clave, "sha256": digest, "size_bytes": size})
        datos = json.dumps(
            {"format": 1, "objects": manifiesto}, ensure_ascii=False, sort_keys=True,
        ).encode("utf-8")
        salida.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(salida, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as exc:
            raise CommandError("El destino del respaldo ya existe; no se sobrescribió") from exc
        os.close(descriptor)
        try:
            with tarfile.open(salida, mode="w:gz") as archivo_tar:
                from io import BytesIO

                info = tarfile.TarInfo(MANIFIESTO)
                info.size = len(datos)
                archivo_tar.addfile(info, BytesIO(datos))
                for elemento in manifiesto:
                    clave = elemento["key"]
                    info = tarfile.TarInfo(clave)
                    info.size = elemento["size_bytes"]
                    with storage.open(clave, "rb") as objeto:
                        archivo_tar.addfile(info, objeto)
        except Exception as exc:
            salida.unlink(missing_ok=True)
            raise CommandError("No se pudo escribir el respaldo de objetos") from exc
        self.stdout.write(self.style.SUCCESS(
            f"objects={len(manifiesto)} archive={salida} source_objects_retained=true"
        ))
