import { useEffect, useState } from "react"
import { listarTodasContribucionesProyecto } from "../../api/revisiones"
import type { ContribucionApoyoProyecto } from "../../api/tipos"
import { IndicadorCarga } from "../base"

type PropsPanelApoyosEditor = {
  idProyecto: string
  puedeEscribir: boolean
  alInsertarEnCapitulo: (aporte: ContribucionApoyoProyecto) => void
  alUsarComoInsumoIA: (aporte: ContribucionApoyoProyecto) => void
}

export function PanelApoyosEditor({
  idProyecto,
  puedeEscribir,
  alInsertarEnCapitulo,
  alUsarComoInsumoIA,
}: PropsPanelApoyosEditor) {
  const [aportes, establecerAportes] = useState<ContribucionApoyoProyecto[]>([])
  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerErrorLocal] = useState<string | null>(null)
  const [avisoLocal, establecerAvisoLocal] = useState<string | null>(null)

  async function cargar() {
    establecerCargando(true)
    establecerErrorLocal(null)
    try {
      const resp = await listarTodasContribucionesProyecto(idProyecto)
      establecerAportes(resp.items ?? [])
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudieron cargar los aportes de ayudantes.")
    } finally {
      establecerCargando(false)
    }
  }

  useEffect(() => {
    void cargar()
  }, [idProyecto])

  return (
    <div style={{ display: "grid", gap: "10px", padding: "10px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
        <strong style={{ fontSize: "12.5px" }}>Aportes de Ayudantes Externos ({aportes.length})</strong>
        <button
          type="button"
          className="boton boton-secundario"
          style={{ fontSize: "11px", padding: "3px 8px" }}
          onClick={() => void cargar()}
          disabled={cargando}
        >
          {cargando ? <IndicadorCarga>Actualizando…</IndicadorCarga> : "Actualizar"}
        </button>
      </div>

      {errorLocal && (
        <div className="alerta alerta-error" role="alert" style={{ fontSize: "12px" }}>
          {errorLocal}
        </div>
      )}
      {avisoLocal && (
        <div className="alerta alerta-exito" role="status" style={{ fontSize: "12px" }}>
          {avisoLocal}
        </div>
      )}

      {cargando ? (
        <p className="aviso" style={{ fontSize: "12px" }}><IndicadorCarga>Cargando aportes recibidos…</IndicadorCarga></p>
      ) : aportes.length === 0 ? (
        <p className="aviso" style={{ fontSize: "12px" }}>
          Aún no hay aportes de ayudantes externos. Puedes invitar a un ayudante desde la sección <strong>Asesoría</strong>.
        </p>
      ) : (
        <div style={{ display: "grid", gap: "10px" }}>
          {aportes.map((aporte) => (
            <article
              key={aporte.contribution_id}
              style={{
                padding: "10px",
                borderRadius: "8px",
                border: "1px solid var(--ed-border)",
                background: "var(--ed-surface)",
                display: "grid",
                gap: "6px",
                fontSize: "12px",
                minWidth: 0,
                overflowWrap: "anywhere",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", gap: "6px", flexWrap: "wrap" }}>
                <strong>{aporte.author_name}</strong>
                <span style={{ color: "var(--ed-muted)", fontSize: "11px" }}>
                  {new Date(aporte.created_at).toLocaleString()}
                </span>
              </div>
              <div style={{ fontSize: "11px", color: "var(--ed-text-secondary)", overflowWrap: "anywhere" }}>
                Tarea: <strong>{aporte.task_id}</strong> — {aporte.task_title}
              </div>
              <p style={{ margin: 0, whiteSpace: "pre-wrap", color: "var(--ed-text)", overflowWrap: "anywhere" }}>{aporte.response_text}</p>

              {aporte.source_excerpts.length > 0 && (
                <div style={{ display: "grid", gap: "4px", padding: "6px 8px", background: "var(--ed-surface-subtle)", borderRadius: "6px", border: "1px solid var(--ed-border)", minWidth: 0 }}>
                  <strong style={{ fontSize: "11px", color: "var(--ed-text-secondary)" }}>
                    Extractos referenciados ({aporte.source_excerpts.length}):
                  </strong>
                  {aporte.source_excerpts.map((ex) => (
                    <div key={ex.excerpt_id} style={{ fontSize: "11px", color: "var(--ed-text-secondary)", overflowWrap: "anywhere", wordBreak: "break-word" }}>
                      <strong>{ex.source_title} (p. {ex.page_no}):</strong> “{ex.text}”
                    </div>
                  ))}
                </div>
              )}

              {puedeEscribir && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "6px", marginTop: "2px" }}>
                  <button
                    type="button"
                    className="boton boton-secundario"
                    style={{ fontSize: "11.5px", padding: "4px 8px" }}
                    onClick={() => {
                      alInsertarEnCapitulo(aporte)
                      establecerAvisoLocal(`Aporte de ${aporte.author_name} insertado como bloque editable en el borrador. Recuerda guardar el capítulo.`)
                    }}
                  >
                    Insertar en capítulo
                  </button>
                  <button
                    type="button"
                    className="boton boton-principal"
                    style={{ fontSize: "11.5px", padding: "4px 8px" }}
                    onClick={() => alUsarComoInsumoIA(aporte)}
                  >
                    Usar como insumo IA
                  </button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
