import hashlib
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from django.test import override_settings

from thesis.integraciones import incrustaciones
from thesis.servicios.errores import ErrorDominio


def _crear_modelo_temporal(tmp_path: Path) -> tuple[Path, dict]:
    ruta = tmp_path / "modelo"
    ruta.mkdir()
    nombres = sorted(incrustaciones.ARCHIVOS_REQUERIDOS_MODELO)
    archivos = []
    for nombre in nombres:
        contenido = f"fixture:{nombre}".encode()
        (ruta / nombre).write_bytes(contenido)
        archivos.append({
            "path": nombre,
            "size": len(contenido),
            "sha256": hashlib.sha256(contenido).hexdigest(),
            "hub_blob_id": "fixture",
            "hub_lfs_sha256": None,
        })
    lock = {
        "model": incrustaciones.NOMBRE_MODELO_INCRUSTACION,
        "repository": incrustaciones.REPOSITORIO_MODELO_INCRUSTACION,
        "revision": incrustaciones.REVISION_MODELO_INCRUSTACION,
        "dimensions": incrustaciones.VECTOR_DIMENSIONS,
        "fastembed_version": incrustaciones.VERSION_FASTEMBED_INCRUSTACION,
        "files": archivos,
    }
    (ruta / incrustaciones.ARCHIVO_MANIFIESTO_MODELO).write_text(json.dumps(lock), encoding="utf-8")
    return ruta, lock


def test_modelo_local_verifica_todos_los_sha_y_dimensiones(tmp_path):
    ruta, lock = _crear_modelo_temporal(tmp_path)

    incrustaciones.verificar_artefacto_modelo(ruta, lock=lock)

    tokenizer = ruta / "tokenizer.json"
    original = tokenizer.read_bytes()
    tokenizer.write_bytes(b"X" + original[1:])
    with pytest.raises(ValueError, match="SHA-256"):
        incrustaciones.verificar_artefacto_modelo(ruta, lock=lock)


def test_modelo_fastembed_usa_solo_ruta_local_y_modo_offline(tmp_path, monkeypatch):
    ruta, lock = _crear_modelo_temporal(tmp_path)
    lock_path = tmp_path / "modelo_embeddings.lock.json"
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    monkeypatch.setattr(incrustaciones, "ARCHIVO_LOCK_MODELO", lock_path)
    fastembed = __import__("fastembed")
    constructor = Mock(return_value=object())
    monkeypatch.setattr(fastembed, "TextEmbedding", constructor)
    incrustaciones._modelo.cache_clear()
    try:
        with override_settings(TESISMCP_FASTEMBED_MODEL_PATH=str(ruta)):
            modelo = incrustaciones._modelo()
    finally:
        incrustaciones._modelo.cache_clear()

    assert modelo is not None
    assert constructor.call_args.kwargs["specific_model_path"] == str(ruta)
    assert constructor.call_args.kwargs["local_files_only"] is True
    assert constructor.call_args.kwargs["model_name"] == incrustaciones.NOMBRE_MODELO_INCRUSTACION


def test_modelo_ausente_no_invoca_fastembed_ni_descarga(tmp_path, monkeypatch):
    lock_path = tmp_path / "modelo_embeddings.lock.json"
    lock_path.write_text(json.dumps({
        "model": incrustaciones.NOMBRE_MODELO_INCRUSTACION,
        "repository": incrustaciones.REPOSITORIO_MODELO_INCRUSTACION,
        "revision": incrustaciones.REVISION_MODELO_INCRUSTACION,
        "dimensions": incrustaciones.VECTOR_DIMENSIONS,
        "fastembed_version": incrustaciones.VERSION_FASTEMBED_INCRUSTACION,
        "files": [],
    }), encoding="utf-8")
    monkeypatch.setattr(incrustaciones, "ARCHIVO_LOCK_MODELO", lock_path)
    fastembed = __import__("fastembed")
    constructor = Mock()
    monkeypatch.setattr(fastembed, "TextEmbedding", constructor)
    incrustaciones._modelo.cache_clear()
    try:
        with override_settings(TESISMCP_FASTEMBED_MODEL_PATH=str(tmp_path / "ausente")):
            with pytest.raises(ErrorDominio) as error:
                incrustaciones._modelo()
    finally:
        incrustaciones._modelo.cache_clear()

    assert error.value.code == "EMBEDDING_UNAVAILABLE"
    constructor.assert_not_called()
