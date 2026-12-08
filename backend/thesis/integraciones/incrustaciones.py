"""Embeddings locales FastEmbed con artefacto fijado e íntegro antes de iniciar."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings

from thesis.servicios.errores import ErrorDominio


NOMBRE_MODELO_INCRUSTACION = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
VECTOR_DIMENSIONS = 384
REVISION_MODELO_INCRUSTACION = "faf4aa4225822f3bc6376869cb1164e8e3feedd0"
REPOSITORIO_MODELO_INCRUSTACION = "Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q"
VERSION_FASTEMBED_INCRUSTACION = "0.9.1"
ARCHIVO_LOCK_MODELO = Path(__file__).with_name("modelo_embeddings.lock.json")
ARCHIVO_MANIFIESTO_MODELO = "tesismcp-model-manifest.json"
ARCHIVOS_REQUERIDOS_MODELO = {
    "config.json",
    "model_optimized.onnx",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
}


def _sha256_archivo(ruta: Path) -> str:
    digest = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def verificar_artefacto_modelo(ruta_modelo: Path, lock: dict | None = None) -> None:
    """Exige revisión, conjunto de archivos, tamaños y hashes fijados al preparar."""
    lock = lock if lock is not None else json.loads(ARCHIVO_LOCK_MODELO.read_text(encoding="utf-8"))
    if (
        lock.get("model") != NOMBRE_MODELO_INCRUSTACION
        or lock.get("repository") != REPOSITORIO_MODELO_INCRUSTACION
        or lock.get("revision") != REVISION_MODELO_INCRUSTACION
        or lock.get("dimensions") != VECTOR_DIMENSIONS
        or lock.get("fastembed_version") != VERSION_FASTEMBED_INCRUSTACION
    ):
        raise ValueError("El lock no coincide con el modelo/revisión aprobados")
    manifiesto = json.loads((ruta_modelo / ARCHIVO_MANIFIESTO_MODELO).read_text(encoding="utf-8"))
    if manifiesto != lock:
        raise ValueError("El manifiesto no coincide con el lock fijado")
    archivos = lock.get("files")
    if not isinstance(archivos, list) or {registro.get("path") for registro in archivos} != ARCHIVOS_REQUERIDOS_MODELO:
        raise ValueError("El lock no contiene exactamente los archivos requeridos por FastEmbed")
    for registro in archivos:
        ruta = ruta_modelo / registro["path"]
        if not ruta.is_file() or ruta.stat().st_size != registro["size"]:
            raise ValueError(f"Falta un archivo o su tamaño no coincide: {registro['path']}")
        if _sha256_archivo(ruta) != registro["sha256"]:
            raise ValueError(f"El SHA-256 no coincide: {registro['path']}")


@lru_cache(maxsize=1)
def _modelo():
    try:
        from fastembed import TextEmbedding

        ruta_configurada = getattr(settings, "TESISMCP_FASTEMBED_MODEL_PATH", "")
        ruta_modelo = Path(ruta_configurada) if ruta_configurada else (
            Path(settings.MEDIA_ROOT).parent / "models" / "fastembed" / "pinned"
        )
        verificar_artefacto_modelo(ruta_modelo)
        # La ruta local específica y local_files_only impiden que el proceso
        # intente resolver o descargar otro snapshot al iniciar.
        return TextEmbedding(
            model_name=NOMBRE_MODELO_INCRUSTACION,
            cache_dir=str(ruta_modelo.parent),
            specific_model_path=str(ruta_modelo),
            local_files_only=True,
            threads=2,
        )
    except Exception as exc:
        raise ErrorDominio("EMBEDDING_UNAVAILABLE", "No se pudo cargar el modelo multilingüe local") from exc


def incrustar_textos(texts: list[str]) -> list[list[float]]:
    try:
        vectors = [vector.tolist() for vector in _modelo().embed(texts, batch_size=16)]
    except ErrorDominio:
        raise
    except Exception as exc:
        raise ErrorDominio("EMBEDDING_UNAVAILABLE", "No se pudieron generar vectores locales") from exc
    if len(vectors) != len(texts) or any(len(vector) != VECTOR_DIMENSIONS for vector in vectors):
        raise ErrorDominio("EMBEDDING_UNAVAILABLE", "El modelo devolvió vectores de tamaño inesperado")
    return vectors
