"""Las citas literales sin identidad de fuente no deben convertirse en referencias."""

import pytest
from docx import Document

from thesis.servicios.exportaciones import (
    _agregar_contenido_arbol_con_apa,
    _agregar_contenido_arbol_con_ieee,
)


@pytest.mark.parametrize("renderizar", [_agregar_contenido_arbol_con_apa, _agregar_contenido_arbol_con_ieee])
def test_listas_preservan_citas_textuales_sin_inventar_fuentes(renderizar):
    arbol = {"blocks": [
        {"type": "bullet_list", "id": "lista", "items": ["A [1, p. 11] y [3]."]},
        {"type": "ordered_list", "id": "ordenada", "items": ["B [1–2] y [sin resolver]."]},
    ]}
    documento = Document()
    renderizar(documento, arbol, {"marks": [], "references": []})
    assert [p.text for p in documento.paragraphs] == [
        "A [1, p. 11] y [3].", "B [1–2] y [sin resolver].",
    ]
