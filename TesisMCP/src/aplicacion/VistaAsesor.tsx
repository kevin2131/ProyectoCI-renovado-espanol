import { useCallback, useEffect, useState } from "react"
import { ErrorAPI } from "../api/cliente"
import { obtenerPanelAsesor } from "../api/revisiones"
import type { ProyectoPanelAsesor, ResumenProyecto } from "../api/tipos"
import { Icono, IndicadorCarga } from "./base"
import { RevisionAsesor } from "./asesor/RevisionAsesor"

/** Etiquetas de estado de capítulo; re-export para compatibilidad con los
 * consumidores de este módulo desde antes de la división. */
export { etiquetaEstadoCapitulo } from "./asesor/etiquetas"

/**
 * Panel asesor (disposición del demo de Figma) alimentado por
 * GET /projects/advisor/dashboard. El contrato entrega solo project_name
 * y el status de cada capítulo: no se inventan métricas de actividad ni
 * de avance de pasos. La revisión de un proyecto vive en asesor/RevisionAsesor.
 */
export function VistaAsesor({
  proyectoActivo,
  tokenCsrf,
  alNoAutorizado,
  alPerderAcceso,
  alActualizarCsrf,
}: {
  proyectoActivo: ResumenProyecto
  tokenCsrf: string
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>
}) {
  const [panelPrincipal, establecerPanelPrincipal] = useState<ProyectoPanelAsesor[] | null>(null)
  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [proyectoSel, establecerProyectoSel] = useState<ProyectoPanelAsesor | null>(null)

  const cargarPanelPrincipal = useCallback(async () => {
    establecerCargando(true)
    establecerError(null)
    try {
      const lista = await obtenerPanelAsesor()
      establecerPanelPrincipal(lista)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else if (causa instanceof ErrorAPI && (causa.status === 404 || causa.status === 403)) alPerderAcceso()
      establecerPanelPrincipal(null)
      establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el panel del asesor.")
    } finally {
      establecerCargando(false)
    }
  }, [alNoAutorizado, alPerderAcceso])

  useEffect(() => {
    void cargarPanelPrincipal()
  }, [cargarPanelPrincipal])

  if (cargando && panelPrincipal === null) {
    return (
      <main className="pagina">
        <div className="estado-pantalla" role="status"><IndicadorCarga>Cargando el panel del asesor…</IndicadorCarga></div>
      </main>
    )
  }

  return (
    <>
      {proyectoSel === null ? (
        <main className="pagina asesor-pagina">
          <div className="pagina-titulo">
            <div>
              <span className="sobretitulo azul">ESPACIO DEL ASESOR</span>
              <h1>Supervisión de tesistas</h1>
              <p>Seguimiento académico y revisiones pendientes.</p>
            </div>
          </div>
          {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
          {panelPrincipal !== null && panelPrincipal.length === 0 && (
            <p className="aviso">
              No tienes proyectos asignados como asesor todavía.
            </p>
          )}
          {panelPrincipal !== null && panelPrincipal.length > 0 && (
            <>
              <div className="asesor-resumen">
                <div>
                  <span>PROYECTOS ASIGNADOS</span>
                  <strong>{panelPrincipal.length}</strong>
                  <small>Datos de GET /projects/advisor/dashboard</small>
                </div>
                <div>
                  <span>CAPÍTULOS EN REVISIÓN</span>
                  <strong>
                    {panelPrincipal.reduce(
                      (total, p) => total + p.chapters.filter((c) => c.status === "READY").length,
                      0,
                    )}
                  </strong>
                  <small>Solo estados READY reales</small>
                </div>
                <div>
                  <span>CAPÍTULOS CON OBSERVACIONES</span>
                  <strong>
                    {panelPrincipal.reduce(
                      (total, p) => total + p.chapters.filter((c) => c.status === "CHANGES_REQUESTED").length,
                      0,
                    )}
                  </strong>
                  <small>Solo estados CHANGES_REQUESTED reales</small>
                </div>
              </div>
              <section className="asesor-contenido">
                <div className="seccion-tarjeta">
                  <div className="seccion-titulo">
                    <div>
                      <h2>Proyectos</h2>
                      <p>El contrato entrega nombre del proyecto y estado por capítulo</p>
                    </div>
                  </div>
                  <div className="capitulo-lista">
                    {panelPrincipal.map((p) => (
                      <button
                        className="capitulo-fila"
                        key={p.project_id}
                        onClick={() => establecerProyectoSel(p)}
                        title="Abrir el espacio de revisión de este proyecto"
                      >
                        <span className="capitulo-numero">{p.chapters.length}</span>
                        <div>
                          <strong>{p.project_name}</strong>
                          <small>
                            {p.chapters.filter((c) => c.status === "READY").length} en revisión ·{" "}
                            {p.chapters.filter((c) => c.status === "CHANGES_REQUESTED").length} con observaciones ·{" "}
                            {p.chapters.filter((c) => c.status === "APPROVED").length} aprobados
                          </small>
                        </div>
                        <Icono nombre="flecha" tamano={15} />
                      </button>
                    ))}
                  </div>
                  <small className="aviso">
                    La membresía como asesor ({proyectoActivo.name} u otro proyecto asignado) no concede edición
                    de documento: el envío a revisión lo realiza el tesista propietario.
                  </small>
                </div>
              </section>
            </>
          )}
        </main>
      ) : (
        <RevisionAsesor
          sel={proyectoSel}
          tokenCsrf={tokenCsrf}
          alNoAutorizado={alNoAutorizado}
          alPerderAcceso={alPerderAcceso}
          alActualizarCsrf={alActualizarCsrf}
          alVolver={() => establecerProyectoSel(null)}
          alRefrescar={cargarPanelPrincipal}
        />
      )}
    </>
  )
}
