import { useRef, type ReactNode } from "react"
import type { BloqueCapitulo, DocumentoFuente } from "../../api/tipos"
import type { EstiloExportacion } from "../../api/exportaciones"
import { esArtefacto } from "./etiquetas"
import type { CitaParaGuardar } from "./tipos"

function formatearEtiquetaCita(
  cita: CitaParaGuardar,
  fuentes: DocumentoFuente[] | null | undefined,
  estilo: EstiloExportacion,
  indiceGlobal: number,
): string {
  if (estilo === "IEEE") return `[${indiceGlobal}]`
  const etiquetas = cita.sources.map((s) => {
    const f = (fuentes ?? []).find((item) => item.source_id === s.source_id)
    if (!f) return s.source_id.slice(0, 8)
    const autores = f.authors && f.authors.length > 0
      ? f.authors.map((a) => a.trim().split(/\s+/).slice(-1)[0]).join(" & ")
      : f.display_label
    const anio = f.publication_year ?? "s. f."
    return `${autores}, ${anio}`
  })
  return `(${etiquetas.join("; ")})`
}

function renderizarFragmentosInline(texto: string): ReactNode[] {
  const tokens = texto.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g)
  return tokens.map((tok, i) => {
    if (tok.startsWith("**") && tok.endsWith("**") && tok.length > 4) {
      return <strong key={i}>{tok.slice(2, -2)}</strong>
    }
    if (tok.startsWith("*") && tok.endsWith("*") && tok.length > 2) {
      return <em key={i}>{tok.slice(1, -1)}</em>
    }
    if (tok.startsWith("`") && tok.endsWith("`") && tok.length > 2) {
      return <code key={i}>{tok.slice(1, -1)}</code>
    }
    return tok
  })
}

function renderizarTextoConCitas(
  texto: string,
  citas: CitaParaGuardar[],
  fuentes: DocumentoFuente[] | null | undefined,
  estilo: EstiloExportacion,
): ReactNode {
  if (citas.length === 0) return renderizarFragmentosInline(texto)
  const ordenadas = [...citas].sort((a, b) => a.position - b.position)
  const partes: ReactNode[] = []
  let cursor = 0
  ordenadas.forEach((cita, idx) => {
    const pos = Math.max(cursor, Math.min(cita.position, texto.length))
    if (pos > cursor) {
      partes.push(<span key={`t-${idx}`}>{renderizarFragmentosInline(texto.slice(cursor, pos))}</span>)
    }
    partes.push(
      <span key={`c-${cita.group_id}`} className={estilo === "IEEE" ? "cita-inline-ieee" : "cita-inline-apa"}>
        {" "}
        {formatearEtiquetaCita(cita, fuentes, estilo, idx + 1)}
      </span>,
    )
    cursor = pos
  })
  if (cursor < texto.length) {
    partes.push(<span key="t-end">{renderizarFragmentosInline(texto.slice(cursor))}</span>)
  }
  return partes
}

/**
 * Un bloque del papel del editor: artefacto vinculado, encabezado, lista o
 * texto (paragraph/blockquote/code_block). Para los párrafos registra la
 * posición del cursor (selectionStart, unidades UTF-16) para anclar citas
 * nuevas, ofrece «Insertar cita» y muestra las citas ancladas con su acción
 * «Quitar»; mientras un bloque tenga citas su texto queda bloqueado para no
 * desplazar el offset Unicode (regla del backend, citation_occurrences.py).
 */
export function BloqueArticulo({
  bloque,
  indice,
  total,
  citas,
  editable,
  activo = false,
  estiloExportacion = "APA_7",
  fuentes = [],
  alEnfocarBloque,
  alEstablecerBloque,
  onMoverBloque,
  onQuitarBloque,
  onInsertarCita,
  onRetirarCita,
}: {
  bloque: BloqueCapitulo
  indice: number
  total: number
  citas: CitaParaGuardar[]
  editable: boolean
  activo?: boolean
  estiloExportacion?: EstiloExportacion
  fuentes?: DocumentoFuente[] | null
  alEnfocarBloque?: (idBloque: string) => void
  alEstablecerBloque: (idBloque: string, actualizacionLocal: (bloque: BloqueCapitulo) => BloqueCapitulo) => void
  onMoverBloque: (indice: number, desplazamientoCambio: -1 | 1) => void
  onQuitarBloque: (idBloque: string) => void
  onInsertarCita: (idBloque: string, indiceUtf16: number | null) => void
  onRetirarCita: (idGrupo: string) => void
}) {
  const cursorTexto = useRef<number | null>(null)
  const anclado = citas.length > 0
  const bloqueEsArtefacto = esArtefacto(bloque)
  const esParrafo = bloque.type === "paragraph"

  function registrarCursorTexto(elemento: HTMLTextAreaElement) {
    cursorTexto.current = elemento.selectionStart
  }

  function autoAjustarAltura(elemento: HTMLTextAreaElement) {
    elemento.style.height = "auto"
    elemento.style.height = `${elemento.scrollHeight}px`
  }

  return (
    <div className={`hoja-bloque hoja-bloque-continuo ${activo ? "activo" : ""}`} onFocus={() => alEnfocarBloque?.(bloque.id)}>
      {bloqueEsArtefacto ? (
        <div className="hoja-artefacto">
          <b>{bloque.type === "data_table" ? "Tabla" : "Figura"}: {bloque.caption}</b>
          <small>
            Artefacto vinculado ·{" "}
            {bloque.type === "data_table" ? bloque.table_version_id : bloque.figure_version_id}
          </small>
        </div>
      ) : bloque.type === "heading" ? (
        !activo || !editable || anclado ? (
          <div
            role={editable && !anclado ? "button" : undefined}
            tabIndex={editable && !anclado ? 0 : undefined}
            className={`hoja-bloque-render titulo nivel-${bloque.level}`}
            onClick={() => editable && !anclado && alEnfocarBloque?.(bloque.id)}
            onKeyDown={(e) => {
              if (editable && !anclado && e.key === "Enter") alEnfocarBloque?.(bloque.id)
            }}
          >
            {bloque.text || "Encabezado vacío"}
          </div>
        ) : (
        <div className="hoja-titulo-bloque">
          <select
            aria-label="Nivel del encabezado"
            value={bloque.level}
            disabled={!editable || anclado}
            onChange={(evento) =>
              alEstablecerBloque(bloque.id, (elemento) =>
                elemento.type === "heading" ? { ...elemento, level: Number(evento.target.value) } : elemento,
              )
            }
          >
            {[1, 2, 3, 4, 5, 6].map((nivel) => (
              <option key={nivel} value={nivel}>Nivel {nivel}</option>
            ))}
          </select>
          <textarea
            aria-label="Texto del encabezado"
            data-editor-block-id={bloque.id}
            className={`hoja-bloque-area-texto titulo nivel-${bloque.level}`}
            rows={1}
            autoFocus
            value={bloque.text}
            maxLength={20000}
            disabled={!editable || anclado}
            onInput={(e) => autoAjustarAltura(e.currentTarget)}
            onChange={(evento) =>
              alEstablecerBloque(bloque.id, (elemento) =>
                elemento.type === "heading" ? { ...elemento, text: evento.target.value } : elemento,
              )
            }
          />
        </div>
        )
      ) : "items" in bloque ? (
        !activo || !editable ? (
          bloque.type === "ordered_list" ? (
            <ol className="hoja-bloque-render lista" onClick={() => editable && alEnfocarBloque?.(bloque.id)}>
              {bloque.items.map((it, idx) => <li key={idx}>{renderizarFragmentosInline(it)}</li>)}
            </ol>
          ) : (
            <ul className="hoja-bloque-render lista" onClick={() => editable && alEnfocarBloque?.(bloque.id)}>
              {bloque.items.map((it, idx) => <li key={idx}>{renderizarFragmentosInline(it)}</li>)}
            </ul>
          )
        ) : (
        <textarea
          aria-label="Elementos de lista, uno por línea"
          data-editor-block-id={bloque.id}
          className="hoja-bloque-area-texto lista"
          rows={Math.max(2, bloque.items.length)}
          autoFocus
          value={bloque.items.join("\n")}
          disabled={!editable}
          onInput={(e) => autoAjustarAltura(e.currentTarget)}
          onChange={(evento) =>
            alEstablecerBloque(bloque.id, (elemento) =>
              "items" in elemento ? { ...elemento, items: evento.target.value.split("\n") } : elemento,
            )
          }
        />
        )
      ) : !activo || !editable || anclado ? (
        <div
          role={editable && !anclado ? "button" : undefined}
          tabIndex={editable && !anclado ? 0 : undefined}
          className={`hoja-bloque-render ${bloque.type === "paragraph" ? "parrafo" : bloque.type}`}
          onClick={() => editable && !anclado && alEnfocarBloque?.(bloque.id)}
          onKeyDown={(e) => {
            if (editable && !anclado && e.key === "Enter") alEnfocarBloque?.(bloque.id)
          }}
        >
          {bloque.text
            ? renderizarTextoConCitas(bloque.text, citas, fuentes, estiloExportacion)
            : "Haz clic para escribir…"}
        </div>
      ) : (
        <textarea
          aria-label="Texto del bloque"
          data-editor-block-id={bloque.id}
          className={`hoja-bloque-area-texto ${bloque.type === "paragraph" ? "" : bloque.type}`}
          rows={Math.max(2, Math.ceil(bloque.text.length / 68))}
          autoFocus
          value={bloque.text}
          maxLength={20000}
          disabled={!editable || anclado}
          onInput={(e) => autoAjustarAltura(e.currentTarget)}
          onSelect={(evento) => {
            if (esParrafo) registrarCursorTexto(evento.currentTarget)
          }}
          onKeyUp={(evento) => {
            if (esParrafo) registrarCursorTexto(evento.currentTarget)
          }}
          onClick={(evento) => {
            if (esParrafo) registrarCursorTexto(evento.currentTarget)
          }}
          onChange={(evento) =>
            alEstablecerBloque(bloque.id, (elemento) =>
              "text" in elemento ? { ...elemento, text: evento.target.value } : elemento,
            )
          }
        />
      )}
      {anclado && (
        <small className="hoja-citas">
          {citas.map((c) => (
            <span key={c.group_id}>
              Cita anclada · posición {c.position} · {c.sources.length}{" "}
              {c.sources.length === 1 ? "fuente" : "fuentes"}
              {editable && (
                <button
                  className="texto-enlace"
                  title="Retirar esta cita del borrador (se confirma al guardar la versión)"
                  onClick={() => onRetirarCita(c.group_id)}
                >
                  Quitar
                </button>
              )}
            </span>
          ))}
          {" · el texto está bloqueado para no desplazar el offset Unicode de la cita."}
        </small>
      )}
      {editable && !bloqueEsArtefacto && (
        <span className="hoja-bloque-acciones">
          {esParrafo && (
            <button
              aria-label="Insertar cita en este párrafo"
              title="Anclar una cita a este párrafo en la posición del cursor (o al final del texto)"
              onClick={() => onInsertarCita(bloque.id, cursorTexto.current)}
            >
              Cita
            </button>
          )}
          <button aria-label="Mover bloque arriba" disabled={indice === 0} onClick={() => onMoverBloque(indice, -1)}>↑</button>
          <button aria-label="Mover bloque abajo" disabled={indice === total - 1} onClick={() => onMoverBloque(indice, 1)}>↓</button>
          <button
            aria-label="Eliminar bloque"
            title={anclado ? "No se puede eliminar mientras tenga citas" : "Eliminar bloque"}
            disabled={anclado}
            onClick={() => onQuitarBloque(bloque.id)}
          >
            ×
          </button>
        </span>
      )}
    </div>
  )
}
