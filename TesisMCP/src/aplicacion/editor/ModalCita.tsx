import { useState } from "react"
import type { BloqueCapitulo, DocumentoFuente } from "../../api/tipos"
import { utf16APuntosCodigo } from "./citas"
import { etiquetaVerificacion } from "./etiquetas"
import { Boton } from "../base"

/**
 * Modal de inserción de cita IEEE sobre un párrafo del borrador: elige una
 * fuente de la biblioteca del proyecto (ya cargada en el editor), un
 * localizador opcional (hasta 200 caracteres) y confirma. La posición es la
 * del cursor del párrafo (o el final del texto); la conversión UTF-16 →
 * puntos de código la hace la lógica de citas. Honestidad declarada: esta
 * interfaz inserta un grupo de una sola fuente (el backend admite hasta 20
 * por grupo) y la cita solo se confirma en el servidor al guardar la versión.
 */
export function ModalCita({
  bloque,
  indiceUtf16,
  fuentes,
  onCancelar,
  onConfirmar,
}: {
  bloque: BloqueCapitulo
  /** selectionStart capturado en el párrafo (UTF-16); null = final del texto. */
  indiceUtf16: number | null
  fuentes: DocumentoFuente[] | null
  onCancelar: () => void
  onConfirmar: (idFuente: string, localizadorCita: string) => void
}) {
  const [filtro, establecerFiltro] = useState("")
  const [idFuente, establecerIdFuente] = useState("")
  const [localizador, establecerLocalizador] = useState("")

  if (bloque.type !== "paragraph") return null
  const texto = bloque.text
  const posicion = utf16APuntosCodigo(texto, indiceUtf16 ?? texto.length)
  const etiquetaFuente = (f: DocumentoFuente) =>
    f.title || f.display_label || f.original_filename || "(sin título)"
  const coinciden = (fuentes ?? []).filter((f) =>
    `${f.title ?? ""} ${f.display_label ?? ""} ${f.original_filename ?? ""} ${(f.authors ?? []).join(" ")}`
      .toLowerCase()
      .includes(filtro.trim().toLowerCase()),
  )
  const seleccionada = (fuentes ?? []).find((f) => f.source_id === idFuente) ?? null

  return (
    <div className="recorrido-modal-fondo" onClick={onCancelar}>
      <section
        className="recorrido-modal-tarjeta"
        role="dialog"
        aria-label="Insertar cita"
        onClick={(evento) => evento.stopPropagation()}
      >
        <h2>Insertar cita en el párrafo</h2>
        <p>La cita se ancla a este párrafo y usa la fuente elegida de la biblioteca del proyecto</p>
        <blockquote className="anclado-cita">
          «{texto.length > 160 ? `${texto.slice(0, 160)}…` : texto || "(párrafo vacío)"}»
        </blockquote>
        <small className="version-sha">
          Posición de anclaje: carácter {posicion} del párrafo (offset Unicode;{" "}
          {indiceUtf16 === null ? "final del texto" : "posición del cursor"}).
        </small>
        {!fuentes || fuentes.length === 0 ? (
          <p className="aviso">
            La biblioteca del proyecto no tiene fuentes todavía. Importa o
            registra fuentes en la pestaña Fuentes antes de citar.
          </p>
        ) : (
          <div className="artefacto-selector">
            <label>
              Filtrar fuentes
              <input
                type="text"
                maxLength={120}
                placeholder="Filtrar por título…"
                value={filtro}
                onChange={(evento) => establecerFiltro(evento.target.value)}
              />
            </label>
            <label>
              Fuente citada
              <select value={idFuente} onChange={(evento) => establecerIdFuente(evento.target.value)}>
                <option value="">— Elegir fuente —</option>
                {coinciden.map((f) => (
                  <option key={f.source_id} value={f.source_id}>
                    {etiquetaFuente(f)} ({etiquetaVerificacion(f.verification_status)})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Localizador (opcional, hasta 200 caracteres)
              <input
                type="text"
                maxLength={200}
                placeholder="p. ej. p. 23, §4.2, tabla 1"
                value={localizador}
                onChange={(evento) => establecerLocalizador(evento.target.value)}
              />
            </label>
            <small className="version-sha">
              {seleccionada
                ? `Cita de una sola fuente en un grupo (el backend admite hasta 20 fuentes por grupo). La numeración IEEE se asigna por primera aparición en la revisión confirmada.`
                : "La numeración IEEE se asigna por primera aparición en la revisión confirmada."}{" "}
              La cita queda local hasta guardar la versión del capítulo.
            </small>
            <div className="recorrido-tarea-acciones">
              <Boton variante="secundario" onClick={onCancelar}>
                Cancelar
              </Boton>
              <Boton
                deshabilitado={!idFuente}
                title={idFuente ? "Preparar la cita local" : "Elegir una fuente"}
                onClick={() => onConfirmar(idFuente, localizador)}
              >
                Preparar cita
              </Boton>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
