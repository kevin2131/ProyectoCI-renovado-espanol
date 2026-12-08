"""Cliente local de GROBID; el TEI resultante es extracción automática."""

import os
from urllib.parse import urlparse

import requests
from defusedxml import ElementTree as ET

from thesis.servicios.errores import ErrorDominio


TEI = "{http://www.tei-c.org/ns/1.0}"
MAX_TEI_BYTES = 20 * 1024 * 1024


def _url_base() -> str:
    url = os.getenv("TESISMCP_GROBID_URL", "http://127.0.0.1:8071").rstrip("/")
    analizado = urlparse(url)
    if analizado.scheme != "http" or analizado.hostname not in {"127.0.0.1", "localhost", "grobid"} or analizado.username or analizado.password or analizado.query or analizado.fragment or analizado.path:
        raise ErrorDominio("GROBID_UNAVAILABLE", "GROBID debe configurarse como servicio HTTP local")
    return url


def procesar_texto_completo(pdf_path) -> bytes:
    try:
        with open(pdf_path, "rb") as pdf:
            with requests.post(
                f"{_url_base()}/api/processFulltextDocument",
                files={"input": ("source.pdf", pdf, "application/pdf")},
                data={"consolidateHeader": "0", "consolidateCitations": "0"},
                headers={"Accept": "application/xml"}, timeout=(5, 120), stream=True,
            ) as respuesta:
                respuesta.raise_for_status()
                chunks, tamano = [], 0
                for fragmento in respuesta.iter_content(65536):
                    tamano += len(fragmento)
                    if tamano > MAX_TEI_BYTES:
                        raise ErrorDominio("GROBID_FAILED", "El TEI de GROBID excede el límite local")
                    chunks.append(fragmento)
                resultado = b"".join(chunks)
                if not resultado:
                    raise ErrorDominio("GROBID_FAILED", "GROBID devolvió una respuesta vacía")
                return resultado
    except (requests.RequestException, OSError) as exc:
        raise ErrorDominio("GROBID_UNAVAILABLE", "No se pudo procesar el PDF con GROBID local") from exc


def _texto(element) -> str:
    return " ".join(" ".join(element.itertext()).split()) if element is not None else ""


def _autores(parent) -> list[str]:
    nombres = []
    for autor in parent.findall(TEI + "author"):
        person = autor.find(TEI + "persName")
        nombres.append(_texto(person if person is not None else autor))
    return [nombre for nombre in nombres if nombre]


def analizar_tei(content: bytes) -> dict:
    try:
        raiz = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ErrorDominio("GROBID_FAILED", "GROBID no devolvió TEI XML válido") from exc
    if raiz.tag != TEI + "TEI":
        raise ErrorDominio("GROBID_FAILED", "GROBID no devolvió un documento TEI")
    encabezado = raiz.find(f"{TEI}teiHeader/{TEI}fileDesc/{TEI}titleStmt")
    encabezado_analitico = raiz.find(f"{TEI}teiHeader/{TEI}fileDesc/{TEI}sourceDesc/{TEI}biblStruct/{TEI}analytic")
    titulo = _texto(encabezado.find(TEI + "title")) if encabezado is not None else ""
    if not titulo and encabezado_analitico is not None:
        titulo = _texto(encabezado_analitico.find(TEI + "title"))
    autores = _autores(encabezado_analitico) if encabezado_analitico is not None else []
    if not autores and encabezado is not None:
        autores = _autores(encabezado)
    referencias = []
    for elemento in raiz.findall(f".//{TEI}listBibl/{TEI}biblStruct")[:500]:
        analytic = elemento.find(TEI + "analytic")
        monogr = elemento.find(TEI + "monogr")
        fuente = analytic if analytic is not None else monogr
        titulo_referencia = _texto(fuente.find(TEI + "title")) if fuente is not None else ""
        if not titulo_referencia and monogr is not None:
            titulo_referencia = _texto(monogr.find(TEI + "title"))
        autores_referencia = _autores(fuente) if fuente is not None else []
        doi = next((_texto(node) for node in elemento.findall(f".//{TEI}idno") if node.get("type", "").lower() == "doi"), None)
        referencias.append({
            "tei_id": elemento.get("{http://www.w3.org/XML/1998/namespace}id"),
            "title": titulo_referencia, "authors": autores_referencia, "doi": doi,
            "raw_text": _texto(elemento)[:2000], "verified_against_original": False,
        })
    return {"title": titulo, "authors": autores, "references": referencias}
