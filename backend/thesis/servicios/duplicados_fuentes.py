"""Coincidencias probables por DOI/título; nunca fusiona registros."""

import re
import unicodedata

from thesis.models import DocumentoFuente


def titulo_clave(value: str) -> str:
    value = unicodedata.normalize("NFKD", (value or "").casefold()).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def coincidencia_duplicado(left: DocumentoFuente, right: DocumentoFuente) -> str | None:
    """Devuelve el indicio compartido; no declara que dos registros sean la misma obra."""
    if (left.record_provider == right.record_provider
            and left.provider_record_id == right.provider_record_id):
        return None
    doi_normalizado = (left.doi or "").casefold()
    same_doi = bool(doi_normalizado and right.doi and doi_normalizado == right.doi.casefold())
    titulo_normalizado = titulo_clave(left.title)
    mismo_titulo = bool(titulo_normalizado and titulo_normalizado == titulo_clave(right.title))
    if same_doi and mismo_titulo:
        return "DOI_AND_TITLE"
    if same_doi:
        return "DOI"
    if mismo_titulo:
        return "TITLE"
    return None


def candidato_duplicates(project, *, title: str, doi: str | None, record_provider: str,
                         provider_record_id: str) -> list[dict]:
    consulta = DocumentoFuente.objects.filter(project=project, kind=DocumentoFuente.Kind.EXTERNAL)
    candidates = []
    probe = DocumentoFuente(title=title, doi=doi, record_provider=record_provider,
                           provider_record_id=provider_record_id)
    for fuente in consulta.only("id", "title", "doi", "record_provider", "provider_record_id"):
        coincidencia = coincidencia_duplicado(probe, fuente)
        if coincidencia:
            candidates.append({
                "source_id": str(fuente.id),
                "match": coincidencia,
                "title": fuente.title,
                "provider": fuente.record_provider,
                "provider_record_id": fuente.provider_record_id,
            })
            if len(candidates) == 10:
                break
    return candidates
