"""Descarga controlada y extracción física de páginas de PDF públicos."""

import hashlib
import ipaddress
import os
import re
import socket
import subprocess
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from thesis.servicios.errores import ErrorDominio

MIB = 1024 * 1024
MAX_PDF_BYTES = int(os.getenv("TESISMCP_MAX_PDF_BYTES", str(100 * MIB)))
MAX_PAGINAS_PDF = int(os.getenv("TESISMCP_MAX_PDF_PAGES", "1000"))
TIEMPO_LIMITE_TEXTO_PDF_SEGUNDOS = int(os.getenv("TESISMCP_PDF_TEXT_TIMEOUT_SECONDS", "180"))
if MAX_PDF_BYTES <= 0 or MAX_PAGINAS_PDF <= 0 or TIEMPO_LIMITE_TEXTO_PDF_SEGUNDOS <= 0:
    raise RuntimeError("Los límites TESISMCP_MAX_PDF_BYTES, TESISMCP_MAX_PDF_PAGES y TESISMCP_PDF_TEXT_TIMEOUT_SECONDS deben ser positivos")


def _https_publica(url: str) -> None:
    analizado = urlparse(url)
    if analizado.scheme != "https" or not analizado.hostname or analizado.username or analizado.password or analizado.port not in (None, 443):
        raise ErrorDominio("PDF_UNAVAILABLE", "El enlace PDF debe ser HTTPS público")
    try:
        direcciones = socket.getaddrinfo(analizado.hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ErrorDominio("PDF_UNAVAILABLE", "No se pudo resolver el servidor del PDF") from exc
    if not direcciones or any(not ipaddress.ip_address(elemento[4][0]).is_global for elemento in direcciones):
        raise ErrorDominio("PDF_UNAVAILABLE", "El enlace PDF no apunta a una dirección pública")


class RedireccionesPublicas(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        _https_publica(newurl)
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def descargar_pdf(url: str, destino: Path) -> str:
    """Devuelve SHA-256; no conserva un archivo parcial ante un fallo."""
    _https_publica(url)
    cliente_descarga = build_opener(ProxyHandler({}), RedireccionesPublicas())
    resumen_hash = hashlib.sha256()
    tamano = 0
    try:
        with cliente_descarga.open(Request(url, headers={"User-Agent": "TesisMCP/0.1", "Accept": "application/pdf"}), timeout=20) as respuesta:
            tipo_contenido = respuesta.headers.get_content_type()
            if tipo_contenido not in {"application/pdf", "application/octet-stream"}:
                raise ErrorDominio("PDF_UNAVAILABLE", "El enlace no devolvió un PDF")
            with destino.open("wb") as salida:
                while fragmento := respuesta.read(65536):
                    tamano += len(fragmento)
                    if tamano > MAX_PDF_BYTES:
                        raise ErrorDominio("PDF_UNAVAILABLE", "El PDF supera el límite local de descarga configurado")
                    salida.write(fragmento)
                    resumen_hash.update(fragmento)
        with destino.open("rb") as archivo_descargado:
            encabezado = archivo_descargado.read(5)
        if tamano == 0 or encabezado != b"%PDF-":
            raise ErrorDominio("PDF_UNAVAILABLE", "El archivo recibido no tiene cabecera PDF")
        return resumen_hash.hexdigest()
    except ErrorDominio:
        destino.unlink(missing_ok=True)
        raise
    except (OSError, TimeoutError, ValueError, HTTPError, URLError) as exc:
        destino.unlink(missing_ok=True)
        raise ErrorDominio("PDF_UNAVAILABLE", "No se pudo descargar el PDF") from exc


def _dividir_paginas_fisicas(texto: str, cantidad_paginas: int) -> list[str]:
    paginas = texto.split("\f")
    while len(paginas) > cantidad_paginas and not paginas[-1].strip():
        paginas.pop()
    if len(paginas) != cantidad_paginas:
        raise ErrorDominio("PDF_UNREADABLE", "Poppler no conservó los límites de página física")
    return [pagina.strip() for pagina in paginas]


def extraer_paginas(
    ruta: Path,
    *,
    paginas_orden_original: set[int] | frozenset[int] | None = None,
    preservar_disposicion: bool = False,
) -> tuple[int, list[tuple[int, str]]]:
    """Extrae el documento en una o dos pasadas y devuelve texto por página física.

    `-raw` solo es una heurística opcional por página OCR; no detecta tablas ni
    garantiza el orden visual. Los PDF digitales usan el orden de lectura normal
    de Poppler salvo que se solicite explícitamente preservar disposición con `-layout`.
    """
    try:
        informacion_pdf = subprocess.run(["pdfinfo", str(ruta)], capture_output=True, text=True, check=True, timeout=20)
        coincidencia = re.search(r"^Pages:\s+(\d+)\s*$", informacion_pdf.stdout, re.MULTILINE)
        if not coincidencia:
            raise ErrorDominio("PDF_UNREADABLE", "pdfinfo no informó el número físico de páginas")
        cantidad = int(coincidencia.group(1))
        if not 1 <= cantidad <= MAX_PAGINAS_PDF:
            raise ErrorDominio("PDF_UNREADABLE", "El número de páginas excede el límite local")
        paginas_originales = set(paginas_orden_original or ())
        if any(not isinstance(numero_pagina, int) or numero_pagina < 1 or numero_pagina > cantidad for numero_pagina in paginas_originales):
            raise ErrorDominio("PDF_UNREADABLE", "Se solicitó un orden de extracción para una página inexistente")

        def extraer_texto(orden_flujo: bool, con_disposicion: bool = False) -> list[str]:
            comando = ["pdftotext"]
            if con_disposicion and not orden_flujo:
                comando.append("-layout")
            if orden_flujo:
                comando.append("-raw")
            comando.extend(["-enc", "UTF-8", str(ruta), "-"])
            resultado = subprocess.run(
                comando, capture_output=True, text=True, check=True,
                timeout=TIEMPO_LIMITE_TEXTO_PDF_SEGUNDOS,
            )
            return _dividir_paginas_fisicas(resultado.stdout, cantidad)

        paginas_predeterminadas = extraer_texto(orden_flujo=False, con_disposicion=preservar_disposicion)
        if paginas_originales:
            paginas_texto_original = extraer_texto(orden_flujo=True)
            textos_paginas = [paginas_texto_original[indice - 1] if indice in paginas_originales else texto
                          for indice, texto in enumerate(paginas_predeterminadas, start=1)]
        else:
            textos_paginas = paginas_predeterminadas
        return cantidad, [(numero_pagina, texto) for numero_pagina, texto in enumerate(textos_paginas, start=1) if texto]
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired, UnicodeError) as exc:
        raise ErrorDominio("PDF_UNREADABLE", "No se pudo extraer el texto físico del PDF") from exc


def inspeccionar_paginas_escaneadas_y_blancas(
    ruta: Path,
    paginas_con_texto: dict[int, str],
    total_paginas: int,
) -> dict[str, list[int]]:
    """Distingue páginas escaneadas con texto mínimo (p. ej. pie 'ii') de páginas realmente en blanco."""
    candidatas = [
        pagina
        for pagina in range(1, total_paginas + 1)
        if len("".join((paginas_con_texto.get(pagina) or "").split())) <= 30
    ]
    if not candidatas:
        return {"blank_pages": [], "scanned_pages_with_minimal_text": []}
    try:
        import pdfplumber
    except ImportError:
        return {"blank_pages": [], "scanned_pages_with_minimal_text": []}

    paginas_en_blanco: list[int] = []
    paginas_escaneadas_minimo: list[int] = []
    try:
        with pdfplumber.open(ruta) as pdf:
            for pagina in candidatas:
                if not 1 <= pagina <= len(pdf.pages):
                    continue
                pg = pdf.pages[pagina - 1]
                area_pagina = float(pg.width or 0) * float(pg.height or 0)
                imagenes = pg.images or []
                ratio_max = (
                    max(((float(im.get("width", 0)) * float(im.get("height", 0))) / area_pagina for im in imagenes), default=0.0)
                    if area_pagina > 0
                    else 0.0
                )
                texto_compacto = "".join((paginas_con_texto.get(pagina) or "").split())
                if ratio_max >= 0.45:
                    if texto_compacto:
                        paginas_escaneadas_minimo.append(pagina)
                elif not texto_compacto and len(imagenes) == 0:
                    paginas_en_blanco.append(pagina)
    except Exception:
        return {"blank_pages": [], "scanned_pages_with_minimal_text": []}

    return {
        "blank_pages": sorted(paginas_en_blanco),
        "scanned_pages_with_minimal_text": sorted(paginas_escaneadas_minimo),
    }


def _limpiar_celda_tabla(valor: object) -> str:
    if valor is None:
        return ""
    return " ".join(str(valor).split()).strip()


def _tabla_pdfplumber_a_markdown(headers: list[str], rows: list[list[str]]) -> str:
    columnas = len(headers)
    if columnas == 0:
        return ""
    esc = lambda c: c.replace("|", "\\|").strip()
    encabezado = "| " + " | ".join(esc(c) for c in headers) + " |"
    separador = "| " + " | ".join("---" for _ in headers) + " |"
    cuerpo = ["| " + " | ".join(esc(c) for c in fila) + " |" for fila in rows]
    return "\n".join([encabezado, separador, *cuerpo])


def extraer_tablas_livianas_pdfplumber(
    ruta: Path,
    *,
    paginas_excluidas: set[int] | None = None,
    max_tablas: int = 80,
) -> list[dict]:
    """Detecta tablas con bordes explícitos mediante pdfplumber sin cargar modelos pesados."""
    if max_tablas <= 0:
        return []
    try:
        import importlib.metadata
        import pdfplumber
    except ImportError:
        return []

    try:
        version_plumber = importlib.metadata.version("pdfplumber")
    except Exception:
        version_plumber = "unknown"

    excluidas = set(paginas_excluidas or ())
    segmentos: list[dict] = []
    try:
        with pdfplumber.open(ruta) as pdf:
            for page_no, pg in enumerate(pdf.pages, start=1):
                if len(segmentos) >= max_tablas:
                    break
                if page_no in excluidas:
                    continue
                if len(pg.lines or ()) + len(pg.rects or ()) < 6:
                    continue
                tablas = pg.extract_tables() or []
                idx_pagina = 0
                for tabla_raw in tablas:
                    if len(segmentos) >= max_tablas:
                        break
                    if not isinstance(tabla_raw, list) or len(tabla_raw) < 2:
                        continue
                    filas_limpias = [
                        [_limpiar_celda_tabla(celda) for celda in fila]
                        for fila in tabla_raw
                        if isinstance(fila, list)
                    ]
                    if len(filas_limpias) < 2:
                        continue
                    max_cols = max((len(f) for f in filas_limpias), default=0)
                    if max_cols < 2:
                        continue
                    normalizadas = [f + [""] * (max_cols - len(f)) for f in filas_limpias]
                    # Podar columnas 100% vacías y filas vacías para evitar tablas rotas/fragmentadas.
                    columnas_activas = [c for c in range(max_cols) if any(f[c] for f in normalizadas)]
                    if len(columnas_activas) < 2:
                        continue
                    podadas = [
                        [f[c] for c in columnas_activas]
                        for f in normalizadas
                        if any(f[c] for c in columnas_activas)
                    ]
                    if len(podadas) < 2:
                        continue
                    total_celdas = len(podadas) * len(columnas_activas)
                    celdas_no_vacias = sum(1 for f in podadas for c in f if c)
                    if total_celdas <= 0 or (celdas_no_vacias / total_celdas) < 0.40:
                        continue
                    cabecera_completa = all(bool(c) for c in podadas[0])
                    headers = [c or f"Columna {i + 1}" for i, c in enumerate(podadas[0])]
                    rows = [f for f in podadas[1:] if any(f)]
                    if not rows:
                        continue
                    idx_pagina += 1
                    texto_md = _tabla_pdfplumber_a_markdown(headers, rows)
                    segmentos.append({
                        "sequence_no": len(segmentos) + 1,
                        "kind": "TABLE",
                        "locator_json": {"physical_page": page_no, "table_index": idx_pagina},
                        "text": texto_md,
                        "text_sha256": hashlib.sha256(texto_md.encode("utf-8")).hexdigest(),
                        "extraction_method": "PDFPLUMBER",
                        "extraction_version": version_plumber,
                        "metadata_json": {
                            "caption": "",
                            "columns": headers,
                            "rows": rows,
                            "column_headers_detected": cabecera_completa,
                            "cell_structure": [],
                            "indexed_in_excerpt": False,
                            "requires_visual_review": True,
                            "semantic_support_verified": False,
                        },
                    })
    except Exception:
        return segmentos
    return segmentos
