"""Renderización preliminar IEEE desde metadatos congelados en una revisión."""

from collections import OrderedDict

from thesis.models import ChapterCitationOccurrence, ChapterDocument
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio


def _referencia_texto(number: int, reference: dict) -> tuple[str, list[str]]:
    autores = reference.get("authors")
    if not isinstance(autores, list):
        autores = []
    texto_autores = ", ".join(str(autor).strip() for autor in autores if str(autor).strip())
    titulo = str(reference.get("title") or "").strip()
    medio_publicacion = str(reference.get("publication_venue") or "").strip()
    anio = reference.get("publication_year")
    doi = str(reference.get("doi") or "").strip()
    url = str(reference.get("url") or "").strip()

    faltantes = []
    if not texto_autores:
        faltantes.append("authors")
    if not titulo:
        faltantes.append("title")
    if not medio_publicacion:
        faltantes.append("publication_venue")
    if not anio:
        faltantes.append("publication_year")

    partes = [f"[{number}]"]
    if texto_autores:
        partes.append(texto_autores)
    if titulo:
        partes.append(f'"{titulo}"')
    if medio_publicacion:
        partes.append(medio_publicacion)
    if anio:
        partes.append(str(anio))
    if doi:
        partes.append(f"doi: {doi}")
    elif url:
        partes.append(url)
    return ", ".join(partes), faltantes


def construir_ieee_cita_view(revision) -> dict:
    """Devuelve numeración por primera aparición y referencias con brechas de metadatos visibles."""
    filas = list(ChapterCitationOccurrence.objects.filter(document_revision=revision).order_by(
        "group_order", "source_order", "id",
    ))
    orden_bloques = {
        bloque["id"]: indice for indice, bloque in enumerate(revision.content_tree.get("blocks", []))
    }
    grouped = OrderedDict()
    numeros_fuentes = OrderedDict()
    frozen_references = {}
    for fila in filas:
        clave_grupo = (str(fila.group_id), str(fila.block_id), fila.char_offset)
        group = grouped.setdefault(clave_grupo, {
            "group_id": str(fila.group_id), "block_id": str(fila.block_id),
            "position": fila.char_offset, "source_ids": [], "occurrence_ids": [], "numbers": [], "locators": [],
        })
        id_fuente = str(fila.source_id)
        if id_fuente not in numeros_fuentes:
            numeros_fuentes[id_fuente] = len(numeros_fuentes) + 1
            frozen_references[id_fuente] = fila.reference_snapshot
        group["source_ids"].append(id_fuente)
        group["occurrence_ids"].append(str(fila.id))
        group["numbers"].append(numeros_fuentes[id_fuente])
        group["locators"].append(fila.locator)

    marcas = list(grouped.values())
    marcas.sort(key=lambda marca: (orden_bloques.get(marca["block_id"], 1_000_000), marca["position"]))
    for marca in marcas:
        marca["citation_text"] = ", ".join(f"[{number}]" for number in marca["numbers"])

    referencias = []
    for id_fuente, numero in numeros_fuentes.items():
        texto_referencia, faltantes = _referencia_texto(numero, frozen_references[id_fuente])
        referencias.append({
            "number": numero,
            "source_id": id_fuente,
            "reference": frozen_references[id_fuente],
            "reference_sha256": next(fila_en_curso.reference_sha256 for fila_en_curso in filas if str(fila_en_curso.source_id) == id_fuente),
            "ieee_text": texto_referencia,
            "status": "INCOMPLETE_METADATA" if faltantes else "METADATA_COMPLETE",
            "missing_fields": faltantes,
        })
    return {
        "style": "IEEE",
        "rendering_status": "PRELIMINARY_METADATA_FORMAT",
        "document_revision_id": str(revision.id),
        "document_revision_sha256": revision.content_sha256,
        "citation_manifest_sha256": revision.citation_manifest_sha256,
        "marks": marcas,
        "references": referencias,
        "notice": "La numeración y el formato se generan desde metadatos congelados; revise el tipo documental y la referencia antes de entregar.",
    }


def obtener_actual_ieee_cita_view(actor, project_id, chapter_no: int) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    documento = ChapterDocument.objects.select_related("current_revision").filter(
        chapter__project=proyecto, chapter__number=chapter_no,
    ).first()
    if not documento or not documento.current_revision:
        raise ErrorDominio("NOT_FOUND", "No hay revisión canónica para este capítulo")
    return construir_ieee_cita_view(documento.current_revision)
