"""Copia y verifica objetos referenciados entre dos alias Django Storage."""

import hashlib

from django.core.files import File
from django.core.files.storage import storages
from django.core.management.base import BaseCommand, CommandError

from thesis.servicios.almacenamiento_archivos import claves_archivo_referenciadas


FRAGMENTO = 1024 * 1024


def _hash(storage, clave):
    digest = hashlib.sha256()
    tamano = 0
    with storage.open(clave, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(FRAGMENTO), b""):
            digest.update(bloque)
            tamano += len(bloque)
    return digest.hexdigest(), tamano


class Command(BaseCommand):
    help = "Copia objetos referenciados, verifica tamaño/SHA-256 y conserva las claves DB."

    def add_arguments(self, parser):
        parser.add_argument("--source-alias", default="default")
        parser.add_argument("--target-alias", default="migration")
        parser.add_argument(
            "--apply", action="store_true",
            help="Ejecuta la copia. Sin esta opción solo verifica origen y destino.",
        )

    def handle(self, *args, **options):
        origen_alias = options["source_alias"]
        destino_alias = options["target_alias"]
        try:
            origen = storages[origen_alias]
            destino = storages[destino_alias]
        except Exception as exc:
            raise CommandError("El alias de Storage indicado no está configurado") from exc
        if origen_alias == destino_alias:
            raise CommandError("Los alias de origen y destino deben ser distintos")

        claves = claves_archivo_referenciadas()
        copiados = 0
        ya_presentes = 0
        for clave in claves:
            try:
                hash_origen, tamano_origen = _hash(origen, clave)
            except Exception as exc:
                raise CommandError(f"No se pudo leer el objeto de origen {clave!r}") from exc
            if destino.exists(clave):
                hash_destino, tamano_destino = _hash(destino, clave)
                if (tamano_destino, hash_destino) != (tamano_origen, hash_origen):
                    raise CommandError(f"Colisión: destino distinto para {clave!r}")
                ya_presentes += 1
                continue
            if not options["apply"]:
                continue
            try:
                with origen.open(clave, "rb") as entrada:
                    nombre = destino.save(clave, File(entrada, name=clave.rsplit("/", 1)[-1]))
                if nombre != clave:
                    destino.delete(nombre)
                    raise CommandError(f"Storage renombró {clave!r}; migración cancelada")
                hash_destino, tamano_destino = _hash(destino, clave)
                if (tamano_destino, hash_destino) != (tamano_origen, hash_origen):
                    raise CommandError(f"La copia no conserva tamaño/SHA-256 para {clave!r}")
            except CommandError:
                raise
            except Exception as exc:
                raise CommandError(f"No se pudo copiar/verificar {clave!r}") from exc
            copiados += 1

        modo = "applied" if options["apply"] else "dry-run"
        self.stdout.write(self.style.SUCCESS(
            f"mode={modo} referenced={len(claves)} copied={copiados} verified_existing={ya_presentes}; "
            "database keys unchanged; source objects retained"
        ))
