"""Registro trazable de resultados que el usuario selecciona en una búsqueda abierta."""

import re
from urllib.parse import urlsplit
from uuid import UUID

from django.db import IntegrityError, transaction

from thesis.models import SearchExecution, SearchExecutionSource, DocumentoFuente
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.duplicados_fuentes import candidato_duplicates
from thesis.servicios.fuentes import _presentar


DISCOVERY_PROVIDERS = {
    "OPENALEX": DocumentoFuente.RecordProvider.OPENALEX,
    "SEMANTIC_SCHOLAR": DocumentoFuente.RecordProvider.SEMANTIC_SCHOLAR,
    "ALICIA": DocumentoFuente.RecordProvider.ALICIA,
    "CROSSREF": DocumentoFuente.RecordProvider.CROSSREF,
    "OPEN_LIBRARY": DocumentoFuente.RecordProvider.OPEN_LIBRARY,
    "ARXIV": DocumentoFuente.RecordProvider.ARXIV,
    "DOAJ": DocumentoFuente.RecordProvider.DOAJ,
    "OPENAIRE": DocumentoFuente.RecordProvider.OPENAIRE,
    "EUROPE_PMC": DocumentoFuente.RecordProvider.EUROPE_PMC,
}


def _url_https(value: str | None, field: str) -> str | None:
    value = str(value or "").strip()
    if not value:
        return None
    if len(value) > 2048:
        raise ErrorDominio("VALIDATION_ERROR", f"{field} supera 2048 caracteres")
    analizado = urlsplit(value)
    try:
        analizado.port
    except ValueError as exc:
        raise ErrorDominio("VALIDATION_ERROR", f"{field} contiene un puerto no válido") from exc
    if analizado.scheme != "https" or not analizado.hostname or analizado.username or analizado.password or any(c.isspace() for c in value):
        raise ErrorDominio("VALIDATION_ERROR", f"{field} debe ser un enlace HTTPS válido")
    return value


def _candidato_datos(payload: dict) -> dict:
    clave_proveedor = str(payload.get("provider", "")).strip().upper()
    proveedor = DISCOVERY_PROVIDERS.get(clave_proveedor)
    if proveedor is None:
        raise ErrorDominio("VALIDATION_ERROR", "provider debe ser OPENALEX, SEMANTIC_SCHOLAR o ALICIA")
    identificador_registro = str(payload.get("provider_record_id", "")).strip()
    if not identificador_registro or len(identificador_registro) > 512 or any(ord(char) < 32 for char in identificador_registro):
        raise ErrorDominio("VALIDATION_ERROR", "provider_record_id está vacío o excede 512 caracteres")
    if proveedor == DocumentoFuente.RecordProvider.OPENALEX:
        coincidencia = re.fullmatch(r"(?:https://openalex\.org/)?(W[1-9][0-9]*)", identificador_registro)
        if not coincidencia:
            raise ErrorDominio("VALIDATION_ERROR", "provider_record_id no es un identificador OpenAlex válido")
        identificador_registro = coincidencia.group(1)
        openalex_id = f"https://openalex.org/{identificador_registro}"
    elif proveedor == DocumentoFuente.RecordProvider.SEMANTIC_SCHOLAR:
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,128}", identificador_registro):
            raise ErrorDominio("VALIDATION_ERROR", "provider_record_id no es un identificador Semantic Scholar válido")
        openalex_id = None
    else:
        if not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,512}", identificador_registro):
            raise ErrorDominio("VALIDATION_ERROR", f"provider_record_id de {proveedor} contiene caracteres no válidos")
        openalex_id = None

    titulo = str(payload.get("title", "")).strip()
    if not titulo or len(titulo) > 2000:
        raise ErrorDominio("VALIDATION_ERROR", "title debe tener entre 1 y 2000 caracteres")
    autores = payload.get("authors", [])
    if not isinstance(autores, list) or len(autores) > 100 or any(
        not isinstance(autor, str) or not autor.strip() or len(autor.strip()) > 300 for autor in autores
    ):
        raise ErrorDominio("VALIDATION_ERROR", "authors debe ser una lista de hasta 100 nombres válidos")
    anio = payload.get("publication_year")
    if anio is not None and (isinstance(anio, bool) or not isinstance(anio, int) or not 1000 <= anio <= 9999):
        raise ErrorDominio("VALIDATION_ERROR", "publication_year debe ser un año de cuatro cifras")
    doi = str(payload.get("doi") or "").strip() or None
    resumen = str(payload.get("abstract") or "").strip()
    medio_publicacion = str(payload.get("publication_venue") or "").strip()
    if doi and len(doi) > 255:
        raise ErrorDominio("VALIDATION_ERROR", "doi supera 255 caracteres")
    if len(resumen) > 50_000 or len(medio_publicacion) > 2_000:
        raise ErrorDominio("VALIDATION_ERROR", "abstract o publication_venue exceden el límite permitido")

    return {
        "provider": proveedor,
        "provider_record_id": identificador_registro,
        "openalex_id": openalex_id,
        "title": titulo,
        "authors_json": [autor.strip() for autor in autores],
        "publication_year": anio,
        "doi": doi,
        "abstract": resumen,
        "publication_venue": medio_publicacion,
        "url": _url_https(payload.get("record_url"), "record_url"),
        "pdf_url": _url_https(payload.get("pdf_url"), "pdf_url"),
    }


def _ejecucion_de_proyecto(project, execution_id):
    if not execution_id:
        return None
    try:
        uuid_ejecucion = UUID(str(execution_id))
    except (TypeError, ValueError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "search_execution_id debe ser UUID") from exc
    ejecucion = SearchExecution.objects.filter(pk=uuid_ejecucion, strategy__project=project).first()
    if ejecucion is None:
        raise ErrorDominio("NOT_FOUND", "Ejecución manual no encontrada en este proyecto")
    return ejecucion


def select_discovery_candidato(actor, project_id, payload: dict) -> dict:
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    normalizado = _candidato_datos(payload)
    ejecucion = _ejecucion_de_proyecto(proyecto, payload.get("search_execution_id"))
    with transaction.atomic():
        consulta = DocumentoFuente.objects.select_for_update().filter(
            project=proyecto, record_provider=normalizado["provider"],
            provider_record_id=normalizado["provider_record_id"], kind=DocumentoFuente.Kind.EXTERNAL,
        )
        fuente = consulta.first()
        creado = False
        if fuente is None:
            try:
                fuente = DocumentoFuente.objects.create(
                    project=proyecto, kind=DocumentoFuente.Kind.EXTERNAL,
                    metadata_origin=DocumentoFuente.MetadataOrigin.USER_SELECTED_CANDIDATE,
                    record_provider=normalizado["provider"], provider_record_id=normalizado["provider_record_id"],
                    openalex_id=normalizado["openalex_id"], title=normalizado["title"],
                    authors_json=normalizado["authors_json"], publication_year=normalizado["publication_year"],
                    doi=normalizado["doi"], abstract=normalizado["abstract"],
                    publication_venue=normalizado["publication_venue"], url=normalizado["url"],
                    pdf_url=normalizado["pdf_url"],
                    verification_status=DocumentoFuente.Status.UNVERIFIED_METADATA,
                )
                creado = True
            except IntegrityError as exc:
                raise ErrorDominio("IDEMPOTENCY_CONFLICT", "El registro ya se añadió concurrentemente al proyecto") from exc
        vinculo_creado = False
        if ejecucion:
            _, vinculo_creado = SearchExecutionSource.objects.get_or_create(
                execution=ejecucion, source=fuente,
                link_kind=SearchExecutionSource.LinkKind.DISCOVERY_SELECTION,
                imported_file_sha256="", defaults={"created_by": actor},
            )

    metadata_conflict = not creado and any((
        fuente.title != normalizado["title"],
        fuente.authors_json != normalizado["authors_json"],
        fuente.publication_year != normalizado["publication_year"],
        fuente.doi != normalizado["doi"],
        fuente.abstract != normalizado["abstract"],
        fuente.publication_venue != normalizado["publication_venue"],
        fuente.url != normalizado["url"],
        fuente.pdf_url != normalizado["pdf_url"],
    ))

    possible_duplicates = candidato_duplicates(
        proyecto, title=fuente.title, doi=fuente.doi,
        record_provider=fuente.record_provider, provider_record_id=fuente.provider_record_id,
    )
    return {
        **_presentar(fuente),
        "created": creado,
        "metadata_origin": fuente.metadata_origin,
        "verification_level": "USER_SUPPLIED_METADATA_UNVERIFIED"
        if fuente.metadata_origin == DocumentoFuente.MetadataOrigin.USER_SELECTED_CANDIDATE
        else "METADATA_ONLY",
        "full_text_inspected": fuente.verification_status == DocumentoFuente.Status.TEXT_CHECKED,
        "metadata_conflict": metadata_conflict,
        "possible_duplicates": possible_duplicates,
        "search_execution_id": str(ejecucion.id) if ejecucion else None,
        "linked_to_execution": vinculo_creado,
        "notice": "El tesista seleccionó el registro y envió estos metadatos. No se cotejaron nuevamente con el proveedor ni se inspeccionó el texto completo.",
    }


def listar_busqueda_ejecucion_fuentes(actor, project_id, strategy_id, execution_id) -> dict:
    proyecto = requerir_proyecto(actor, project_id)
    ejecucion = SearchExecution.objects.filter(
        pk=execution_id, strategy_id=strategy_id, strategy__project=proyecto,
    ).first()
    if ejecucion is None:
        raise ErrorDominio("NOT_FOUND", "Ejecución manual no encontrada en este proyecto")
    filas = SearchExecutionSource.objects.filter(execution=ejecucion).select_related("source", "created_by") \
        .order_by("created_at", "id")
    return {
        "search_execution_id": str(ejecucion.id),
        "strategy_id": str(ejecucion.strategy_id),
        "sources": [
            {
                "link_id": str(vinculo.id),
                "link_kind": vinculo.link_kind,
                "imported_file_sha256": vinculo.imported_file_sha256 or None,
                "created_by_id": vinculo.created_by_id,
                "created_at": vinculo.created_at.isoformat(),
                "source": _presentar(vinculo.source),
            }
            for vinculo in filas
        ],
    }
