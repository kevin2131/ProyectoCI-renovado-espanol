import { useCallback, useEffect, useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import { obtenerCitasIEEECapitulo } from "../../api/capitulos"
import type { VistaCitasIEEE } from "../../api/tipos"
import { IndicadorCarga, InsigniaEstado } from "../base"

/**
 * Pestaña «Citas IEEE» del panel derecho: vista preliminar de numeración y
 * referencias que produce el backend (`GET /chapters/{n}/citations/ieee`,
 * construir_ieee_cita_view) a partir de la revisión canónica actual. El
 * render es preliminar desde metadatos: el backend declara su estado y sus
 * brechas (missing_fields) y la UI las muestra tal cual, sin completar nada.
 * Las citas locales sin guardar no aparecen aquí (la vista refleja la última
 * revisión confirmada en el servidor).
 */
export function PanelIeee({
  idProyecto,
  numeroCapitulo,
  activa,
  tieneRevisionCanonica = true,
  alNoAutorizado,
}: {
  idProyecto: string
  numeroCapitulo: number | null
  activa: boolean
  tieneRevisionCanonica?: boolean
  alNoAutorizado: () => void
}) {
  const [vista, establecerVista] = useState<VistaCitasIEEE | null>(null)
  const [cargando, establecerCargando] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [sinRevisionServidor, establecerSinRevisionServidor] = useState(false)

  const cargar = useCallback(async () => {
    if (numeroCapitulo === null || !tieneRevisionCanonica) {
      establecerVista(null)
      establecerError(null)
      establecerSinRevisionServidor(!tieneRevisionCanonica)
      return
    }
    establecerCargando(true)
    establecerError(null)
    establecerSinRevisionServidor(false)
    try {
      establecerVista(await obtenerCitasIEEECapitulo(idProyecto, numeroCapitulo))
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
        return
      }
      if (causa instanceof ErrorAPI && causa.status === 404) {
        establecerVista(null)
        establecerError(null)
        establecerSinRevisionServidor(true)
        return
      }
      establecerVista(null)
      establecerError(causa instanceof Error ? causa.message : "No se pudo consultar la vista de citas IEEE.")
    } finally {
      establecerCargando(false)
    }
  }, [idProyecto, numeroCapitulo, tieneRevisionCanonica, alNoAutorizado])

  useEffect(() => {
    if (activa) void cargar()
  }, [activa, cargar])

  if (!activa) return null
  if (cargando && !vista) {
    return <p className="aviso" role="status"><IndicadorCarga>Consultando la vista preliminar IEEE…</IndicadorCarga></p>
  }
  if (sinRevisionServidor || !tieneRevisionCanonica) {
    return (
      <p className="aviso">
        Este capítulo aún no tiene una versión guardada en el servidor. Guarda un borrador para consultar su vista preliminar de citas IEEE.
      </p>
    )
  }
  if (errorLocal) {
    return (
      <div className="comentarios-lista">
        <div className="aviso aviso-error" role="alert">{errorLocal}</div>
        <button className="texto-enlace" onClick={() => void cargar()}>Reintentar</button>
      </div>
    )
  }
  if (!vista) return null

  const referencias = Array.isArray(vista.references) ? vista.references : []
  const marcas = Array.isArray(vista.marks) ? vista.marks : []
  const incompletas = referencias.filter((r) => r.status === "INCOMPLETE_METADATA")

  return (
    <div className="comentarios-lista">
      <div className="aviso">
        <b>{vista.rendering_status}</b> — {vista.notice}
      </div>
      {marcas.length === 0 ? (
        <p className="aviso">
          Este capítulo no tiene citas confirmadas en el servidor. Las citas
          locales sin guardar aparecen aquí después de guardar la versión.
        </p>
      ) : (
        <>
          <div className="capitulo-lista">
            {marcas.map((m) => (
              <article className="capitulo-fila" key={m.group_id}>
                <span className="capitulo-numero">{m.citation_text}</span>
                <div>
                  <small>
                    Párrafo {(m.block_id ?? "").slice(0, 8)}… · posición {m.position} ·{" "}
                    {(m.numbers ?? []).length > 1 ? `números ${(m.numbers ?? []).join(", ")}` : `número ${(m.numbers ?? [])[0] ?? "—"}`}
                  </small>
                </div>
              </article>
            ))}
          </div>
          <span className="sobretitulo azul">REFERENCIAS ({referencias.length})</span>
          <div className="capitulo-lista">
            {referencias.map((r) => (
              <article className="capitulo-fila" key={r.reference_sha256}>
                <span className="capitulo-numero">{r.number}</span>
                <div>
                  <small>{r.ieee_text}</small>
                  {r.status === "INCOMPLETE_METADATA" && (
                    <small className="version-sha">
                      Metadatos incompletos: {r.missing_fields.join(", ")}
                    </small>
                  )}
                </div>
                <InsigniaEstado punto={false}>
                  {r.status === "METADATA_COMPLETE" ? "Completa" : "Incompleta"}
                </InsigniaEstado>
              </article>
            ))}
          </div>
          {incompletas.length > 0 && (
            <small className="version-sha">
              {incompletas.length} de {vista.references.length} referencias tienen
              metadatos incompletos; complétalas desde la pestaña Fuentes
              (verificación contra portada) y vuelve a guardar para regenerar la vista.
            </small>
          )}
        </>
      )}
      <button className="texto-enlace" onClick={() => void cargar()}>
        Actualizar vista IEEE
      </button>
    </div>
  )
}
