import { useCallback, useEffect, useState } from "react"
import { IndicadorCarga } from "../base"
import { obtenerProyecto } from "../../api/proyectos"
import { obtenerEstadoRecorrido } from "../../api/recorridos"
import {
  listarConjuntosDatos,
  listarFiguras,
  listarRecetasTabla,
  listarVersionesConjuntoDatos,
  listarVersionesFigura,
  listarVersionesRecetaTabla,
  materializarTablaDesdePropuesta,
  obtenerURLVistaPreviaFigura,
  proponerArtefactoDesdeFuentes,
  type PropuestaArtefactoFuentes,
} from "../../api/investigacion"
import type {
  BloqueCapitulo,
  DocumentoFuente,
  EstadoRecorrido,
  FiguraInvestigacion,
  RecetaTabla,
  VersionFiguraInvestigacion,
  VersionRecetaTabla,
} from "../../api/tipos"
import {
  generarMermaidDesdeProyecto,
  type EstadoProyectoDiagramas,
  type OrientacionMermaid,
  type TipoDiagramaMermaid,
} from "../../funcionalidades/artefactos/EstudioDiagramasMermaid"
import { VisorDiagramaMermaid } from "./VisorDiagramaMermaid"

type ModoDatosFiguras = "diagramas" | "tablas_figuras" | "matriz_ia"

function generarUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID()
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === "x" ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

const OPCIONES_DIAGRAMA: Array<{ valor: TipoDiagramaMermaid; etiqueta: string }> = [
  { valor: "VARIABLES", etiqueta: "Variables e indicadores" },
  { valor: "CONSISTENCIA", etiqueta: "Matriz de consistencia" },
  { valor: "METODOLOGIA", etiqueta: "Flujo metodológico" },
  { valor: "ARQUITECTURA", etiqueta: "Arquitectura del sistema" },
  { valor: "ER", etiqueta: "Modelo Entidad-Relación" },
  { valor: "CLASES", etiqueta: "Diagrama de Clases" },
  { valor: "ESTADOS", etiqueta: "Diagrama de Estados" },
  { valor: "MINDMAP", etiqueta: "Mapa conceptual" },
  { valor: "SEM", etiqueta: "Modelo de rutas / SEM" },
  { valor: "SECUENCIA", etiqueta: "Diagrama de secuencia" },
  { valor: "PRISMA", etiqueta: "Embudo PRISMA" },
  { valor: "GANTT", etiqueta: "Cronograma Gantt" },
]

export function PanelDatosFigurasIA({
  idProyecto,
  tokenCsrf,
  puedeEscribir,
  fuentes = [],
  alInsertarBloque,
  alAbrirEstudioCompleto,
}: {
  idProyecto: string
  tokenCsrf: string
  puedeEscribir: boolean
  fuentes?: DocumentoFuente[]
  alInsertarBloque?: (bloque: BloqueCapitulo) => void
  alAbrirEstudioCompleto?: () => void
}) {
  const [modo, establecerModo] = useState<ModoDatosFiguras>("diagramas")
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [errorLocal, establecerErrorLocal] = useState<string | null>(null)

  // --- Estado: Diagramas Mermaid ---
  const [tipoDiagrama, establecerTipoDiagrama] = useState<TipoDiagramaMermaid>("VARIABLES")
  const [orientacion, establecerOrientacion] = useState<OrientacionMermaid>("TD")
  const [codigoMermaid, establecerCodigoMermaid] = useState("")
  const [proyectoDiagramas, establecerProyectoDiagramas] = useState<EstadoProyectoDiagramas | null>(null)
  const [recorridoDiagramas, establecerRecorridoDiagramas] = useState<EstadoRecorrido | null>(null)
  const [cargandoDiagrama, establecerCargandoDiagrama] = useState(false)

  // --- Estado: Tablas y figuras existentes ---
  const [cargandoArtefactos, establecerCargandoArtefactos] = useState(false)
  const [tablasConVersion, establecerTablasConVersion] = useState<
    Array<{ idConjuntoDatos: string; receta: RecetaTabla; ultima: VersionRecetaTabla | null }>
  >([])
  const [figurasConVersion, establecerFigurasConVersion] = useState<
    Array<{ idConjuntoDatos: string; figura: FiguraInvestigacion; ultima: VersionFiguraInvestigacion | null }>
  >([])

  // --- Estado: Matriz IA desde fuentes ---
  const fuentesVerificadas = fuentes.filter((f) => f.verification_status === "TEXT_CHECKED")
  const [fuentesElegidas, establecerFuentesElegidas] = useState<string[]>([])
  const [tipoArtefactoIA, establecerTipoArtefactoIA] = useState<"TABLE" | "FIGURE" | "MERMAID">("TABLE")
  const [instruccionIA, establecerInstruccionIA] = useState("")
  const [proponiendoIA, establecerProponiendoIA] = useState(false)
  const [materializando, establecerMaterializando] = useState(false)
  const [propuestaIA, establecerPropuestaIA] = useState<PropuestaArtefactoFuentes | null>(null)

  useEffect(() => {
    if (fuentesElegidas.length === 0 && fuentesVerificadas.length > 0) {
      establecerFuentesElegidas(fuentesVerificadas.slice(0, 3).map((f) => f.source_id))
    }
  }, [fuentesVerificadas.length])

  useEffect(() => {
    let cancelado = false
    establecerCargandoDiagrama(true)
    Promise.all([obtenerProyecto(idProyecto), obtenerEstadoRecorrido(idProyecto)])
      .then(([proj, rec]) => {
        if (cancelado) return
        const projDiag = proj as EstadoProyectoDiagramas
        establecerProyectoDiagramas(projDiag)
        establecerRecorridoDiagramas(rec)
        establecerCodigoMermaid(
          generarMermaidDesdeProyecto("VARIABLES", "TD", proj.title || proj.name, projDiag, rec),
        )
      })
      .catch(() => {
        if (!cancelado) {
          establecerCodigoMermaid(generarMermaidDesdeProyecto("VARIABLES", "TD", "Proyecto de Tesis", null, null))
        }
      })
      .finally(() => {
        if (!cancelado) establecerCargandoDiagrama(false)
      })
    return () => {
      cancelado = true
    }
  }, [idProyecto])

  const cargarTablasYFiguras = useCallback(async () => {
    establecerCargandoArtefactos(true)
    establecerErrorLocal(null)
    try {
      const conjuntos = await listarConjuntosDatos(idProyecto)
      const tablasAcumuladas: Array<{ idConjuntoDatos: string; receta: RecetaTabla; ultima: VersionRecetaTabla | null }> = []
      const figurasAcumuladas: Array<{ idConjuntoDatos: string; figura: FiguraInvestigacion; ultima: VersionFiguraInvestigacion | null }> = []

      for (const ds of conjuntos.slice(0, 4)) {
        const versionesDs = await listarVersionesConjuntoDatos(idProyecto, ds.dataset_id).catch(() => [])
        const ultimaDs = versionesDs[0]
        if (!ultimaDs) continue
        const recetas = await listarRecetasTabla(idProyecto, ds.dataset_id, ultimaDs.version_no).catch(() => [])
        for (const receta of recetas.slice(0, 6)) {
          const versionesTabla = await listarVersionesRecetaTabla(idProyecto, ds.dataset_id, receta.recipe_id).catch(() => [])
          const ultimaTabla = versionesTabla[0] ?? null
          tablasAcumuladas.push({ idConjuntoDatos: ds.dataset_id, receta, ultima: ultimaTabla })
          if (ultimaTabla) {
            const figs = await listarFiguras(idProyecto, ds.dataset_id, receta.recipe_id, ultimaTabla.version_no).catch(() => [])
            for (const figura of figs.slice(0, 6)) {
              const versionesFig = await listarVersionesFigura(idProyecto, ds.dataset_id, figura.figure_id).catch(() => [])
              figurasAcumuladas.push({
                idConjuntoDatos: ds.dataset_id,
                figura,
                ultima: versionesFig[0] ?? null,
              })
            }
          }
        }
      }
      establecerTablasConVersion(tablasAcumuladas)
      establecerFigurasConVersion(figurasAcumuladas)
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudieron cargar las tablas y figuras.")
    } finally {
      establecerCargandoArtefactos(false)
    }
  }, [idProyecto])

  useEffect(() => {
    if (modo === "tablas_figuras") {
      void cargarTablasYFiguras()
    }
  }, [modo, cargarTablasYFiguras])

  function regenerarDiagrama(nuevoTipo: TipoDiagramaMermaid, nuevaOrientacion: OrientacionMermaid) {
    const nombre = proyectoDiagramas?.title || proyectoDiagramas?.name || "Proyecto de Tesis"
    establecerCodigoMermaid(
      generarMermaidDesdeProyecto(nuevoTipo, nuevaOrientacion, nombre, proyectoDiagramas, recorridoDiagramas),
    )
  }

  function insertarDiagramaEnCapitulo(codigo: string, etiqueta: string) {
    if (!alInsertarBloque || !puedeEscribir || !codigo.trim()) return
    alInsertarBloque({
      type: "code_block",
      id: generarUuid(),
      text: codigo.trim(),
    })
    establecerAviso(`${etiqueta} insertado en el borrador del capítulo. Recuerda guardar la versión.`)
  }

  async function manejarProponerDesdeFuentes() {
    if (fuentesElegidas.length === 0) {
      establecerErrorLocal("Selecciona al menos una fuente verificada.")
      return
    }
    establecerProponiendoIA(true)
    establecerErrorLocal(null)
    establecerAviso(null)
    try {
      const resp = await proponerArtefactoDesdeFuentes(
        idProyecto,
        {
          source_ids: fuentesElegidas,
          artifact_kind: tipoArtefactoIA,
          prompt_text:
            instruccionIA.trim() ||
            (tipoArtefactoIA === "TABLE"
              ? "Extrae una tabla comparativa con autores, año, método y hallazgos clave."
              : tipoArtefactoIA === "FIGURE"
                ? "Extrae datos numéricos comparables y propón un gráfico claro."
                : "Sintetiza el flujo o arquitectura en un diagrama Mermaid claro en español."),
        },
        tokenCsrf,
      )
      establecerPropuestaIA(resp.proposal)
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo generar la propuesta desde fuentes.")
    } finally {
      establecerProponiendoIA(false)
    }
  }

  async function manejarMaterializarEInsertarPropuesta() {
    if (!propuestaIA || !alInsertarBloque || !puedeEscribir) return
    if (propuestaIA.artifact_kind === "MERMAID") {
      insertarDiagramaEnCapitulo(propuestaIA.diagrama_mermaid, "Diagrama IA")
      return
    }
    establecerMaterializando(true)
    establecerErrorLocal(null)
    try {
      const resp = await materializarTablaDesdePropuesta(
        idProyecto,
        {
          name: propuestaIA.title || "Tabla desde fuentes",
          description: propuestaIA.summary || "",
          columns: propuestaIA.columns,
          rows: propuestaIA.rows,
          idempotency_key: generarUuid(),
          chart_spec:
            propuestaIA.artifact_kind === "FIGURE" && propuestaIA.x_column && propuestaIA.y_column
              ? {
                  chart_type: propuestaIA.chart_type || "BAR",
                  x_column: propuestaIA.x_column,
                  y_column: propuestaIA.y_column,
                  title: propuestaIA.title || "Figura comparativa",
                }
              : null,
        },
        tokenCsrf,
      )
      const tablaVersionId = typeof resp.table?.version_id === "string" ? resp.table.version_id : ""
      const tablaSha = typeof resp.table?.result_sha256 === "string" ? resp.table.result_sha256 : ""
      const figVersionId = typeof resp.figure?.version_id === "string" ? resp.figure.version_id : ""
      const figSha = typeof resp.figure?.output_sha256 === "string" ? resp.figure.output_sha256 : ""

      if (propuestaIA.artifact_kind === "FIGURE" && figVersionId && figSha) {
        alInsertarBloque({
          type: "figure",
          id: generarUuid(),
          figure_version_id: figVersionId,
          output_sha256: figSha,
          caption: propuestaIA.title || "Figura generada con IA",
        })
        establecerAviso("Figura materializada e insertada en el capítulo actual.")
      } else if (tablaVersionId && tablaSha) {
        alInsertarBloque({
          type: "data_table",
          id: generarUuid(),
          table_version_id: tablaVersionId,
          result_sha256: tablaSha,
          caption: propuestaIA.title || "Tabla comparativa",
        })
        establecerAviso("Tabla materializada e insertada en el capítulo actual.")
      } else {
        establecerAviso("Artefacto materializado en Datos y figuras.")
      }
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo materializar el artefacto.")
    } finally {
      establecerMaterializando(false)
    }
  }

  return (
    <div className="ia-panel">
      <div className="ia-cabecera">
        <div className="ia-cabecera-fila">
          <strong className="ia-cabecera-titulo">✦ Datos, figuras y diagramas</strong>
          {alAbrirEstudioCompleto && (
            <button
              type="button"
              className="texto-enlace"
              style={{ fontSize: "11px" }}
              onClick={alAbrirEstudioCompleto}
            >
              Estudio completo ↗
            </button>
          )}
        </div>
        <p className="ia-subtitulo-gobernanza">
          Genera o inserta artefactos visuales directamente en el capítulo activo.
        </p>
      </div>

      <div className="ed-segmented" style={{ width: "100%" }} role="group" aria-label="Modo de Datos y figuras">
        <button
          type="button"
          className={modo === "diagramas" ? "activo" : ""}
          style={{ flex: 1, fontSize: "11px", padding: "5px 6px" }}
          onClick={() => establecerModo("diagramas")}
        >
          Diagramas
        </button>
        <button
          type="button"
          className={modo === "tablas_figuras" ? "activo" : ""}
          style={{ flex: 1, fontSize: "11px", padding: "5px 6px" }}
          onClick={() => establecerModo("tablas_figuras")}
        >
          Tablas y figuras
        </button>
        <button
          type="button"
          className={modo === "matriz_ia" ? "activo" : ""}
          style={{ flex: 1, fontSize: "11px", padding: "5px 6px" }}
          onClick={() => establecerModo("matriz_ia")}
        >
          Matriz IA
        </button>
      </div>

      {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
      {aviso && <div className="aviso" role="status">{aviso}</div>}

      {modo === "diagramas" && (
        <div style={{ display: "grid", gap: "8px" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: "6px" }}>
            <select
              className="ia-select-editorial"
              aria-label="Tipo de diagrama"
              value={tipoDiagrama}
              onChange={(e) => {
                const next = e.target.value as TipoDiagramaMermaid
                establecerTipoDiagrama(next)
                regenerarDiagrama(next, orientacion)
              }}
            >
              {OPCIONES_DIAGRAMA.map((op) => (
                <option key={op.valor} value={op.valor}>{op.etiqueta}</option>
              ))}
            </select>
            <select
              className="ia-select-editorial"
              aria-label="Orientación del diagrama"
              value={orientacion}
              style={{ width: "auto" }}
              onChange={(e) => {
                const next = e.target.value as OrientacionMermaid
                establecerOrientacion(next)
                regenerarDiagrama(tipoDiagrama, next)
              }}
            >
              <option value="TD">Vertical</option>
              <option value="LR">Horizontal</option>
            </select>
          </div>

          <div className="ia-artefacto-card">
            {cargandoDiagrama ? (
              <span style={{ fontSize: "11.5px", color: "var(--ed-muted)" }}><IndicadorCarga>Cargando datos del proyecto…</IndicadorCarga></span>
            ) : (
              <VisorDiagramaMermaid codigo={codigoMermaid} />
            )}
          </div>

          <details className="ia-config-acordeon">
            <summary>
              <span>Editar código Mermaid</span>
            </summary>
            <div className="ia-config-cuerpo">
              <textarea
                aria-label="Código Mermaid"
                className="ia-select-editorial"
                rows={5}
                value={codigoMermaid}
                onChange={(e) => establecerCodigoMermaid(e.target.value)}
                style={{ fontFamily: "var(--ed-mono, monospace)", fontSize: "11px" }}
              />
            </div>
          </details>

          <button
            type="button"
            className="ed-btn ed-btn-primary"
            disabled={!puedeEscribir || !alInsertarBloque || !codigoMermaid.trim()}
            onClick={() => insertarDiagramaEnCapitulo(codigoMermaid, "Diagrama")}
          >
            Insertar en este capítulo
          </button>
        </div>
      )}

      {modo === "tablas_figuras" && (
        <div style={{ display: "grid", gap: "8px" }}>
          {cargandoArtefactos ? (
            <div style={{ fontSize: "12px", color: "var(--ed-muted)" }}><IndicadorCarga>Cargando artefactos del proyecto…</IndicadorCarga></div>
          ) : tablasConVersion.length === 0 && figurasConVersion.length === 0 ? (
            <div className="ia-artefacto-card">
              <p style={{ margin: 0, fontSize: "12px", color: "var(--ed-muted)" }}>
                Aún no hay tablas ni figuras creadas. Puedes generar una en <strong>Matriz IA</strong> o subir CSVs en el estudio completo.
              </p>
            </div>
          ) : (
            <>
              {tablasConVersion.map(({ receta, ultima }) => (
                <article key={receta.recipe_id} className="ia-artefacto-card">
                  <div className="ia-cabecera-fila">
                    <strong style={{ fontSize: "12px" }}>Tabla: {receta.name}</strong>
                    <span className="ed-badge">
                      {ultima ? `${ultima.row_count} filas · ${ultima.result_columns.length} cols` : "Sin versión"}
                    </span>
                  </div>
                  {ultima && alInsertarBloque && (
                    <button
                      type="button"
                      className="ed-btn ed-btn-ghost"
                      style={{ height: "28px", fontSize: "11.5px", justifySelf: "start" }}
                      disabled={!puedeEscribir}
                      onClick={() => {
                        alInsertarBloque({
                          type: "data_table",
                          id: generarUuid(),
                          table_version_id: ultima.version_id,
                          result_sha256: ultima.result_sha256,
                          caption: receta.name,
                        })
                        establecerAviso(`Tabla "${receta.name}" insertada en el capítulo.`)
                      }}
                    >
                      Insertar en este capítulo
                    </button>
                  )}
                </article>
              ))}

              {figurasConVersion.map(({ idConjuntoDatos, figura, ultima }) => (
                <article key={figura.figure_id} className="ia-artefacto-card">
                  <div className="ia-cabecera-fila">
                    <strong style={{ fontSize: "12px" }}>Figura: {figura.name}</strong>
                    <span className="ed-badge">{ultima ? `v${ultima.version_no}` : "Sin versión"}</span>
                  </div>
                  {ultima && (
                    <img
                      src={obtenerURLVistaPreviaFigura(idProyecto, idConjuntoDatos, figura.figure_id, ultima.version_no)}
                      alt={figura.name}
                      className="ia-miniatura-figura"
                      loading="lazy"
                    />
                  )}
                  {ultima && alInsertarBloque && (
                    <button
                      type="button"
                      className="ed-btn ed-btn-ghost"
                      style={{ height: "28px", fontSize: "11.5px", justifySelf: "start" }}
                      disabled={!puedeEscribir}
                      onClick={() => {
                        alInsertarBloque({
                          type: "figure",
                          id: generarUuid(),
                          figure_version_id: ultima.version_id,
                          output_sha256: ultima.output_sha256,
                          caption: figura.name,
                        })
                        establecerAviso(`Figura "${figura.name}" insertada en el capítulo.`)
                      }}
                    >
                      Insertar en este capítulo
                    </button>
                  )}
                </article>
              ))}
            </>
          )}
        </div>
      )}

      {modo === "matriz_ia" && (
        <div style={{ display: "grid", gap: "8px" }}>
          <select
            className="ia-select-editorial"
            aria-label="Tipo de artefacto a proponer"
            value={tipoArtefactoIA}
            onChange={(e) => establecerTipoArtefactoIA(e.target.value as "TABLE" | "FIGURE" | "MERMAID")}
          >
            <option value="TABLE">Tabla comparativa de antecedentes</option>
            <option value="FIGURE">Figura estadística desde fuentes</option>
            <option value="MERMAID">Diagrama metodológico Mermaid</option>
          </select>

          <div className="ia-artefacto-card" style={{ gap: "6px" }}>
            <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)" }}>
              Fuentes verificadas ({fuentesElegidas.length}/{fuentesVerificadas.length})
            </span>
            {fuentesVerificadas.length === 0 ? (
              <span style={{ fontSize: "11.5px", color: "var(--ed-muted)" }}>
                Sube y verifica un PDF en Fuentes para generar matrices o gráficos.
              </span>
            ) : (
              <div style={{ display: "grid", gap: "4px", maxHeight: "110px", overflowY: "auto" }}>
                {fuentesVerificadas.map((f) => (
                  <label key={f.source_id} style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "11.5px" }}>
                    <input
                      type="checkbox"
                      checked={fuentesElegidas.includes(f.source_id)}
                      onChange={(e) => {
                        establecerFuentesElegidas((prev) =>
                          e.target.checked ? [...prev, f.source_id] : prev.filter((id) => id !== f.source_id),
                        )
                      }}
                    />
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {f.display_label || f.title || f.original_filename || f.source_id}
                    </span>
                  </label>
                ))}
              </div>
            )}
          </div>

          <div className="ia-compositor">
            <textarea
              rows={2}
              value={instruccionIA}
              onChange={(e) => establecerInstruccionIA(e.target.value)}
              placeholder="Ej. Comparar muestra, variables y resultados de los estudios…"
            />
            <div className="ia-compositor-pie">
              <span style={{ fontSize: "11px", color: "var(--ed-muted)" }}>
                {tipoArtefactoIA === "TABLE" ? "Tabla" : tipoArtefactoIA === "FIGURE" ? "Figura" : "Diagrama"}
              </span>
              <button
                type="button"
                className="ed-btn ed-btn-primary"
                disabled={proponiendoIA || fuentesElegidas.length === 0}
                onClick={() => void manejarProponerDesdeFuentes()}
              >
                {proponiendoIA ? "Proponiendo…" : "Proponer con IA"}
              </button>
            </div>
          </div>

          {propuestaIA && (
            <article className="ia-estado-tarjeta">
              <strong style={{ fontSize: "12px" }}>{propuestaIA.title}</strong>
              {propuestaIA.summary && (
                <p style={{ margin: 0, fontSize: "11.5px", color: "var(--ed-muted)" }}>{propuestaIA.summary}</p>
              )}
              {propuestaIA.artifact_kind === "MERMAID" && propuestaIA.diagrama_mermaid ? (
                <VisorDiagramaMermaid codigo={propuestaIA.diagrama_mermaid} />
              ) : propuestaIA.columns.length > 0 ? (
                <div style={{ fontSize: "11px", color: "var(--ed-muted)" }}>
                  {propuestaIA.rows.length} filas · {propuestaIA.columns.join(", ")}
                </div>
              ) : null}
              {puedeEscribir && alInsertarBloque && (
                <button
                  type="button"
                  className="ed-btn ed-btn-primary"
                  disabled={materializando}
                  onClick={() => void manejarMaterializarEInsertarPropuesta()}
                >
                  {materializando ? "Materializando…" : "Insertar en este capítulo"}
                </button>
              )}
            </article>
          )}
        </div>
      )}
    </div>
  )
}
