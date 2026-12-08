"""Reglas de literatura, referencias y constructos."""

from thesis.models import ResearchVariable, DocumentoFuente, ExtractoFuente
from thesis.servicios.errores import ErrorDominio

from .registro import ContextoEjecucionPaso, _obtener_salida_paso_completado, registrar_paso_manejador


def _coincidencia_fuente_documento(valid_sources: list[DocumentoFuente], estudio: dict) -> DocumentoFuente | None:
    sid = estudio.get("source_id")
    doi = (estudio.get("doi") or "").strip().casefold()
    titulo = estudio["titulo"].strip().casefold()
    for src in valid_sources:
        if sid:
            if str(src.id) == sid:
                return src
            continue
        if doi and src.doi and src.doi.strip().casefold() == doi:
            return src
        if src.title.strip().casefold() == titulo:
            return src
    return None


@registrar_paso_manejador("P16")
def procesar_p16_matriz_literatura(ctx: ContextoEjecucionPaso) -> None:
    datos_p15 = _obtener_salida_paso_completado(ctx.proyecto, "P15")
    incluidos_p15 = datos_p15.get("estudios_incluidos")
    if incluidos_p15 is not None and len(ctx.salida_validada["estudios"]) != incluidos_p15:
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            f"El número de estudios en P16 ({len(ctx.salida_validada['estudios'])}) debe coincidir "
            f"exactamente con los estudios incluidos del embudo PRISMA en P15 ({incluidos_p15})",
        )
    datos_p14 = _obtener_salida_paso_completado(ctx.proyecto, "P14")
    anio_ini = datos_p14.get("anio_inicio", 2018)
    anio_fin = datos_p14.get("anio_fin", 2026)
    valid_sources = list(DocumentoFuente.objects.filter(
        project=ctx.proyecto,
        verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        page_count__gt=0,
        storage_key__isnull=False,
        sha256__isnull=False,
    ).exclude(storage_key="").filter(excerpts__isnull=False).distinct())
    for estudio in ctx.salida_validada["estudios"]:
        if not (anio_ini <= estudio["anio"] <= anio_fin):
            raise ErrorDominio(
                "RULE_CONSISTENCY_MISMATCH",
                f"El estudio '{estudio['titulo']}' ({estudio['anio']}) está fuera del "
                f"rango temporal definido en P14 ({anio_ini}-{anio_fin})",
            )
        coincidente = _coincidencia_fuente_documento(valid_sources, estudio)
        if coincidente is None:
            raise ErrorDominio(
                "UNVERIFIED_SOURCE",
                f"El estudio '{estudio['titulo']}' requiere un PDF extraído con páginas físicas "
                "y extractos en este proyecto antes de incluirlo en P16",
            )
        if coincidente.title.strip().casefold() != estudio["titulo"].strip().casefold():
            raise ErrorDominio("SOURCE_METADATA_MISMATCH", "El título de P16 no coincide con la ficha registrada")
        if coincidente.publication_year is not None and coincidente.publication_year != estudio["anio"]:
            raise ErrorDominio("SOURCE_METADATA_MISMATCH", "El año de P16 no coincide con la ficha registrada")
        if coincidente.doi and estudio.get("doi") and coincidente.doi.strip().casefold() != estudio["doi"].strip().casefold():
            raise ErrorDominio("SOURCE_METADATA_MISMATCH", "El DOI de P16 no coincide con la ficha registrada")
        for campo in ("metodologia_evidencia", "muestra_evidencia", "hallazgo_evidencia"):
            evidencia = estudio[campo]
            extracto = ExtractoFuente.objects.filter(pk=evidencia["excerpt_id"], source=coincidente).first()
            if extracto is None or evidencia["cita_textual"] not in extracto.text:
                raise ErrorDominio(
                    "UNVERIFIED_SOURCE",
                    f"La cita textual de {campo} para '{estudio['titulo']}' no aparece en "
                    "un extracto de la fuente seleccionada",
                )
            evidencia["pagina_fisica"] = extracto.page_no
            evidencia["excerpt_sha256"] = extracto.text_sha256
        if estudio.get("verification_level") is not None and estudio["verification_level"] != "TEXT_EXTRACTED_WITH_QUOTES":
            raise ErrorDominio(
                "UNVERIFIED_SOURCE",
                f"El nivel de verificación de '{estudio['titulo']}' debe ser 'TEXT_EXTRACTED_WITH_QUOTES'",
            )
        if estudio.get("paginas_reales") is not None and estudio["paginas_reales"] != coincidente.page_count:
            raise ErrorDominio(
                "SOURCE_METADATA_MISMATCH",
                f"El número de páginas afirmado ({estudio['paginas_reales']}) no coincide con el conteo físico del PDF ({coincidente.page_count})",
            )
        estudio["source_id"] = str(coincidente.id)
        estudio["source_sha256"] = coincidente.sha256
        estudio["verification_level"] = "TEXT_EXTRACTED_WITH_QUOTES"
        estudio["paginas_reales"] = coincidente.page_count


@registrar_paso_manejador("P20")
def procesar_p20_referencias(ctx: ContextoEjecucionPaso) -> None:
    datos_p16 = _obtener_salida_paso_completado(ctx.proyecto, "P16")
    estudios_p16 = datos_p16.get("estudios", [])
    if len(ctx.salida_validada["referencias_formateadas"]) < len(estudios_p16):
        raise ErrorDominio(
            "RULE_CONSISTENCY_MISMATCH",
            f"El número de referencias en P20 ({len(ctx.salida_validada['referencias_formateadas'])}) "
            f"no puede ser menor a los estudios incluidos en P16 ({len(estudios_p16)})",
        )


@registrar_paso_manejador("P22")
def procesar_p22_constructos(ctx: ContextoEjecucionPaso) -> None:
    variables_proyecto = list(ResearchVariable.objects.filter(project=ctx.proyecto))
    terminos_definidos = [c["termino"].casefold() for c in ctx.salida_validada["constructos"]]
    for var in variables_proyecto:
        clave_variable = var.name.casefold()
        if not any(clave_variable in termino or termino in clave_variable for termino in terminos_definidos):
            raise ErrorDominio(
                "RULE_CONSISTENCY_MISMATCH",
                f"La variable '{var.name}' definida en P11 debe estar definida dentro de los constructos de P22",
            )
