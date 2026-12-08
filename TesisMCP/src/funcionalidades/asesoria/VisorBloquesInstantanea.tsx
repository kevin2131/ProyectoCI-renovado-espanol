import { Fragment, type RefObject } from "react"
import type { DetalleInstantaneaCapituloAPI } from "../../api/tipos"
import { formatearAutoresApaInline } from "../../aplicacion/editor/fuentesCita"
import type { BloqueAnclable } from "./anclajeBloque"

type FuenteCitaInstantanea = {
  source_id?: string
  locator?: string
  reference?: {
    title?: string
    authors?: string[]
    publication_year?: number | null
  }
}

type CitaInstantanea = {
  block_id?: string
  position?: number
  sources?: FuenteCitaInstantanea[]
}

function formatearGrupoCitaApa(cita: CitaInstantanea): string {
  const fuentes = Array.isArray(cita.sources) ? cita.sources : []
  const partes = fuentes
    .map((src) => {
      const ref = src.reference ?? {}
      const autores = Array.isArray(ref.authors) ? ref.authors.map((a) => String(a ?? "").trim()).filter(Boolean) : []
      const etiquetaAutor = formatearAutoresApaInline(autores, ref.title?.trim() || src.source_id || "Fuente")
      const anio = typeof ref.publication_year === "number" && ref.publication_year > 0 ? ref.publication_year : "s. f."
      const loc = typeof src.locator === "string" ? src.locator.trim() : ""
      return loc ? `${etiquetaAutor}, ${anio}, ${loc}` : `${etiquetaAutor}, ${anio}`
    })
    .filter(Boolean)
  return partes.length > 0 ? `(${partes.join("; ")})` : ""
}

const _ESTILO_MARCADOR_OCULTO = { fontSize: 0, color: "transparent" } as const

function renderizarTextoInlineConOffsets(texto: string) {
  const segmentos = texto.split(/(\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g)
  return segmentos.map((seg, idx) => {
    if (seg.startsWith("**") && seg.endsWith("**") && seg.length > 4) {
      return (
        <Fragment key={idx}>
          <span style={_ESTILO_MARCADOR_OCULTO}>**</span>
          <strong>{seg.slice(2, -2)}</strong>
          <span style={_ESTILO_MARCADOR_OCULTO}>**</span>
        </Fragment>
      )
    }
    if (seg.startsWith("*") && seg.endsWith("*") && seg.length > 2) {
      return (
        <Fragment key={idx}>
          <span style={_ESTILO_MARCADOR_OCULTO}>*</span>
          <em>{seg.slice(1, -1)}</em>
          <span style={_ESTILO_MARCADOR_OCULTO}>*</span>
        </Fragment>
      )
    }
    return <Fragment key={idx}>{seg}</Fragment>
  })
}

export function VisorBloquesInstantanea({
  detalle,
  bloques,
  seleccionable,
  refContenedor,
  onMouseUp,
  onKeyUp,
}: {
  detalle: DetalleInstantaneaCapituloAPI
  bloques: BloqueAnclable[]
  seleccionable: boolean
  refContenedor?: RefObject<HTMLDivElement | null>
  onMouseUp?: () => void
  onKeyUp?: () => void
}) {
  const citasPorBloque = new Map<string, CitaInstantanea[]>()
  for (const raw of Array.isArray(detalle.citations) ? detalle.citations : []) {
    const cita = raw as CitaInstantanea
    if (typeof cita.block_id !== "string" || !cita.block_id) continue
    const lista = citasPorBloque.get(cita.block_id) ?? []
    lista.push(cita)
    citasPorBloque.set(cita.block_id, lista)
  }
  for (const lista of citasPorBloque.values()) {
    lista.sort((a, b) => (Number(a.position) || 0) - (Number(b.position) || 0))
  }

  return (
    <div
      ref={refContenedor}
      onMouseUp={seleccionable ? onMouseUp : undefined}
      onKeyUp={seleccionable ? onKeyUp : undefined}
      className="visor-bloques-instantanea"
      style={{ font: "14px/1.8 'Source Serif 4', Georgia, serif", color: "var(--tinta)" }}
    >
      {bloques.map((bloque) => {
        if (bloque.type === "heading" && typeof bloque.text === "string") {
          const nivel = Math.min(4, Math.max(1, Number(bloque.level) || 1))
          const estiloHeading = {
            margin: "18px 0 8px",
            color: "var(--azul-marino)",
            fontSize: nivel === 1 ? "18px" : nivel === 2 ? "16px" : "14.5px",
            fontWeight: 700,
          }
          const contenido = (
            <span data-anchor-block-id={bloque.id} data-anchor-segment="0">
              {bloque.text}
            </span>
          )
          if (nivel === 1) return <h2 key={bloque.id} style={estiloHeading}>{contenido}</h2>
          if (nivel === 2) return <h3 key={bloque.id} style={estiloHeading}>{contenido}</h3>
          return <h4 key={bloque.id} style={estiloHeading}>{contenido}</h4>
        }

        if (bloque.type === "paragraph" && typeof bloque.text === "string") {
          const citas = citasPorBloque.get(bloque.id) ?? []
          return (
            <p key={bloque.id} style={{ margin: "0 0 12px" }}>
              <span data-anchor-block-id={bloque.id} data-anchor-segment="0">
                {renderizarTextoInlineConOffsets(bloque.text)}
              </span>
              {citas.map((cita, idx) => {
                const etiqueta = formatearGrupoCitaApa(cita)
                if (!etiqueta) return null
                return (
                  <span
                    key={`${bloque.id}-cita-${idx}`}
                    className="cita-inline-apa"
                    style={{ userSelect: "none", marginLeft: "5px" }}
                    title="Cita anclada en la instantánea"
                  >
                    {etiqueta}
                  </span>
                )
              })}
            </p>
          )
        }

        if (bloque.type === "blockquote" && typeof bloque.text === "string") {
          return (
            <blockquote
              key={bloque.id}
              style={{
                margin: "12px 0",
                padding: "8px 14px",
                borderLeft: "3px solid var(--azul)",
                background: "var(--ed-surface-subtle)",
                color: "var(--ed-text)",
              }}
            >
              <span data-anchor-block-id={bloque.id} data-anchor-segment="0" style={{ whiteSpace: "pre-wrap" }}>
                {renderizarTextoInlineConOffsets(bloque.text)}
              </span>
            </blockquote>
          )
        }

        if (bloque.type === "code_block" && typeof bloque.text === "string") {
          return (
            <pre
              key={bloque.id}
              style={{
                margin: "12px 0",
                padding: "10px 12px",
                background: "var(--ed-surface-subtle)",
                borderRadius: "6px",
                overflowX: "auto",
                fontSize: "12.5px",
              }}
            >
              <code>
                <span data-anchor-block-id={bloque.id} data-anchor-segment="0">
                  {bloque.text}
                </span>
              </code>
            </pre>
          )
        }

        if ((bloque.type === "bullet_list" || bloque.type === "ordered_list") && Array.isArray(bloque.items)) {
          const items = bloque.items.map((el, idx) => (
            <li key={`${bloque.id}-item-${idx}`} style={{ marginBottom: "4px" }}>
              <span data-anchor-block-id={bloque.id} data-anchor-segment={String(idx)}>
                {renderizarTextoInlineConOffsets(String(el))}
              </span>
            </li>
          ))
          return bloque.type === "bullet_list" ? (
            <ul key={bloque.id} style={{ margin: "0 0 12px", paddingLeft: "22px" }}>{items}</ul>
          ) : (
            <ol key={bloque.id} style={{ margin: "0 0 12px", paddingLeft: "22px" }}>{items}</ol>
          )
        }

        if ((bloque.type === "data_table" || bloque.type === "figure") && typeof bloque.caption === "string") {
          return (
            <figure
              key={bloque.id}
              style={{
                margin: "12px 0",
                padding: "8px 12px",
                border: "1px solid var(--linea)",
                borderRadius: "6px",
                background: "var(--ed-surface-subtle)",
              }}
            >
              <figcaption style={{ fontSize: "13px" }}>
                <strong style={{ userSelect: "none" }}>
                  {bloque.type === "data_table" ? "Tabla: " : "Figura: "}
                </strong>
                <span data-anchor-block-id={bloque.id} data-anchor-segment="0">
                  {bloque.caption}
                </span>
              </figcaption>
            </figure>
          )
        }

        return null
      })}
    </div>
  )
}
