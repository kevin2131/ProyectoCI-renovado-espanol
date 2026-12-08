import { useState } from "react"
import { useIndicadorPestanas } from "../aplicacion/useIndicadorPestanas"

export function VistaArtefactosPreview({
  mostrarConexiones,
  renderEtiqueta,
  alInsertarEnEditor,
}: {
  mostrarConexiones: boolean
  renderEtiqueta: (clave: string) => React.ReactNode
  alInsertarEnEditor: () => void
}) {
  const [tab, establecerTab] = useState<"fuentes" | "graficos" | "diagramas" | "citas">("fuentes")
  const [tipoPropuesta, establecerTipoPropuesta] = useState<"Tabla comparativa" | "Matriz metodológica" | "Resumen cuantitativo">(
    "Tabla comparativa",
  )
  const [fuentesSel, establecerFuentesSel] = useState<string[]>(["unjbg", "udep"])
  const [tipoGrafico, establecerTipoGrafico] = useState<"Barras" | "Líneas">("Barras")
  const [preTest, establecerPreTest] = useState(44.8)
  const [postTest, establecerPostTest] = useState(63.8)
  const [plantillaDiagrama, establecerPlantillaDiagrama] = useState<"Flujo metodológico" | "Arquitectura" | "Secuencia">(
    "Flujo metodológico",
  )
  const refTabs = useIndicadorPestanas<HTMLDivElement>(tab)

  function toggleFuente(id: string) {
    establecerFuentesSel((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
  }

  const deltaPp = (postTest - preTest).toFixed(2)

  return (
    <>
      <div>
        <h1 className="editorial-page-title">Artefactos y Evidencia Visual</h1>
        <p className="editorial-page-sub">
          Genera tablas desde PDFs verificados, gráficos cuantitativos editables, diagramas sin código y audita tus citas.
        </p>
      </div>

      <div ref={refTabs} className="editorial-tabs">
        <button
          type="button"
          className={`editorial-tab-btn ${tab === "fuentes" ? "activo" : ""}`}
          onClick={() => establecerTab("fuentes")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            table_chart
          </span>
          Desde fuentes (IA)
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${tab === "graficos" ? "activo" : ""}`}
          onClick={() => establecerTab("graficos")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            bar_chart
          </span>
          Datos y gráficos (CSV)
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${tab === "diagramas" ? "activo" : ""}`}
          onClick={() => establecerTab("diagramas")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            account_tree
          </span>
          Diagramas visuales
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${tab === "citas" ? "activo" : ""}`}
          onClick={() => establecerTab("citas")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            fact_check
          </span>
          Revisión de citas
        </button>
      </div>

      {tab === "fuentes" && (
        <>
          {mostrarConexiones && renderEtiqueta("artefactos_fuentes")}
          <div className="ed-config-inline">
            <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
              1. Selecciona PDFs verificados ({fuentesSel.length} activos)
            </span>
            <div className="ed-chip-row">
              {[
                { id: "unjbg", etiqueta: "Quispe-Chura (2025 · UNJBG)" },
                { id: "udep", etiqueta: "Vásquez (2025 · UDEP)" },
                { id: "arxiv", etiqueta: "Chen & Patel (2025 · arXiv)" },
              ].map((f) => (
                <label key={f.id} className="ed-rubric-item" style={{ padding: "3px 8px" }}>
                  <input
                    type="checkbox"
                    checked={fuentesSel.includes(f.id)}
                    onChange={() => toggleFuente(f.id)}
                  />
                  <span>{f.etiqueta}</span>
                </label>
              ))}
            </div>
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            <div className="ed-chip-row">
              {(["Tabla comparativa", "Matriz metodológica", "Resumen cuantitativo"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  className={`ed-chip ${tipoPropuesta === t ? "activo" : ""}`}
                  onClick={() => establecerTipoPropuesta(t)}
                >
                  {t}
                </button>
              ))}
            </div>
            <button type="button" className="ed-btn ed-btn-primary" onClick={alInsertarEnEditor}>
              Insertar en Editor
            </button>
          </div>

          <div className="elicit-table-wrap">
            <table className="elicit-table">
              <thead>
                <tr>
                  <th>Estudio</th>
                  <th>Año</th>
                  <th>Métrica / Aporte verificado ({tipoPropuesta})</th>
                  <th>Trazabilidad</th>
                </tr>
              </thead>
              <tbody>
                {fuentesSel.includes("unjbg") && (
                  <tr>
                    <td className="elicit-paper-title">UNJBG (Seguimiento Web)</td>
                    <td>2025</td>
                    <td>Cumplimiento de hitos: 44.80% → 63.80% (+19.00 pp)</td>
                    <td><span className="ed-badge ok">p. 84 · SHA-256</span></td>
                  </tr>
                )}
                {fuentesSel.includes("udep") && (
                  <tr>
                    <td className="elicit-paper-title">UDEP (Repositorio Digital)</td>
                    <td>2025</td>
                    <td>Centralización cualitativa de evidencias y lecciones aprendidas</td>
                    <td><span className="ed-badge ok">p. 39 · SHA-256</span></td>
                  </tr>
                )}
                {fuentesSel.includes("arxiv") && (
                  <tr>
                    <td className="elicit-paper-title">Chen & Patel (arXiv)</td>
                    <td>2025</td>
                    <td>Validación de citas contra pasajes indexados antes de aceptar borrador</td>
                    <td><span className="ed-badge ok">p. 11 · SHA-256</span></td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="linear-group">
            <div className="linear-group-header">
              <span>Galería de artefactos guardados en el proyecto</span>
              <span>3 listos para DOCX</span>
            </div>
            <div className="linear-row">
              <div className="linear-row-left">
                <span className="linear-dot done" />
                <span className="linear-code">TAB-01</span>
                <span>Comparativa de antecedentes nacionales (UNJBG / UDEP)</span>
              </div>
              <span className="ed-badge ok">En Cap. II</span>
            </div>
            <div className="linear-row">
              <div className="linear-row-left">
                <span className="linear-dot done" />
                <span className="linear-code">FIG-01</span>
                <span>Cumplimiento de entregas pre/post intervención (PNG)</span>
              </div>
              <span className="ed-badge">Disponible</span>
            </div>
          </div>
        </>
      )}

      {tab === "graficos" && (
        <>
          {mostrarConexiones && renderEtiqueta("artefactos_csv")}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
            <div className="ed-segmented">
              {(["Barras", "Líneas"] as const).map((g) => (
                <button
                  key={g}
                  type="button"
                  className={tipoGrafico === g ? "activo" : ""}
                  onClick={() => establecerTipoGrafico(g)}
                >
                  {g}
                </button>
              ))}
            </div>
            <div style={{ display: "flex", gap: "8px" }}>
              <button type="button" className="ed-btn ed-btn-ghost">
                Subir CSV
              </button>
              <button type="button" className="ed-btn ed-btn-primary" onClick={alInsertarEnEditor}>
                Exportar PNG e insertar
              </button>
            </div>
          </div>

          <div className="ed-config-inline">
            <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
              Datos CSV editables en vivo (indicadores_cumplimiento_unjbg.csv)
            </span>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
              <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                Pre-test (%)
                <input
                  type="number"
                  step="0.1"
                  className="ed-input"
                  value={preTest}
                  onChange={(e) => establecerPreTest(Math.max(0, Math.min(100, Number(e.target.value) || 0)))}
                />
              </label>
              <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                Post-test (%)
                <input
                  type="number"
                  step="0.1"
                  className="ed-input"
                  value={postTest}
                  onChange={(e) => establecerPostTest(Math.max(0, Math.min(100, Number(e.target.value) || 0)))}
                />
              </label>
            </div>
          </div>

          <div className="ed-chart-surface">
            <strong style={{ fontSize: "14px" }}>
              Figura 1. Cumplimiento oportuno de entregas ({tipoGrafico})
            </strong>
            {tipoGrafico === "Barras" ? (
              <>
                <div className="ed-bar-row">
                  <span>Pre-test (flujo manual)</span>
                  <div className="ed-bar-track">
                    <div className="ed-bar-fill" style={{ width: `${preTest}%`, opacity: 0.55 }} />
                  </div>
                  <strong>{preTest.toFixed(2)}%</strong>
                </div>
                <div className="ed-bar-row">
                  <span>Post-test (sistema web)</span>
                  <div className="ed-bar-track">
                    <div className="ed-bar-fill" style={{ width: `${postTest}%` }} />
                  </div>
                  <strong>{postTest.toFixed(2)}%</strong>
                </div>
              </>
            ) : (
              <svg viewBox="0 0 420 120" style={{ width: "100%", maxWidth: "460px", height: "120px" }}>
                <line x1="30" y1="100" x2="390" y2="100" stroke="var(--ed-border-strong)" strokeWidth="1" />
                <polyline
                  fill="none"
                  stroke="var(--ed-accent)"
                  strokeWidth="2.5"
                  points={`90,${100 - preTest * 0.85} 320,${100 - postTest * 0.85}`}
                />
                <circle cx="90" cy={100 - preTest * 0.85} r="5" fill="var(--ed-accent)" />
                <circle cx="320" cy={100 - postTest * 0.85} r="5" fill="var(--ed-accent)" />
                <text x="72" y="116" fontSize="11" fill="var(--ed-muted)">Pre ({preTest.toFixed(1)}%)</text>
                <text x="295" y="116" fontSize="11" fill="var(--ed-muted)">Post ({postTest.toFixed(1)}%)</text>
              </svg>
            )}
            <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
              Diferencia absoluta: {Number(deltaPp) >= 0 ? `+${deltaPp}` : deltaPp} puntos porcentuales.
            </span>
          </div>
        </>
      )}

      {tab === "diagramas" && (
        <>
          {mostrarConexiones && renderEtiqueta("artefactos_diagrama")}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
            <div className="ed-chip-row">
              {(["Flujo metodológico", "Arquitectura", "Secuencia"] as const).map((p) => (
                <button
                  key={p}
                  type="button"
                  className={`ed-chip ${plantillaDiagrama === p ? "activo" : ""}`}
                  onClick={() => establecerPlantillaDiagrama(p)}
                >
                  {p}
                </button>
              ))}
            </div>
            <button type="button" className="ed-btn ed-btn-primary" onClick={alInsertarEnEditor}>
              Insertar diagrama en Editor
            </button>
          </div>

          <div className="ed-mermaid-canvas">
            <div className="ed-mermaid-node">1. Fuentes PDF (SHA-256)</div>
            <span style={{ color: "var(--ed-muted)" }}>→</span>
            <div className="ed-mermaid-node destacado">2. Editor + IA con Diff</div>
            <span style={{ color: "var(--ed-muted)" }}>→</span>
            <div className="ed-mermaid-node">3. Auditoría determinista</div>
            <span style={{ color: "var(--ed-muted)" }}>→</span>
            <div className="ed-mermaid-node">4. Aprobación del Asesor</div>
          </div>

          <details>
            <summary className="ed-summary-link">Ver o editar código Mermaid (opcional)</summary>
            <pre
              style={{
                marginTop: "8px",
                padding: "12px",
                borderRadius: "8px",
                background: "var(--ed-surface-subtle)",
                border: "1px solid var(--ed-border)",
                fontSize: "12px",
                overflowX: "auto",
              }}
            >
              {`flowchart LR\n  A[Fuentes PDF SHA-256] --> B[Editor + IA con Diff]\n  B --> C[Auditoría determinista]\n  C --> D[Aprobación del Asesor]`}
            </pre>
          </details>
        </>
      )}

      {tab === "citas" && (
        <div className="elicit-table-wrap">
          <table className="elicit-table">
            <thead>
              <tr>
                <th>Cita</th>
                <th>Capítulo</th>
                <th>Fuente primaria</th>
                <th>Página</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="linear-code">[1]</td>
                <td>Cap. I, Cap. II</td>
                <td className="elicit-paper-title">Quispe-Chura (2025) · UNJBG</td>
                <td>p. 84</td>
                <td><span className="ed-badge ok">Verificada</span></td>
              </tr>
              <tr>
                <td className="linear-code">[2]</td>
                <td>Cap. II</td>
                <td className="elicit-paper-title">Vásquez (2025) · UDEP Piura</td>
                <td>p. 39</td>
                <td><span className="ed-badge ok">Verificada</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
