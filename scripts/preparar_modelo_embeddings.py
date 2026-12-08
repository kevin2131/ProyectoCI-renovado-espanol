#!/usr/bin/env python3
"""Prepara o verifica fuera de línea el FastEmbed 384D fijado para TesisMCP.

La descarga solo ocurre al invocar este comando de preparación. La aplicación
usa la copia local y valida el lock; nunca descarga modelos durante una petición.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from thesis.integraciones.incrustaciones import (  # noqa: E402
    ARCHIVO_LOCK_MODELO,
    ARCHIVO_MANIFIESTO_MODELO,
    ARCHIVOS_REQUERIDOS_MODELO,
    NOMBRE_MODELO_INCRUSTACION,
    REPOSITORIO_MODELO_INCRUSTACION,
    REVISION_MODELO_INCRUSTACION,
    VECTOR_DIMENSIONS,
    VERSION_FASTEMBED_INCRUSTACION,
    verificar_artefacto_modelo,
)


def sha256_archivo(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_blob_sha1(path: Path) -> str:
    digest = hashlib.sha1()
    digest.update(f"blob {path.stat().st_size}\0".encode("ascii"))
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _archivos_fuente(info) -> dict[str, object]:
    return {
        item.rfilename: item
        for item in (info.siblings or [])
        if item.rfilename in ARCHIVOS_REQUERIDOS_MODELO
    }


def _crear_lock(info, snapshot: Path) -> dict:
    if info.sha != REVISION_MODELO_INCRUSTACION:
        raise RuntimeError(f"Hugging Face resolvió otra revisión: {info.sha}")
    archivos_fuente = _archivos_fuente(info)
    if set(archivos_fuente) != ARCHIVOS_REQUERIDOS_MODELO:
        faltan = sorted(ARCHIVOS_REQUERIDOS_MODELO - set(archivos_fuente))
        raise RuntimeError(f"La revisión no contiene todos los archivos esperados: {faltan}")
    version = importlib.metadata.version("fastembed")
    if version != VERSION_FASTEMBED_INCRUSTACION:
        raise RuntimeError(f"Se requiere fastembed=={VERSION_FASTEMBED_INCRUSTACION}; se encontró {version}")

    files = []
    for relative in sorted(ARCHIVOS_REQUERIDOS_MODELO):
        source = archivos_fuente[relative]
        path = snapshot / relative
        size = path.stat().st_size
        if size != source.size:
            raise RuntimeError(f"Tamaño distinto al publicado para {relative}: {size} != {source.size}")
        lfs = getattr(source, "lfs", None)
        if lfs:
            source_sha256 = lfs.sha256
            if sha256_archivo(path) != source_sha256:
                raise RuntimeError(f"SHA-256 LFS distinto al publicado para {relative}")
        else:
            source_sha256 = None
            if git_blob_sha1(path) != source.blob_id:
                raise RuntimeError(f"Git blob distinto al publicado para {relative}")
        files.append({
            "path": relative,
            "size": size,
            "sha256": sha256_archivo(path),
            "hub_blob_id": source.blob_id,
            "hub_lfs_sha256": source_sha256,
        })
    return {
        "model": NOMBRE_MODELO_INCRUSTACION,
        "repository": REPOSITORIO_MODELO_INCRUSTACION,
        "revision": REVISION_MODELO_INCRUSTACION,
        "dimensions": VECTOR_DIMENSIONS,
        "fastembed_version": version,
        "files": files,
    }


def _escribir_json_atomico(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def preparar(output_dir: Path, *, write_lock: bool) -> dict:
    try:
        from huggingface_hub import HfApi, snapshot_download
    except ImportError as exc:
        raise RuntimeError("Falta huggingface-hub; instale las dependencias de la API") from exc

    output_dir = output_dir.resolve()
    if output_dir.exists():
        try:
            verificar_artefacto_modelo(output_dir)
            return json.loads((output_dir / ARCHIVO_MANIFIESTO_MODELO).read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"La ruta destino existe pero no verifica; se conserva intacta: {output_dir}") from exc

    info = HfApi().model_info(
        REPOSITORIO_MODELO_INCRUSTACION,
        revision=REVISION_MODELO_INCRUSTACION,
        files_metadata=True,
    )
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tesismcp-fastembed-prep-") as temporary:
        temporary_path = Path(temporary)
        snapshot = Path(snapshot_download(
            repo_id=REPOSITORIO_MODELO_INCRUSTACION,
            revision=REVISION_MODELO_INCRUSTACION,
            cache_dir=str(temporary_path / "hf-cache"),
            allow_patterns=sorted(ARCHIVOS_REQUERIDOS_MODELO),
        ))
        lock = _crear_lock(info, snapshot)
        if ARCHIVO_LOCK_MODELO.is_file():
            existing = json.loads(ARCHIVO_LOCK_MODELO.read_text(encoding="utf-8"))
            if existing != lock:
                raise RuntimeError("Los archivos del commit no coinciden con el lock versionado")
        elif write_lock:
            _escribir_json_atomico(ARCHIVO_LOCK_MODELO, lock)
        else:
            raise RuntimeError(f"Falta lock versionado: {ARCHIVO_LOCK_MODELO}; use --write-lock solo al fijar la revisión")

        staging = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.tmp-", dir=output_dir.parent))
        staging.chmod(0o755)
        try:
            for item in lock["files"]:
                archivo_destino = staging / item["path"]
                shutil.copyfile(snapshot / item["path"], archivo_destino)
                archivo_destino.chmod(0o644)
            _escribir_json_atomico(staging / ARCHIVO_MANIFIESTO_MODELO, lock)
            (staging / ARCHIVO_MANIFIESTO_MODELO).chmod(0o644)
            verificar_artefacto_modelo(staging, lock=lock)
            os.replace(staging, output_dir)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    return lock


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--write-lock", action="store_true", help="crea el lock versionado si todavía no existe")
    parser.add_argument("--verify-only", action="store_true", help="verifica manifiesto y SHA-256 sin red")
    args = parser.parse_args()
    if args.verify_only:
        lock = json.loads(ARCHIVO_LOCK_MODELO.read_text(encoding="utf-8"))
        verificar_artefacto_modelo(args.output_dir.resolve(), lock=lock)
    else:
        lock = preparar(args.output_dir, write_lock=args.write_lock)
    print(json.dumps({
        "verified": True,
        "model": lock["model"],
        "revision": lock["revision"],
        "dimensions": lock["dimensions"],
        "bytes": sum(item["size"] for item in lock["files"]),
        "files": lock["files"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
