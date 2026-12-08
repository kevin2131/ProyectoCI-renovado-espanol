import { useEffect, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import { guardarDocumentoCapitulo, obtenerDocumentoCapitulo } from "../../api/capitulos"
import { listarFuentes } from "../../api/fuentes"
import {
  materializarTablaDesdePropuesta,
  proponerArtefactoDesdeFuentes,
  type CitaPropuestaArtefacto,
} from "../../api/investigacion"
import type { DocumentoFuente } from "../../api/tipos"
import { VisorDiagramaMermaid } from "../../aplicacion/editor/VisorDiagramaMermaid"

type TipoArtefactoIA = "TABLE" | "FIGURE" | "MERMAID"
type TipoGraficoIA = "BAR" | "HORIZONTAL_BAR" | "LINE" | "SCATTER" | "HISTOGRAM" | "BOXPLOT" | "PIE"

type PropsEstudioArtefactosFuentesIA = {
  idProyecto: string
  puedeEscribir: boolean
  tokenCsrf?: string
  alMaterializarTabla?: () => Promise<void> | void
}

const PROMPTS_BASE: Record<TipoArtefactoIA, string> = {
  TABLE:
    "Extrae una tabla comparativa estructurada con los autores/estudios, año, enfoque o variables clave, muestra o alcance, y resultados principales reportados en los pasajes seleccionados.",
  FIGURE:
    "Extrae los datos numéricos comparables presentes en las fuentes seleccionadas y propón una tabla limpia junto con el tipo de gráfico estadístico más adecuado (barras, líneas o dispersión) para visualizarlos.",
  MERMAID:
    "Sintetiza el flujo metodológico, arquitectura o relación causal descrita en las fuentes seleccionadas en un diagrama claro (flowchart TD) con etiquetas breves en español.",
}

const ETIQUETAS_GRAFICO: Array<{ valor: TipoGraficoIA; etiqueta: string }> = [
  { valor: "BAR", etiqueta: "Barras verticales" },
  { valor: "HORIZONTAL_BAR", etiqueta: "Barras horizontales" },
  { valor: "LINE", etiqueta: "Líneas" },
  { valor: "SCATTER", etiqueta: "Dispersión" },
  { valor: "HISTOGRAM", etiqueta: "Histograma" },
  { valor: "BOXPLOT", etiqueta: "Diagrama de caja" },
  { valor: "PIE", etiqueta: "Sectores" },
]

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

export function EstudioArtefactosFuentesIA({
  idProyecto,
  puedeEscribir,
  tokenCsrf,
  alMaterializarTabla,
}: PropsEstudioArtefactosFuentesIA) {
  const [fuentes, establecerFuentes] = useState<DocumentoFuente[]>([])
  const [cargandoFuentes, establecerCargandoFuentes] = useState(true)
  const [fuentesSeleccionadas, establecerFuentesSeleccionadas] = useState<string[]>([])
  const [tipoArtefacto, establecerTipoArtefacto] = useState<TipoArtefactoIA>("TABLE")
  const [promptTexto, establecerPromptTexto] = useState(PROMPTS_BASE.TABLE)

  const [generando, establecerGenerando] = useState(false)
  const [materializando, establecerMaterializando] = useState(false)
  const [insertandoMermaid, establecerInsertandoMermaid] = useState(false)
  const [errorLocal, establecerErrorLocal] = useState<string | null>(null)
  const [avisoExito, establecerAvisoExito] = useState<string | null>(null)

  const [tituloPropuesta, establecerTituloPropuesta] = useState("")
  const [resumenPropuesta, establecerResumenPropuesta] = useState("")
  const [columnas, establecerColumnas] = useState<string[]>([])
  const [filas, establecerFilas] = useState<Array<Record<string, string>>>([])
  const [tipoGrafico, establecerTipoGrafico] = useState<TipoGraficoIA | "">("")
  const [columnaX, establecerColumnaX] = useState("")
  const [columnaY, establecerColumnaY] = useState("")
  const [diagramaMermaid, establecerDiagramaMermaid] = useState("")
  const [citasPropuesta, establecerCitasPropuesta] = useState<CitaPropuestaArtefacto[]>([])
  const [metaModelo, establecerMetaModelo] = useState<{ provider: string; model: string } | null>(null)
  const [capituloDestino, establecerCapituloDestino] = useState(2)
  const [tienePropuesta, establecerTienePropuesta] = useState(false)

  useEffect(() => {
    let cancelado = false
    async function cargarFuentes() {
      establecerCargandoFuentes(true)
      try {
        const lista = await listarFuentes(idProyecto)
        if (cancelado) return
        const verificadas = lista.filter((f) => f.verification_status === "TEXT_CHECKED")
        establecerFuentes(verificadas)
        if (verificadas.length > 0) {
          establecerFuentesSeleccionadas(verificadas.slice(0, 3).map((f) => f.source_id))
        }
      } catch (causa) {
        if (!cancelado) {
          establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudieron cargar las fuentes verificadas.")
        }
      } finally {
        if (!cancelado) establecerCargandoFuentes(false)
      }
    }
    void cargarFuentes()
    return () => {
      cancelado = true
    }
  }, [idProyecto])

  function cambiarTipoArtefacto(nuevoTipo: TipoArtefactoIA) {
    const promptAnteriorPorDefecto = PROMPTS_BASE[tipoArtefacto]
    establecerTipoArtefacto(nuevoTipo)
    if (!promptTexto.trim() || promptTexto.trim() === promptAnteriorPorDefecto.trim()) {
      establecerPromptTexto(PROMPTS_BASE[nuevoTipo])
    }
  }

  function alternarFuente(sourceId: string) {
    establecerFuentesSeleccionadas((prev) =>
      prev.includes(sourceId) ? prev.filter((id) => id !== sourceId) : [...prev, sourceId],
    )
  }

  async function manejarGenerarPropuesta() {
    if (fuentesSeleccionadas.length === 0) {
      establecerErrorLocal("Selecciona al menos un PDF con texto verificado.")
      return
    }
    if (!promptTexto.trim()) {
      establecerErrorLocal("Describe qué información deseas extraer o graficar.")
      return
    }
    establecerGenerando(true)
    establecerErrorLocal(null)
    establecerAvisoExito(null)
    try {
      const resp = await proponerArtefactoDesdeFuentes(
        idProyecto,
        {
          source_ids: fuentesSeleccionadas,
          prompt_text: promptTexto.trim(),
          artifact_kind: tipoArtefacto,
        },
        tokenCsrf ?? "",
      )
      const p = resp.proposal
      establecerTituloPropuesta(p.title || "Artefacto propuesto desde fuentes")
      establecerResumenPropuesta(p.summary || "")
      const cols = Array.isArray(p.columns) ? p.columns : []
      establecerColumnas(cols)
      establecerFilas(
        (Array.isArray(p.rows) ? p.rows : []).map((fila) => {
          const obj: Record<string, string> = {}
          for (const col of cols) {
            const val = fila?.[col]
            obj[col] = val == null ? "" : String(val)
          }
          return obj
        }),
      )
      establecerTipoGrafico((p.chart_type as TipoGraficoIA | "") || (tipoArtefacto === "FIGURE" ? "BAR" : ""))
      establecerColumnaX(p.x_column || cols[0] || "")
      establecerColumnaY(p.y_column || cols[1] || "")
      establecerDiagramaMermaid(p.diagrama_mermaid || "")
      establecerCitasPropuesta(Array.isArray(p.source_citations) ? p.source_citations : [])
      establecerMetaModelo({ provider: resp.provider, model: resp.model })
      establecerTienePropuesta(true)
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo generar la propuesta desde fuentes.")
    } finally {
      establecerGenerando(false)
    }
  }

  function actualizarCelda(indiceFila: number, columna: string, valor: string) {
    establecerFilas((prev) =>
      prev.map((fila, idx) => (idx === indiceFila ? { ...fila, [columna]: valor } : fila)),
    )
  }

  function agregarFila() {
    if (columnas.length === 0) return
    const nueva: Record<string, string> = {}
    for (const col of columnas) nueva[col] = ""
    establecerFilas((prev) => [...prev, nueva])
  }

  function eliminarFila(indiceFila: number) {
    establecerFilas((prev) => prev.filter((_, idx) => idx !== indiceFila))
  }

  async function manejarMaterializarTabla(conGrafico: boolean) {
    if (!puedeEscribir) return
    if (columnas.length === 0 || filas.length === 0) {
      establecerErrorLocal("La tabla debe tener al menos una columna y una fila para materializarse.")
      return
    }
    establecerMaterializando(true)
    establecerErrorLocal(null)
    establecerAvisoExito(null)
    try {
      const filasConvertidas = filas.map((fila) => {
        const salida: Record<string, unknown> = {}
        for (const col of columnas) {
          const raw = (fila[col] ?? "").trim()
          const num = raw !== "" && !Number.isNaN(Number(raw)) ? Number(raw) : raw
          salida[col] = num
        }
        return salida
      })

      const chartSpec =
        conGrafico && tipoGrafico && columnaX && columnaY
          ? {
              chart_type: tipoGrafico,
              x_column: columnaX,
              y_column: columnaY,
              title: tituloPropuesta.trim() || "Figura generada desde fuentes",
              x_label: columnaX,
              y_label: columnaY,
              alt_text: `Gráfico ${tipoGrafico} de ${columnaY} según ${columnaX}`,
            }
          : null

      const resp = await materializarTablaDesdePropuesta(
        idProyecto,
        {
          name: tituloPropuesta.trim() || "Tabla desde fuentes",
          columns: columnas,
          rows: filasConvertidas,
          idempotency_key: generarUuid(),
          description: resumenPropuesta.trim(),
          chart_spec: chartSpec,
          accept_truncated_input: true,
        },
        tokenCsrf ?? "",
      )
      if (alMaterializarTabla) {
        await alMaterializarTabla()
      }
      establecerAvisoExito(
        resp.figure
          ? "Tabla y figura PNG materializadas con SHA-256. Ya aparecen en las pestañas 1–3 y puedes insertarlas en /editor."
          : "Tabla académica materializada como dataset y receta verificable. Ya aparece en las pestañas 1–2 y en /editor.",
      )
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo materializar la tabla en el repositorio.")
    } finally {
      establecerMaterializando(false)
    }
  }

  async function manejarInsertarMermaidEnCapitulo() {
    if (!puedeEscribir || !diagramaMermaid.trim()) return
    establecerInsertandoMermaid(true)
    establecerErrorLocal(null)
    establecerAvisoExito(null)
    try {
      const doc = await obtenerDocumentoCapitulo(idProyecto, capituloDestino)
      const bloquesActuales = Array.isArray(doc.content_tree?.blocks) ? doc.content_tree.blocks : []
      const citasParaGuardar = (doc.citations ?? []).map((c) => ({
        group_id: c.group_id,
        block_id: c.block_id,
        position: c.position,
        sources: (c.sources ?? []).map((s) => ({
          source_id: s.source_id,
          locator: s.locator ?? "",
        })),
      }))
      const nuevoBloque = {
        type: "code_block" as const,
        id: generarUuid(),
        text: diagramaMermaid.trim(),
      }
      await guardarDocumentoCapitulo(
        idProyecto,
        capituloDestino,
        {
          content_tree: {
            schema_version: doc.content_tree?.schema_version ?? 2,
            blocks: [...bloquesActuales, nuevoBloque],
          },
          citations: citasParaGuardar,
          expected_version: doc.document_version,
          idempotency_key: generarUuid(),
        },
        tokenCsrf ?? "",
      )
      establecerAvisoExito(`Diagrama insertado en el Capítulo ${capituloDestino}. Ábrelo en el Editor para verlo y exportarlo a Word.`)
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo insertar el diagrama en el capítulo.")
    } finally {
      establecerInsertandoMermaid(false)
    }
  }

  return (
    <div className="pestana-contenido" style={{ display: "grid", gap: "14px" }}>
      <div
        style={{
          padding: "12px 14px",
          borderRadius: "8px",
          background: "var(--ed-surface-subtle, #fafafa)",
          border: "1px solid var(--ed-border, #d4d4d4)",
          display: "grid",
          gap: "10px",
        }}
      >
        <div>
          <h3 style={{ margin: "0 0 4px" }}>Asistente de Artefactos desde tus Fuentes PDF</h3>
          <p style={{ margin: 0, fontSize: "12.5px", color: "var(--ed-text-secondary, #545454)" }}>
            Selecciona tus PDFs verificados, edita la instrucción en lenguaje natural y revisa visualmente la tabla, figura o diagrama antes de guardarlo.
          </p>
        </div>

        <div style={{ display: "grid", gap: "6px" }}>
          <strong style={{ fontSize: "12.5px" }}>1. Fuentes verificadas disponibles ({fuentes.length}):</strong>
          {cargandoFuentes ? (
            <span style={{ fontSize: "12px", color: "var(--ed-muted, #737373)" }}><IndicadorCarga>Cargando fuentes verificadas…</IndicadorCarga></span>
          ) : fuentes.length === 0 ? (
            <div style={{ fontSize: "12px", color: "var(--ed-warn, #92400e)", background: "var(--ed-warn-soft, #fffbeb)", border: "1px solid var(--ed-border-strong, #fde68a)", padding: "8px 10px", borderRadius: "6px" }}>
              Aún no hay PDFs con texto verificado en este proyecto. Sube e indexa al menos un PDF en <strong>Biblioteca científica</strong> para generar tablas o diagramas desde tus fuentes.
            </div>
          ) : (
            <div style={{ display: "grid", gap: "4px", maxHeight: "150px", overflowY: "auto", padding: "6px 8px", background: "var(--ed-surface, #ffffff)", borderRadius: "6px", border: "1px solid var(--ed-border, #e7e7e7)" }}>
              {fuentes.map((f) => {
                const marcada = fuentesSeleccionadas.includes(f.source_id)
                return (
                  <label key={f.source_id} style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "12.5px", cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={marcada}
                      onChange={() => alternarFuente(f.source_id)}
                    />
                    <span>
                      <strong>{f.display_label || f.title || f.original_filename || "Fuente sin título"}</strong>
                      {f.physical_page_count ? ` (${f.physical_page_count} p.)` : ""}
                    </span>
                  </label>
                )
              })}
            </div>
          )}
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
          <strong style={{ fontSize: "12.5px" }}>2. Qué deseas construir:</strong>
          {(
            [
              { id: "TABLE", etiqueta: "Tabla académica" },
              { id: "FIGURE", etiqueta: "Tabla + Figura PNG" },
              { id: "MERMAID", etiqueta: "Diagrama visual" },
            ] as const
          ).map((op) => (
            <button
              key={op.id}
              type="button"
              className={`pestana-boton-compacto ${tipoArtefacto === op.id ? "activo" : ""}`}
              onClick={() => cambiarTipoArtefacto(op.id)}
            >
              {op.etiqueta}
            </button>
          ))}
        </div>

        <div style={{ display: "grid", gap: "6px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
            <label htmlFor="prompt-artefacto-fuentes" style={{ fontSize: "12.5px", fontWeight: 600 }}>
              3. Instrucción para la IA (editable):
            </label>
            <button
              type="button"
              className="boton boton-secundario"
              style={{ fontSize: "11px", padding: "3px 8px" }}
              onClick={() => establecerPromptTexto(PROMPTS_BASE[tipoArtefacto])}
            >
              Restaurar instrucción base
            </button>
          </div>
          <textarea
            id="prompt-artefacto-fuentes"
            rows={3}
            value={promptTexto}
            onChange={(e) => establecerPromptTexto(e.target.value)}
            placeholder="Describe qué tabla, gráfico o diagrama necesitas a partir de tus fuentes…"
            style={{ width: "100%", padding: "8px", borderRadius: "6px", border: "1px solid var(--ed-border, #d4d4d4)", fontSize: "12.5px" }}
          />
        </div>

        <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
          <button
            type="button"
            className="boton boton-principal"
            disabled={generando || !puedeEscribir || fuentes.length === 0}
            onClick={() => void manejarGenerarPropuesta()}
          >
            {generando ? "Analizando fuentes y estructurando…" : "Proponer artefacto desde fuentes"}
          </button>
          {metaModelo && (
            <span style={{ fontSize: "11.5px", color: "var(--ed-muted, #737373)" }}>
              Generado con {metaModelo.provider} / {metaModelo.model}
            </span>
          )}
        </div>
      </div>

      {errorLocal && (
        <div className="alerta alerta-error" role="alert">
          {errorLocal}
        </div>
      )}
      {avisoExito && (
        <div className="alerta alerta-exito" role="status">
          {avisoExito}
        </div>
      )}

      {tienePropuesta && (
        <div
          style={{
            padding: "14px",
            borderRadius: "8px",
            background: "var(--ed-surface, #ffffff)",
            border: "1px solid var(--ed-border, #d4d4d4)",
            display: "grid",
            gap: "12px",
          }}
        >
          <div style={{ display: "grid", gap: "6px" }}>
            <label style={{ fontSize: "12px", fontWeight: 600 }}>
              Título del artefacto:
              <input
                type="text"
                value={tituloPropuesta}
                onChange={(e) => establecerTituloPropuesta(e.target.value)}
                style={{ width: "100%", marginTop: "4px", padding: "6px 8px", borderRadius: "6px", border: "1px solid var(--ed-border, #d4d4d4)" }}
              />
            </label>
            {resumenPropuesta && (
              <p style={{ margin: 0, fontSize: "12px", color: "var(--ed-text-secondary, #545454)" }}>{resumenPropuesta}</p>
            )}
          </div>

          {tipoArtefacto !== "MERMAID" && (
            <div style={{ display: "grid", gap: "8px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                <strong style={{ fontSize: "12.5px" }}>Vista previa editable de la tabla ({filas.length} filas):</strong>
                <button
                  type="button"
                  className="boton boton-secundario"
                  style={{ fontSize: "11.5px", padding: "4px 10px" }}
                  onClick={agregarFila}
                  disabled={columnas.length === 0}
                >
                  + Agregar fila
                </button>
              </div>

              {columnas.length === 0 ? (
                <p style={{ margin: 0, fontSize: "12px", color: "var(--ed-muted, #737373)" }}>
                  La IA no devolvió columnas tabulares para esta solicitud. Prueba afinando la instrucción.
                </p>
              ) : (
                <div style={{ overflowX: "auto", border: "1px solid var(--ed-border, #e7e7e7)", borderRadius: "6px" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
                    <thead>
                      <tr style={{ background: "var(--ed-surface-subtle, #f4f4f4)" }}>
                        {columnas.map((col, idxCol) => (
                          <th key={`${col}-${idxCol}`} style={{ padding: "6px 8px", borderBottom: "1px solid var(--ed-border, #d4d4d4)", textAlign: "left" }}>
                            {col}
                          </th>
                        ))}
                        <th style={{ padding: "6px 8px", borderBottom: "1px solid var(--ed-border, #d4d4d4)", width: "70px" }}>Acción</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filas.map((fila, idxFila) => (
                        <tr key={idxFila} style={{ borderBottom: "1px solid var(--ed-border, #e7e7e7)" }}>
                          {columnas.map((col) => (
                            <td key={col} style={{ padding: "4px 6px" }}>
                              <input
                                type="text"
                                value={fila[col] ?? ""}
                                onChange={(e) => actualizarCelda(idxFila, col, e.target.value)}
                                style={{ width: "100%", minWidth: "110px", padding: "4px 6px", border: "1px solid var(--ed-border, #e7e7e7)", borderRadius: "4px", fontSize: "12px" }}
                              />
                            </td>
                          ))}
                          <td style={{ padding: "4px 6px", textAlign: "center" }}>
                            <button
                              type="button"
                              className="boton boton-secundario"
                              style={{ fontSize: "11px", padding: "2px 6px" }}
                              onClick={() => eliminarFila(idxFila)}
                            >
                              Quitar
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {(tipoArtefacto === "FIGURE" || tipoGrafico) && columnas.length >= 2 && (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "8px", padding: "10px", background: "var(--ed-surface-subtle, #fafafa)", borderRadius: "6px", border: "1px solid var(--ed-border, #e7e7e7)" }}>
                  <label style={{ fontSize: "12px" }}>
                    Tipo de gráfico PNG:
                    <select
                      value={tipoGrafico}
                      onChange={(e) => establecerTipoGrafico(e.target.value as TipoGraficoIA | "")}
                      style={{ width: "100%", marginTop: "4px", padding: "5px", borderRadius: "4px" }}
                    >
                      <option value="">Solo tabla (sin figura)</option>
                      {ETIQUETAS_GRAFICO.map((g) => (
                        <option key={g.valor} value={g.valor}>
                          {g.etiqueta}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label style={{ fontSize: "12px" }}>
                    Eje X / Categoría:
                    <select
                      value={columnaX}
                      onChange={(e) => establecerColumnaX(e.target.value)}
                      style={{ width: "100%", marginTop: "4px", padding: "5px", borderRadius: "4px" }}
                    >
                      {columnas.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label style={{ fontSize: "12px" }}>
                    Eje Y / Valor numérico:
                    <select
                      value={columnaY}
                      onChange={(e) => establecerColumnaY(e.target.value)}
                      style={{ width: "100%", marginTop: "4px", padding: "5px", borderRadius: "4px" }}
                    >
                      {columnas.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              )}

              <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                <button
                  type="button"
                  className="boton boton-principal"
                  disabled={materializando || !puedeEscribir || columnas.length === 0 || filas.length === 0}
                  onClick={() => void manejarMaterializarTabla(Boolean(tipoGrafico && columnaX && columnaY))}
                >
                  {materializando
                    ? <IndicadorCarga>Guardando artefacto…</IndicadorCarga>
                    : tipoGrafico && columnaX && columnaY
                      ? "Materializar Tabla y Figura PNG"
                      : "Materializar Tabla verificable"}
                </button>
              </div>
            </div>
          )}

          {tipoArtefacto === "MERMAID" && diagramaMermaid.trim() && (
            <div style={{ display: "grid", gap: "10px" }}>
              <VisorDiagramaMermaid
                codigo={diagramaMermaid}
                titulo={tituloPropuesta || "Diagrama propuesto desde fuentes"}
              />
              <details style={{ fontSize: "12px" }}>
                <summary style={{ cursor: "pointer", color: "var(--ed-text-secondary, #545454)" }}>Ajuste avanzado del diagrama (opcional)</summary>
                <textarea
                  rows={5}
                  value={diagramaMermaid}
                  onChange={(e) => establecerDiagramaMermaid(e.target.value)}
                  style={{ width: "100%", marginTop: "6px", fontFamily: "monospace", fontSize: "12px", padding: "8px", borderRadius: "6px", border: "1px solid var(--ed-border, #d4d4d4)" }}
                />
              </details>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
                <label style={{ fontSize: "12px", display: "flex", alignItems: "center", gap: "6px" }}>
                  Insertar en Capítulo:
                  <select
                    value={capituloDestino}
                    onChange={(e) => establecerCapituloDestino(Number(e.target.value))}
                    style={{ padding: "4px 6px", borderRadius: "4px" }}
                  >
                    {[1, 2, 3, 4, 5, 6].map((n) => (
                      <option key={n} value={n}>
                        Capítulo {n}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="boton boton-principal"
                  disabled={insertandoMermaid || !puedeEscribir}
                  onClick={() => void manejarInsertarMermaidEnCapitulo()}
                >
                  {insertandoMermaid ? "Insertando…" : `Insertar en Capítulo ${capituloDestino}`}
                </button>
              </div>
            </div>
          )}

          {citasPropuesta.length > 0 && (
            <div style={{ borderTop: "1px solid var(--ed-border, #e7e7e7)", paddingTop: "10px", display: "grid", gap: "6px" }}>
              <strong style={{ fontSize: "12px" }}>Evidencia y páginas citadas por la propuesta ({citasPropuesta.length}):</strong>
              <ul style={{ margin: 0, paddingLeft: "18px", fontSize: "11.5px", color: "var(--ed-text-secondary, #404040)", display: "grid", gap: "4px" }}>
                {citasPropuesta.map((c, idx) => (
                  <li key={`${c.source_id}-${c.page_no}-${idx}`}>
                    <strong>p. {c.page_no}</strong> — “{c.evidence_quote}”
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
