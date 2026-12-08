import { InsigniaEstado } from "../base"
import type { ComentarioRevision } from "../../api/tipos"
import { limpiarSintaxisMarkdown } from "../editor/textoEnriquecido"

/** Comentarios marginales de la revisión: listado con estado (Pendiente/
 * Resuelta), cita anclada y acción "Marcar como atendida". */
export function ComentariosMarginales({
  comentarios,
  abiertas,
  procesando,
  onResolver,
}: {
  comentarios: ComentarioRevision[]
  abiertas: number
  procesando: string | null
  onResolver: (c: ComentarioRevision) => void
}) {
  return (
    <aside className="margen-comentarios">
      <div className="comentarios-resumen">
        <b>Comentarios marginales</b>
        <span>{abiertas} abiertos</span>
      </div>
      <div className="comentarios-lista">
        {comentarios.length === 0 ? (
          <p className="aviso">Sin observaciones registradas.</p>
        ) : (
          comentarios.map((c) => (
            <article
              className={`asesor-comentario ${c.status === "RESOLVED" ? "resuelto" : ""}`}
              key={`${c.comment_id}:${c.snapshot_id ?? "base"}`}
            >
              <div className="comentario-encabezado">
                <div className="avatar asesor-avatar">{c.author.slice(0, 2).toUpperCase()}</div>
                <div>
                  <b>{c.author}</b>
                  <span>{new Date(c.created_at).toLocaleString()}</span>
                </div>
                <InsigniaEstado punto={false}>
                  {c.status === "OPEN" ? "Pendiente" : "Resuelta"}
                </InsigniaEstado>
              </div>
              <p>{c.body}</p>
              {c.selected_text && <div className="anclado-cita">«{limpiarSintaxisMarkdown(c.selected_text)}»</div>}
              {c.status === "OPEN" && (
                <div className="comentario-acciones">
                  <button
                    className="texto-enlace"
                    disabled={procesando !== null}
                    onClick={() => onResolver(c)}
                  >
                    Marcar como atendida
                  </button>
                </div>
              )}
            </article>
          ))
        )}
      </div>
    </aside>
  )
}
