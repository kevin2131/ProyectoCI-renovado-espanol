"""Validación, persistencia y lectura de marcas de cita para revisiones canónicas."""

import hashlib
import json
from collections import OrderedDict
from uuid import UUID

from thesis.models import ChapterCitationOccurrence, DocumentoFuente
from thesis.servicios.errores import ErrorDominio


MAX_GRUPOS_CITA = 500
MAX_FUENTES_POR_GRUPO_CITA = 20
MAX_APARICIONES_CITA = 1000


def _uuid(value, field: str) -> UUID:
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", f"{field} debe ser UUID") from exc


def _calcular_hash(value: dict | list) -> str:
    carga_util = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(carga_util).hexdigest()


def frozen_referencia(source: DocumentoFuente) -> dict:
    return {
        "source_id": str(source.id), "kind": source.kind, "title": source.title,
        "authors": source.authors_json, "publication_year": source.publication_year,
        "doi": source.doi, "publication_venue": source.publication_venue,
        "record_provider": source.record_provider, "provider_record_id": source.provider_record_id,
        "metadata_origin": source.metadata_origin, "verification_status": source.verification_status,
        "url": source.url, "sha256": source.sha256,
    }


def normalizar_cita_marcas(project, content_tree: dict, marks) -> tuple[list[dict], str]:
    if not isinstance(marks, list) or len(marks) > MAX_GRUPOS_CITA:
        raise ErrorDominio("VALIDATION_ERROR", f"citations debe ser una lista de hasta {MAX_GRUPOS_CITA} grupos")
    paragraph_order = {UUID(bloque["id"]): indice for indice, bloque in enumerate(content_tree["blocks"])
                       if bloque["type"] == "paragraph"}
    parrafos = {UUID(bloque["id"]): bloque["text"] for bloque in content_tree["blocks"]
                  if bloque["type"] == "paragraph"}
    normalizado = []
    seen_groups = set()
    ids_fuentes_solicitados = set()
    cantidad_apariciones = 0
    for indice_marca, marca in enumerate(marks):
        if not isinstance(marca, dict) or set(marca) != {"group_id", "block_id", "position", "sources"}:
            raise ErrorDominio("VALIDATION_ERROR", "Cada cita requiere group_id, block_id, position y sources")
        group_id = _uuid(marca["group_id"], "group_id")
        id_bloque = _uuid(marca["block_id"], "block_id")
        posicion = marca["position"]
        fuentes = marca["sources"]
        if str(group_id) in seen_groups:
            raise ErrorDominio("VALIDATION_ERROR", "group_id debe ser único dentro de la revisión")
        seen_groups.add(str(group_id))
        if id_bloque not in parrafos:
            raise ErrorDominio("VALIDATION_ERROR", "La cita debe anclarse a un bloque paragraph de la revisión")
        if type(posicion) is not int or posicion < 0 or posicion > len(parrafos[id_bloque]):
            raise ErrorDominio("VALIDATION_ERROR", "position debe ser un offset Unicode dentro del párrafo")
        if not isinstance(fuentes, list) or not 1 <= len(fuentes) <= MAX_FUENTES_POR_GRUPO_CITA:
            raise ErrorDominio("VALIDATION_ERROR", f"Cada cita debe tener entre 1 y {MAX_FUENTES_POR_GRUPO_CITA} fuentes")
        filas = []
        fuentes_vistas = set()
        for elemento in fuentes:
            if not isinstance(elemento, dict) or set(elemento) != {"source_id", "locator"}:
                raise ErrorDominio("VALIDATION_ERROR", "Cada fuente citada requiere source_id y locator")
            id_fuente = _uuid(elemento["source_id"], "source_id")
            localizador = elemento["locator"]
            if not isinstance(localizador, str) or len(localizador.strip()) > 200:
                raise ErrorDominio("VALIDATION_ERROR", "locator debe ser texto de hasta 200 caracteres")
            if id_fuente in fuentes_vistas:
                raise ErrorDominio("VALIDATION_ERROR", "Una fuente no puede repetirse dentro del mismo grupo de cita")
            fuentes_vistas.add(id_fuente)
            ids_fuentes_solicitados.add(id_fuente)
            filas.append({"source_id": id_fuente, "locator": localizador.strip()})
        cantidad_apariciones += len(filas)
        normalizado.append({"group_id": group_id, "block_id": id_bloque, "position": posicion,
                           "sources": filas, "input_order": indice_marca})
    if cantidad_apariciones > MAX_APARICIONES_CITA:
        raise ErrorDominio("VALIDATION_ERROR", f"Una revisión admite hasta {MAX_APARICIONES_CITA} ocurrencias de fuente")

    fuentes = {source.id: source for source in DocumentoFuente.objects.filter(
        project=project, pk__in=ids_fuentes_solicitados,
    )}
    if len(fuentes) != len(ids_fuentes_solicitados):
        raise ErrorDominio("NOT_FOUND", "Una o más fuentes citadas no pertenecen a este proyecto")

    normalizado.sort(key=lambda marca: (paragraph_order[marca["block_id"]], marca["position"], marca["input_order"]))

    manifiesto = []
    for group_order, marca in enumerate(normalizado, start=1):
        marca["group_order"] = group_order
        elementos = []
        for fila_fuente in marca["sources"]:
            fuente = fuentes[fila_fuente["source_id"]]
            instantanea_referencias = frozen_referencia(fuente)
            fila_fuente["reference_snapshot"] = instantanea_referencias
            fila_fuente["reference_sha256"] = _calcular_hash(instantanea_referencias)
            elementos.append({"source_id": str(fuente.id), "locator": fila_fuente["locator"],
                          "reference_sha256": fila_fuente["reference_sha256"]})
        manifiesto.append({"group_id": str(marca["group_id"]), "block_id": str(marca["block_id"]),
                         "position": marca["position"], "sources": elementos})
    return normalizado, _calcular_hash(manifiesto)


def persist_cita_marcas(revision, actor, marks: list[dict]) -> None:
    ChapterCitationOccurrence.objects.bulk_create([
        ChapterCitationOccurrence(
            document_revision=revision, group_id=marca["group_id"], group_order=marca["group_order"],
            block_id=marca["block_id"],
            char_offset=marca["position"], source_id=fila_fuente["source_id"], source_order=indice,
            locator=fila_fuente["locator"], reference_snapshot=fila_fuente["reference_snapshot"],
            reference_sha256=fila_fuente["reference_sha256"], created_by=actor,
        )
        for marca in marks for indice, fila_fuente in enumerate(marca["sources"], start=1)
    ])


def listar_cita_marcas(revision) -> list[dict]:
    grouped = OrderedDict()
    filas = ChapterCitationOccurrence.objects.filter(document_revision=revision).order_by(
        "group_order", "source_order", "id",
    )
    for fila in filas:
        clave_grupo = (fila.group_id, fila.block_id, fila.char_offset)
        marca = grouped.setdefault(clave_grupo, {
            "group_id": str(fila.group_id), "block_id": str(fila.block_id), "position": fila.char_offset,
            "sources": [],
        })
        marca["sources"].append({
            "source_id": str(fila.source_id), "source_order": fila.source_order,
            "locator": fila.locator, "reference": fila.reference_snapshot,
            "reference_sha256": fila.reference_sha256,
        })
    return list(grouped.values())
