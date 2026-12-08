"""Indexación y recuperación semántica de pasajes con página física."""

import hashlib
import json
import tempfile

from django.db import transaction
from django.db.models import Q
from pgvector.django import CosineDistance

from thesis.integraciones.incrustaciones import NOMBRE_MODELO_INCRUSTACION, incrustar_textos
from thesis.models import DocumentoFuente, SourcePassage
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.lease_documental import exigir_lease_documental_en_transaccion


CARACTERES_POR_PASAJE = 500
MAX_PASAJES_POR_FUENTE = 20000
TAMANO_LOTE_INCRUSTACION = 64
TAMANO_LOTE_ESCRITURA = 200


def _iterar_piezas_fuente(fuente):
    """Itera sin materializar todo el texto de la fuente en memoria."""
    for extracto in fuente.excerpts.only("id", "text").order_by("chunk_no").iterator(chunk_size=100):
        for inicio in range(0, len(extracto.text), CARACTERES_POR_PASAJE):
            valor = extracto.text[inicio:inicio + CARACTERES_POR_PASAJE].strip()
            if valor:
                yield str(extracto.pk), None, inicio, valor
    for segmento in fuente.segments.exclude(text="").only("id", "text", "metadata_json").order_by("sequence_no").iterator(chunk_size=100):
        if (segmento.metadata_json or {}).get("indexed_in_excerpt"):
            continue
        for inicio in range(0, len(segmento.text), CARACTERES_POR_PASAJE):
            valor = segmento.text[inicio:inicio + CARACTERES_POR_PASAJE].strip()
            if valor:
                yield None, str(segmento.pk), inicio, valor


def _guardar_lote_incrustado(archivo, piezas):
    vectores = incrustar_textos([pieza[3] for pieza in piezas])
    for (extracto_id, segmento_id, inicio, texto), vector in zip(piezas, vectores, strict=True):
        archivo.write(json.dumps({
            "excerpt_id": extracto_id,
            "segment_id": segmento_id,
            "start_char": inicio,
            "text": texto,
            "text_sha256": hashlib.sha256(texto.encode("utf-8")).hexdigest(),
            "embedding": vector,
        }, ensure_ascii=False, allow_nan=False))
        archivo.write("\n")


def indexar_pasajes_fuente(actor, project_id, source_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    fuente_parcial = fuente.verification_status == DocumentoFuente.Status.OCR_REQUIRED
    tiene_texto_local = (
        fuente.excerpts.exclude(text="").exists()
        or fuente.segments.exclude(text="").exists()
    )
    if fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED and not (fuente_parcial and tiene_texto_local):
        raise ErrorDominio("VALIDATION_ERROR", "La fuente aún no tiene texto extraído")
    total = 0
    lote = []
    # Los vectores pueden ocupar mucho más que el texto. El temporal desacopla
    # su cálculo de la sustitución atómica del índice anterior.
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as archivo:
        for pieza in _iterar_piezas_fuente(fuente):
            total += 1
            if total > MAX_PASAJES_POR_FUENTE:
                raise ErrorDominio("VALIDATION_ERROR", "La fuente supera el límite de pasajes para indexación")
            lote.append(pieza)
            if len(lote) == TAMANO_LOTE_INCRUSTACION:
                _guardar_lote_incrustado(archivo, lote)
                lote.clear()
        if not total:
            raise ErrorDominio("VALIDATION_ERROR", "La fuente no tiene pasajes para indexar")
        if lote:
            _guardar_lote_incrustado(archivo, lote)

        archivo.seek(0)
        with transaction.atomic():
            exigir_lease_documental_en_transaccion()
            DocumentoFuente.objects.select_for_update().get(pk=fuente.pk)
            alcance = SourcePassage.objects.filter(Q(excerpt__source=fuente) | Q(segment__source=fuente))
            alcance.filter(evidence_links__isnull=True).delete()
            protegidos = {
                (
                    int(e_id) if e_id is not None else None,
                    int(s_id) if s_id is not None else None,
                    int(sc),
                ): pk
                for pk, e_id, s_id, sc in alcance.filter(evidence_links__isnull=False).values_list(
                    "pk", "excerpt_id", "segment_id", "start_char",
                )
            }
            filas = []
            for linea in archivo:
                datos = json.loads(linea)
                e_id = int(datos["excerpt_id"]) if datos["excerpt_id"] is not None else None
                s_id = int(datos["segment_id"]) if datos["segment_id"] is not None else None
                clave = (e_id, s_id, int(datos["start_char"]))
                if clave in protegidos:
                    SourcePassage.objects.filter(pk=protegidos[clave]).update(
                        embedding=datos["embedding"], embedding_model=NOMBRE_MODELO_INCRUSTACION,
                    )
                    continue
                filas.append(SourcePassage(**datos, embedding_model=NOMBRE_MODELO_INCRUSTACION))
                if len(filas) == TAMANO_LOTE_ESCRITURA:
                    SourcePassage.objects.bulk_create(filas, batch_size=TAMANO_LOTE_ESCRITURA)
                    filas.clear()
            if filas:
                SourcePassage.objects.bulk_create(filas, batch_size=TAMANO_LOTE_ESCRITURA)
    return {"source_id": str(fuente.id), "indexed_passages": total,
            "embedding_model": NOMBRE_MODELO_INCRUSTACION, "index_status": "INDEXED_PARTIAL" if fuente_parcial else "INDEXED",
            "partial_source": fuente_parcial, "scientific_claims_verified": False}


def buscar_pasajes_fuente(actor, project_id, query: str, *, limit: int = 5, source_ids=None) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    query = query.strip()
    if not query or len(query) > 500 or not 1 <= limit <= 20:
        raise ErrorDominio("VALIDATION_ERROR", "Consulta o límite inválido")
    pasajes_proyecto = SourcePassage.objects.filter(embedding_model=NOMBRE_MODELO_INCRUSTACION).filter(
        Q(excerpt__source__project=proyecto) | Q(segment__source__project=proyecto))
    if source_ids is not None:
        pasajes_proyecto = pasajes_proyecto.filter(
            Q(excerpt__source_id__in=source_ids) | Q(segment__source_id__in=source_ids))
    if not pasajes_proyecto.exists():
        return {"query": query, "results": [], "search_status": "NO_INDEXED_PASSAGES"}
    vector = incrustar_textos([query])[0]
    coincidencias = (pasajes_proyecto.select_related("excerpt__source", "segment__source")
               .annotate(distance=CosineDistance("embedding", vector))
               .order_by("distance", "pk")[:limit])
    return {"query": query, "search_status": "CANDIDATES_ONLY", "results": [{
        "source_id": str(elemento.excerpt.source_id if elemento.excerpt_id else elemento.segment.source_id), "passage_id": elemento.id,
        "source_title": elemento.excerpt.source.title if elemento.excerpt_id else elemento.segment.source.title,
        "excerpt_id": elemento.excerpt_id, "segment_id": elemento.segment_id,
        "physical_page": (
            elemento.excerpt.page_no if elemento.excerpt_id
            else (elemento.segment.locator_json.get("physical_page") if elemento.segment_id and isinstance(elemento.segment.locator_json, dict) else None)
        ),
        "locator": ({"physical_page": elemento.excerpt.page_no} if elemento.excerpt_id
                    else elemento.segment.locator_json),
        "locator_kind": "PDF_PAGE" if elemento.excerpt_id else elemento.segment.kind,
        "start_char": elemento.start_char, "text": elemento.text, "text_sha256": elemento.text_sha256,
        "cosine_distance": elemento.distance, "embedding_model": elemento.embedding_model,
        "supports_claim_verified": False,
    } for elemento in coincidencias]}
