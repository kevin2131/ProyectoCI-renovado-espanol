import type { ResumenInstantaneaCapituloAPI } from "../../api/tipos"

/** Historial de versiones enviadas del capítulo, con el SHA del payload del
 * contrato real (payload_sha256) y la fecha de creación. */
export function PanelVersionesAsesor({
  instantaneas,
  detalleId,
  procesando,
  onAbrir,
}: {
  instantaneas: ResumenInstantaneaCapituloAPI[]
  detalleId: string | null
  procesando: string | null
  onAbrir: (s: ResumenInstantaneaCapituloAPI) => void
}) {
  return (
    <aside className="version-panel">
      <div className="panel-titulo">
        <b>Versiones enviadas</b>
      </div>
      {instantaneas.length === 0 ? (
        <small className="aviso">
          Sin versiones enviadas todavía.
        </small>
      ) : (
        instantaneas.map((s) => (
          <button
            className={detalleId === s.id ? "activo" : undefined}
            key={s.id}
            disabled={procesando !== null && procesando === `version:${s.id}`}
            onClick={() => onAbrir(s)}
          >
            <span>Versión {s.snapshot_no}</span>
            <small>
              SHA {s.payload_sha256.slice(0, 12)}… · {new Date(s.created_at).toLocaleString()}
            </small>
          </button>
        ))
      )}
    </aside>
  )
}
