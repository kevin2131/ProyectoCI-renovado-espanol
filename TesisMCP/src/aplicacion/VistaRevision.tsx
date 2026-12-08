import { useEffect, useMemo, useState } from "react"
import { Link } from "react-router"
import {
  listarInstantaneasCapitulo,
  listarComentarios,
} from "../api/revisiones"
import { obtenerEstadoRecorrido } from "../api/recorridos"
import type {
  ResumenInstantaneaCapituloAPI,
  ResumenProyecto,
  ComentarioRevision,
} from "../api/tipos"
import { Icono, IndicadorCarga, InsigniaEstado } from "./base"
import { limpiarSintaxisMarkdown } from "./editor/textoEnriquecido"

/**
 * Vista «Revisión» del tesista (diseño de la maqueta de Figma, datos reales).
 * Lectura pura: observaciones del asesor y versiones (snapshots) por capítulo.
 * Escribir observaciones o decidir corresponde al asesor (bloque R5).
 */
export function VistaRevision({
  proyecto,
}: {
  proyecto: ResumenProyecto
}) {
  const [numerosCapitulo, establecerNumerosCapitulo] = useState<number[]>([])
  const [numeroCapitulo, establecerNumeroCapitulo] = useState<number | null>(null)
  const [instantaneas, establecerInstantaneas] = useState<ResumenInstantaneaCapituloAPI[]>([])
  const [comentarios, establecerComentarios] = useState<ComentarioRevision[]>([])
  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerError] = useState("")

  useEffect(() => {
    let vigente = true
    obtenerEstadoRecorrido(proyecto.project_id)
      .then((w) => {
        if (!vigente) return
        const numeros = Array.from(
          new Set(
            (w.published?.tasks ?? [])
              .map((t) => t.chapter_no)
              .filter((n): n is number => typeof n === "number"),
          ),
        ).sort((a, b) => a - b)
        establecerNumerosCapitulo(numeros)
        establecerNumeroCapitulo(numeros.length > 0 ? numeros[0] : null)
        if (numeros.length === 0) establecerCargando(false)
      })
      .catch((causa) => {
        if (vigente) {
          establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el recorrido del proyecto.")
          establecerCargando(false)
        }
      })
    return () => {
      vigente = false
    }
  }, [proyecto.project_id])

  useEffect(() => {
    if (numeroCapitulo === null) return
    let vigente = true
    async function cargar() {
      establecerCargando(true)
      establecerError("")
      // El módulo legacy de demo (src/funcionalidades/) comparte listChapterSnapshots con el
      // contrato antiguo; aquí se ajusta al contrato real del backend sin tocarlo.
      const resumen = (await listarInstantaneasCapitulo(proyecto.project_id, numeroCapitulo as number)) as unknown as ResumenInstantaneaCapituloAPI[]
      const comentariosCap = await listarComentarios(proyecto.project_id, numeroCapitulo as number)
      if (!vigente) return
      const detalle = await Promise.allSettled(
        resumen.map((s) => listarComentarios(proyecto.project_id, numeroCapitulo as number, s.id)),
      )
      if (!vigente) return
      const comentariosPorSnapshot = detalle
        .map((r) => (r.status === "fulfilled" ? (r as PromiseFulfilledResult<ComentarioRevision[]>).value : []))
        .flat()
      const vistos = new Set(comentariosPorSnapshot.map((c) => c.comment_id))
      const unificados = [
        ...comentariosCap.filter((c) => !vistos.has(c.comment_id)),
        ...comentariosPorSnapshot,
      ]
      establecerInstantaneas(resumen)
      establecerComentarios(unificados)
      establecerCargando(false)
    }
    cargar().catch((causa) => {
      if (vigente) {
        establecerError(causa instanceof Error ? causa.message : "No se pudo cargar la revisión del capítulo.")
        establecerCargando(false)
      }
    })
    return () => {
      vigente = false
    }
  }, [proyecto.project_id, numeroCapitulo])

  const abiertos = useMemo(
    () => comentarios.filter((c) => c.status === "OPEN").length,
    [comentarios],
  )

  if (cargando) {
    return (
      <main className="pagina">
        <div className="estado-pantalla" role="status"><IndicadorCarga>Cargando la revisión del capítulo…</IndicadorCarga></div>
      </main>
    )
  }

  return (
    <main className="pagina">
      <div className="pagina-titulo">
        <div>
          <span className="sobretitulo azul">OBSERVACIONES DE REVISIÓN</span>
          <h1>Revisión del capítulo</h1>
          <p>
            Observaciones ancladas del asesor a las versiones enviadas. El envío
            y la decisión por capítulo se administran en el panel de revisión y apoyos.
          </p>
        </div>
        <Link
          className="boton boton-principal"
          to={`/proyectos/${encodeURIComponent(proyecto.project_id)}/asesor`}
        >
          Ir a envío y decisión del capítulo →
        </Link>
      </div>

      {numerosCapitulo.length > 0 ? (
        <label style={{ display: "inline-flex", gap: 8, alignItems: "center", marginBottom: 16 }}>
          Capítulo
          <select
            value={numeroCapitulo ?? ""}
            onChange={(evento) => establecerNumeroCapitulo(Number(evento.target.value))}
          >
            {numerosCapitulo.map((n) => (
              <option key={n} value={n}>Capítulo {n}</option>
            ))}
          </select>
        </label>
      ) : (
        <p className="aviso">
          El recorrido del proyecto no tiene capítulos numerados aún.
        </p>
      )}

      {errorLocal && (
        <div className="aviso aviso-error" role="alert">{errorLocal}</div>
      )}

      {numeroCapitulo !== null && (
        <div className="panel-cuadricula">
          <section className="seccion-tarjeta">
            <div className="seccion-titulo">
              <div>
                <h2>Observaciones</h2>
                <p>Capítulo {numeroCapitulo} · {comentarios.length} total · {abiertos} sin resolver</p>
              </div>
            </div>
            {comentarios.length === 0 ? (
              <p className="aviso">
                No hay observaciones registradas para este capítulo.
              </p>
            ) : (
              <div className="capitulo-lista">
                {comentarios.map((c) => (
                  <div className="capitulo-fila" key={`${c.comment_id}:${c.snapshot_id ?? "base"}`}>
                    <Icono nombre="comentario" tamano={15} />
                    <div>
                      <strong>{c.selected_text ? `«${limpiarSintaxisMarkdown(c.selected_text)}»` : "Observación general"}</strong>
                      <small>
                        {c.author} · {new Date(c.created_at).toLocaleString()} ·{" "}
                        {c.snapshot_id ? "sobre versión enviada" : "texto base"}
                      </small>
                      <p>{c.body}</p>
                    </div>
                    <InsigniaEstado>{c.status === "OPEN" ? "Pendiente" : "Resuelta"}</InsigniaEstado>
                  </div>
                ))}
              </div>
            )}
          </section>
          <aside className="panel-lateral">
            <section className="metodologia-tarjeta">
              <span className="sobretitulo azul">VERSIONES ENVIADAS</span>
              {instantaneas.length === 0 ? (
                <p>
                  Este capítulo aún no tiene versiones enviadas a revisión.
                </p>
              ) : (
                <div className="capitulo-lista">
                  {instantaneas.map((s) => (
                    <div className="capitulo-fila" key={s.id}>
                      <span className="capitulo-numero">{s.snapshot_no}</span>
                      <div>
                        <strong>Instantánea #{s.snapshot_no} · v{s.document_revision_no ?? s.format_version}</strong>
                        <small>
                          SHA {s.payload_sha256.slice(0, 12)}… ·{" "}
                          {new Date(s.created_at).toLocaleString()}
                        </small>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </aside>
        </div>
      )}
    </main>
  )
}
