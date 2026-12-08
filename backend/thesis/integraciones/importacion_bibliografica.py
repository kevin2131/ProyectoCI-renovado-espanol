"""Parseres deliberadamente acotados para exportaciones bibliográficas aportadas por usuarios."""

import csv
import io
import re
import unicodedata
from typing import Any

from thesis.servicios.errores import ErrorDominio


MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_RECORDS = 500
MAX_LONGITUD_CAMPO = 20_000
SUPPORTED_FORMATS = {"ris", "bib", "bibtex", "csv"}


def _limpiar(value: Any, max_length: int = MAX_LONGITUD_CAMPO) -> str:
    if value is None:
        return ""
    return " ".join(str(value).replace("\x00", "").split())[:max_length]


def _normalizar_registro(registro: dict[str, Any]) -> dict[str, Any] | None:
    titulo = _limpiar(registro.get("title"))
    if not titulo:
        return None
    autores = registro.get("authors") or []
    if isinstance(autores, str):
        autores = re.split(r"\s+and\s+|\s*;\s*", autores, flags=re.IGNORECASE)
    autores = [_limpiar(autor, 500) for autor in autores if _limpiar(autor, 500)]
    anio_original = _limpiar(registro.get("year"), 10)
    coincidencia_anio = re.search(r"\b(\d{4})\b", anio_original)
    anio = int(coincidencia_anio.group(1)) if coincidencia_anio else None
    if anio is not None and not 1000 <= anio <= 9999:
        anio = None
    doi = _limpiar(registro.get("doi"), 255)
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE).rstrip(".,; ") or None
    url = _limpiar(registro.get("url"), 2048)
    if url and not re.match(r"^https?://", url, flags=re.IGNORECASE):
        url = ""
    return {
        "title": titulo,
        "authors": autores,
        "year": anio,
        "doi": doi,
        "url": url or None,
        "abstract": _limpiar(registro.get("abstract")),
        "venue": _limpiar(registro.get("venue"), 2000),
        "record_id": _limpiar(registro.get("record_id"), 512) or None,
    }


def _dividir_ris(text: str) -> list[dict[str, Any]]:
    filas: list[dict[str, Any]] = []
    registro: dict[str, Any] = {"authors": []}
    ultima_clave: str | None = None

    def finalizar() -> None:
        nonlocal registro
        if registro:
            filas.append(registro)
        registro = {"authors": []}

    for linea in text.splitlines():
        coincidencia = re.match(r"^([A-Z0-9]{2})\s+-\s+(.*)$", linea)
        if not coincidencia:
            if linea[:1].isspace() and ultima_clave and registro.get(ultima_clave):
                old = registro[ultima_clave]
                if isinstance(old, list):
                    old[-1] = f"{old[-1]} {linea.strip()}"
                else:
                    registro[ultima_clave] = f"{old} {linea.strip()}"
            continue
        tag, valor = coincidencia.groups()
        valor = valor.strip()
        if tag == "TY" and registro.get("title"):
            finalizar()
        if tag == "ER":
            finalizar()
            ultima_clave = None
            continue
        mapping = {
            "TI": "title", "T1": "title", "CT": "title", "AU": "authors", "A1": "authors",
            "PY": "year", "Y1": "year", "DO": "doi", "UR": "url", "AB": "abstract",
            "N2": "abstract", "JO": "venue", "JF": "venue", "T2": "venue", "ID": "record_id",
            "AN": "record_id", "DB": "venue",
        }
        clave = mapping.get(tag)
        if clave:
            if clave == "authors":
                registro["authors"].append(valor)
            elif clave in ("title", "abstract", "venue") and clave in registro and valor:
                registro[clave] = f"{registro[clave]} {valor}"
            else:
                registro[clave] = valor
            ultima_clave = clave
        else:
            ultima_clave = None
    finalizar()
    return filas


def _leer_valor_entre_llaves(text: str, pos: int) -> tuple[str, int]:
    if pos >= len(text):
        return "", pos
    if text[pos] == "{":
        depth, inicio, pos = 1, pos + 1, pos + 1
        while pos < len(text) and depth:
            if text[pos] == "{":
                depth += 1
            elif text[pos] == "}":
                depth -= 1
            pos += 1
        return text[inicio:pos - 1], pos
    if text[pos] == '"':
        inicio, pos = pos + 1, pos + 1
        escaped = False
        while pos < len(text):
            char = text[pos]
            if char == '"' and not escaped:
                return text[inicio:pos], pos + 1
            escaped = char == "\\" and not escaped
            if char != "\\":
                escaped = False
            pos += 1
        return text[inicio:], pos
    inicio = pos
    while pos < len(text) and text[pos] not in ",}\n":
        pos += 1
    return text[inicio:pos].strip(), pos


def _dividir_bibtex(text: str) -> list[dict[str, Any]]:
    filas: list[dict[str, Any]] = []
    pos = 0
    while True:
        inicio = text.find("@", pos)
        if inicio < 0:
            break
        head = re.match(r"@([A-Za-z]+)\s*([{(])", text[inicio:])
        if not head:
            pos = inicio + 1
            continue
        tipo, opening = head.group(1).lower(), head.group(2)
        inicio_cuerpo = inicio + head.end()
        closing = "}" if opening == "{" else ")"
        depth, quoted, escaped, fin = 1, False, False, inicio_cuerpo
        while fin < len(text) and depth:
            char = text[fin]
            if char == '"' and not escaped:
                quoted = not quoted
            elif not quoted:
                if char == opening:
                    depth += 1
                elif char == closing:
                    depth -= 1
            escaped = char == "\\" and not escaped
            if char != "\\":
                escaped = False
            fin += 1
        pos = fin
        if tipo in {"comment", "preamble", "string"}:
            continue
        cuerpo = text[inicio_cuerpo:fin - 1]
        comma = cuerpo.find(",")
        if comma < 0:
            continue
        clave = cuerpo[:comma].strip()
        texto_campos = cuerpo[comma + 1:]
        campos: dict[str, str] = {}
        cursor_local = 0
        while cursor_local < len(texto_campos):
            while cursor_local < len(texto_campos) and texto_campos[cursor_local] in " \t\r\n,":
                cursor_local += 1
            coincidencia = re.match(r"([A-Za-z][A-Za-z0-9_-]*)\s*=\s*", texto_campos[cursor_local:])
            if not coincidencia:
                cursor_local += 1
                continue
            campo = coincidencia.group(1).lower()
            cursor_local += coincidencia.end()
            pieces = []
            valor, cursor_local = _leer_valor_entre_llaves(texto_campos, cursor_local)
            pieces.append(valor)
            while cursor_local < len(texto_campos) and texto_campos[cursor_local] == "#":
                valor, cursor_local = _leer_valor_entre_llaves(texto_campos, cursor_local + 1)
                pieces.append(valor)
            campos[campo] = "".join(pieces)
            while cursor_local < len(texto_campos) and texto_campos[cursor_local] not in ",":
                cursor_local += 1
        texto_autor = campos.get("author", "")
        plain = lambda value: re.sub(r"[{}]", "", value or "")
        filas.append({
            "title": plain(campos.get("title")),
            "authors": re.split(r"\s+and\s+", plain(texto_autor), flags=re.IGNORECASE) if texto_autor else [],
            "year": plain(campos.get("year")), "doi": plain(campos.get("doi")), "url": plain(campos.get("url")),
            "abstract": plain(campos.get("abstract")), "venue": plain(campos.get("journal") or campos.get("booktitle")),
            "record_id": clave,
        })
    return filas


def _dividir_csv(text: str) -> list[dict[str, Any]]:
    try:
        lector = csv.DictReader(io.StringIO(text))
        if not lector.fieldnames:
            raise ErrorDominio("VALIDATION_ERROR", "El CSV debe incluir una fila de encabezados")
        aliases = {
            "title": {"title", "titulo", "document title", "articletitle"},
            "authors": {"authors", "author", "autores", "autor"},
            "year": {"year", "publication year", "año", "ano", "date"},
            "doi": {"doi", "digital object identifier"},
            "url": {"url", "link", "record url", "web of science accession number url"},
            "abstract": {"abstract", "resumen"},
            "venue": {"journal", "source title", "publication name", "revista", "venue"},
            "record_id": {"record id", "accession number", "eid", "document id", "id"},
        }

        def normalizar_clave(value: str) -> str:
            value = unicodedata.normalize("NFKD", value.lower()).encode("ascii", "ignore").decode("ascii")
            return re.sub(r"[^a-z0-9]+", " ", value).strip()

        mapping = {}
        for encabezado in lector.fieldnames:
            normalizado = normalizar_clave(encabezado or "")
            for campo, nombres in aliases.items():
                if normalizado in {normalizar_clave(nombre) for nombre in nombres}:
                    mapping[encabezado] = campo
                    break
        if "title" not in mapping.values():
            raise ErrorDominio("VALIDATION_ERROR", "El CSV necesita una columna title o titulo")
        filas = []
        for original in lector:
            fila = {campo_destino: original.get(encabezado) for encabezado, campo_destino in mapping.items()}
            if fila.get("authors"):
                fila["authors"] = re.split(r"\s*;\s*|\s+and\s+", fila["authors"], flags=re.IGNORECASE)
            filas.append(fila)
        return filas
    except csv.Error as exc:
        raise ErrorDominio("VALIDATION_ERROR", "El CSV no tiene formato válido") from exc


def analizar_bibliografia(content: bytes, file_format: str) -> list[dict[str, Any]]:
    """Parsea RIS, BibTeX o CSV y retorna solo registros con título, sin certificar sus metadatos."""
    file_format = file_format.lower().lstrip(".")
    if file_format not in SUPPORTED_FORMATS:
        raise ErrorDominio("VALIDATION_ERROR", "Formato no admitido; use RIS, BibTeX o CSV")
    if not content or len(content) > MAX_IMPORT_BYTES:
        raise ErrorDominio("VALIDATION_ERROR", "El archivo debe pesar entre 1 byte y 5 MiB")
    try:
        texto = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ErrorDominio("VALIDATION_ERROR", "El archivo debe estar codificado como UTF-8") from exc
    filas_originales = _dividir_ris(texto) if file_format == "ris" else _dividir_bibtex(texto) if file_format in {"bib", "bibtex"} else _dividir_csv(texto)
    if len(filas_originales) > MAX_IMPORT_RECORDS:
        raise ErrorDominio("VALIDATION_ERROR", f"El archivo supera el máximo de {MAX_IMPORT_RECORDS} registros")
    return [fila for datos_crudos in filas_originales if (fila := _normalizar_registro(datos_crudos))]
