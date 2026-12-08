import type { RefObject } from "react"
import type { DetalleInstantaneaCapituloAPI } from "../../api/tipos"
import { Boton } from "../base"
import type { Anclaje } from "./anclaje"

/** Área del documento en revisión: solo lectura, con captura de selección
 * (mouseup) para anclar una nueva observación al snapshot vigente. */
export function DocumentoRevision({
  detalle,
  anclaje,
  motivo,
  onMotivo,
  procesando,
  textoRef,
  onCapturarAnclaje,
  onRegistrarObservacion,
  onCancelarAnclaje,
}: {
  detalle: DetalleInstantaneaCapituloAPI | null
  anclaje: Anclaje | null
  motivo: string
  onMotivo: (valor: string) => void
  procesando: string | null
  textoRef: RefObject<HTMLDivElement | null>
  onCapturarAnclaje: () => void
  onRegistrarObservacion: () => void
  onCancelarAnclaje: () => void
}) {
  return (
    <section className="revision-documento-area">
      {detalle ? (
        <>
          {anclaje && (
            <div className="decision-accion-caja">
              <b>Nueva observación sobre «{anclaje.selected_text.slice(0, 40)}…»</b>
              <textarea
                placeholder="Contenido de la observación (1 a 5000 caracteres)"
                maxLength={5000}
                value={motivo}
                onChange={(evento) => onMotivo(evento.target.value)}
              />
              <div className="decision-acciones">
                <Boton deshabilitado={procesando !== null} onClick={onRegistrarObservacion}>
                  {procesando === "comentario" ? "Registrando…" : "Registrar observación"}
                </Boton>
                <Boton variante="secundario" onClick={onCancelarAnclaje}>
                  Cancelar
                </Boton>
              </div>
            </div>
          )}
          <div ref={textoRef} onMouseUp={onCapturarAnclaje}>
            <article className="hoja revision-hoja">
              <pre className="hoja-instantanea">{detalle.content_md}</pre>
            </article>
          </div>
          <small className="aviso">
            Documento de solo lectura para el asesor. Selecciona un fragmento
            para anclar una observación al snapshot vigente.
          </small>
        </>
      ) : (
        <p className="aviso">
          Este capítulo no tiene una versión enviada que pueda recibir
          observaciones. El tesista debe enviarlo a revisión primero.
        </p>
      )}
    </section>
  )
}
