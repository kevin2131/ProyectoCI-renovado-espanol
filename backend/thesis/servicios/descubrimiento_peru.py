"""Servicio de búsqueda y clasificación de antecedentes científicos nacionales y locales (Perú)."""

from typing import Any

from thesis.integraciones.alicia import buscar_tesis_alicia
from thesis.integraciones.articulos_peruanos import buscar_articulos_con_afiliacion_peru
from thesis.models import ResearchProfile
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.geografia import AmbitoGeografico, _contiene_termino, _quitar_acentos, resolver_ambito_geografico


def _clasificar_localidad(item: dict, scope: AmbitoGeografico) -> tuple[bool, str]:
    """Evalúa de forma determinista si un registro califica como local y explica la razón."""
    titulo_limpio = _quitar_acentos(item.get("title") or "")
    abstract_clean = _quitar_acentos(item.get("abstract") or "")
    texto_combinado = f"{titulo_limpio} {abstract_clean}"

    # 1. Comprobar si la institución es una universidad local de la zona (por acrónimo o nombre de región)
    inst_clean = _quitar_acentos(item.get("institution") or "")
    region_clean = _quitar_acentos(scope.region)
    if scope.match_keywords and _contiene_termino(inst_clean, region_clean):
        return True, f"LOCAL_POR_INSTITUCION: {item.get('institution')}"

    for local_inst in scope.local_institutions:
        if _contiene_termino(inst_clean, local_inst):
            return True, f"LOCAL_POR_INSTITUCION: {item.get('institution')}"

    # 2. Comprobar si el objeto de estudio, población o empresa está en la localidad
    for kw in scope.match_keywords:
        if _contiene_termino(texto_combinado, kw) or _contiene_termino(inst_clean, kw):
            return True, f"LOCAL_POR_OBJETO_ESTUDIO: Coincidencia geográfica con '{kw}'"

    return False, "NACIONAL: Ámbito general Perú"


def busqueda_peru_antecedents(
    actor,
    project_id,
    query: str,
    scope_filter: str = "todos",
    include_articles: bool = True,
    limit: int = 5,
) -> dict[str, Any]:
    """Busca tesis en ALICIA y artículos con filiación peruana, sin certificar arbitraje."""
    proyecto = requerir_proyecto(actor, project_id)
    query = query.strip()
    if not query:
        raise ErrorDominio("VALIDATION_ERROR", "La consulta de búsqueda no puede estar vacía")
    if scope_filter not in ("todos", "locales", "nacionales"):
        raise ErrorDominio("VALIDATION_ERROR", "scope_filter debe ser 'todos', 'locales' o 'nacionales'")
    if not 1 <= limit <= 20:
        raise ErrorDominio("VALIDATION_ERROR", "limit debe estar entre 1 y 20")

    perfil = ResearchProfile.objects.filter(project=proyecto).first()
    place = perfil.place if perfil else None
    alcance = resolver_ambito_geografico(place)
    if scope_filter == "locales" and not alcance.match_keywords:
        raise ErrorDominio("VALIDATION_ERROR", "Configura el lugar del proyecto antes de buscar antecedentes locales")

    candidatos_sin_procesar: list[dict] = []
    provider_errors: list[str] = []
    cantidad_proveedores_exitosos = 0

    # 1. Búsqueda local orientada a la región
    if scope_filter in ("todos", "locales") and alcance.match_keywords:
        try:
            consulta_local = f"{query} {alcance.region}"
            theses_local = buscar_tesis_alicia(consulta_local, limit=limit)
            candidatos_sin_procesar.extend(theses_local)
            cantidad_proveedores_exitosos += 1
        except ErrorDominio:
            provider_errors.append("ALICIA_LOCAL")

    # 2. Búsqueda nacional en ALICIA
    if scope_filter in ("todos", "nacionales") or len(candidatos_sin_procesar) < limit:
        try:
            theses_national = buscar_tesis_alicia(query, limit=limit)
            candidatos_sin_procesar.extend(theses_national)
            cantidad_proveedores_exitosos += 1
        except ErrorDominio:
            provider_errors.append("ALICIA_NACIONAL")

    # 3. Artículos con filiación peruana; la revisión por pares queda sin acreditar.
    if include_articles:
        try:
            articles = buscar_articulos_con_afiliacion_peru(query, limit=min(limit, 5))
            candidatos_sin_procesar.extend(articles)
            cantidad_proveedores_exitosos += 1
        except ErrorDominio:
            provider_errors.append("OPENALEX_PERU")
    if not cantidad_proveedores_exitosos:
        raise ErrorDominio("SEARCH_UNAVAILABLE", "No se pudo consultar ningún proveedor de antecedentes peruanos")

    # Clasificación y deduplicación por título normalizado
    seen_titles = set()
    resultados_clasificados = []
    for elemento in candidatos_sin_procesar:
        titulo_clave = (elemento.get("title") or "").strip().lower()
        if not titulo_clave or titulo_clave in seen_titles:
            continue
        seen_titles.add(titulo_clave)

        is_local, justification = _clasificar_localidad(elemento, alcance)
        elemento["es_local"] = is_local
        elemento["justificacion_local"] = justification
        elemento["region_evaluada"] = alcance.region

        # Filtrar según la opción seleccionada
        if scope_filter == "locales" and not is_local:
            continue
        if scope_filter == "nacionales" and is_local:
            continue

        resultados_clasificados.append(elemento)

    # Ordenar: si es "todos", priorizar los locales primero, luego por año descendente
    def _sort_clave(doc: dict):
        local_weight = 0 if doc.get("es_local") else 1
        ponderacion_anio = -(doc.get("publication_year") or 0)
        return (local_weight, ponderacion_anio)

    resultados_clasificados.sort(key=_sort_clave)
    final_list = resultados_clasificados[:limit]

    return {
        "project_id": str(proyecto.id),
        "query": query,
        "region_detectada": alcance.region,
        "scope_filter": scope_filter,
        "total_encontrados": len(final_list),
        "resultados": final_list,
        "fuentes_no_disponibles": provider_errors,
        "verification_level": "METADATA_ONLY",
        "full_text_inspected": False,
    }
