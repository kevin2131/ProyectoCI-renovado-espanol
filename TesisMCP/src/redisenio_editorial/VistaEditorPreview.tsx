import { useState } from "react"
import { DATOS_DEMO_EDITORIAL, type CapituloEditorDemo } from "./mapaConexiones"

type TipoBloqueEditor = "p" | "h1" | "h2" | "h3" | "cita" | "ul" | "ol" | "code"

export function VistaEditorPreview({
  mostrarConexiones,
  renderEtiqueta,
  panelEditorAbierto,
  establecerPanelEditorAbierto,
  panelEditorTab,
  establecerPanelEditorTab,
  promptIa,
  establecerPromptIa,
  alIrAArtefactos,
}: {
  mostrarConexiones: boolean
  renderEtiqueta: (clave: string) => React.ReactNode
  panelEditorAbierto: boolean
  establecerPanelEditorAbierto: (fn: (v: boolean) => boolean) => void
  panelEditorTab: "ia" | "observaciones" | "apoyos" | "calidad"
  establecerPanelEditorTab: (tab: "ia" | "observaciones" | "apoyos" | "calidad") => void
  promptIa: string
  establecerPromptIa: (v: string) => void
  alIrAArtefactos: () => void
}) {
  const [capitulos, establecerCapitulos] = useState<CapituloEditorDemo[]>(DATOS_DEMO_EDITORIAL.capitulosEditor)
  const [capituloActivoId, establecerCapituloActivoId] = useState("cap-2")
  const [modoDocumento, establecerModoDocumento] = useState<"borrador" | "enviado" | "instantanea">("borrador")
  const [estiloCita, establecerEstiloCita] = useState<"APA 7" | "IEEE">("APA 7")
  const [zoom, establecerZoom] = useState<90 | 100 | 110>(100)
  const [alineacion, establecerAlineacion] = useState<"left" | "justify">("left")
  const [mostrarIndice, establecerMostrarIndice] = useState(false)
  const [tipoBloqueActivo, establecerTipoBloqueActivo] = useState<TipoBloqueEditor>("p")
  const [mostrarBuscar, establecerMostrarBuscar] = useState(false)
  const [terminoBuscar, establecerTerminoBuscar] = useState("")
  const [mostrarMenuCitar, establecerMostrarMenuCitar] = useState(false)
  const [mostrarMenuArtefacto, establecerMostrarMenuArtefacto] = useState(false)
  const [citaInspeccionada, establecerCitaInspeccionada] = useState<string | null>(null)
  const [artefactoInsertado, establecerArtefactoInsertado] = useState<string | null>(null)
  const [avisoEditor, establecerAvisoEditor] = useState<string | null>(null)

  const capActivo = capitulos.find((c) => c.id === capituloActivoId) ?? capitulos[0]
  const soloLectura = modoDocumento !== "borrador"

  function actualizarParrafo(parrafoId: string, nuevoTexto: string) {
    establecerCapitulos((prev) =>
      prev.map((c) =>
        c.id !== capActivo.id
          ? c
          : {
              ...c,
              parrafos: c.parrafos.map((p) => (p.id === parrafoId ? { ...p, texto: nuevoTexto } : p)),
            },
      ),
    )
  }

  function agregarBloque(tipo: "p" | "h2" | "cita") {
    establecerCapitulos((prev) =>
      prev.map((c) =>
        c.id !== capActivo.id
          ? c
          : {
              ...c,
              parrafos: [
                ...c.parrafos,
                {
                  id: `blk-${Date.now()}`,
                  tipo,
                  texto:
                    tipo === "h2"
                      ? "Nuevo subtítulo metodológico"
                      : tipo === "cita"
                        ? "«Cita textual larga de respaldo académico con trazabilidad verificada.»"
                        : "Nuevo párrafo editable. Escribe aquí o usa el panel IA para redactar sobre tus fuentes verificadas.",
                },
              ],
            },
      ),
    )
    establecerAvisoEditor("Bloque añadido al capítulo.")
  }

  function aplicarFormatoInline(cmd: "bold" | "italic" | "underline" | "undo" | "redo") {
    try {
      document.execCommand(cmd)
    } catch {
      // fallback silencioso en entornos sin selección activa
    }
  }

  function alternarIndice() {
    establecerMostrarIndice((v) => {
      const proximo = !v
      if (proximo && window.innerWidth < 1440) {
        establecerPanelEditorAbierto(() => false)
      }
      return proximo
    })
  }

  function alternarPanelDerecho() {
    establecerPanelEditorAbierto((v) => {
      const proximo = !v
      if (proximo && window.innerWidth < 1440) {
        establecerMostrarIndice(false)
      }
      return proximo
    })
  }

  function insertarCitaEnCapitulo(codigo: string, etiqueta: string) {
    establecerCapitulos((prev) =>
      prev.map((c) =>
        c.id !== capActivo.id
          ? c
          : {
              ...c,
              parrafos: [
                ...c.parrafos,
                {
                  id: `c-${Date.now()}`,
                  tipo: "p",
                  texto: `Evidencia incorporada desde biblioteca verificada (${etiqueta}).`,
                  cita: codigo,
                },
              ],
            },
      ),
    )
    establecerMostrarMenuCitar(false)
    establecerAvisoEditor(`Cita ${codigo} insertada con trazabilidad.`)
  }

  return (
    <div className={mostrarIndice ? "notion-layout" : ""}>
      {mostrarIndice && (
        <aside className="notion-outline" aria-label="Estructura de capítulos">
          <div className="notion-outline-title">Estructura</div>
          {capitulos.map((c) => (
            <button
              key={c.id}
              type="button"
              className={`notion-outline-btn ${c.id === capActivo.id ? "activo" : ""}`}
              onClick={() => {
                establecerCapituloActivoId(c.id)
                establecerCitaInspeccionada(null)
              }}
            >
              <span>{c.numero}</span>
              <small>
                {c.titulo} · {c.estado}
              </small>
            </button>
          ))}
        </aside>
      )}

      <div className="notion-page" style={{ maxWidth: "780px" }}>
        {/* Sub-barra de modos del documento + envío a revisión (como BarraSuperior real) */}
        <div className="ed-editor-subbar">
          <div className="ed-segmented" role="group" aria-label="Modo del documento">
            {(
              [
                { id: "borrador", etiqueta: "Borrador editable" },
                { id: "enviado", etiqueta: "Enviada al asesor" },
                { id: "instantanea", etiqueta: "Instantánea v2" },
              ] as const
            ).map((m) => (
              <button
                key={m.id}
                type="button"
                className={modoDocumento === m.id ? "activo" : ""}
                onClick={() => establecerModoDocumento(m.id)}
              >
                {m.etiqueta}
              </button>
            ))}
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
              {capActivo.palabras} palabras · ~2 pág.
            </span>
            <button
              type="button"
              className="ed-btn ed-btn-primary"
              style={{ height: "28px", fontSize: "12px", padding: "0 10px" }}
              onClick={() => establecerAvisoEditor(`${capActivo.numero} validado y enviado al asesor (Gate PASS).`)}
            >
              Enviar a revisión
            </button>
          </div>
        </div>

        {/* Barra editorial completa en 1 sola fila */}
        <div className="ed-editor-ribbon" role="toolbar" aria-label="Herramientas del editor">
          <button
            type="button"
            className={`ed-ribbon-btn ${mostrarIndice ? "activo" : ""}`}
            onClick={alternarIndice}
            title="Mostrar u ocultar índice de capítulos"
          >
            <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
              toc
            </span>
            {capActivo.numero}
          </button>

          <span className="ed-ribbon-sep" />

          <button type="button" className="ed-ribbon-btn" onClick={() => aplicarFormatoInline("undo")} title="Deshacer">
            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>undo</span>
          </button>
          <button type="button" className="ed-ribbon-btn" onClick={() => aplicarFormatoInline("redo")} title="Rehacer">
            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>redo</span>
          </button>

          <span className="ed-ribbon-sep" />

          <select
            aria-label="Tipo de bloque"
            value={tipoBloqueActivo}
            onChange={(e) => establecerTipoBloqueActivo(e.target.value as TipoBloqueEditor)}
            style={{
              height: "26px",
              border: "0",
              background: "transparent",
              color: "var(--ed-text)",
              fontSize: "12px",
              fontWeight: 500,
              cursor: "pointer",
            }}
          >
            <option value="p">Párrafo</option>
            <option value="h1">Título H1</option>
            <option value="h2">Subtítulo H2</option>
            <option value="h3">Subtítulo H3</option>
            <option value="cita">Cita textual</option>
            <option value="ul">Lista viñetas</option>
            <option value="ol">Lista numerada</option>
            <option value="code">Código</option>
          </select>

          <button type="button" className="ed-ribbon-btn" onClick={() => aplicarFormatoInline("bold")} title="Negrita">
            <strong>B</strong>
          </button>
          <button type="button" className="ed-ribbon-btn" onClick={() => aplicarFormatoInline("italic")} title="Cursiva">
            <em>I</em>
          </button>
          <button type="button" className="ed-ribbon-btn" onClick={() => aplicarFormatoInline("underline")} title="Subrayado">
            <u>U</u>
          </button>
          <button
            type="button"
            className={`ed-ribbon-btn ${alineacion === "justify" ? "activo" : ""}`}
            onClick={() => establecerAlineacion((a) => (a === "left" ? "justify" : "left"))}
            title="Alternar alineación izquierda / justificada"
          >
            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>
              {alineacion === "justify" ? "format_align_justify" : "format_align_left"}
            </span>
          </button>

          <span className="ed-ribbon-sep" />

          <button
            type="button"
            className={`ed-ribbon-btn ${mostrarMenuCitar ? "activo" : ""}`}
            onClick={() => {
              establecerMostrarMenuCitar((v) => !v)
              establecerMostrarMenuArtefacto(false)
              establecerMostrarBuscar(false)
            }}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>format_quote</span>
            Citar
          </button>

          <button
            type="button"
            className={`ed-ribbon-btn ${mostrarMenuArtefacto ? "activo" : ""}`}
            onClick={() => {
              establecerMostrarMenuArtefacto((v) => !v)
              establecerMostrarMenuCitar(false)
              establecerMostrarBuscar(false)
            }}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>add_chart</span>
            Artefacto
          </button>

          <button
            type="button"
            className={`ed-ribbon-btn ${mostrarBuscar ? "activo" : ""}`}
            onClick={() => {
              establecerMostrarBuscar((v) => !v)
              establecerMostrarMenuCitar(false)
              establecerMostrarMenuArtefacto(false)
            }}
            title="Buscar y reemplazar"
          >
            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>find_replace</span>
          </button>

          <span className="ed-ribbon-sep" />

          <button
            type="button"
            className="ed-ribbon-btn"
            onClick={() => establecerEstiloCita((s) => (s === "APA 7" ? "IEEE" : "APA 7"))}
            title="Cambiar estilo APA 7 / IEEE"
          >
            {estiloCita}
          </button>

          <button
            type="button"
            className="ed-ribbon-btn"
            onClick={() => establecerZoom((z) => (z === 100 ? 110 : z === 110 ? 90 : 100))}
            title="Ajustar zoom de lectura"
          >
            {zoom}%
          </button>

          <button
            type="button"
            className="ed-ribbon-btn"
            onClick={() => establecerAvisoEditor(`Exportando ${capActivo.numero} en formato DOCX (${estiloCita})…`)}
            title="Exportar Word (.docx)"
          >
            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>download</span>
          </button>

          <div style={{ flex: 1 }} />

          <button
            type="button"
            className={`ed-ribbon-btn ${panelEditorAbierto ? "activo" : ""}`}
            onClick={alternarPanelDerecho}
            title={panelEditorAbierto ? "Ocultar panel lateral" : "Mostrar panel lateral"}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 16 }}>dock_to_left</span>
          </button>
        </div>

        {avisoEditor && (
          <div style={{ marginBottom: "12px" }}>
            <span className="ed-badge ok">{avisoEditor}</span>
          </div>
        )}

        {soloLectura && (
          <div style={{ marginBottom: "14px" }}>
            <span className="ed-badge warn">
              Vista de solo lectura ({modoDocumento === "enviado" ? "Versión enviada al asesor" : "Instantánea congelada v2"})
            </span>
          </div>
        )}

        {mostrarConexiones && (
          <div style={{ display: "flex", gap: "8px", marginBottom: "14px", flexWrap: "wrap" }}>
            {renderEtiqueta("editor_cargar")}
            {renderEtiqueta("editor_guardar")}
          </div>
        )}

        {mostrarBuscar && (
          <div className="ed-config-inline" style={{ marginBottom: "16px" }}>
            <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
              <input
                type="text"
                className="ed-input"
                value={terminoBuscar}
                onChange={(e) => establecerTerminoBuscar(e.target.value)}
                placeholder="Buscar en el capítulo…"
              />
              <input type="text" className="ed-input" placeholder="Reemplazar por…" />
              <button type="button" className="ed-btn ed-btn-ghost" onClick={() => establecerMostrarBuscar(false)}>
                Cerrar
              </button>
            </div>
          </div>
        )}

        {mostrarMenuCitar && (
          <div className="ed-config-inline" style={{ marginBottom: "16px" }}>
            <strong style={{ fontSize: "12.5px" }}>Insertar cita desde fuentes verificadas</strong>
            <div className="ed-chip-row">
              <button
                type="button"
                className="ed-chip"
                onClick={() => insertarCitaEnCapitulo("[1]", "Quispe-Chura, 2025 · UNJBG p. 84")}
              >
                + [1] Quispe-Chura (2025) · UNJBG
              </button>
              <button
                type="button"
                className="ed-chip"
                onClick={() => insertarCitaEnCapitulo("[2]", "Vásquez, 2025 · UDEP p. 39")}
              >
                + [2] Vásquez (2025) · UDEP Piura
              </button>
            </div>
          </div>
        )}

        {mostrarMenuArtefacto && (
          <div className="ed-config-inline" style={{ marginBottom: "16px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: "12.5px" }}>Insertar artefacto verificado en {capActivo.numero}</strong>
              <button type="button" className="ed-btn ed-btn-ghost" onClick={alIrAArtefactos}>
                Abrir estudio completo →
              </button>
            </div>
            <div className="ed-chip-row">
              {[
                "Tabla 1 · Comparativa UNJBG vs UDEP (SHA-256)",
                "Figura 1 · Cumplimiento de entregas (+19.00 pp)",
                "Figura 2 · Flujo metodológico P01–P32",
              ].map((art) => (
                <button
                  key={art}
                  type="button"
                  className="ed-chip"
                  onClick={() => {
                    establecerArtefactoInsertado(art)
                    establecerMostrarMenuArtefacto(false)
                  }}
                >
                  + {art}
                </button>
              ))}
            </div>
          </div>
        )}

        <div style={{ fontSize: `${zoom}%` }}>
          <h1 className="notion-title">{capActivo.titulo}</h1>

          <div className="notion-body" style={{ textAlign: alineacion }}>
            {capActivo.parrafos.map((p) => (
              <div key={p.id} className="notion-block">
                {p.tipo === "h2" ? (
                  <h2
                    contentEditable={!soloLectura}
                    suppressContentEditableWarning
                    onBlur={(e) => actualizarParrafo(p.id, e.currentTarget.textContent ?? p.texto)}
                    style={{ outline: "none", margin: "8px 0 4px", fontSize: "20px", fontFamily: "Inter, sans-serif" }}
                  >
                    {p.texto}
                  </h2>
                ) : p.tipo === "cita" ? (
                  <blockquote
                    contentEditable={!soloLectura}
                    suppressContentEditableWarning
                    onBlur={(e) => actualizarParrafo(p.id, e.currentTarget.textContent ?? p.texto)}
                    className="scispace-quote"
                    style={{ outline: "none", margin: 0 }}
                  >
                    {p.texto}
                  </blockquote>
                ) : (
                  <p
                    contentEditable={!soloLectura}
                    suppressContentEditableWarning
                    onBlur={(e) => actualizarParrafo(p.id, e.currentTarget.textContent ?? p.texto)}
                    style={{ outline: "none", margin: 0 }}
                  >
                    {p.texto}
                    {p.cita && (
                      <button
                        type="button"
                        className="notion-cite"
                        style={{ border: 0, cursor: "pointer" }}
                        onClick={() => establecerCitaInspeccionada(p.cita ?? null)}
                        title="Inspeccionar o reemplazar cita verificada"
                      >
                        {estiloCita === "IEEE" ? p.cita : p.cita === "[1]" ? "(Quispe-Chura, 2025)" : "(Vásquez, 2025)"}
                      </button>
                    )}
                  </p>
                )}
              </div>
            ))}

            {!soloLectura && (
              <div style={{ display: "flex", gap: "6px", marginTop: "10px", flexWrap: "wrap" }}>
                <button type="button" className="ed-btn ed-btn-ghost" onClick={() => agregarBloque("p")}>
                  + Párrafo
                </button>
                <button type="button" className="ed-btn ed-btn-ghost" onClick={() => agregarBloque("h2")}>
                  + Subtítulo H2
                </button>
                <button type="button" className="ed-btn ed-btn-ghost" onClick={() => agregarBloque("cita")}>
                  + Cita textual
                </button>
              </div>
            )}

            {artefactoInsertado && (
              <div className="ed-config-inline" style={{ marginTop: "14px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="ed-badge ok">Artefacto insertado</span>
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    style={{ height: "24px", padding: "0 6px" }}
                    onClick={() => establecerArtefactoInsertado(null)}
                  >
                    Quitar
                  </button>
                </div>
                <strong style={{ fontSize: "13px" }}>{artefactoInsertado}</strong>
              </div>
            )}

            {citaInspeccionada && (
              <div className="ed-config-inline" style={{ marginTop: "16px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ fontSize: "12.5px" }}>Inspector de cita {citaInspeccionada}</strong>
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    style={{ height: "24px", padding: "0 6px" }}
                    onClick={() => establecerCitaInspeccionada(null)}
                  >
                    Cerrar
                  </button>
                </div>
                <div className="scispace-quote">
                  {citaInspeccionada === "[1]"
                    ? "Quispe-Chura (2025, UNJBG, p. 84): incremento absoluto de +19.00 puntos porcentuales (44.80% → 63.80%)."
                    : "Vásquez (2025, UDEP, p. 39): centralización de evidencias documentales para auditoría académica."}
                </div>
                <div style={{ display: "flex", gap: "8px" }}>
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    onClick={() => {
                      establecerPromptIa(`Verifica y amplía la cita ${citaInspeccionada} usando únicamente evidencia literal del PDF.`)
                      establecerPanelEditorTab("ia")
                      establecerPanelEditorAbierto(() => true)
                    }}
                  >
                    Revisar con IA
                  </button>
                </div>
              </div>
            )}

            {/* Referencias bibliográficas generadas automáticamente según APA 7 o IEEE */}
            <section className="ed-references-block" aria-label="Referencias del capítulo">
              <h3>Referencias generadas automáticamente ({estiloCita})</h3>
              {estiloCita === "APA 7" ? (
                <>
                  <p>
                    Quispe-Chura, M. (2025). <em>Efecto de un sistema web para el control y seguimiento de proyectos de tesis</em> [Tesis de pregrado, Universidad Nacional Jorge Basadre Grohmann]. Repositorio ALICIA.
                  </p>
                  <p>
                    Vásquez, L. (2025). <em>Diseño, desarrollo e implementación de un repositorio digital de lecciones aprendidas</em> [Tesis de pregrado, Universidad de Piura].
                  </p>
                </>
              ) : (
                <>
                  <p>
                    [1] M. Quispe-Chura, &quot;Efecto de un sistema web para el control y seguimiento de proyectos de tesis,&quot; Tesis de pregrado, UNJBG, Tacna, Perú, 2025, p. 84.
                  </p>
                  <p>
                    [2] L. Vásquez, &quot;Diseño, desarrollo e implementación de un repositorio digital de lecciones aprendidas,&quot; Tesis de pregrado, UDEP, Piura, Perú, 2025, p. 39.
                  </p>
                </>
              )}
            </section>
          </div>
        </div>
      </div>
    </div>
  )
}

export function DrawerEditorContextual({
  panelEditorTab,
  establecerPanelEditorTab,
  mostrarConexiones,
  renderEtiqueta,
  promptIa,
  establecerPromptIa,
}: {
  panelEditorTab: "ia" | "observaciones" | "apoyos" | "calidad"
  establecerPanelEditorTab: (tab: "ia" | "observaciones" | "apoyos" | "calidad") => void
  mostrarConexiones: boolean
  renderEtiqueta: (clave: string) => React.ReactNode
  promptIa: string
  establecerPromptIa: (v: string) => void
}) {
  const [mostrarConfigIa, establecerMostrarConfigIa] = useState(false)
  const [mostrarDiff, establecerMostrarDiff] = useState(false)
  const [modeloIa, establecerModeloIa] = useState("OpenRouter · Claude 3.5 Sonnet")
  const [estadoAplicacion, establecerEstadoAplicacion] = useState<string | null>(null)

  return (
    <aside className="scispace-drawer" aria-label="Panel contextual del editor">
      <div className="ed-segmented" style={{ width: "100%", justifyContent: "space-between" }}>
        {(
          [
            { id: "ia", etiqueta: "IA" },
            { id: "observaciones", etiqueta: "Asesor" },
            { id: "apoyos", etiqueta: "Apoyos" },
            { id: "calidad", etiqueta: "Calidad" },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            className={panelEditorTab === t.id ? "activo" : ""}
            style={{ flex: 1 }}
            onClick={() => establecerPanelEditorTab(t.id)}
          >
            {t.etiqueta}
          </button>
        ))}
      </div>

      {panelEditorTab === "ia" && (
        <div style={{ display: "grid", gap: "10px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: "13.5px" }}>Asistente IA integrado</strong>
            <button
              type="button"
              className="ed-btn ed-btn-ghost"
              style={{ height: "26px", padding: "0 8px" }}
              onClick={() => establecerMostrarConfigIa((v) => !v)}
              title="Configurar proveedor, modelo y API Key"
            >
              <span className="material-symbols-outlined" style={{ fontSize: 15 }}>settings</span>
              Modelo
            </button>
          </div>

          {mostrarConexiones && (
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              {renderEtiqueta("ia_generar")}
              {renderEtiqueta("ia_config_key")}
            </div>
          )}

          {mostrarConfigIa && (
            <div className="ed-config-inline">
              <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
                Proveedor y API Key
              </span>
              <select className="ed-input" value={modeloIa} onChange={(e) => establecerModeloIa(e.target.value)}>
                <option>OpenRouter · Claude 3.5 Sonnet</option>
                <option>OpenRouter · Gemini 2.5 Pro</option>
                <option>OpenRouter · GPT-4.1</option>
              </select>
              <input type="password" className="ed-input" placeholder="sk-or-v1-•••••••• (clave personal opcional)" />
              <button type="button" className="ed-btn ed-btn-ghost" onClick={() => establecerMostrarConfigIa(false)}>
                Guardar configuración
              </button>
            </div>
          )}

          <p className="editorial-page-sub" style={{ margin: 0 }}>
            Prompt base editable sobre 2 fuentes verificadas. Nada se aplica sin tu aprobación.
          </p>

          <textarea
            rows={4}
            className="ed-input"
            value={promptIa}
            onChange={(e) => establecerPromptIa(e.target.value)}
            placeholder="Ej. Amplía la discusión metodológica citando [1]…"
          />

          <button
            type="button"
            className="ed-btn ed-btn-primary"
            onClick={() => {
              establecerMostrarDiff(true)
              establecerEstadoAplicacion(null)
            }}
          >
            Proponer cambio y auditar
          </button>

          {mostrarDiff && (
            <div style={{ display: "grid", gap: "8px" }}>
              <span className="ed-badge ok">Auditoría determinista: PASS · 0 placeholders</span>
              <div className="ed-diff-box">
                <div className="ed-diff-del">
                  eleva el cumplimiento de entregables en 19.00 puntos porcentuales [1].
                </div>
                <div className="ed-diff-add">
                  eleva el cumplimiento oportuno de entregables de 44.80% a 63.80% (+19.00 puntos porcentuales absolutos) [1].
                </div>
              </div>
              <div style={{ display: "flex", gap: "8px" }}>
                <button
                  type="button"
                  className="ed-btn ed-btn-primary"
                  style={{ flex: 1 }}
                  onClick={() => {
                    establecerMostrarDiff(false)
                    establecerEstadoAplicacion("Cambio incorporado al borrador.")
                  }}
                >
                  Aplicar diff
                </button>
                <button
                  type="button"
                  className="ed-btn ed-btn-ghost"
                  style={{ flex: 1 }}
                  onClick={() => establecerMostrarDiff(false)}
                >
                  Descartar
                </button>
              </div>
            </div>
          )}

          {estadoAplicacion && <span className="ed-badge ok">{estadoAplicacion}</span>}

          <details>
            <summary className="ed-summary-link">Historial reciente de ejecuciones (2)</summary>
            <div style={{ marginTop: "8px", display: "grid", gap: "6px", fontSize: "12px", color: "var(--ed-muted)" }}>
              <div>• Hace 14 min · Síntesis antecedentes · PASS</div>
              <div>• Ayer · Revisión terminológica Cap. I · PASS</div>
            </div>
          </details>
        </div>
      )}

      {panelEditorTab === "observaciones" && (
        <div style={{ display: "grid", gap: "10px" }}>
          <span className="ed-badge warn">1 observación abierta</span>
          <div className="scispace-quote">
            “Aclarar la diferencia entre puntos porcentuales (+19.00 pp) y variación porcentual relativa.”
          </div>
          <button
            type="button"
            className="ed-btn ed-btn-primary"
            onClick={() => {
              establecerPromptIa(
                "Atiende la observación del asesor: precisa explícitamente que 44.80% a 63.80% equivale a +19.00 puntos porcentuales absolutos, citando [1].",
              )
              establecerPanelEditorTab("ia")
            }}
          >
            Atender con IA
          </button>
        </div>
      )}

      {panelEditorTab === "apoyos" && (
        <div style={{ display: "grid", gap: "10px" }}>
          <span className="ed-badge accent">Lucía Ayudante · P05</span>
          <div className="scispace-quote">
            “Síntesis de apoyo: los repositorios académicos reducen el tiempo de revisión documental.”
          </div>
          <div style={{ display: "flex", gap: "8px" }}>
            <button type="button" className="ed-btn ed-btn-ghost" style={{ flex: 1 }}>
              Insertar
            </button>
            <button
              type="button"
              className="ed-btn ed-btn-primary"
              style={{ flex: 1 }}
              onClick={() => {
                establecerPromptIa(
                  "Integra la síntesis de apoyo de Lucía Ayudante en el Capítulo II manteniendo rigor académico y citando [2].",
                )
                establecerPanelEditorTab("ia")
              }}
            >
              Usar en IA
            </button>
          </div>
        </div>
      )}

      {panelEditorTab === "calidad" && (
        <div style={{ display: "grid", gap: "10px" }}>
          <strong style={{ fontSize: "13.5px" }}>Gate de calidad pre-envío</strong>
          <div className="linear-group">
            <div className="linear-row">
              <div className="linear-row-left">
                <span className="linear-dot done" />
                <span>Citas respaldadas (2/2)</span>
              </div>
              <span className="ed-badge ok">OK</span>
            </div>
            <div className="linear-row">
              <div className="linear-row-left">
                <span className="linear-dot done" />
                <span>0 marcadores TODO / TBD</span>
              </div>
              <span className="ed-badge ok">OK</span>
            </div>
            <div className="linear-row">
              <div className="linear-row-left">
                <span className="linear-dot progress" />
                <span>1 observación del asesor</span>
              </div>
              <span className="ed-badge warn">Revisar</span>
            </div>
          </div>
          <details>
            <summary className="ed-summary-link">Historial de versiones (3 instantáneas)</summary>
            <div style={{ marginTop: "8px", display: "grid", gap: "6px", fontSize: "12px", color: "var(--ed-muted)" }}>
              <div>• v3 · Borrador actual (412 palabras)</div>
              <div>• v2 · Envío a revisión #1 (388 palabras)</div>
              <div>• v1 · Estructura inicial (210 palabras)</div>
            </div>
          </details>
        </div>
      )}
    </aside>
  )
}
