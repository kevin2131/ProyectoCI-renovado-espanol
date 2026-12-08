"""Extracción de candidatos bibliográficos locales usando Poppler y reglas."""

import re
import statistics
import subprocess
from pathlib import Path

from thesis.integraciones.pdf import extraer_paginas


MOTOR_BIBLIOGRAFICO = "tesismcp-excerpts-regex-layout"
VERSION_MOTOR_BIBLIOGRAFICO = "2.1.0"
MAX_REFERENCIAS = 500
MAX_CARACTERES_REFERENCIA = 20_000

_ENCABEZADO_REFERENCIAS = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*[.)]?\s+)?"
    r"(?:references(?:\s+and\s+notes)?|bibliography|works\s+cited|"
    r"referencias(?:\s+bibliogr[aá]f[ií]cas)?|bibliograf[ií]a)\s*$",
    re.IGNORECASE,
)
_ENCABEZADO_EMBEBIDO_2COL = re.compile(
    r"(?:^|\s{2,})"
    r"(?:\d+(?:\.\d+)*[.)]?\s+|[IVXLCDM]+[.)]\s+)?"
    r"(?:references(?:\s+and\s+notes)?|bibliography|works\s+cited|"
    r"referencias(?:\s+bibliogr[aá]f[ií]cas)?|bibliograf[ií]a)"
    r"(?=\s{2,}|\s*$|\s+(?:\[\d{1,4}\]|\d{1,4}[.)]\s))",
    re.IGNORECASE,
)
_SUBTITULO_CATEGORIA_REFERENCIAS = re.compile(
    r"^\s*(?:libros?|art[ií]culos?(?:\s+cient[ií]ficos?)?|tesis|"
    r"fuentes?\s+de\s+internet|p[aá]ginas?\s+web|documentos?\s+electr[oó]nicos?|"
    r"revistas?|informes?|normas?)\s*:?\s*$",
    re.IGNORECASE,
)
_FIN_SECCION = re.compile(
    r"^\s*(?:(?:\d+(?:\.\d+)*[.)]?|[A-Z](?:\.\d+)?)[ \t]+)?"
    r"(?:appendix|appendices|anexo|anexos|ap[eé]ndice|ap[eé]ndices|"
    r"acknowledg(?:e)?ments|agradecimientos|index|[ií]ndice|"
    r"supplementary\s+materials?)\s*$",
    re.IGNORECASE,
)
_MARCADOR_REFERENCIA = re.compile(r"^\s*(?:\[(\d{1,4})\]\s*|(\d{1,4})[.)](?:\s+|(?=[A-ZÀ-Þ])))(.+)$")
_INICIO_AUTOR = re.compile(
    r"^(?:[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35}(?:\s+[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35}){0,3}\s*,\s*(?:[A-ZÀ-ÿ](?:\.[A-ZÀ-ÿ]?)*\.|\[\s*(?:sin\s+fecha|s\.?\s*f\.?|n\.?\s*d\.?)\s*\])"
    r"|[A-ZÀ-Þ][A-ZÀ-Þ'’.-]{1,30}(?:\s+[A-ZÀ-Þ][A-ZÀ-Þ'’.-]{1,30}){0,4}\s*,\s*(?:[A-ZÀ-ÿ](?:\.[A-ZÀ-ÿ]?)*\.|\[\s*(?:sin\s+fecha|s\.?\s*f\.?|n\.?\s*d\.?)\s*\])"
    r"|[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35},\s*[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35}\s*\(\s*(?:18|19|20|21)\d{2}[a-z]?\)"
    r"|[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35}(?:\s+[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35}){0,2}\s+[A-ZÀ-Þ]\.(?:\s*(?:,|y|&|\())"
    r"|[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35}\s+(?:y|&)\s+[A-ZÀ-Þ][A-Za-zÀ-ÿ'’.-]{1,35}\s*\(\s*(?:18|19|20|21)\d{2}[a-z]?\)"
    r"|[A-ZÀ-Þ][A-ZÀ-Þ0-9'’.-]{1,30}(?:\s+[A-ZÀ-Þ][A-ZÀ-Þ0-9'’.-]{1,30}){0,4},\s*(?:18|19|20|21)\d{2}[a-z]?\."
    r"|[A-ZÀ-Þ][A-Za-zÀ-ÿ0-9'’.-]{1,35}(?:\s+[A-ZÀ-Þ][A-Za-zÀ-ÿ0-9'’.-]{1,35}){0,3}\.?\s*(?:\(\s*(?:(?:(?:\d{1,2}\s+de\s+)?[A-Za-zÀ-ÿ]+\s+(?:de\s+|del\s+)?)?(?:18|19|20|21)\d{2}[a-z]?|s\.?\s*f\.?|n\.?\s*d\.?)|,\s*Est[aá]ndar\b))"
)
_ANIO = re.compile(
    r"(?:\(\s*(?:(?:\d{1,2}\s+de\s+)?[A-Za-zÀ-ÿ]+\s+(?:de\s+|del\s+)?)?((?:18|19|20|21)\d{2}[a-z]?)(?:\s*[,;][^)]{1,80})?\s*\)"
    r"|[,;]\s*((?:18|19|20|21)\d{2}[a-z]?)(?=[.;)\s])"
    r"|\b(?:del?|en)\s+((?:18|19|20|21)\d{2}[a-z]?)(?=[.,;\s]|$)"
    r"|(?<!\d)((?:18|19|20|21)\d{2}[a-z]?)(?=\.\s))",
    re.IGNORECASE,
)
_AUTOR_INICIALES_PRIMERO = re.compile(
    r"^(?:[A-ZÀ-Þ]{1,2}\.(?:-[A-ZÀ-Þ]{1,2}\.)?(?:\s+[A-ZÀ-Þ]{1,2}\.)*"
    r"(?:\s+(?:van|von|de|del|la|da|do|dos|der|den|ten))*"
    r"\s+[A-ZÀ-Þ][^\W\d_]*(?:['’.-][^\W\d_]+)*(?:\s+[A-ZÀ-Þ][^\W\d_]*(?:['’.-][^\W\d_]+)*)?|Eds?\.)$"
)
_SIN_FECHA = re.compile(r"[\[(]\s*(?:sin\s+fecha|s\.?\s*f\.?|n\.?\s*d\.?)\s*[\])]", re.IGNORECASE)
_DOI = re.compile(r"(?i)(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)?(10\.\d{4,9}/[^\s<>\"{}|\\^`]+)")
_PIE_PAGINA = re.compile(r"^(?:page\s+\d+\s+of\s+\d+|\d+)$", re.IGNORECASE)


def _marcador_referencia(linea: str):
    coincidencia = _MARCADOR_REFERENCIA.match(linea)
    if coincidencia is None:
        return None
    numero = coincidencia.group(1) or coincidencia.group(2)
    resto = coincidencia.group(3) or ""
    if not numero or numero.startswith("0") or resto[:1].isdigit():
        return None
    valor = int(numero)
    return coincidencia if 1 <= valor <= MAX_REFERENCIAS else None


def _localizar_seccion(paginas: list[tuple[int, str]]) -> tuple[int, int] | None:
    """Devuelve el índice de la última sección de referencias detectada."""
    coincidencias = []
    for indice_pagina, (_pagina_fisica, texto) in enumerate(paginas):
        for indice_linea, linea in enumerate(texto.splitlines()):
            if _ENCABEZADO_REFERENCIAS.match(linea.strip()):
                coincidencias.append((indice_pagina, indice_linea))
    return coincidencias[-1] if coincidencias else None


def _extraer_campos_iniciales_primero(texto_sin_marcador: str) -> dict | None:
    """Extrae autores, título y año en citas tipo Science/IEEE con iniciales antes del apellido."""
    partes = [parte.strip() for parte in texto_sin_marcador.split(",")]
    autores: list[str] = []
    idx = 0
    while idx < len(partes):
        cand = partes[idx]
        if _AUTOR_INICIALES_PRIMERO.match(cand):
            if cand.lower() not in {"ed.", "eds."}:
                autores.append(cand)
            idx += 1
        elif (
            idx == 0
            and len(partes) >= 2
            and re.match(r"^[A-ZÀ-Þ][A-Za-zÀ-ÿ0-9 .-]{1,30}$", cand)
            and not re.search(r"\d{4}", cand)
        ):
            autores.append(cand)
            idx += 1
            break
        else:
            break
    if not autores or idx >= len(partes):
        return None
    resto = ", ".join(partes[idx:]).strip()
    anios = list(re.finditer(r"\b((?:18|19|20|21)\d{2}[a-z]?)\b", resto))
    anio_val = anios[-1].group(1) if anios else None
    entre_comillas = re.match(r'^["“]([^"”]+?)["”][,.]?\s*', resto)
    if entre_comillas:
        titulo = entre_comillas.group(1).strip(" .,:;")
    elif resto.lower().startswith(("paper presented at", "http://", "https://")):
        titulo = ""
    else:
        corte = re.split(
            r"\.\s+(?=[A-ZÀ-Þ0-9])|\s+\([^()]*\b(?:18|19|20|21)\d{2}[a-z]?\b[^()]*\)\.?(?:$|\s*;|\s+https?://)",
            resto,
            maxsplit=1,
        )[0].strip(" .,:;")
        titulo = "" if corte.lower().startswith(("http://", "https://", "paper presented at")) else corte
    return {"authors": autores, "title": titulo, "year": anio_val}


def _normalizar_referencia(
    lineas: list[str], paginas: list[int], ordinal: int,
    *, contexto_anterior: str = "", contexto_posterior: str = "",
) -> dict | None:
    texto_original = "\n".join(linea.rstrip() for linea in lineas).strip()
    texto = " ".join(texto_original.split())
    marcador = _marcador_referencia(texto)
    if marcador:
        texto_sin_marcador = marcador.group(3).strip()
    else:
        texto_sin_marcador = texto
    if len(texto_sin_marcador) < 25:
        return None
    if len(texto_original) > MAX_CARACTERES_REFERENCIA:
        raise ValueError("Una referencia excede el límite de almacenamiento del extractor")

    doi_match = _DOI.search(texto_sin_marcador)
    doi = None
    if doi_match:
        doi = doi_match.group(1)
        cursor = doi_match.end()
        # Poppler -layout conserva el guion de corte de línea de ciertos DOI.
        while doi.endswith("-"):
            continuacion = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9./_-]*)", texto_sin_marcador[cursor:])
            if continuacion is None:
                break
            doi += continuacion.group(1)
            cursor += continuacion.end()
        doi = doi.rstrip(".,;:)]}").strip()
    doi = doi.removeprefix("https://doi.org/").removeprefix("http://doi.org/") if doi else None

    titulo = ""
    autores: list[str] = []
    anio = _ANIO.search(texto_sin_marcador)
    sin_fecha = _SIN_FECHA.search(texto_sin_marcador)
    if sin_fecha and (anio is None or sin_fecha.start() < anio.start()):
        fecha = sin_fecha
        anio_val = None
    else:
        fecha = anio or sin_fecha
        anio_val = next((g for g in anio.groups() if g), None) if anio else None

    primera_parte = texto_sin_marcador.split(",", 1)[0].strip()
    es_estilo_iniciales = bool(_AUTOR_INICIALES_PRIMERO.match(primera_parte))
    prefijo_fecha = texto_sin_marcador[:fecha.start()].strip(" ,;") if fecha else ""
    fecha_dentro_parentesis_pub = bool(fecha and prefijo_fecha.count("(") > prefijo_fecha.count(")"))
    usar_iniciales_primero = (
        es_estilo_iniciales
        or not fecha
        or fecha.start() > len(texto_sin_marcador) * 0.85
        or fecha_dentro_parentesis_pub
    )

    if not usar_iniciales_primero and fecha:
        prefijo = texto_sin_marcador[:fecha.start()].strip(" ,;")
        despues = texto_sin_marcador[fecha.end():].lstrip(" .,:;")
        if despues:
            titulo = re.split(
                r"(?<=[.!?])\s+(?=(?:[A-ZÀ-Þ0-9]|arXiv\b|preprint\b|in\s+(?:proc|proceedings)\b))",
                despues, maxsplit=1, flags=re.IGNORECASE,
            )[0].strip(" .")
            if titulo.lower().startswith(("in ", "en ")):
                titulo = ""
        autores = [parte.strip(" ,") for parte in re.split(r"\s+(?:&|y)\s+", prefijo) if parte.strip(" ,")]
    else:
        campos = _extraer_campos_iniciales_primero(texto_sin_marcador)
        if campos:
            autores = campos["authors"]
            titulo = campos["title"]
            if campos["year"]:
                anio_val = campos["year"]

    return {
        "reference_id": f"ref-{ordinal:04d}",
        "physical_page": min(paginas),
        "physical_pages": sorted(set(paginas)),
        "raw_text": texto_original,
        "context_before": " ".join(contexto_anterior.split())[-300:],
        "context_after": " ".join(contexto_posterior.split())[:300],
        "boundary_confidence": "HEURISTIC",
        "title": titulo,
        "authors": autores,
        "year": anio_val,
        "doi": doi,
        "verified_against_original": False,
        "registry_match": {"status": "NOT_CHECKED"},
    }


def extraer_referencias_locales(paginas: list[tuple[int, str]]) -> dict:
    """Propone límites de referencia desde texto persistido y conserva páginas físicas."""
    seccion = _localizar_seccion(paginas)
    if seccion is None:
        return {"section_found": False, "section_start_page": None, "references": [], "warnings": ["NO_BIBLIOGRAPHY_SECTION"]}

    pagina_inicio, linea_inicio = seccion
    marcadores_inicio = sum(
        1
        for indice_pagina in range(pagina_inicio, min(pagina_inicio + 3, len(paginas)))
        for linea in paginas[indice_pagina][1].splitlines()[linea_inicio + 1 if indice_pagina == pagina_inicio else 0:]
        if _marcador_referencia(linea)
    )
    referencias_numeradas = marcadores_inicio >= 2
    entradas: list[tuple[list[str], list[int], str, str]] = []
    actual: list[str] = []
    paginas_actuales: list[int] = []
    contexto_antes_actual = paginas[pagina_inicio][1].splitlines()[linea_inicio].strip()
    ultima_linea_no_vacia = contexto_antes_actual
    detener = False

    def guardar_actual(contexto_posterior: str = "") -> None:
        nonlocal actual, paginas_actuales
        if actual:
            entradas.append((actual, paginas_actuales, contexto_antes_actual, contexto_posterior))
            actual, paginas_actuales = [], []

    for indice_pagina in range(pagina_inicio, len(paginas)):
        pagina_fisica, contenido = paginas[indice_pagina]
        lineas = contenido.splitlines()
        comienzo = linea_inicio + 1 if indice_pagina == pagina_inicio else 0
        for indice_linea in range(comienzo, len(lineas)):
            linea = lineas[indice_linea]
            limpia = linea.strip()
            if _PIE_PAGINA.match(limpia):
                continue
            if not limpia:
                continue
            if _FIN_SECCION.match(limpia):
                guardar_actual(limpia)
                detener = True
                break
            if _SUBTITULO_CATEGORIA_REFERENCIAS.match(limpia):
                guardar_actual(limpia)
                ultima_linea_no_vacia = limpia
                continue
            marcador = _marcador_referencia(linea)
            texto_actual = " ".join(" ".join(actual).split())
            tiene_fecha_actual = bool(_ANIO.search(texto_actual) or _SIN_FECHA.search(texto_actual))
            inicio_directo = bool(_INICIO_AUTOR.match(limpia))
            inicio_envuelto = False
            if (
                not inicio_directo
                and len(limpia) <= 20
                and not limpia.endswith((".", ")", "]"))
                and actual
                and not actual[-1].strip().endswith((",", "y", "&", "de", "del"))
            ):
                ventana = " ".join(part.strip() for part in lineas[indice_linea:indice_linea + 7] if part.strip())
                inicio_envuelto = bool(_INICIO_AUTOR.match(ventana))
            nueva_entrada_sin_marcador = bool(
                (inicio_directo or inicio_envuelto) and tiene_fecha_actual
            )
            if actual and (marcador if referencias_numeradas else nueva_entrada_sin_marcador):
                linea_previa = actual[-1].strip()
                guardar_actual(limpia)
                contexto_antes_actual = linea_previa
            elif not actual:
                contexto_antes_actual = ultima_linea_no_vacia
            actual.append(linea)
            paginas_actuales.append(pagina_fisica)
            ultima_linea_no_vacia = limpia
        if detener:
            break
        linea_inicio = -1
    guardar_actual()

    referencias = []
    for lineas, paginas_referencia, contexto_antes, contexto_despues in entradas:
        referencia = _normalizar_referencia(
            lineas, paginas_referencia, len(referencias) + 1,
            contexto_anterior=contexto_antes, contexto_posterior=contexto_despues,
        )
        if referencia:
            referencias.append(referencia)
        if len(referencias) >= MAX_REFERENCIAS:
            break
    return {
        "section_found": True,
        "section_start_page": paginas[pagina_inicio][0],
        "references": referencias,
        "warnings": (["REFERENCE_BOUNDARIES_HEURISTIC"] if referencias else [])
        + (["REFERENCE_LIMIT_REACHED"] if len(referencias) >= MAX_REFERENCIAS else []),
    }


def _parece_inicio_referencia(lineas: list[str]) -> bool:
    """Heurística solo para resolver una frontera física entre columnas/páginas."""
    candidato = " ".join(lineas[:8])
    anio = re.search(r"\b(?:18|19|20|21)\d{2}[a-z]?\.", candidato, re.IGNORECASE)
    return bool(anio and anio.start() <= 220)


def _pagina_es_dos_columnas(pagina) -> bool:
    """Comprueba geométricamente si una página real tiene 2 columnas antes de dividirla."""
    extractor = getattr(pagina, "extract_words", None)
    if not callable(extractor):
        return True
    palabras = extractor()
    if len(palabras) < 20:
        return True
    mitad = float(pagina.width) / 2.0
    cruzadas = sum(1 for p in palabras if float(p.get("x0", mitad)) < mitad < float(p.get("x1", mitad)))
    return (cruzadas / len(palabras)) <= 0.03


def extraer_referencias_pdfplumber(ruta_pdf: Path, paginas_candidatas: set[int]) -> dict:
    """Recupera secciones cuyo encabezado está incrustado en una página a dos columnas.

    Solo abre el PDF si Poppler encontró texto con una palabra de encabezado, pero
    no pudo aislar la línea completa. Las coordenadas de cada recorte conservan
    página y columna físicas; una separación incierta sigue siendo un candidato.
    """
    if not paginas_candidatas:
        return {"section_found": False, "section_start_page": None, "references": [], "warnings": []}
    try:
        import pdfplumber
    except ImportError:
        return {
            "section_found": False, "section_start_page": None, "references": [],
            "warnings": ["PDFPLUMBER_LAYOUT_UNAVAILABLE"],
        }

    encabezados = []
    with pdfplumber.open(ruta_pdf) as pdf:
        for pagina_fisica in sorted(paginas_candidatas):
            if not 1 <= pagina_fisica <= len(pdf.pages):
                continue
            pagina = pdf.pages[pagina_fisica - 1]
            if not _pagina_es_dos_columnas(pagina):
                continue
            mitad = pagina.width / 2
            for columna, bbox in (("left", (0, 0, mitad, pagina.height)),
                                  ("right", (mitad, 0, pagina.width, pagina.height))):
                lineas = pagina.crop(bbox).extract_text_lines(
                    x_tolerance=1, y_tolerance=3, strip=True, return_chars=False,
                )
                for indice, linea in enumerate(lineas):
                    texto = linea.get("text", "").strip()
                    if _ENCABEZADO_REFERENCIAS.match(texto):
                        encabezados.append((pagina_fisica, columna, indice))
        if not encabezados:
            return {"section_found": False, "section_start_page": None, "references": [], "warnings": []}

        pagina_inicio, columna_inicio, indice_inicio = encabezados[-1]
        columnas = ("left", "right")
        entradas: list[tuple[list[str], list[int], list[str]]] = []
        actual: list[str] = []
        paginas_actuales: list[int] = []
        columnas_actuales: list[str] = []
        detener = False

        def guardar_actual() -> None:
            nonlocal actual, paginas_actuales, columnas_actuales
            if actual:
                entradas.append((actual, paginas_actuales, columnas_actuales))
                actual, paginas_actuales, columnas_actuales = [], [], []

        def agregar_columna(pagina_fisica: int, columna: str, indice_primera: int = 0) -> None:
            nonlocal detener
            pagina = pdf.pages[pagina_fisica - 1]
            mitad = pagina.width / 2
            bbox = (0, 0, mitad, pagina.height) if columna == "left" else (mitad, 0, pagina.width, pagina.height)
            lineas = pagina.crop(bbox).extract_text_lines(
                x_tolerance=1, y_tolerance=3, strip=True, return_chars=False,
            )
            seleccion = lineas[indice_primera:]
            textos = [str(linea.get("text", "")).strip() for linea in seleccion]
            if actual and actual[-1].rstrip().endswith((".", "!", "?")) and _parece_inicio_referencia(textos):
                guardar_actual()

            alturas = [
                max(1.0, float(linea.get("bottom", 0)) - float(linea.get("top", 0)))
                for linea in seleccion if str(linea.get("text", "")).strip()
            ]
            salto_parrafo = max(5.0, statistics.median(alturas) * 0.65) if alturas else 5.0
            anterior_bottom = None
            for linea in seleccion:
                limpia = str(linea.get("text", "")).strip()
                if not limpia or _PIE_PAGINA.match(limpia):
                    continue
                if _FIN_SECCION.match(limpia):
                    guardar_actual()
                    detener = True
                    break
                top = float(linea.get("top", 0))
                bottom = float(linea.get("bottom", top + 1))
                if actual and anterior_bottom is not None and top - anterior_bottom > salto_parrafo:
                    guardar_actual()
                actual.append(limpia)
                paginas_actuales.append(pagina_fisica)
                columnas_actuales.append(columna)
                anterior_bottom = bottom

        for pagina_fisica in range(pagina_inicio, len(pdf.pages) + 1):
            if pagina_fisica == pagina_inicio:
                indice_columna_inicio = columnas.index(columna_inicio)
                secuencia = columnas[indice_columna_inicio:]
            else:
                secuencia = columnas
            for columna in secuencia:
                primera = indice_inicio + 1 if pagina_fisica == pagina_inicio and columna == columna_inicio else 0
                agregar_columna(pagina_fisica, columna, primera)
                if detener:
                    break
            if detener:
                break
        guardar_actual()

    referencias = []
    for indice_entrada, (lineas, paginas_referencia, columnas_referencia) in enumerate(entradas):
        if len(referencias) >= MAX_REFERENCIAS:
            break
        contexto_antes = " ".join(entradas[indice_entrada - 1][0]) if indice_entrada else ""
        contexto_despues = " ".join(entradas[indice_entrada + 1][0]) if indice_entrada + 1 < len(entradas) else ""
        referencia = _normalizar_referencia(
            lineas, paginas_referencia, len(referencias) + 1,
            contexto_anterior=contexto_antes, contexto_posterior=contexto_despues,
        )
        if referencia:
            referencia["physical_columns"] = list(dict.fromkeys(columnas_referencia))
            referencia["layout_origin"] = "pdfplumber_column_crop"
            referencias.append(referencia)
        if len(referencias) >= MAX_REFERENCIAS:
            break
    return {
        "section_found": True,
        "section_start_page": pagina_inicio,
        "references": referencias,
        "warnings": ["LAYOUT_BOUNDARIES_HEURISTIC", "REFERENCE_BOUNDARIES_HEURISTIC"]
        + (["REFERENCE_LIMIT_REACHED"] if len(referencias) >= MAX_REFERENCIAS else []),
    }


_AUTORES_PDFINFO_GENERICOS = {
    "user", "usuario", "admin", "administrador", "author", "autor",
    "hp", "dell", "lenovo", "asus", "acer", "pc", "windows", "microsoft",
    "unknown", "desconocido", "equipo", "default",
}


def _es_autor_pdfinfo_plausible(valor: str) -> bool:
    limpio = valor.strip()
    if not limpio or limpio.lower() in _AUTORES_PDFINFO_GENERICOS:
        return False
    return len(re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", limpio)) >= 2


def metadatos_pdf_candidatos(ruta_pdf: Path) -> dict:
    """Lee el diccionario Info del PDF; son metadatos candidatos, no portada verificada."""
    try:
        resultado = subprocess.run(
            ["pdfinfo", str(ruta_pdf)], capture_output=True, text=True, check=True, timeout=20,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return {"title": "", "authors": [], "origin": "PDF_INFO", "warnings": ["PDF_INFO_UNAVAILABLE"]}
    valores = {}
    for linea in resultado.stdout.splitlines():
        clave, separador, valor = linea.partition(":")
        if separador and clave.strip().lower() in {"title", "author"}:
            valores[clave.strip().lower()] = valor.strip()
    titulo = valores.get("title", "")
    autor = valores.get("author", "")
    candidatos_autor = [parte.strip() for parte in re.split(r"\s*;\s*|\s+\|\s+", autor) if parte.strip()]
    autores = [parte for parte in candidatos_autor if _es_autor_pdfinfo_plausible(parte)]
    advertencias = [] if titulo or autores else ["PDF_INFO_METADATA_EMPTY"]
    if candidatos_autor and len(autores) < len(candidatos_autor):
        advertencias.append("PDF_INFO_AUTHOR_DISCARDED")
    return {
        "title": titulo,
        "authors": autores,
        "origin": "PDF_INFO",
        "warnings": advertencias,
    }


def analizar_pdf_bibliografia(ruta_pdf: Path) -> dict:
    """Identifica páginas físicas, metadatos candidatos y entradas bibliográficas."""
    # Layout conserva guiones DOI partidos por línea y separaciones físicas de referencias.
    cantidad_paginas, paginas = extraer_paginas(ruta_pdf, preservar_disposicion=True)
    return analizar_paginas_bibliografia(ruta_pdf, paginas, cantidad_paginas)


def _paginas_candidatas_encabezado_embebido(paginas: list[tuple[int, str]]) -> set[int]:
    candidatas: set[int] = set()
    for pagina_fisica, texto in paginas:
        for linea in texto.splitlines():
            if _ENCABEZADO_EMBEBIDO_2COL.search(linea):
                candidatas.add(pagina_fisica)
                break
    return candidatas


def analizar_paginas_bibliografia(ruta_pdf: Path, paginas: list[tuple[int, str]], cantidad_paginas: int) -> dict:
    """Analiza únicamente páginas textuales persistidas; recurre a pdfplumber ante 2 columnas."""
    metadatos = metadatos_pdf_candidatos(ruta_pdf)
    extraccion = extraer_referencias_locales(paginas)
    if not extraccion["section_found"]:
        paginas_candidatas = _paginas_candidatas_encabezado_embebido(paginas)
        if paginas_candidatas:
            try:
                fallback = extraer_referencias_pdfplumber(ruta_pdf, paginas_candidatas)
            except OSError:
                fallback = {}
            if fallback.get("section_found"):
                extraccion = fallback
            elif "PDFPLUMBER_LAYOUT_UNAVAILABLE" in fallback.get("warnings", []):
                extraccion["warnings"] = list(extraccion.get("warnings", [])) + ["PDFPLUMBER_LAYOUT_UNAVAILABLE"]
    elif extraccion.get("section_start_page") is not None and (
        not extraccion["references"]
        or (
            len(extraccion["references"]) <= 5
            and any(len(ref.get("raw_text", "")) > 1200 for ref in extraccion["references"])
        )
    ):
        try:
            fallback = extraer_referencias_pdfplumber(ruta_pdf, {int(extraccion["section_start_page"])})
        except OSError:
            fallback = {}
        if fallback.get("section_found") and len(fallback.get("references", [])) > len(extraccion["references"]):
            extraccion = fallback
    return {
        "engine": MOTOR_BIBLIOGRAFICO,
        "engine_version": VERSION_MOTOR_BIBLIOGRAFICO,
        "physical_page_count": cantidad_paginas,
        "extracted_title": metadatos["title"],
        "extracted_authors": metadatos["authors"],
        "metadata_origin": metadatos["origin"],
        "section_found": extraccion["section_found"],
        "section_start_page": extraccion["section_start_page"],
        "references": extraccion["references"],
        "warnings": metadatos["warnings"] + extraccion["warnings"],
        "cover_metadata_verified": False,
        "references_verified": False,
    }
