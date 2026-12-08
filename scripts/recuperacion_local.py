#!/usr/bin/env python3
"""Respaldo local PostgreSQL + media y restauración exclusivamente aislada.

Requiere detener web/workers y otros escritores durante backup. No es un
planificador, un respaldo de roles/claves de cifrado ni una copia fuera del disco.
Solo usa stdlib y el cliente PostgreSQL del contenedor existente.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid


ROOT = Path(__file__).resolve().parent.parent
REFERENCES = {
    "source_document": [("storage_key", "sha256"), ("derived_storage_key", "derived_sha256")],
    "manuscript_document": [("storage_key", "sha256")],
    "research_dataset_version": [("storage_key", "sha256")],
    "research_figure_version": [("storage_key", "output_sha256")],
}


def ejecutar(args, **kwargs):
    return subprocess.run(args, check=True, timeout=600, **kwargs)


def sha(path):
    with path.open("rb") as flujo:
        return hashlib.file_digest(flujo, "sha256").hexdigest()


def ruta_segura(path):
    path = Path(os.path.abspath(path))
    if any(part.is_symlink() for part in [path, *path.parents]):
        raise ValueError("No se admiten rutas con enlaces simbólicos")
    return path


def directorio_privado(path):
    path = ruta_segura(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    # No cambiar permisos de una carpeta compartida preexistente.
    if path.stat().st_mode & 0o077:
        raise ValueError(f"El directorio debe tener permisos 0700: {path}")
    return path


def inventario_media(root):
    root = ruta_segura(root)
    if not root.is_dir():
        raise ValueError("MEDIA_ROOT no existe; no se sustituye por una copia vacía")
    resultado = {}
    for ruta in sorted(root.rglob("*")):
        mode = ruta.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        if not stat.S_ISREG(mode):
            raise ValueError("Media contiene un enlace o archivo especial")
        resultado[str(ruta.relative_to(root))] = {"bytes": ruta.stat().st_size, "sha256": sha(ruta)}
    return resultado


def copiar_media(source, destination, inventario):
    destination.mkdir(mode=0o700)
    for clave in inventario:
        relative = Path(clave)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Ruta media fuera del directorio")
        destino = destination / relative
        destino.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with ruta_segura(source / relative).open("rb") as src, destino.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        destino.chmod(0o600)
    if inventario_media(destination) != inventario:
        raise ValueError("La copia media no coincide con el inventario")


def identificador_sql(value):
    return '"' + value.replace('"', '""') + '"'


def restricciones_canonicas(definitions):
    """pg_dump/restore redistribuye el cast varchar[] -> text[] en cada literal.

    Normalizar SOLO ese caso con literales (sin funciones, NULL ni expresiones).
    No eliminar casts ni comparar únicamente nombres: una restricción debilitada
    o un valor permitido diferente tiene que cambiar el fingerprint.
    """
    literal = r"'(?:[^']|'')*'::character varying"
    pattern = rf"\(ARRAY\[({literal}(?:,\s*{literal})*)\]\)::text\[\]"
    return re.sub(pattern, lambda match: "ARRAY[" + ", ".join(
        f"({value})::text" for value in re.findall(literal, match.group(1))
    ) + "]", definitions)


class BaseDatos:
    def __init__(self, runtime, container, database, user):
        self.runtime, self.container, self.database, self.user = runtime, container, database, user

    def comando(self, comando, *args, interactive=False):
        return [self.runtime, "exec", *(["-i"] if interactive else []), self.container,
                comando, "-U", self.user, "-d", self.database, *args]

    def sql(self, query):
        cmd = [self.runtime, "exec", "-e", "PGOPTIONS=-c timezone=UTC -c default_transaction_read_only=on",
               self.container, "psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1",
               "-U", self.user, "-d", self.database, "-c", query]
        return ejecutar(cmd, capture_output=True, text=True).stdout.strip()

    def exigir_inactividad(self):
        cantidad = self.sql("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()")
        if cantidad != "0":
            raise ValueError("Hay otras sesiones en la base: detener web, workers y demás escritores")

    def esquema(self):
        filas = self.sql("""SELECT json_build_array(table_name, column_name) FROM information_schema.columns
            WHERE table_schema='public' AND table_name IN
            (SELECT tablename FROM pg_tables WHERE schemaname='public')
            ORDER BY table_name, ordinal_position""")
        resultado = {}
        for linea in filas.splitlines():
            tabla, column = json.loads(linea)
            resultado.setdefault(tabla, []).append(column)
        return resultado

    def inventario(self, columns=None):
        resultado = {}
        for tabla, campos in (columns if columns is not None else self.esquema()).items():
            consulta = f"SELECT row_to_json(t)::text FROM (SELECT {','.join(map(identificador_sql, campos))} FROM public.{identificador_sql(tabla)}) t"
            # Solo se persisten hashes; nunca filas, correos, hashes de contraseñas o claves.
            hashes = sorted(hashlib.sha256(line.encode()).hexdigest() for line in self.sql(consulta).splitlines())
            resultado[tabla] = {"columns": campos, "rows": len(hashes), "row_hashes": hashes}
        return resultado

    def estructura(self):
        resultado = {}
        queries = {
            "constraints": "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace='public'::regnamespace ORDER BY 1,2",
            "triggers": "SELECT tgrelid::regclass::text,tgname,pg_get_triggerdef(oid),tgenabled FROM pg_trigger WHERE NOT tgisinternal AND tgrelid IN (SELECT oid FROM pg_class WHERE relnamespace='public'::regnamespace) ORDER BY 1,2",
            "indexes": "SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY 1,2",
            "functions": "SELECT proname,pg_get_function_identity_arguments(oid),prosrc FROM pg_proc WHERE pronamespace='public'::regnamespace ORDER BY 1,2",
            "extensions": "SELECT extname,extversion FROM pg_extension ORDER BY 1",
        }
        for etiqueta, consulta in queries.items():
            definition = self.sql(consulta)
            if etiqueta == "constraints":
                definition = restricciones_canonicas(definition)
            resultado[etiqueta] = hashlib.sha256(definition.encode()).hexdigest()
        resultado["sequences"] = {}
        for seq in self.sql("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY 1").splitlines():
            resultado["sequences"][seq] = self.sql(f"SELECT last_value,is_called FROM public.{identificador_sql(seq)}")
        return resultado

    def verificar_referencias(self, files):
        tables = self.esquema()
        checked = 0
        for tabla, pairs in REFERENCES.items():
            if tabla not in tables:
                continue
            for clave, resumen_hash in pairs:
                filas = self.sql(f"SELECT json_build_array({identificador_sql(clave)},{identificador_sql(resumen_hash)}) FROM public.{identificador_sql(tabla)} WHERE {identificador_sql(clave)} IS NOT NULL AND {identificador_sql(clave)}<>''")
                for fila in filas.splitlines():
                    nombre, esperado = json.loads(fila)
                    if nombre not in files or files[nombre]["sha256"] != esperado:
                        raise ValueError(f"Referencia sin archivo/hash coincidente en {tabla}.{clave}")
                    checked += 1
        return checked


def escribir_json(path, content):
    with path.open("x", encoding="utf-8") as out:
        json.dump(content, out, ensure_ascii=False, indent=2)
        out.write("\n")
    path.chmod(0o600)


def verificar_paquete(bundle):
    bundle = ruta_segura(bundle)
    for ruta in [bundle, *bundle.rglob("*")]:
        mode = ruta.lstat().st_mode
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)) or mode & 0o077:
            raise ValueError("Respaldo con permisos públicos, enlaces o archivos especiales")
    if sha(bundle / "manifest.json") != (bundle / "manifest.sha256").read_text().strip():
        raise ValueError("Hash del manifiesto incorrecto")
    datos = json.loads((bundle / "manifest.json").read_text())
    if datos["format_version"] not in {1, 2} or sha(bundle / "database.dump") != datos["dump_sha256"]:
        raise ValueError("Formato/hash del dump incorrecto")
    if inventario_media(bundle / "media") != datos["media"]:
        raise ValueError("Media incompleto o modificado")
    return datos


def crear_respaldo(args):
    if not args.maintenance_confirmed:
        raise ValueError("Detener escritores y pasar --maintenance-confirmed; el script no los detiene")
    media = ruta_segura(args.media_root)
    destino = directorio_privado(args.destination)
    if media == destino or media in destino.parents or destino in media.parents:
        raise ValueError("Media y destino de backup no deben contenerse entre sí")
    db = BaseDatos(args.runtime, args.container, args.database, args.user)
    db.exigir_inactividad()
    before = db.inventario()
    estructura = db.estructura()
    archivos = inventario_media(media)
    referencias = db.verificar_referencias(archivos)
    imagen = ejecutar([args.runtime, "inspect", args.container, "--format", "{{.Image}}"], capture_output=True, text=True).stdout.strip()
    nombre = "backup-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    stage = Path(tempfile.mkdtemp(prefix=".incomplete-", dir=destino))
    try:
        with (stage / "database.dump").open("xb") as out:
            ejecutar(db.comando("pg_dump", "-Fc"), stdout=out)
        with (stage / "database.dump").open("rb") as src:
            ejecutar([args.runtime, "exec", "-i", args.container, "pg_restore", "--list"], stdin=src, stdout=subprocess.DEVNULL)
        copiar_media(media, stage / "media", archivos)
        db.exigir_inactividad()
        if before != db.inventario() or estructura != db.estructura() or archivos != inventario_media(media):
            raise ValueError("La base/media cambió durante el respaldo; no se publica como válido")
        escribir_json(stage / "manifest.json", {
            "format_version": 2, "created_at": datetime.now(timezone.utc).isoformat(),
            "database": args.database, "user": args.user, "source_container": args.container,
            "postgres_image_id": imagen, "dump_sha256": sha(stage / "database.dump"),
            "postgres_version": db.sql("SHOW server_version"),
            "extensions": db.sql("SELECT extname,extversion FROM pg_extension ORDER BY 1"),
            "pg_dump_version": ejecutar([args.runtime, "exec", args.container, "pg_dump", "--version"], capture_output=True, text=True).stdout.strip(),
            "media": archivos, "verified_file_references": referencias, "tables": before, "structure": estructura,
        })
        (stage / "manifest.sha256").write_text(sha(stage / "manifest.json") + "\n")
        verificar_paquete(stage)
        final = destino / nombre
        stage.rename(final)
        return {"backup": str(final), "tables": len(before), "files": len(archivos), "references": referencias}
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def restaurar_aislado(args):
    bundle = ruta_segura(args.bundle)
    datos = verificar_paquete(bundle)
    if datos["format_version"] != 2:
        raise ValueError("Crear un nuevo backup formato 2 para comparar restricciones normalizadas")
    parent = directorio_privado(args.destination)
    nombre = "tesismcp-recovery-" + uuid.uuid4().hex[:12]
    directory = parent / nombre
    directory.mkdir(mode=0o700)
    creado = False
    try:
        env = os.environ.copy()
        env["POSTGRES_PASSWORD"] = secrets.token_urlsafe(32)
        ejecutar([args.runtime, "create", "--name", nombre, "--network", "none",
             "--label", "org.tesismcp.recovery=1", "--tmpfs", "/var/lib/postgresql/data:rw,size=1g",
             "--env", f"POSTGRES_USER={datos['user']}", "--env", f"POSTGRES_DB={datos['database']}",
             "--env", "POSTGRES_PASSWORD", datos["postgres_image_id"]], env=env, stdout=subprocess.DEVNULL)
        creado = True
        ejecutar([args.runtime, "start", nombre], stdout=subprocess.DEVNULL)
        db = BaseDatos(args.runtime, nombre, datos["database"], datos["user"])
        for _ in range(60):
            ready = subprocess.run(db.comando("pg_isready", "-h", "127.0.0.1"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise ValueError("PostgreSQL aislado no inició")
        with (bundle / "database.dump").open("rb") as src:
            ejecutar(db.comando("pg_restore", "--exit-on-error", "--single-transaction", interactive=True), stdin=src)
        copiar_media(bundle / "media", directory / "media", datos["media"])
        restored_tables = db.inventario()
        restored_structure = db.estructura()
        differences = [f"table:{key}" for key in set(restored_tables) | set(datos["tables"])
                       if restored_tables.get(key) != datos["tables"].get(key)]
        differences += [f"structure:{key}" for key in restored_structure
                        if restored_structure[key] != datos["structure"].get(key)]
        if differences:
            raise ValueError("Restauración difiere en: " + ", ".join(sorted(differences)))
        referencias = db.verificar_referencias(inventario_media(directory / "media"))
        report = {"container": nombre, "backup": str(bundle), "media_root": str(directory / "media"),
                  "restore_verified": True, "verified_file_references": referencias,
                  "verification_scope": "public table rows, sequences, schema fingerprints (normalized CHECK casts), media hashes",
                  "network": "none", "host_ports": [], "temporary_pgdata": True}
        escribir_json(directory / "restore-report.json", report)
        return report
    except BaseException:
        if creado:
            subprocess.run([args.runtime, "rm", "--force", nombre], stdout=subprocess.DEVNULL, timeout=60)
        shutil.rmtree(directory)
        raise


def comparar_version_heredada(args):
    datos = verificar_paquete(ruta_segura(args.bundle))
    db = BaseDatos(args.runtime, args.container, datos["database"], datos["user"])
    actual = db.inventario({table: info["columns"] for table, info in datos["tables"].items()})
    additions = {"auth_permission", "django_content_type", "django_migrations"}
    cambiado = []
    for tabla, before in datos["tables"].items():
        if tabla in additions:
            if Counter(before["row_hashes"]) - Counter(actual[tabla]["row_hashes"]):
                cambiado.append(tabla)
        elif before != actual[tabla]:
            cambiado.append(tabla)
    if cambiado:
        raise ValueError(f"Filas previas modificadas/eliminadas: {', '.join(cambiado)}")
    referencias = db.verificar_referencias(inventario_media(args.media_root))
    return {"legacy_tables_preserved": len(actual), "verified_file_references": referencias}


def verificar_aplicacion(args):
    """Leer con el código Django vigente, sin login con escritura ni llamadas externas."""
    sys.path.insert(0, str(ROOT / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from django.core.files.storage import default_storage
    from django.db import connection, transaction
    from django.test import override_settings
    from thesis.models import ProjectParticipant, SourceDocument
    from thesis.servicios.fuentes import listar_extractos, listar_fuentes

    if connection.vendor != "postgresql":
        raise ValueError("La lectura de recuperación exige PostgreSQL real")
    archivos = inventario_media(args.media_root)
    archivos_leidos, listed, projects = 0, 0, 0
    with override_settings(MEDIA_ROOT=str(ruta_segura(args.media_root))), transaction.atomic():
        with connection.cursor() as cursor_local:
            cursor_local.execute("SET TRANSACTION READ ONLY")
        for member in ProjectParticipant.objects.filter(role="OWNER", active=True, project__status="ACTIVE").select_related("user", "project"):
            filas = listar_fuentes(member.user, member.project_id)
            listed += len(filas)
            projects += 1
            for fila in filas:
                listar_extractos(member.user, member.project_id, fila["source_id"], limit=1)
        for fuente in SourceDocument.objects.exclude(storage_key__isnull=True).exclude(storage_key=""):
            if fuente.storage_key not in archivos:
                raise ValueError("Falta un archivo de fuente restaurada")
            with default_storage.open(fuente.storage_key, "rb") as flujo:
                if hashlib.file_digest(flujo, "sha256").hexdigest() != fuente.sha256:
                    raise ValueError("Django leyó bytes distintos del hash persistido")
            if fuente.storage_key.lower().endswith(".pdf"):
                # Lectura física del PDF, sin mostrar contenido ni modificarlo.
                ejecutar(["pdfinfo", str(args.media_root / fuente.storage_key)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            archivos_leidos += 1
    return {"projects_read_via_services": projects, "sources_listed": listed,
            "source_files_read_via_django_storage": archivos_leidos, "database_read_only": True}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", default="podman", choices=["podman", "docker"])
    sub = parser.add_subparsers(dest="action", required=True)
    b = sub.add_parser("backup")
    b.add_argument("--container", required=True)
    b.add_argument("--database", default="tesismcp")
    b.add_argument("--user", default="tesismcp")
    b.add_argument("--media-root", type=Path, default=ROOT / "var/media")
    b.add_argument("--destination", type=Path, default=ROOT / "var/backups")
    b.add_argument("--maintenance-confirmed", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("bundle", type=Path)
    r = sub.add_parser("restore-isolated")
    r.add_argument("bundle", type=Path)
    r.add_argument("--destination", type=Path, default=ROOT / "var/recovery")
    c = sub.add_parser("comparar-legacy")
    c.add_argument("bundle", type=Path)
    c.add_argument("--container", required=True)
    c.add_argument("--media-root", type=Path, required=True)
    a = sub.add_parser("check-app")
    a.add_argument("--media-root", type=Path, required=True)
    args = parser.parse_args()
    started = time.monotonic()
    try:
        if args.action == "backup":
            resultado = crear_respaldo(args)
        elif args.action == "restore-isolated":
            resultado = restaurar_aislado(args)
        elif args.action == "comparar-legacy":
            resultado = comparar_version_heredada(args)
        elif args.action == "check-app":
            resultado = verificar_aplicacion(args)
        else:
            datos = verificar_paquete(args.bundle)
            resultado = {"checksums_verified": True, "files": len(datos["media"])}
        resultado["elapsed_seconds"] = round(time.monotonic() - started, 2)
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # No imprimir salida SQL o contenido privado del dump en errores.
        print(f"ERROR ({time.monotonic() - started:.2f}s): {type(error).__name__}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
