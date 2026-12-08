"""Extracción y saneamiento determinista de citas [N, p. X] en propuestas IA."""

from __future__ import annotations

import copy
import re
from typing import Any
from uuid import NAMESPACE_URL, uuid5


_CORCHETE_RE = re.compile(r"\[([^\[\]\n]{1,120})\]")
_SOLO_NUMEROS_COMA_RE = re.compile(r"^\d+(?:\s*,\s*\d+)+$")
_SEGMENTO_CITA_RE = re.compile(
    r"^(\d+)(?:\s*,\s*((?:pp?\.|págs?\.|sec\.|secc\.|cap\.|fig\.|tabla)\s*[^\];]+))?$",
    re.IGNORECASE,
)


def _limpiar_localizador(raw: str | None) -> str:
    if not raw:
        return ""
    limpio = " ".join(str(raw).split()).strip(" ,;")
    return limpio[:200]


def _parsear_grupo_corchetes(contenido: str, num_fuentes: int) -> list[tuple[int, str]] | None:
    """Interpreta grupos válidos [1], [1, p. 16], [1, 2], [1, p. 16; 2, p. 38]."""
    texto = " ".join(contenido.split()).strip()
    if not texto or num_fuentes <= 0:
        return None

    if _SOLO_NUMEROS_COMA_RE.match(texto):
        pares_numeros: list[tuple[int, str]] = []
        for token in texto.split(","):
            idx = int(token.strip())
            if not (1 <= idx <= num_fuentes):
                return None
            pares_numeros.append((idx, ""))
        return pares_numeros

    pares: list[tuple[int, str]] = []
    for segmento in [s.strip() for s in texto.split(";") if s.strip()]:
        coinc = _SEGMENTO_CITA_RE.match(segmento)
        if not coinc:
            return None
        idx = int(coinc.group(1))
        if not (1 <= idx <= num_fuentes):
            return None
        loc = _limpiar_localizador(coinc.group(2))
        pares.append((idx, loc))
    return pares or None


def _extraer_citas_de_parrafo(
    texto: str,
    block_id: str,
    fuentes_ordenadas: list[Any],
    seed_key: str,
) -> tuple[str, list[dict[str, Any]]]:
    num_fuentes = len(fuentes_ordenadas)
    if not texto or num_fuentes == 0 or "[" not in texto:
        return texto, []

    coincidencias: list[tuple[int, int, list[tuple[int, str]]]] = []
    for match in _CORCHETE_RE.finditer(texto):
        pares = _parsear_grupo_corchetes(match.group(1), num_fuentes)
        if pares:
            coincidencias.append((match.start(), match.end(), pares))

    if not coincidencias:
        return texto, []

    partes: list[str] = []
    marcas: list[dict[str, Any]] = []
    cursor = 0

    for idx_grupo, (start, end, pares) in enumerate(coincidencias):
        antes = texto[cursor:start]
        despues_char = texto[end:end + 1]

        # Suprime un espacio previo cuando la cita precede puntuación, cierre o espacio doble.
        if antes.endswith(" ") and (despues_char in ".,;:)?!\n" or despues_char == "" or despues_char == " "):
            antes = antes[:-1]
        partes.append(antes)

        pos = sum(len(p) for p in partes)

        fuentes_dedup: list[dict[str, str]] = []
        por_id: dict[str, dict[str, str]] = {}
        for num_fuente, locator in pares:
            src_id = str(fuentes_ordenadas[num_fuente - 1].id)
            if src_id not in por_id:
                item = {"source_id": src_id, "locator": locator}
                por_id[src_id] = item
                fuentes_dedup.append(item)
            elif locator:
                existente = por_id[src_id]["locator"]
                if not existente:
                    por_id[src_id]["locator"] = locator
                elif locator not in existente:
                    combinado = f"{existente}; {locator}"
                    por_id[src_id]["locator"] = combinado[:200]

        if fuentes_dedup:
            group_id = str(uuid5(NAMESPACE_URL, f"tesismcp:ai-cite:{seed_key}:{block_id}:{idx_grupo}"))
            marcas.append({
                "group_id": group_id,
                "block_id": block_id,
                "position": pos,
                "sources": fuentes_dedup,
            })

        cursor = end

    partes.append(texto[cursor:])
    texto_limpio = "".join(partes)

    # Si al quitar todas las citas el párrafo quedara vacío, preserva el texto original.
    if not texto_limpio.strip():
        return texto, []

    return texto_limpio, marcas


def extraer_citas_estructuradas_arbol(
    content_tree: dict[str, Any],
    fuentes_ordenadas: list[Any],
    seed_key: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Convierte citas textuales [N, p. X] de párrafos en ChapterCitationOccurrence."""
    arbol = copy.deepcopy(content_tree)
    bloques = arbol.get("blocks") or []
    citas: list[dict[str, Any]] = []
    if not fuentes_ordenadas:
        return arbol, citas

    for bloque in bloques:
        if bloque.get("type") != "paragraph":
            continue
        texto_original = str(bloque.get("text") or "")
        texto_limpio, marcas_bloque = _extraer_citas_de_parrafo(
            texto_original,
            str(bloque["id"]),
            fuentes_ordenadas,
            seed_key,
        )
        bloque["text"] = texto_limpio
        citas.extend(marcas_bloque)

    return arbol, citas


def sanear_citas_para_guardar(
    citas_listadas: list[dict[str, Any]] | None,
    valid_block_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Reduce marcas listadas de una revisión al esquema exacto esperado por normalizar_cita_marcas."""
    salida: list[dict[str, Any]] = []
    for marca in citas_listadas or []:
        bid = str(marca.get("block_id") or "")
        if valid_block_ids is not None and bid not in valid_block_ids:
            continue
        fuentes = [
            {"source_id": str(s["source_id"]), "locator": str(s.get("locator") or "")[:200]}
            for s in (marca.get("sources") or [])
            if s.get("source_id")
        ]
        if not fuentes:
            continue
        salida.append({
            "group_id": str(marca["group_id"]),
            "block_id": bid,
            "position": int(marca["position"]),
            "sources": fuentes,
        })
    return salida
