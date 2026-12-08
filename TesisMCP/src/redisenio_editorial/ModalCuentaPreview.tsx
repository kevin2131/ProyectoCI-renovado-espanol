import { useState } from "react"
import { BotonCiclicoTema } from "../aplicacion/BotonCiclicoTema"

type TemaPreview = "claro" | "oscuro"

export function ModalCuentaPreview({
  tema,
  alCambiarTema,
  cerrar,
  alCerrarSesion,
}: {
  tema: TemaPreview
  alCambiarTema: (t: TemaPreview) => void
  cerrar: () => void
  alCerrarSesion: () => void
}) {
  const [tab, establecerTab] = useState<"perfil" | "apariencia" | "ia" | "integraciones" | "seguridad">("perfil")
  const [estiloDefault, establecerEstiloDefault] = useState<"APA 7" | "IEEE">("APA 7")
  const [guardado, establecerGuardado] = useState(false)

  const secciones = [
    { id: "perfil", etiqueta: "Perfil académico", icono: "person" },
    { id: "apariencia", etiqueta: "Apariencia y editor", icono: "tune" },
    { id: "ia", etiqueta: "IA y modelos", icono: "auto_awesome" },
    { id: "integraciones", etiqueta: "Integraciones", icono: "extension" },
    { id: "seguridad", etiqueta: "Seguridad y sesiones", icono: "shield" },
  ] as const

  return (
    <div className="ed-modal-backdrop" role="dialog" aria-modal="true" aria-label="Configuración de cuenta">
      <div className="ed-settings-modal">
        {/* Columna izquierda: menú de categorías estilo Notion / Linear */}
        <aside className="ed-settings-nav">
          <div className="ed-settings-nav-title">Configuración</div>
          {secciones.map((s) => (
            <button
              key={s.id}
              type="button"
              className={`ed-settings-nav-btn ${tab === s.id ? "activo" : ""}`}
              onClick={() => {
                establecerTab(s.id)
                establecerGuardado(false)
              }}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 17 }}>
                {s.icono}
              </span>
              {s.etiqueta}
            </button>
          ))}

          <div style={{ marginTop: "auto", paddingTop: "12px", borderTop: "1px solid var(--ed-border)" }}>
            <button
              type="button"
              className="ed-settings-nav-btn"
              style={{ width: "100%", color: "#dc2626" }}
              onClick={() => {
                cerrar()
                alCerrarSesion()
              }}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 17 }}>
                logout
              </span>
              Cerrar sesión
            </button>
          </div>
        </aside>

        {/* Columna derecha: contenido detallado */}
        <div className="ed-settings-content">
          <div className="ed-modal-header">
            <strong style={{ fontSize: "15px" }}>
              {secciones.find((s) => s.id === tab)?.etiqueta}
            </strong>
            <button type="button" className="ed-btn ed-btn-ghost" onClick={cerrar} aria-label="Cerrar configuración">
              <span className="material-symbols-outlined" style={{ fontSize: 17 }}>close</span>
            </button>
          </div>

          <div className="ed-settings-body">
            {tab === "perfil" && (
              <>
                <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
                  <div
                    style={{
                      width: "48px",
                      height: "48px",
                      borderRadius: "999px",
                      background: "var(--ed-accent-soft)",
                      color: "var(--ed-accent)",
                      display: "grid",
                      placeItems: "center",
                      fontWeight: 700,
                      fontSize: "16px",
                    }}
                  >
                    CA
                  </div>
                  <div>
                    <strong style={{ display: "block", fontSize: "14.5px" }}>Carlos Audit</strong>
                    <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                      tesista.audit2026@utp.edu.pe · 1 proyecto como Tesista · 1 como Asesor
                    </span>
                  </div>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "12px" }}>
                  <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                    Nombre visible
                    <input type="text" className="ed-input" defaultValue="Carlos Audit" />
                  </label>
                  <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                    ORCID iD (opcional)
                    <input type="text" className="ed-input" placeholder="0000-0002-1825-0097" />
                  </label>
                  <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                    Universidad / Institución
                    <input type="text" className="ed-input" defaultValue="Universidad Tecnológica del Perú (UTP)" />
                  </label>
                  <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                    Facultad / Carrera
                    <input type="text" className="ed-input" defaultValue="Ingeniería de Sistemas e Informática" />
                  </label>
                </div>
              </>
            )}

            {tab === "apariencia" && (
              <>
                <div className="ed-settings-row">
                  <div>
                    <strong style={{ display: "block", fontSize: "13px" }}>Tema de interfaz</strong>
                    <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                      Se aplica a todo el espacio de trabajo y al editor.
                    </span>
                  </div>
                  <div className="ed-segmented" role="group" aria-label="Tema visual">
                    <BotonCiclicoTema
                      tema={tema}
                      alCambiarTema={(nuevoTema) => alCambiarTema(nuevoTema)}
                    />
                  </div>
                </div>

                <div className="ed-settings-row">
                  <div>
                    <strong style={{ display: "block", fontSize: "13px" }}>Estilo bibliográfico por defecto</strong>
                    <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                      Formato inicial para nuevos capítulos y exportación DOCX.
                    </span>
                  </div>
                  <div className="ed-segmented">
                    {(["APA 7", "IEEE"] as const).map((e) => (
                      <button
                        key={e}
                        type="button"
                        className={estiloDefault === e ? "activo" : ""}
                        onClick={() => establecerEstiloDefault(e)}
                      >
                        {e}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="ed-settings-row" style={{ borderBottom: 0 }}>
                  <div>
                    <strong style={{ display: "block", fontSize: "13px" }}>Guardado automático</strong>
                    <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                      Guarda el borrador del capítulo cada vez que terminas de editar un bloque.
                    </span>
                  </div>
                  <span className="ed-badge ok">Activo</span>
                </div>
              </>
            )}

            {tab === "ia" && (
              <>
                <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                  Proveedor y modelo principal
                  <select className="ed-input" defaultValue="OpenRouter · Claude 3.5 Sonnet">
                    <option>OpenRouter · Claude 3.5 Sonnet</option>
                    <option>OpenRouter · Gemini 2.5 Pro</option>
                    <option>OpenRouter · GPT-4.1</option>
                  </select>
                </label>
                <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                  API Key personal (almacenada cifrada en servidor)
                  <input type="password" className="ed-input" placeholder="sk-or-v1-••••••••" />
                </label>
                <div className="ed-config-inline">
                  <strong style={{ fontSize: "12.5px" }}>Regla de gobernanza académica</strong>
                  <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                    La IA solo propone borradores auditados sobre fuentes verificadas con SHA-256. Nunca aprueba capítulos automáticamente.
                  </span>
                </div>
              </>
            )}

            {tab === "integraciones" && (
              <>
                <div className="ed-config-inline">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontSize: "13px" }}>Zotero (Biblioteca personal)</strong>
                    <span className="ed-badge ok">Conectado · API Key</span>
                  </div>
                  <input type="password" className="ed-input" defaultValue="zotero-key-••••••••" />
                  <span style={{ fontSize: "11.5px", color: "var(--ed-muted)" }}>
                    Última sincronización: hace 12 minutos · Solo lectura de colecciones.
                  </span>
                </div>

                <div className="ed-config-inline">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontSize: "13px" }}>Buscador académico abierto (9 APIs)</strong>
                    <span className="ed-badge ok">Activas</span>
                  </div>
                  <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                    OpenAlex · Semantic Scholar · Crossref · ALICIA · Open Library · arXiv · DOAJ · OpenAIRE · Europe PMC
                  </span>
                </div>
              </>
            )}

            {tab === "seguridad" && (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "12px" }}>
                  <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                    Contraseña actual
                    <input type="password" className="ed-input" placeholder="••••••••" />
                  </label>
                  <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                    Nueva contraseña
                    <input type="password" className="ed-input" placeholder="Mínimo 10 caracteres" />
                  </label>
                </div>

                <div className="linear-group">
                  <div className="linear-group-header">
                    <span>Sesiones activas</span>
                    <span>1 dispositivo</span>
                  </div>
                  <div className="linear-row">
                    <div className="linear-row-left">
                      <span className="linear-dot done" />
                      <div>
                        <div style={{ fontSize: "12.5px", fontWeight: 500 }}>Linux · Navegador actual</div>
                        <div style={{ fontSize: "11.5px", color: "var(--ed-muted)" }}>Sesión activa ahora</div>
                      </div>
                    </div>
                    <span className="ed-badge ok">Actual</span>
                  </div>
                </div>
              </>
            )}
          </div>

          <div className="ed-settings-footer">
            {guardado ? <span className="ed-badge ok">Preferencias guardadas</span> : <span />}
            <div style={{ display: "flex", gap: "8px" }}>
              <button type="button" className="ed-btn ed-btn-ghost" onClick={cerrar}>
                Cerrar
              </button>
              <button type="button" className="ed-btn ed-btn-primary" onClick={() => establecerGuardado(true)}>
                Guardar cambios
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
