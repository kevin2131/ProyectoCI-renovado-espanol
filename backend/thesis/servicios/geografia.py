"""Mapeo y expansión geográfica dinámica para búsquedas de literatura local."""

from dataclasses import dataclass, field
import re
import unicodedata


@dataclass(frozen=True)
class AmbitoGeografico:
    region: str
    geographic_terms: list[str]
    local_institutions: list[str]
    match_keywords: list[str] = field(default_factory=list)


def _quitar_acentos(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    ).lower()


def _contiene_termino(text: str, term: str) -> bool:
    """Busca palabras o frases completas para evitar coincidencias como UNI/Universidad."""
    termino_normalizado = _quitar_acentos(term).strip()
    return bool(termino_normalizado and re.search(
        rf"(?<!\w){re.escape(termino_normalizado)}(?!\w)", _quitar_acentos(text)
    ))


REGIONAL_MAP: dict[str, AmbitoGeografico] = {
    "piura": AmbitoGeografico(
        region="Piura",
        geographic_terms=["Piura", "Sullana", "Paita", "Talara", "Sechura", "Chulucanas", "Morropón"],
        local_institutions=["UDEP", "UNP", "UNFS"],
        match_keywords=["piura", "sullana", "paita", "talara", "sechura", "chulucanas", "morropon", "castilla", "catacaos", "tambogrande"],
    ),
    "lambayeque": AmbitoGeografico(
        region="Lambayeque",
        geographic_terms=["Lambayeque", "Chiclayo", "Ferreñafe", "Monsefú", "Pimentel"],
        local_institutions=["UNPRG", "USAT", "USS"],
        match_keywords=["lambayeque", "chiclayo", "ferrenafe", "pimentel", "monsefu"],
    ),
    "la libertad": AmbitoGeografico(
        region="La Libertad",
        geographic_terms=["La Libertad", "Trujillo", "Chepén", "Pacasmayo", "Huamachuco", "Virú"],
        local_institutions=["UNT", "UPAO", "UCV"],
        match_keywords=["la libertad", "trujillo", "chepen", "pacasmayo", "huamachuco", "viru"],
    ),
    "arequipa": AmbitoGeografico(
        region="Arequipa",
        geographic_terms=["Arequipa", "Camaná", "Caylloma", "Islay", "Mollendo", "Cerro Colorado"],
        local_institutions=["UNSA", "UCSP", "UCSM"],
        match_keywords=["arequipa", "camana", "caylloma", "islay", "mollendo"],
    ),
    "lima": AmbitoGeografico(
        region="Lima",
        geographic_terms=["Lima", "Callao", "Huacho", "Cañete", "Huaral", "Barranca"],
        local_institutions=["PUCP", "UNMSM", "UNI", "URP", "UPC", "ULIMA"],
        match_keywords=["lima", "callao", "huacho", "canete", "huaral", "barranca"],
    ),
    "cusco": AmbitoGeografico(
        region="Cusco",
        geographic_terms=["Cusco", "Urubamba", "Sicuani", "Quillabamba", "Espinar"],
        local_institutions=["UNSAAC", "UAC"],
        match_keywords=["cusco", "cuzco", "urubamba", "sicuani", "quillabamba", "espinar"],
    ),
    "junin": AmbitoGeografico(
        region="Junín",
        geographic_terms=["Junín", "Huancayo", "Tarma", "Jauja", "Chanchamayo", "Satipo"],
        local_institutions=["UNCP", "UPLA"],
        match_keywords=["junin", "huancayo", "tarma", "jauja", "chanchamayo", "satipo"],
    ),
    "loreto": AmbitoGeografico(
        region="Loreto",
        geographic_terms=["Loreto", "Iquitos", "Yurimaguas", "Nauta"],
        local_institutions=["UNAP"],
        match_keywords=["loreto", "iquitos", "yurimaguas", "nauta"],
    ),
}


def resolver_ambito_geografico(place: str | None) -> AmbitoGeografico:
    """Resuelve la jerarquía geográfica del texto libre configurado en el proyecto."""
    original = (place or "").strip()
    if not original:
        return AmbitoGeografico(
            region="Perú",
            geographic_terms=["Perú"],
            local_institutions=[],
            match_keywords=[],
        )

    limpio = _quitar_acentos(original)
    for clave, alcance in REGIONAL_MAP.items():
        if _contiene_termino(limpio, clave) or any(_contiene_termino(limpio, termino) for termino in alcance.match_keywords):
            return alcance

# Búsqueda alternativa para localidades no indexadas de forma explícita.
    return AmbitoGeografico(
        region=original,
        geographic_terms=[original],
        local_institutions=[],
        match_keywords=[limpio],
    )
