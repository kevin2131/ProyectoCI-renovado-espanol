"""Generación asistida de tablas, gráficos y diagramas Mermaid desde fuentes PDF verificadas."""

import csv
import io
import json
import uuid
from typing import Any, Literal
from uuid import UUID

from django.core.files.uploadedfile import SimpleUploadedFile
from pydantic import BaseModel, ConfigDict, Field

from thesis.integraciones.llm import MensajeLLM, obtener_adaptador_llm
from thesis.models import DocumentoFuente, ExtractoFuente, SegmentoFuente
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.credenciales_llm import obtener_config_llm_usuario
from thesis.servicios.datos_investigacion import crear_conjunto_datos
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.figuras_investigacion import crear_figura
from thesis.servicios.tablas_investigacion import crear_tabla_receta


class CitaArtefactoFuente(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=64)
    page_no: int = Field(ge=1)
    evidence_quote: str = Field(min_length=3, max_length=400)


class PropuestaArtefactoFuentes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_kind: Literal["TABLE", "FIGURE", "MERMAID"]
    title: str = Field(min_length=3, max_length=180)
    summary: str = Field(min_length=3, max_length=600)
    columns: list[str] = Field(default_factory=list, max_length=15)
    rows: list[dict[str, str | float | int]] = Field(default_factory=list, max_length=100)
    chart_type: Literal["BAR", "HORIZONTAL_BAR", "LINE", "SCATTER", "HISTOGRAM", "BOXPLOT", "PIE"] | None = None
    x_column: str | None = None
    y_column: str | None = None
    diagrama_mermaid: str | None = None
    source_citations: list[CitaArtefactoFuente] = Field(default_factory=list, max_length=40)


def _recopilar_contexto_fuentes(proyecto, source_ids: list[str]) -> tuple[list[DocumentoFuente], str]:
    ids_limpios = [str(UUID(str(sid))) for sid in source_ids[:8]]
    fuentes = list(
        DocumentoFuente.objects.filter(
            project=proyecto,
            id__in=ids_limpios,
            verification_status=DocumentoFuente.Status.TEXT_CHECKED,
        ).order_by("created_at")
    )
    if not fuentes:
        raise ErrorDominio(
            "VALIDATION_ERROR",
            "Selecciona al menos una fuente verificada (TEXT_CHECKED) del proyecto",
        )
    bloques_ctx: list[str] = []
    for idx, fuente in enumerate(fuentes, start=1):
        cab = f"[FUENTE {idx}] id={fuente.id} | título={fuente.title} | autores={fuente.authors_json} | año={fuente.publication_year}"
        partes = [cab]
        segmentos = list(
            SegmentoFuente.objects.filter(source=fuente)
            .order_by("sequence_no")[:4]
        )
        for seg in segmentos:
            pag = (seg.locator_json or {}).get("physical_page", "?")
            partes.append(f"  - Tabla/Segmento p.{pag}: {seg.text[:900]}")
        extractos = list(
            ExtractoFuente.objects.filter(source=fuente)
            .order_by("page_no", "chunk_no")[:5]
        )
        for ext in extractos:
            partes.append(f"  - Extracto p.{ext.page_no}: {ext.text[:900]}")
        bloques_ctx.append("\n".join(partes))
    return fuentes, "\n\n".join(bloques_ctx)


def proponer_artefacto_desde_fuentes(
    actor: Any,
    project_id: UUID,
    *,
    source_ids: list[str],
    prompt_text: str,
    artifact_kind: str = "TABLE",
) -> dict[str, Any]:
    """Solicita al LLM una tabla, gráfico o diagrama Mermaid estrictamente anclado a fuentes PDF."""
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    if artifact_kind not in {"TABLE", "FIGURE", "MERMAID"}:
        raise ErrorDominio("VALIDATION_ERROR", "artifact_kind debe ser TABLE, FIGURE o MERMAID")
    instruccion = (prompt_text or "").strip()
    if len(instruccion) < 5 or len(instruccion) > 4000:
        raise ErrorDominio("VALIDATION_ERROR", "prompt_text debe tener entre 5 y 4000 caracteres")
    if not source_ids:
        raise ErrorDominio("VALIDATION_ERROR", "Debes seleccionar al menos una fuente PDF verificada")

    fuentes, contexto_fuentes = _recopilar_contexto_fuentes(proyecto, source_ids)

    try:
        config_usuario = obtener_config_llm_usuario(actor)
        if config_usuario is not None:
            prov_u, mod_u, clave_u, base_url_u = config_usuario
            adapter = obtener_adaptador_llm(prov_u, api_key=clave_u, model=mod_u, base_url=base_url_u)
        else:
            adapter = obtener_adaptador_llm()
    except Exception as exc:
        raise ErrorDominio("PROVIDER_UNAVAILABLE", str(exc)) from exc

    reglas_tipo = {
        "TABLE": "Devuelve `artifact_kind='TABLE'`, `columns` (3 a 7 columnas claras en español) y `rows` (una fila por hallazgo/fuente, con claves exactamente iguales a `columns`).",
        "FIGURE": "Devuelve `artifact_kind='FIGURE'`, `columns` (incluyendo una columna categórica/etiqueta y al menos una columna numérica), `rows` con datos numéricos reales extraídos de las fuentes (nunca inventes cifras; si no hay cifra en el texto, omite la fila o explica en summary), `chart_type`, `x_column` y `y_column`.",
        "MERMAID": "Devuelve `artifact_kind='MERMAID'` y `diagrama_mermaid` con sintaxis Mermaid válida (`flowchart LR`, `flowchart TD`, `sequenceDiagram` o `mindmap`, sin cercas ```mermaid).",
    }[artifact_kind]

    mensajes = [
        MensajeLLM(
            role="system",
            content=(
                "Eres un asistente metodológico de investigación en español. "
                "Extraes y estructuras tablas, datos cuantitativos para gráficos o diagramas conceptuales "
                "EXCLUSIVAMENTE a partir de las fuentes verificadas proporcionadas. "
                "Prohibido inventar cifras, autores, años o resultados ausentes en las fuentes."
            ),
        ),
        MensajeLLM(
            role="user",
            content=(
                f"PROYECTO: {proyecto.title or proyecto.name}\n"
                f"TIPO SOLICITADO: {artifact_kind}\n"
                f"INSTRUCCIÓN DEL INVESTIGADOR:\n{instruccion}\n\n"
                f"REGLA DE FORMATO:\n{reglas_tipo}\n\n"
                f"FUENTES VERIFICADAS DISPONIBLES:\n{contexto_fuentes}"
            ),
        ),
    ]
    resultado = adapter.generar_estructurado(
        messages=mensajes,
        output_schema=PropuestaArtefactoFuentes.model_json_schema(),
        model_config={"max_tokens": 4096},
        timeout=90.0,
    )
    propuesta = PropuestaArtefactoFuentes.model_validate(resultado.parsed_data)
    return {
        "proposal": propuesta.model_dump(),
        "sources_used": [
            {"source_id": str(f.id), "title": f.title, "publication_year": f.publication_year}
            for f in fuentes
        ],
        "provider": str(getattr(adapter, "provider", "") or getattr(adapter, "provider_name", "") or ""),
        "model": str(getattr(adapter, "model", "") or getattr(adapter, "model_name", "") or ""),
    }


def materializar_tabla_desde_propuesta(
    actor: Any,
    project_id: UUID,
    *,
    name: str,
    columns: list[str],
    rows: list[dict[str, Any]],
    idempotency_key: str,
    description: str = "",
    chart_spec: dict[str, Any] | None = None,
    accept_truncated_input: bool = False,
) -> dict[str, Any]:
    """Convierte una tabla revisada por el estudiante en Dataset + Receta (+ Figura PNG opcional) con SHA-256."""
    requerir_proyecto(actor, project_id, owner_only=True)
    nombre_limpio = (name or "").strip()
    if not nombre_limpio or len(nombre_limpio) > 160:
        raise ErrorDominio("VALIDATION_ERROR", "name debe tener entre 1 y 160 caracteres")
    cols = [str(c).strip() for c in (columns or []) if str(c).strip()]
    if not cols or len(cols) > 20 or len(set(cols)) != len(cols):
        raise ErrorDominio("VALIDATION_ERROR", "columns debe contener entre 1 y 20 columnas únicas")
    if not rows or len(rows) > 500:
        raise ErrorDominio("VALIDATION_ERROR", "rows debe contener entre 1 y 500 filas")

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    for fila in rows:
        if not isinstance(fila, dict):
            raise ErrorDominio("VALIDATION_ERROR", "Cada fila debe ser un objeto clave-valor")
        writer.writerow({col: fila.get(col, "") for col in cols})

    csv_bytes = buffer.getvalue().encode("utf-8")
    archivo_virtual = SimpleUploadedFile(
        "tabla_desde_fuentes.csv",
        csv_bytes,
        content_type="text/csv",
    )
    dataset_res = crear_conjunto_datos(
        actor,
        project_id,
        nombre_limpio,
        archivo_virtual,
        idempotency_key,
        description=(description or "Tabla generada desde fuentes verificadas").strip()[:500],
    )
    dataset_id = dataset_res["dataset"]["id"]
    dataset_version_no = dataset_res["version"]["version_no"]

    receta_res = crear_tabla_receta(
        actor,
        project_id,
        dataset_id,
        dataset_version_no,
        nombre_limpio,
        {"columns": cols, "filters": [], "sort": [], "limit": min(len(rows), 10000)},
        str(uuid.uuid4()),
    )
    figura_res = None
    if chart_spec and isinstance(chart_spec, dict):
        recipe_id = receta_res["recipe"]["id"]
        table_version_no = receta_res["version"]["version_no"]
        x_col = str(chart_spec.get("x_column") or chart_spec.get("x") or (cols[0] if cols else "")).strip()
        y_col = str(chart_spec.get("y_column") or chart_spec.get("y") or (cols[1] if len(cols) > 1 else "")).strip()
        chart_title = str(chart_spec.get("title") or nombre_limpio).strip()[:160]
        chart_type = str(chart_spec.get("chart_type") or "BAR").strip().upper()
        spec_normalizado = {
            "chart_type": chart_type,
            "x_column": x_col,
            "y_column": y_col,
            "title": chart_title,
            "x_label": str(chart_spec.get("x_label") or x_col).strip()[:80],
            "y_label": str(chart_spec.get("y_label") or y_col).strip()[:80],
            "alt_text": str(
                chart_spec.get("alt_text")
                or f"Gráfico {chart_type} de {y_col} por {x_col}: {chart_title}"
            ).strip()[:200],
        }
        figura_res = crear_figura(
            actor,
            project_id,
            dataset_id,
            recipe_id,
            table_version_no,
            f"{nombre_limpio} (Gráfico)"[:160],
            spec_normalizado,
            str(uuid.uuid4()),
            accept_truncated_input=accept_truncated_input,
        )

    return {
        "dataset": dataset_res,
        "table": receta_res,
        "figure": figura_res,
    }
