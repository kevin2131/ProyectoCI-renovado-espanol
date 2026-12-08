import { useCallback, useEffect, useMemo, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import { obtenerEstadoCapitulo } from "../../api/capitulos"
import {
  aceptarPropuesta,
  generarPropuesta,
  listarTrabajosGeneracion,
  obtenerTrabajoGeneracion,
  rechazarPropuesta,
} from "../../api/generacion"
import { guardarPaso } from "../../api/recorridos"
import type {
  EstadoCapitulo,
  EstadoProyecto,
  ResumenProyecto,
  TrabajoGeneracionIA,
} from "../../api/tipos"

type CodigoP0 = "P01" | "P02" | "P03" | "P04"

const PASOS_P0: Array<{
  codigo: CodigoP0
  titulo: string
  subtitulo: string
  placeholder: string
}> = [
  {
    codigo: "P01",
    titulo: "1. Mapa de temas viables",
    subtitulo: "Explora 5 a 10 alternativas de investigación con pros, contras y viabilidad real.",
    placeholder: "Ej.: Ingeniería de Sistemas e Informática, automatización con IA, sistemas web académicos en Perú…",
  },
  {
    codigo: "P02",
    titulo: "2. Matriz de factibilidad",
    subtitulo: "Compara 3 finalistas con puntajes del 1 al 5 en acceso a datos, relevancia, brecha y recursos.",
    placeholder: "Ej.: Prioriza acceso directo a datos reales y factibilidad en un ciclo académico…",
  },
  {
    codigo: "P03",
    titulo: "3. Alineación ODS y Línea UTP",
    subtitulo: "Vincula el tema ganador con el ODS principal, su meta específica y la línea de investigación UTP.",
    placeholder: "Ej.: Destaca el impacto en educación de calidad (ODS 4) o innovación e infraestructura (ODS 9)…",
  },
  {
    codigo: "P04",
    titulo: "4. Delimitación y título oficial",
    subtitulo: "Consolida el título (≤ 20 palabras), variables confirmadas, unidad de análisis, lugar y periodo.",
    placeholder: "Ej.: Delimita población universitaria en Lima Metropolitana durante el periodo 2026…",
  },
]

function nuevoUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID()
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === "x" ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

function colorViabilidad(v: string): { bg: string; fg: string; borde: string } {
  const k = v.toUpperCase()
  if (k === "ALTA") return { bg: "rgba(16, 185, 129, 0.12)", fg: "#047857", borde: "rgba(16, 185, 129, 0.35)" }
  if (k === "MEDIA") return { bg: "rgba(245, 158, 11, 0.14)", fg: "#b45309", borde: "rgba(245, 158, 11, 0.35)" }
  return { bg: "rgba(239, 68, 68, 0.12)", fg: "#b91c1c", borde: "rgba(239, 68, 68, 0.32)" }
}

export function PantallaDefinicionTema({
  proyecto,
  detalles,
  tokenCsrf,
  alIrIntroduccion,
  alCambiarVersionEstado,
}: {
  proyecto: ResumenProyecto
  detalles: EstadoProyecto
  tokenCsrf: string
  alIrIntroduccion: () => void
  alCambiarVersionEstado: (nuevaVersion: number) => void
}) {
  const [pasoActivo, establecerPasoActivo] = useState<CodigoP0>("P01")
  const [estadoCap1, establecerEstadoCap1] = useState<EstadoCapitulo | null>(null)
  const [trabajos, establecerTrabajos] = useState<TrabajoGeneracionIA[]>([])
  const [instruccion, establecerInstruccion] = useState("")
  const [cargando, establecerCargando] = useState(true)
  const [generando, establecerGenerando] = useState(false)
  const [guardando, establecerGuardando] = useState(false)
  const [aviso, establecerAviso] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null)
  const puedeEditar = proyecto.role === "OWNER"

  const cargarTodo = useCallback(async () => {
    establecerCargando(true)
    try {
      const [cap1, listaTrabajos] = await Promise.all([
        obtenerEstadoCapitulo(proyecto.project_id, 1),
        listarTrabajosGeneracion(proyecto.project_id).catch(() => []),
      ])
      establecerEstadoCap1(cap1)
      establecerTrabajos(listaTrabajos)
      const completados = new Set(
        cap1.steps.filter((s) => s.status === "COMPLETED").map((s) => s.step_code),
      )
      const primerPendiente = PASOS_P0.find((p) => !completados.has(p.codigo))?.codigo
      if (primerPendiente) establecerPasoActivo(primerPendiente)
    } catch (err) {
      establecerAviso({
        tipo: "error",
        texto: err instanceof Error ? err.message : "No se pudo cargar el estado de Punto 0.",
      })
    } finally {
      establecerCargando(false)
    }
  }, [proyecto.project_id])

  useEffect(() => {
    void cargarTodo()
  }, [cargarTodo, detalles.state_version])

  const mapaPasos = useMemo(() => {
    const mapa = new Map<string, EstadoCapitulo["steps"][number]>()
    for (const s of estadoCap1?.steps ?? []) mapa.set(s.step_code, s)
    return mapa
  }, [estadoCap1])

  const trabajoPendientePaso = useMemo(() => {
    return (
      trabajos.find(
        (t) =>
          t.task_id === pasoActivo &&
          t.status === "SUCCEEDED" &&
          t.acceptance_status === "PENDING_ACCEPTANCE",
      ) ?? null
    )
  }, [trabajos, pasoActivo])

  const trabajoEnCurso = useMemo(() => {
    return (
      trabajos.find(
        (t) => t.task_id === pasoActivo && (t.status === "QUEUED" || t.status === "RUNNING"),
      ) ?? null
    )
  }, [trabajos, pasoActivo])

  // Polling si hay un trabajo en curso
  useEffect(() => {
    if (!trabajoEnCurso) return
    const timer = window.setInterval(async () => {
      try {
        const actualizado = await obtenerTrabajoGeneracion(proyecto.project_id, trabajoEnCurso.job_id)
        establecerTrabajos((prev) => prev.map((t) => (t.job_id === actualizado.job_id ? actualizado : t)))
        if (actualizado.status === "SUCCEEDED" || actualizado.status === "FAILED" || actualizado.status === "CANCELLED") {
          establecerGenerando(false)
          if (actualizado.status === "FAILED") {
            establecerAviso({ tipo: "error", texto: actualizado.error_message || "La generación falló." })
          } else if (actualizado.status === "SUCCEEDED") {
            establecerAviso({ tipo: "ok", texto: `Propuesta de ${pasoActivo} lista para revisar y confirmar.` })
          }
        }
      } catch {
        // Ignorar error transitorio de red durante polling
      }
    }, 2500)
    return () => window.clearInterval(timer)
  }, [trabajoEnCurso, proyecto.project_id, pasoActivo])

  const datosPasoGuardado = (mapaPasos.get(pasoActivo)?.output_json ?? null) as Record<string, unknown> | null
  const datosActivos = (trabajoPendientePaso?.output_data ?? datosPasoGuardado) as Record<string, unknown> | null
  const esBorradorIA = Boolean(trabajoPendientePaso)

  async function manejarGenerar() {
    if (!puedeEditar || generando) return
    establecerGenerando(true)
    establecerAviso(null)
    try {
      const creado = await generarPropuesta(
        proyecto.project_id,
        pasoActivo,
        {
          input_data: {
            ...(instruccion.trim() ? { user_instruction: instruccion.trim() } : {}),
            career: "Ingeniería de Sistemas e Informática (UTP)",
          },
          expected_state_version: detalles.state_version,
          idempotency_key: nuevoUuid(),
        },
        tokenCsrf,
      )
      establecerTrabajos((prev) => [creado, ...prev.filter((x) => x.job_id !== creado.job_id)])
      if (creado.status === "SUCCEEDED") {
        establecerGenerando(false)
        establecerAviso({ tipo: "ok", texto: `Propuesta de ${pasoActivo} generada. Revísala y confirma para guardarla en el perfil.` })
      } else if (creado.status === "FAILED") {
        establecerGenerando(false)
        establecerAviso({ tipo: "error", texto: creado.error_message || "No se pudo generar la propuesta." })
      }
    } catch (err) {
      establecerGenerando(false)
      establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "Error al iniciar la generación." })
    }
  }

  async function manejarAceptarPropuesta() {
    if (!trabajoPendientePaso || !puedeEditar || guardando) return
    establecerGuardando(true)
    establecerAviso(null)
    try {
      const res = await aceptarPropuesta(
        proyecto.project_id,
        trabajoPendientePaso.job_id,
        {
          expected_state_version: detalles.state_version,
          decision_key: nuevoUuid(),
        },
        tokenCsrf,
      )
      if (typeof res.state_version === "number") {
        alCambiarVersionEstado(res.state_version)
      }
      establecerAviso({
        tipo: "ok",
        texto: `${pasoActivo} confirmado en el perfil del tema (sin ensuciar la hoja del Capítulo 1).`,
      })
      await cargarTodo()
    } catch (err) {
      establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "No se pudo aceptar la propuesta." })
    } finally {
      establecerGuardando(false)
    }
  }

  async function manejarRechazarPropuesta() {
    if (!trabajoPendientePaso || !puedeEditar || guardando) return
    establecerGuardando(true)
    try {
      await rechazarPropuesta(
        proyecto.project_id,
        trabajoPendientePaso.job_id,
        { decision_key: nuevoUuid(), reason: "Descartado desde Punto 0" },
        tokenCsrf,
      )
      establecerTrabajos((prev) =>
        prev.map((t) => (t.job_id === trabajoPendientePaso.job_id ? { ...t, acceptance_status: "REJECTED" } : t)),
      )
      establecerAviso({ tipo: "ok", texto: "Propuesta descartada. Puedes generar una nueva alternativa." })
    } catch (err) {
      establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "No se pudo rechazar la propuesta." })
    } finally {
      establecerGuardando(false)
    }
  }

  async function manejarPreseleccionarTemaP01(temaId: number) {
    if (!puedeEditar || !datosPasoGuardado || guardando) return
    const temas = Array.isArray(datosPasoGuardado.temas_propuestos) ? datosPasoGuardado.temas_propuestos : []
    const elegido = temas.find((t: Record<string, unknown>) => Number(t.id) === temaId) as Record<string, unknown> | undefined
    if (!elegido) return
    establecerGuardando(true)
    establecerAviso(null)
    try {
      const nuevoOutput = { ...datosPasoGuardado, tema_preseleccionado_id: temaId }
      const res = await guardarPaso(
        proyecto.project_id,
        "P01",
        {
          content_md: `Tema preseleccionado: ${String(elegido.titulo_tentativo || "")}`,
          output_data: nuevoOutput,
          expected_version: detalles.state_version,
          idempotency_key: nuevoUuid(),
        },
        tokenCsrf,
      )
      if (typeof res.state_version === "number") {
        alCambiarVersionEstado(res.state_version)
      }
      establecerAviso({ tipo: "ok", texto: `Tema #${temaId} marcado como preseleccionado.` })
      await cargarTodo()
    } catch (err) {
      establecerAviso({ tipo: "error", texto: err instanceof Error ? err.message : "No se pudo actualizar la preselección." })
    } finally {
      establecerGuardando(false)
    }
  }

  const p04Completado = mapaPasos.get("P04")?.status === "COMPLETED"
  const metaPaso = PASOS_P0.find((p) => p.codigo === pasoActivo)!

  return (
    <main className="editorial-scroll">
      <div className="editorial-container" style={{ maxWidth: "1080px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
          <div>
            <span className="ed-badge accent" style={{ marginBottom: "6px" }}>
              Punto 0 · Pre-escritura desacoplada del documento
            </span>
            <h1 className="editorial-page-title">Definición del tema de tesis</h1>
            <p className="editorial-page-sub">
              Elige tu tema, compara factibilidad, alinea el ODS y fija el título oficial aquí. Estos pasos alimentan a la IA y al perfil del proyecto <strong>sin pegarse en la hoja del Capítulo 1</strong>.
            </p>
          </div>
          <button type="button" className="ed-btn ed-btn-primary" onClick={alIrIntroduccion}>
            {p04Completado ? "Ir a redactar Introducción (P05) →" : "Abrir editor (Cap. 1) →"}
          </button>
        </div>

        {/* Stepper visual P01–P04 */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
            gap: "10px",
            marginTop: "14px",
          }}
        >
          {PASOS_P0.map((paso) => {
            const info = mapaPasos.get(paso.codigo)
            const completo = info?.status === "COMPLETED"
            const activo = pasoActivo === paso.codigo
            return (
              <button
                key={paso.codigo}
                type="button"
                onClick={() => {
                  establecerPasoActivo(paso.codigo)
                  establecerAviso(null)
                }}
                style={{
                  textAlign: "left",
                  padding: "12px 14px",
                  borderRadius: "12px",
                  border: activo ? "1.5px solid var(--ed-accent, #a84b32)" : "1px solid var(--ed-border, #e7e7e7)",
                  background: activo ? "var(--ed-accent-soft, #f8ece7)" : "var(--ed-surface, #ffffff)",
                  cursor: "pointer",
                  display: "grid",
                  gap: "4px",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                  <span style={{ fontSize: "11px", fontWeight: 700, color: "var(--ed-accent, #a84b32)" }}>{paso.codigo}</span>
                  <span className={`ed-badge ${completo ? "ok" : ""}`} style={{ fontSize: "10.5px" }}>
                    {completo ? "Completado" : "Pendiente"}
                  </span>
                </div>
                <strong style={{ fontSize: "13px", color: "var(--ed-text)" }}>{paso.titulo}</strong>
              </button>
            )
          })}
        </div>

        {aviso && (
          <div
            className={`aviso ${aviso.tipo === "error" ? "aviso-error" : "aviso-exito"}`}
            role={aviso.tipo === "error" ? "alert" : "status"}
            style={{ marginTop: "12px" }}
          >
            {aviso.texto}
          </div>
        )}

        {/* Panel de acción del paso activo */}
        <section
          className="ed-config-inline"
          style={{ marginTop: "16px", display: "grid", gap: "12px" }}
        >
          <div>
            <h2 style={{ margin: 0, fontSize: "16px", color: "var(--ed-text)" }}>{metaPaso.titulo}</h2>
            <p style={{ margin: "4px 0 0", fontSize: "13px", color: "var(--ed-muted)" }}>{metaPaso.subtitulo}</p>
          </div>

          {puedeEditar && (
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
              <input
                type="text"
                className="ed-input"
                style={{ flex: "1 1 320px" }}
                value={instruccion}
                onChange={(e) => establecerInstruccion(e.target.value)}
                placeholder={metaPaso.placeholder}
                aria-label={`Indicación para ${pasoActivo}`}
              />
              <button
                type="button"
                className="ed-btn ed-btn-primary"
                disabled={generando || Boolean(trabajoEnCurso)}
                onClick={() => void manejarGenerar()}
              >
                {generando || trabajoEnCurso ? <IndicadorCarga>{`Generando ${pasoActivo}…`}</IndicadorCarga> : datosActivos ? `Regenerar ${pasoActivo} con IA` : `Generar ${pasoActivo} con IA`}
              </button>
            </div>
          )}

          {esBorradorIA && puedeEditar && (
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "10px",
                flexWrap: "wrap",
                padding: "10px 12px",
                borderRadius: "10px",
                background: "var(--ed-accent-soft, #f8ece7)",
                border: "1px solid var(--ed-border, #e7e7e7)",
              }}
            >
              <span style={{ fontSize: "12.5px", fontWeight: 500 }}>
                Propuesta de IA lista para {pasoActivo}. Al confirmar se guardará en el perfil metodológico sin alterar la hoja del Capítulo 1.
              </span>
              <div style={{ display: "flex", gap: "8px" }}>
                <button type="button" className="ed-btn ed-btn-ghost" disabled={guardando} onClick={() => void manejarRechazarPropuesta()}>
                  Descartar
                </button>
                <button type="button" className="ed-btn ed-btn-primary" disabled={guardando} onClick={() => void manejarAceptarPropuesta()}>
                  {guardando ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Confirmar y guardar en perfil"}
                </button>
              </div>
            </div>
          )}
        </section>

        {/* Tarjetas visuales del paso activo */}
        <section style={{ marginTop: "16px" }}>
          {cargando ? (
            <div className="estado-pantalla" role="status"><IndicadorCarga>Cargando información de Punto 0…</IndicadorCarga></div>
          ) : !datosActivos ? (
            <div
              className="ed-config-inline"
              style={{ textAlign: "center", padding: "32px 18px", color: "var(--ed-muted)" }}
            >
              Aún no hay datos guardados para <strong>{pasoActivo}</strong>. Escribe tus intereses o enfoque arriba y pulsa{" "}
              <strong>Generar {pasoActivo} con IA</strong>.
            </div>
          ) : pasoActivo === "P01" ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: "12px" }}>
              {(Array.isArray(datosActivos.temas_propuestos) ? datosActivos.temas_propuestos : []).map(
                (tema: Record<string, unknown>, idx: number) => {
                  const idTema = Number(tema.id ?? idx + 1)
                  const esPre = Number(datosActivos.tema_preseleccionado_id) === idTema
                  const viab = String(tema.viabilidad_preliminar ?? "MEDIA")
                  const col = colorViabilidad(viab)
                  const pros = Array.isArray(tema.pros) ? tema.pros : []
                  const contras = Array.isArray(tema.contras) ? tema.contras : []
                  return (
                    <article
                      key={idTema}
                      style={{
                        borderRadius: "12px",
                        padding: "14px 16px",
                        border: esPre ? "2px solid var(--ed-accent, #a84b32)" : "1px solid var(--ed-border, #e7e7e7)",
                        background: "var(--ed-surface, #fff)",
                        display: "grid",
                        gap: "10px",
                        alignContent: "space-between",
                      }}
                    >
                      <div style={{ display: "grid", gap: "8px" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", gap: "6px", flexWrap: "wrap" }}>
                          <span
                            style={{
                              fontSize: "11px",
                              fontWeight: 700,
                              padding: "2px 8px",
                              borderRadius: "999px",
                              background: col.bg,
                              color: col.fg,
                              border: `1px solid ${col.borde}`,
                            }}
                          >
                            Viabilidad {viab}
                          </span>
                          {esPre && <span className="ed-badge ok">Preseleccionado</span>}
                        </div>
                        <h3 style={{ margin: 0, fontSize: "14px", lineHeight: 1.35, color: "var(--ed-text)" }}>
                          {idTema}. {String(tema.titulo_tentativo || "Tema propuesto")}
                        </h3>
                        <div style={{ display: "grid", gap: "6px", fontSize: "12.5px" }}>
                          {pros.length > 0 && (
                            <div>
                              <strong style={{ color: "#047857" }}>Ventajas:</strong>{" "}
                              <span style={{ color: "var(--ed-muted)" }}>{pros.join(" · ")}</span>
                            </div>
                          )}
                          {contras.length > 0 && (
                            <div>
                              <strong style={{ color: "#b45309" }}>Limitaciones:</strong>{" "}
                              <span style={{ color: "var(--ed-muted)" }}>{contras.join(" · ")}</span>
                            </div>
                          )}
                        </div>
                      </div>
                      {puedeEditar && !esBorradorIA && !esPre && (
                        <button
                          type="button"
                          className="ed-btn ed-btn-ghost"
                          disabled={guardando}
                          onClick={() => void manejarPreseleccionarTemaP01(idTema)}
                        >
                          Preseleccionar este tema
                        </button>
                      )}
                    </article>
                  )
                },
              )}
            </div>
          ) : pasoActivo === "P02" ? (
            <div style={{ display: "grid", gap: "12px" }}>
              {Boolean(datosActivos.tema_ganador_titulo) && (
                <div className="ed-config-inline" style={{ borderLeft: "4px solid #10b981" }}>
                  <span style={{ fontSize: "11px", fontWeight: 700, color: "#047857", textTransform: "uppercase" }}>
                    Tema ganador por factibilidad
                  </span>
                  <div style={{ fontSize: "15px", fontWeight: 600, marginTop: "4px" }}>
                    {String(datosActivos.tema_ganador_titulo)}
                  </div>
                </div>
              )}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: "12px" }}>
                {(Array.isArray(datosActivos.matriz_comparativa) ? datosActivos.matriz_comparativa : []).map(
                  (fila: Record<string, unknown>, idx: number) => {
                    const puntajes = (fila.puntajes ?? {}) as Record<string, number>
                    const esGanador = Number(fila.tema_id) === Number(datosActivos.tema_ganador_id)
                    const criterios: Array<[string, number]> = [
                      ["Acceso a datos", Number(puntajes.acceso_a_datos ?? 0)],
                      ["Relevancia profesional", Number(puntajes.relevancia_profesional ?? 0)],
                      ["Brecha de conocimiento", Number(puntajes.brecha_conocimiento ?? 0)],
                      ["Recursos disponibles", Number(puntajes.recursos_disponibles ?? 0)],
                    ]
                    return (
                      <article
                        key={idx}
                        style={{
                          borderRadius: "12px",
                          padding: "14px 16px",
                          border: esGanador ? "2px solid #10b981" : "1px solid var(--ed-border, #e7e7e7)",
                          background: "var(--ed-surface, #fff)",
                          display: "grid",
                          gap: "10px",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px" }}>
                          <strong style={{ fontSize: "13.5px" }}>{String(fila.titulo || `Alternativa ${idx + 1}`)}</strong>
                          <span className={`ed-badge ${esGanador ? "ok" : ""}`}>
                            {String(fila.puntaje_total ?? "—")}/20
                          </span>
                        </div>
                        <div style={{ display: "grid", gap: "6px" }}>
                          {criterios.map(([etiqueta, val]) => (
                            <div key={etiqueta} style={{ display: "grid", gap: "3px" }}>
                              <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px" }}>
                                <span>{etiqueta}</span>
                                <strong>{val}/5</strong>
                              </div>
                              <div style={{ height: "6px", borderRadius: "99px", background: "var(--ed-border, #e7e7e7)", overflow: "hidden" }}>
                                <div
                                  style={{
                                    width: `${Math.max(0, Math.min(100, (val / 5) * 100))}%`,
                                    height: "100%",
                                    background: esGanador ? "#10b981" : "var(--ed-accent, #a84b32)",
                                  }}
                                />
                              </div>
                            </div>
                          ))}
                        </div>
                        {Boolean(fila.justificacion_eleccion) && (
                          <p style={{ margin: 0, fontSize: "12.5px", color: "var(--ed-muted)", lineHeight: 1.5 }}>
                            {String(fila.justificacion_eleccion)}
                          </p>
                        )}
                      </article>
                    )
                  },
                )}
              </div>
            </div>
          ) : pasoActivo === "P03" ? (
            <div className="ed-config-inline" style={{ display: "grid", gap: "12px" }}>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                <span className="ed-badge accent">
                  ODS {String(datosActivos.ods_principal_numero ?? "—")}: {String(datosActivos.ods_principal_nombre ?? "")}
                </span>
                {Boolean(datosActivos.meta_ods_especifica) && (
                  <span className="ed-badge">Meta {String(datosActivos.meta_ods_especifica)}</span>
                )}
                {Boolean(datosActivos.linea_utp_vinculada) && (
                  <span className="ed-badge ok">Línea UTP: {String(datosActivos.linea_utp_vinculada)}</span>
                )}
              </div>
              <p style={{ margin: 0, fontSize: "13.5px", lineHeight: 1.65, color: "var(--ed-text)" }}>
                {String(datosActivos.argumento_alineacion || "")}
              </p>
            </div>
          ) : (
            <div className="ed-config-inline" style={{ display: "grid", gap: "12px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <span style={{ fontSize: "11px", fontWeight: 700, color: "var(--ed-accent)", textTransform: "uppercase" }}>
                  Título oficial delimitado
                </span>
                <span className="ed-badge ok">
                  {String(datosActivos.titulo_oficial || "").trim().split(/\s+/).filter(Boolean).length} palabras (máx. 20)
                </span>
              </div>
              <div style={{ fontSize: "17px", fontWeight: 700, lineHeight: 1.35, color: "var(--ed-text)" }}>
                {String(datosActivos.titulo_oficial || "Pendiente")}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "10px", fontSize: "13px" }}>
                <div>
                  <strong style={{ display: "block", fontSize: "11.5px", color: "var(--ed-muted)" }}>Variables confirmadas</strong>
                  <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", marginTop: "4px" }}>
                    {(Array.isArray(datosActivos.variables_confirmadas) ? datosActivos.variables_confirmadas : []).map(
                      (v: unknown, i: number) => (
                        <span key={i} className="ed-badge accent">{String(v)}</span>
                      ),
                    )}
                  </div>
                </div>
                <div>
                  <strong style={{ display: "block", fontSize: "11.5px", color: "var(--ed-muted)" }}>Unidad de análisis</strong>
                  <span>{String(datosActivos.unidad_analisis_confirmada || "—")}</span>
                </div>
                <div>
                  <strong style={{ display: "block", fontSize: "11.5px", color: "var(--ed-muted)" }}>Lugar y periodo</strong>
                  <span>
                    {String(datosActivos.lugar_confirmado || "—")} · {String(datosActivos.periodo_confirmado || "—")}
                  </span>
                </div>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", paddingTop: "6px" }}>
                <button type="button" className="ed-btn ed-btn-primary" onClick={alIrIntroduccion}>
                  Continuar a Introducción (P05) en el Editor →
                </button>
              </div>
            </div>
          )}
        </section>
      </div>
    </main>
  )
}

export default PantallaDefinicionTema
