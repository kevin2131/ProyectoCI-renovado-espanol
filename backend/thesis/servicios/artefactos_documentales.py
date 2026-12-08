"""Validación y resolución exacta de artefactos referenciados por capítulos."""

import hashlib
import json
from uuid import UUID

from thesis.models import ResearchFigureVersion, ResearchTableRecipeVersion
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.almacenamiento_archivos import hash_archivo


def _canonico(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _calcular_hash(value):
    return hashlib.sha256(value).hexdigest()


def _cargar_versiones_artefactos(project_id, table_version_ids, figure_version_ids):
    tablas = {}
    if table_version_ids:
        tablas = {
            str(version.pk): version
            for version in ResearchTableRecipeVersion.objects.filter(
                pk__in=table_version_ids,
                recipe__dataset_version__dataset__project_id=project_id,
            )
        }
    figuras = {}
    if figure_version_ids:
        figuras = {
            str(version.pk): version
            for version in ResearchFigureVersion.objects.filter(
                pk__in=figure_version_ids,
                figure__table_version__recipe__dataset_version__dataset__project_id=project_id,
            )
        }
    return tablas, figuras


def validar_documento_artefactos(project, content_tree):
    """Exige que cada referencia exista en el proyecto y coincidan hashes y archivo físico."""
    manifiesto = []
    bloques = content_tree.get("blocks", [])
    table_ids = {
        bloque["table_version_id"] for bloque in bloques if bloque["type"] == "data_table"
    }
    figure_ids = {
        bloque["figure_version_id"] for bloque in bloques if bloque["type"] == "figure"
    }
    tablas, figuras = _cargar_versiones_artefactos(project.pk, table_ids, figure_ids)

    for bloque in bloques:
        if bloque["type"] == "data_table":
            version_local = tablas.get(str(bloque["table_version_id"]))
            if version_local is None:
                raise ErrorDominio("ARTIFACT_NOT_FOUND", "La versión de tabla no pertenece a este proyecto")
            if _calcular_hash(_canonico(version_local.result_json)) != version_local.result_sha256 or version_local.result_sha256 != bloque["result_sha256"]:
                raise ErrorDominio("ARTIFACT_HASH_MISMATCH", "El resultado de tabla no coincide con el hash del bloque")
            manifiesto.append({"block_id": bloque["id"], "type": "data_table", "artifact_version_id": str(version_local.id),
                             "artifact_sha256": version_local.result_sha256, "caption": bloque["caption"],
                             "source_result_sha256": version_local.expected_input_sha256})
        elif bloque["type"] == "figure":
            version_local = figuras.get(str(bloque["figure_version_id"]))
            if version_local is None:
                raise ErrorDominio("ARTIFACT_NOT_FOUND", "La versión de figura no pertenece a este proyecto")
            if version_local.output_sha256 != bloque["output_sha256"]:
                raise ErrorDominio("ARTIFACT_HASH_MISMATCH", "El hash de la figura no coincide con el bloque")
            try:
                hash_png, tamano_png = hash_archivo(version_local.storage_key)
            except (OSError, ValueError) as exc:
                raise ErrorDominio("ARTIFACT_UNAVAILABLE", "El PNG de la figura no está disponible") from exc
            if tamano_png != version_local.size_bytes or hash_png != version_local.output_sha256:
                raise ErrorDominio("ARTIFACT_UNAVAILABLE", "El PNG de la figura no está disponible")
            manifiesto.append({"block_id": bloque["id"], "type": "figure", "artifact_version_id": str(version_local.id),
                             "artifact_sha256": version_local.output_sha256, "caption": bloque["caption"],
                             "accessibility": version_local.accessibility_json, "width": version_local.width,
                             "height": version_local.height, "mime_type": version_local.mime_type,
                             "renderer_version": version_local.renderer_version,
                             "source_result_sha256": version_local.source_result_sha256})
    return manifiesto


def verificar_artefactos_instantanea(snapshot):
    """Revalida los bytes/versiones exactos del snapshot antes de entregar un export."""
    manifiesto = snapshot.document_artifacts_manifest
    if not isinstance(manifiesto, list):
        raise ErrorDominio("ARTIFACT_MANIFEST_INVALID", "El manifest de artefactos del snapshot no es una lista")
    revision = snapshot.document_revision
    bloques = {bloque["id"]: bloque for bloque in (revision.content_tree.get("blocks", []) if revision else [])}
    esperado = []
    for bloque in bloques.values():
        if bloque["type"] in {"data_table", "figure"}:
            esperado.append(bloque["id"])
    if sorted(esperado) != sorted(elemento_en_curso.get("block_id") for elemento_en_curso in manifiesto):
        raise ErrorDominio("ARTIFACT_MANIFEST_INVALID", "El manifest no cubre exactamente los bloques de artefacto")
    table_ids = [
        elemento.get("artifact_version_id") for elemento in manifiesto
        if elemento.get("type") == "data_table"
    ]
    figure_ids = [
        elemento.get("artifact_version_id") for elemento in manifiesto
        if elemento.get("type") == "figure"
    ]
    tablas, figuras = _cargar_versiones_artefactos(
        snapshot.chapter.project_id, table_ids, figure_ids,
    )
    verified = []
    for elemento in manifiesto:
        bloque = bloques.get(elemento.get("block_id"))
        if bloque is None or elemento.get("type") != bloque["type"]:
            raise ErrorDominio("ARTIFACT_MANIFEST_INVALID", "El tipo o bloque del manifest no coincide")
        if bloque["type"] == "data_table":
            version_local = tablas.get(str(elemento.get("artifact_version_id")))
            if (version_local is None or str(version_local.id) != bloque["table_version_id"]
                    or version_local.result_sha256 != bloque["result_sha256"]
                    or elemento.get("artifact_sha256") != version_local.result_sha256
                    or elemento.get("caption") != bloque["caption"]
                    or _calcular_hash(_canonico(version_local.result_json)) != version_local.result_sha256):
                raise ErrorDominio("ARTIFACT_HASH_MISMATCH", "La tabla congelada del snapshot falta o no coincide")
            verified.append({**elemento, "result": version_local.result_json})
        else:
            version_local = figuras.get(str(elemento.get("artifact_version_id")))
            if (version_local is None or str(version_local.id) != bloque["figure_version_id"]
                    or version_local.output_sha256 != bloque["output_sha256"]
                    or elemento.get("artifact_sha256") != version_local.output_sha256
                    or elemento.get("caption") != bloque["caption"]
                    or elemento.get("accessibility") != version_local.accessibility_json
                    or elemento.get("width") != version_local.width or elemento.get("height") != version_local.height
                    or elemento.get("mime_type") != version_local.mime_type
                    or elemento.get("renderer_version") != version_local.renderer_version):
                raise ErrorDominio("ARTIFACT_HASH_MISMATCH", "La figura congelada del snapshot falta o no coincide")
            try:
                hash_png, tamano_png = hash_archivo(version_local.storage_key)
            except (OSError, ValueError) as exc:
                raise ErrorDominio("ARTIFACT_UNAVAILABLE", "El PNG congelado del snapshot no está disponible") from exc
            if tamano_png != version_local.size_bytes or hash_png != version_local.output_sha256:
                raise ErrorDominio("ARTIFACT_UNAVAILABLE", "El PNG congelado del snapshot no está disponible")
            verified.append({**elemento, "storage_key": version_local.storage_key,
                             "output_sha256": version_local.output_sha256,
                             "size_bytes": version_local.size_bytes})
    return {elemento_en_curso["block_id"]: elemento_en_curso for elemento_en_curso in verified}
