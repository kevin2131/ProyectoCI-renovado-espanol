"""Cotejos documentales conservadores, sin dictámenes científicos automáticos."""

import re

from rapidfuzz import fuzz
from django.db import transaction

from thesis.integraciones.crossref import obtener_registro_doi
from thesis.models import DocumentoFuente, ExtractoFuente, SourceMetadataCheck
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.lease_documental import exigir_lease_documental_en_transaccion


def _fuente(actor, project_id, source_id, *, owner_only=False):
    proyecto = requerir_proyecto(actor, project_id, owner_only=owner_only)
    fuente = DocumentoFuente.objects.filter(project=proyecto, pk=source_id).first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Fuente no encontrada")
    return fuente


def comprobar_fuente_doi(actor, project_id, source_id) -> dict:
    fuente = _fuente(actor, project_id, source_id, owner_only=True)
    if not fuente.doi:
        raise ErrorDominio("VALIDATION_ERROR", "La fuente no tiene DOI declarado")
    registro = obtener_registro_doi(fuente.doi)
    titulo = (registro.get("title") or [""])[0]
    autores = [" ".join(parte for parte in [elemento.get("given", ""), elemento.get("family", "")] if parte)
               for elemento in registro.get("author", []) if isinstance(elemento, dict)]
    ficha_confirmada = (fuente.extraction_details_json or {}).get("confirmed_bibliography") or {}
    bibliografia_confirmada = bool(isinstance(ficha_confirmada, dict) and ficha_confirmada.get("confirmed"))
    if fuente.kind != DocumentoFuente.Kind.UPLOAD or bibliografia_confirmada:
        titulo_fuente = str((ficha_confirmada.get("title") if bibliografia_confirmada else "") or fuente.title or "").strip()
        similitud_titulo = (
            fuzz.ratio(titulo_fuente.casefold(), titulo.casefold())
            if titulo_fuente and titulo
            else None
        )
    else:
        similitud_titulo = None
    with transaction.atomic():
        exigir_lease_documental_en_transaccion()
        entrada, _ = SourceMetadataCheck.objects.update_or_create(source=fuente, defaults={
            "doi": registro["DOI"], "registered_title": titulo,
            "registered_authors_json": autores, "title_similarity": similitud_titulo,
            "registry_record_json": {"DOI": registro["DOI"], "title": registro.get("title", []),
                                     "author": registro.get("author", []), "published": registro.get("published"),
                                     "container-title": registro.get("container-title", [])},
        })
    return presentar_metadatos_comprobar(entrada)


def presentar_metadatos_comprobar(entry: SourceMetadataCheck) -> dict:
    return {"source_id": str(entry.source_id), "doi": entry.doi, "registry": entry.registry,
            "registered_title": entry.registered_title, "registered_authors": entry.registered_authors_json,
            "title_similarity_candidate": entry.title_similarity,
            "registry_record": entry.registry_record_json,
            "checked_at": entry.checked_at.isoformat(), "registry_record_found": True,
            "cover_metadata_verified": False, "scientific_claims_verified": False}


def obtener_fuente_metadatos_comprobar(actor, project_id, source_id) -> dict:
    fuente = _fuente(actor, project_id, source_id)
    entrada = SourceMetadataCheck.objects.filter(source=fuente).first()
    if entrada is None:
        raise ErrorDominio("NOT_FOUND", "Aún no se ha cotejado el DOI")
    return presentar_metadatos_comprobar(entrada)


def localizar_cita(actor, project_id, source_id, quote: str, *, limit: int = 5) -> dict:
    fuente = _fuente(actor, project_id, source_id)
    quote = quote.strip()
    if fuente.verification_status != DocumentoFuente.Status.TEXT_CHECKED:
        raise ErrorDominio("VALIDATION_ERROR", "La fuente no tiene texto extraído")
    if not 10 <= len(quote) <= 500 or not 1 <= limit <= 10:
        raise ErrorDominio("VALIDATION_ERROR", "La cita debe tener entre 10 y 500 caracteres")
    coincidencias = []
    for extracto in ExtractoFuente.objects.filter(source=fuente).order_by("page_no", "chunk_no"):
        exact = re.search(re.escape(quote), extracto.text, flags=re.IGNORECASE)
        if exact is not None:
            coincidencias.append({"physical_page": extracto.page_no, "excerpt_id": extracto.pk,
                            "start_char": exact.start(), "end_char": exact.end(),
                            "matched_text": extracto.text[exact.start():exact.end()],
                            "excerpt_sha256": extracto.text_sha256, "match_type": "EXACT", "similarity": 100.0})
            continue
        # Solo propone frases realmente presentes en el texto extraído.
        spans = [(coincidencia.start(), coincidencia.end()) for coincidencia in re.finditer(r"[^.!?\n]+[.!?]?", extracto.text)
                 if coincidencia.group().strip()]
        for inicio, fin in spans:
            candidato = extracto.text[inicio:fin].strip()
            score = fuzz.ratio(quote.casefold(), candidato.casefold())
            if score >= 70:
                inicio_actual = extracto.text.find(candidato, inicio, fin)
                coincidencias.append({"physical_page": extracto.page_no, "excerpt_id": extracto.pk,
                                "start_char": inicio_actual, "end_char": inicio_actual + len(candidato),
                                "matched_text": candidato, "excerpt_sha256": extracto.text_sha256,
                                "match_type": "FUZZY_CANDIDATE", "similarity": round(score, 2)})
    coincidencias.sort(key=lambda item: (item["match_type"] != "EXACT", -item["similarity"], item["physical_page"]))
    return {"source_id": str(fuente.id), "query": quote, "matches": coincidencias[:limit],
            "full_text_inspected": True, "scientific_claims_verified": False,
            "note": "La coincidencia localiza texto extraído; requiere cotejo con el PDF físico"}
