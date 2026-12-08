import { useState } from "react"
import { useIndicadorPestanas } from "../aplicacion/useIndicadorPestanas"
import { DATOS_DEMO_EDITORIAL } from "./mapaConexiones"

export function VistaSupervisionAsesorPreview({
  mostrarConexiones,
  renderEtiqueta,
  alResolverEnEditor,
}: {
  mostrarConexiones: boolean
  renderEtiqueta: (clave: string) => React.ReactNode
  alResolverEnEditor: (promptSugerido: string) => void
}) {
  const [tab, establecerTab] = useState<"cola" | "revision" | "ayudantes">("cola")
  const [modoLectura, establecerModoLectura] = useState<"comentada" | "comparar">("comentada")
  const [citaVerificada, establecerCitaVerificada] = useState<string | null>(null)
  const [rubrica, establecerRubrica] = useState({
    rigor: true,
    citas: true,
    redaccion: true,
    sinPlaceholders: true,
  })
  const [notaPrivada, establecerNotaPrivada] = useState(
    "Ana corrigió la precisión de puntos porcentuales en v2. En la siguiente reunión revisar operacionalización de variables del Cap. III.",
  )
  const [notaGuardada, establecerNotaGuardada] = useState(false)
  const [decision, establecerDecision] = useState<string | null>(null)
  const [invitandoAyudante, establecerInvitandoAyudante] = useState(false)
  const [tesistaActivo, establecerTesistaActivo] = useState(DATOS_DEMO_EDITORIAL.colaAsesor[0])
  const refTabs = useIndicadorPestanas<HTMLDivElement>(tab)

  const criteriosCumplidos = Object.values(rubrica).filter(Boolean).length

  return (
    <>
      <div>
        <h1 className="editorial-page-title">Supervisión, Revisión y Apoyos</h1>
        <p className="editorial-page-sub">
          Espacio completo para el asesor (cola multi-tesista, comparador v1 vs v2, verificador de citas, rúbrica y notas privadas) y gestión de ayudantes externos.
        </p>
      </div>

      <div ref={refTabs} className="editorial-tabs">
        <button
          type="button"
          className={`editorial-tab-btn ${tab === "cola" ? "activo" : ""}`}
          onClick={() => establecerTab("cola")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            supervisor_account
          </span>
          Cola de tesistas ({DATOS_DEMO_EDITORIAL.colaAsesor.length})
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${tab === "revision" ? "activo" : ""}`}
          onClick={() => establecerTab("revision")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            rate_review
          </span>
          Revisión activa ({tesistaActivo.codigo})
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${tab === "ayudantes" ? "activo" : ""}`}
          onClick={() => establecerTab("ayudantes")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            group_add
          </span>
          Ayudantes externos ({DATOS_DEMO_EDITORIAL.ayudantesExternos.length})
        </button>
      </div>

      {tab === "cola" && (
        <>
          {mostrarConexiones && renderEtiqueta("asesor_dashboard")}
          <div className="linear-group">
            <div className="linear-group-header">
              <span>Tesis supervisadas por ti (rol Asesor)</span>
              <span>Ordenadas por urgencia</span>
            </div>
            {DATOS_DEMO_EDITORIAL.colaAsesor.map((item) => (
              <div
                key={item.id}
                className="linear-row"
                style={{ cursor: "pointer" }}
                onClick={() => {
                  establecerTesistaActivo(item)
                  establecerTab("revision")
                }}
              >
                <div className="linear-row-left">
                  <span
                    className={`linear-dot ${item.urgencia === "warn" ? "progress" : item.urgencia}`}
                  />
                  <span className="linear-code">{item.codigo}</span>
                  <div>
                    <div className="elicit-paper-title">
                      {item.tesista} · {item.titulo}
                    </div>
                    <div className="elicit-paper-meta">
                      {item.capitulo} · {item.hace} · Citas verificadas: {item.citasVerificadas}
                    </div>
                  </div>
                </div>
                <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                  <span
                    className={`ed-badge ${
                      item.urgencia === "done" ? "ok" : item.urgencia === "warn" ? "warn" : "accent"
                    }`}
                  >
                    {item.estado}
                  </span>
                  <button type="button" className="ed-btn ed-btn-ghost">
                    Revisar →
                  </button>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {tab === "revision" && (
        <>
          {mostrarConexiones && (
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              {renderEtiqueta("asesor_enviar")}
              {renderEtiqueta("asesor_decidir")}
              {renderEtiqueta("asesor_rubrica")}
              {renderEtiqueta("asesor_notas_privadas")}
            </div>
          )}

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
            <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
              <span className="ed-badge accent">{tesistaActivo.tesista} · {tesistaActivo.capitulo}</span>
              <span className="ed-badge ok">Gate pre-envío: PASS</span>
            </div>
            <div className="ed-segmented" role="group" aria-label="Modo de lectura del asesor">
              <button
                type="button"
                className={modoLectura === "comentada" ? "activo" : ""}
                onClick={() => establecerModoLectura("comentada")}
              >
                Lectura comentada
              </button>
              <button
                type="button"
                className={modoLectura === "comparar" ? "activo" : ""}
                onClick={() => establecerModoLectura("comparar")}
              >
                Comparar v1 vs v2
              </button>
            </div>
          </div>

          <div className="ed-review-split">
            {/* Columna izquierda: Instantánea o Diff v1 vs v2 + Verificador de citas en 1 clic */}
            <div className="ed-chart-surface">
              {modoLectura === "comentada" ? (
                <>
                  <span style={{ fontSize: "11.5px", color: "var(--ed-muted)" }}>
                    Haz clic en cualquier cita ([1], [2]) para verificar el pasaje literal del PDF del tesista.
                  </span>
                  <p style={{ margin: 0, lineHeight: 1.75, fontFamily: "'Source Serif 4', Georgia, serif", fontSize: "15.5px" }}>
                    Estudios empíricos recientes en universidades peruanas evidencian que el seguimiento estructurado
                    eleva el cumplimiento de entregables de{" "}
                    <mark style={{ background: "var(--ed-ok-soft)", color: "inherit", padding: "0 3px", borderRadius: "4px" }}>
                      44.80% a 63.80% (+19.00 puntos porcentuales absolutos)
                    </mark>{" "}
                    respecto a flujos informales basados en archivos aislados{" "}
                    <button
                      type="button"
                      className="notion-cite"
                      style={{ border: 0, cursor: "pointer" }}
                      onClick={() => establecerCitaVerificada("[1]")}
                    >
                      [1]
                    </button>
                    .
                  </p>
                  <p style={{ margin: 0, lineHeight: 1.75, fontFamily: "'Source Serif 4', Georgia, serif", fontSize: "15.5px" }}>
                    Complementariamente, la centralización de fuentes primarias con verificación literal impide la
                    propagación de citas fabricadas{" "}
                    <button
                      type="button"
                      className="notion-cite"
                      style={{ border: 0, cursor: "pointer" }}
                      onClick={() => establecerCitaVerificada("[2]")}
                    >
                      [2]
                    </button>
                    .
                  </p>
                </>
              ) : (
                <div style={{ display: "grid", gap: "10px" }}>
                  <strong style={{ fontSize: "13px" }}>Comparación de cambios: v1 (anterior) → v2 (enviada)</strong>
                  <div className="ed-diff-box">
                    <div className="ed-diff-del">
                      v1: ...eleva el cumplimiento de entregables en 19.00% respecto a flujos informales [1].
                    </div>
                    <div className="ed-diff-add">
                      v2: ...eleva el cumplimiento de entregables de 44.80% a 63.80% (+19.00 puntos porcentuales absolutos) respecto a flujos informales [1].
                    </div>
                  </div>
                  <span className="ed-badge ok">Observación del asesor corregida en v2</span>
                </div>
              )}

              {citaVerificada && (
                <div className="ed-config-inline">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontSize: "12.5px" }}>Verificador de cita en 1 clic · {citaVerificada}</strong>
                    <button
                      type="button"
                      className="ed-btn ed-btn-ghost"
                      style={{ height: "24px", padding: "0 6px" }}
                      onClick={() => establecerCitaVerificada(null)}
                    >
                      Cerrar
                    </button>
                  </div>
                  <div className="scispace-quote">
                    {citaVerificada === "[1]"
                      ? "Quispe-Chura (2025, UNJBG, p. 84): «Los resultados muestran un incremento absoluto de 19.00 puntos porcentuales (44.80% a 63.80%).»"
                      : "Vásquez (2025, UDEP, p. 39): «La centralización de evidencias documentales facilita la auditoría académica.»"}
                  </div>
                  <span style={{ fontFamily: "monospace", fontSize: "11px", color: "var(--ed-muted)" }}>
                    PDF físico verificado · SHA-256: {citaVerificada === "[1]" ? "8f3c91a2e4b018c67d..." : "2f49c5fed0304f9bcf..."}
                  </span>
                </div>
              )}

              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", paddingTop: "6px" }}>
                <button
                  type="button"
                  className="ed-btn ed-btn-subtle-ok"
                  onClick={() => establecerDecision(`Capítulo aprobado (${criteriosCumplidos}/4 criterios de rúbrica).`)}
                >
                  Aprobar capítulo
                </button>
                <button
                  type="button"
                  className="ed-btn ed-btn-ghost"
                  onClick={() => establecerDecision("Cambios solicitados al tesista con comentarios anclados.")}
                >
                  Solicitar cambios
                </button>
              </div>
              {decision && <span className="ed-badge ok">{decision}</span>}
            </div>

            {/* Columna derecha: Comentarios, Rúbrica rápida y Notas privadas del asesor */}
            <div style={{ display: "grid", gap: "12px" }}>
              <div className="ed-comment-card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ fontSize: "12.5px" }}>Comentarios anclados</strong>
                  <span className="ed-badge warn">1 abierta</span>
                </div>
                <p style={{ margin: 0, fontSize: "12.5px", color: "var(--ed-text-secondary)" }}>
                  Precisar el valor base (44.80% → 63.80%) para distinguir puntos porcentuales de variación relativa.
                </p>
                <button
                  type="button"
                  className="ed-btn ed-btn-ghost"
                  onClick={() =>
                    alResolverEnEditor(
                      "Atiende la observación marginal del asesor: agrega el rango base 44.80% a 63.80% (+19.00 pp) citando [1].",
                    )
                  }
                >
                  Resolver en Editor con IA →
                </button>
              </div>

              <div className="ed-comment-card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ fontSize: "12.5px" }}>Rúbrica rápida</strong>
                  <span className="ed-badge ok">{criteriosCumplidos} / 4</span>
                </div>
                {(
                  [
                    { k: "rigor", label: "Rigor metodológico y coherencia" },
                    { k: "citas", label: "Citas respaldadas en PDFs físicos" },
                    { k: "redaccion", label: "Redacción académica APA/IEEE" },
                    { k: "sinPlaceholders", label: "Sin marcadores pendientes (TODO/TBD)" },
                  ] as const
                ).map((item) => (
                  <label key={item.k} className="ed-rubric-item">
                    <input
                      type="checkbox"
                      checked={rubrica[item.k]}
                      onChange={() => establecerRubrica((r) => ({ ...r, [item.k]: !r[item.k] }))}
                    />
                    <span>{item.label}</span>
                  </label>
                ))}
              </div>

              <div className="ed-private-note">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ fontSize: "12px", display: "inline-flex", alignItems: "center", gap: "5px" }}>
                    <span className="material-symbols-outlined" style={{ fontSize: 15 }}>
                      lock
                    </span>
                    Notas privadas del asesor
                  </strong>
                  <span style={{ fontSize: "11px", color: "var(--ed-muted)" }}>Solo tú las ves</span>
                </div>
                <textarea
                  rows={3}
                  className="ed-input"
                  value={notaPrivada}
                  onChange={(e) => {
                    establecerNotaPrivada(e.target.value)
                    establecerNotaGuardada(false)
                  }}
                />
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  {notaGuardada ? <span className="ed-badge ok">Guardada</span> : <span />}
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    onClick={() => establecerNotaGuardada(true)}
                  >
                    Guardar nota privada
                  </button>
                </div>
              </div>
            </div>
          </div>
        </>
      )}

      {tab === "ayudantes" && (
        <>
          {mostrarConexiones && renderEtiqueta("asesor_apoyos")}
          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <button
              type="button"
              className="ed-btn ed-btn-primary"
              onClick={() => establecerInvitandoAyudante((v) => !v)}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                person_add
              </span>
              Invitar ayudante externo
            </button>
          </div>

          {invitandoAyudante && (
            <div className="ed-config-inline" style={{ maxWidth: "560px" }}>
              <strong style={{ fontSize: "13px" }}>Nueva invitación de apoyo (sin acceso de aprobación)</strong>
              <input type="email" className="ed-input" placeholder="correo.ayudante@utp.edu.pe" />
              <input type="text" className="ed-input" placeholder="Alcance: ej. Revisión de antecedentes Cap. II" />
              <div style={{ display: "flex", gap: "8px" }}>
                <button type="button" className="ed-btn ed-btn-primary" onClick={() => establecerInvitandoAyudante(false)}>
                  Enviar invitación
                </button>
                <button type="button" className="ed-btn ed-btn-ghost" onClick={() => establecerInvitandoAyudante(false)}>
                  Cancelar
                </button>
              </div>
            </div>
          )}

          <div className="linear-group">
            <div className="linear-group-header">
              <span>Colaboradores externos</span>
              <span>{DATOS_DEMO_EDITORIAL.ayudantesExternos.length} registros</span>
            </div>
            {DATOS_DEMO_EDITORIAL.ayudantesExternos.map((ay) => (
              <div key={ay.id} className="linear-row">
                <div className="linear-row-left">
                  <span className={`linear-dot ${ay.estado.startsWith("Activo") ? "done" : "progress"}`} />
                  <div>
                    <div className="elicit-paper-title">{ay.nombre}</div>
                    <div className="elicit-paper-meta">
                      {ay.correo} · {ay.alcance}
                    </div>
                  </div>
                </div>
                <span className="ed-badge">{ay.estado}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </>
  )
}
