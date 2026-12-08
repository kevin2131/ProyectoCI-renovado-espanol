import { useState } from "react"
import { Link } from "react-router"
import { actualizarPerfilUsuario } from "../../api/autenticacion"
import type { UsuarioSesion } from "../../api/tipos"
import { Icono, IndicadorCarga } from "../../aplicacion/base"
import { BotonCiclicoTema } from "../../aplicacion/BotonCiclicoTema"
import { useTemaEditorial } from "../../aplicacion/useTemaEditorial"
import { CajaApiKeyIA } from "../ia/CajaApiKeyIA"

function obtenerIniciales(nombre: string): string {
  const partes = nombre.trim().split(/\s+/).slice(0, 2)
  return partes.map((p) => p[0]?.toUpperCase() ?? "").join("") || "??"
}

export function ModalMiCuenta({
  usuario,
  rolProyecto,
  rutaZotero,
  tokenCsrf,
  alActualizarUsuario,
  alCerrarSesion,
  alCerrar,
}: {
  usuario: UsuarioSesion
  rolProyecto?: string
  rutaZotero?: string
  tokenCsrf: string
  alActualizarUsuario: (usuario: UsuarioSesion) => void
  alCerrarSesion: () => void
  alCerrar: () => void
}) {
  const { tema, establecerTema } = useTemaEditorial()
  const [tab, establecerTab] = useState<"perfil" | "apariencia" | "ia" | "integraciones" | "seguridad">("perfil")
  const [panelMovilAbierto, establecerPanelMovilAbierto] = useState(true)

  const [nombreVisible, establecerNombreVisible] = useState(usuario.display_name)
  const [guardandoPerfil, establecerGuardandoPerfil] = useState(false)
  const [avisoPerfil, establecerAvisoPerfil] = useState<string | null>(null)
  const [errorPerfil, establecerErrorPerfil] = useState<string | null>(null)

  const [contrasenaActual, establecerContrasenaActual] = useState("")
  const [nuevaContrasena, establecerNuevaContrasena] = useState("")
  const [confirmarContrasena, establecerConfirmarContrasena] = useState("")
  const [guardandoClave, establecerGuardandoClave] = useState(false)
  const [avisoClave, establecerAvisoClave] = useState<string | null>(null)
  const [errorClave, establecerErrorClave] = useState<string | null>(null)

  const secciones = [
    { id: "perfil", etiqueta: "Perfil académico", icono: "person" },
    { id: "apariencia", etiqueta: "Apariencia", icono: "tune" },
    { id: "ia", etiqueta: "IA y modelos", icono: "auto_awesome" },
    { id: "integraciones", etiqueta: "Integraciones", icono: "extension" },
    { id: "seguridad", etiqueta: "Seguridad", icono: "shield" },
  ] as const

  function manejarSeleccionTab(seccion: (typeof secciones)[number]["id"]) {
    const mismoTab = tab === seccion
    establecerTab(seccion)
    establecerPanelMovilAbierto((abierto) => (mismoTab ? !abierto : true))
  }

  async function manejarGuardarNombre(evento: React.FormEvent) {
    evento.preventDefault()
    if (!nombreVisible.trim()) {
      establecerErrorPerfil("El nombre visible no puede estar vacío.")
      return
    }
    establecerGuardandoPerfil(true)
    establecerErrorPerfil(null)
    establecerAvisoPerfil(null)
    try {
      const res = await actualizarPerfilUsuario({ display_name: nombreVisible.trim() }, tokenCsrf)
      alActualizarUsuario(res.user)
      establecerAvisoPerfil("Nombre actualizado correctamente.")
    } catch (causa) {
      establecerErrorPerfil(causa instanceof Error ? causa.message : "No se pudo actualizar el nombre.")
    } finally {
      establecerGuardandoPerfil(false)
    }
  }

  async function manejarCambioContrasena(evento: React.FormEvent) {
    evento.preventDefault()
    establecerErrorClave(null)
    establecerAvisoClave(null)
    if (!contrasenaActual || !nuevaContrasena) {
      establecerErrorClave("Completa tu contraseña actual y la nueva contraseña.")
      return
    }
    if (nuevaContrasena !== confirmarContrasena) {
      establecerErrorClave("Las contraseñas nuevas no coinciden.")
      return
    }
    establecerGuardandoClave(true)
    try {
      await actualizarPerfilUsuario(
        { current_password: contrasenaActual, new_password: nuevaContrasena },
        tokenCsrf,
      )
      establecerContrasenaActual("")
      establecerNuevaContrasena("")
      establecerConfirmarContrasena("")
      establecerAvisoClave("Contraseña actualizada correctamente.")
    } catch (causa) {
      establecerErrorClave(causa instanceof Error ? causa.message : "No se pudo cambiar la contraseña.")
    } finally {
      establecerGuardandoClave(false)
    }
  }

  return (
    <div className="ed-modal-backdrop" onClick={alCerrar} role="dialog" aria-modal="true" aria-label="Mi cuenta y configuración">
      <div
        className={`ed-settings-modal${panelMovilAbierto ? "" : " ed-settings-modal-panel-acoplado"}`}
        onClick={(e) => e.stopPropagation()}
      >
        <aside className="ed-settings-nav">
          <div className="ed-settings-nav-title">Configuración</div>
          {secciones.map((s) => (
            <button
              key={s.id}
              type="button"
              className={`ed-settings-nav-btn ${tab === s.id ? "activo" : ""}`}
              aria-label={s.etiqueta}
              title={s.etiqueta}
              onClick={() => manejarSeleccionTab(s.id)}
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
              aria-label="Cerrar sesión"
              title="Cerrar sesión"
              onClick={alCerrarSesion}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 17 }}>
                logout
              </span>
              Cerrar sesión
            </button>
          </div>
        </aside>

        <div className="ed-settings-content">
          <div className="ed-modal-header">
            <strong style={{ fontSize: "15px" }}>
              {secciones.find((s) => s.id === tab)?.etiqueta}
            </strong>
            <button type="button" className="boton boton-secundario" onClick={alCerrar}>
              Cerrar
            </button>
          </div>

          <div className="ed-settings-body">
            {tab === "perfil" && (
              <form onSubmit={(e) => void manejarGuardarNombre(e)} style={{ display: "grid", gap: "14px" }}>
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
                    {obtenerIniciales(usuario.display_name)}
                  </div>
                  <div>
                    <strong style={{ display: "block", fontSize: "14.5px" }}>{usuario.display_name}</strong>
                    <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                      {usuario.email}{rolProyecto ? ` · Rol activo: ${rolProyecto}` : ""}
                    </span>
                  </div>
                </div>

                <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                  <span>Nombre completo o visible</span>
                  <input
                    type="text"
                    className="ed-input"
                    value={nombreVisible}
                    onChange={(e) => establecerNombreVisible(e.target.value)}
                    maxLength={150}
                  />
                </label>

                <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                  <span>Correo institucional</span>
                  <input type="email" className="ed-input" value={usuario.email} disabled />
                </label>

                {errorPerfil && <div className="aviso aviso-error">{errorPerfil}</div>}
                {avisoPerfil && <div className="ed-badge ok">{avisoPerfil}</div>}

                <div>
                  <button type="submit" className="boton boton-principal" disabled={guardandoPerfil}>
                    {guardandoPerfil ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Guardar nombre"}
                  </button>
                </div>
              </form>
            )}

            {tab === "apariencia" && (
              <div className="ed-settings-row" style={{ borderBottom: 0 }}>
                <div>
                  <strong style={{ display: "block", fontSize: "13px" }}>Tema de interfaz</strong>
                  <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                    Se aplica al espacio de trabajo, editor y biblioteca.
                  </span>
                </div>
                <div className="ed-segmented" role="group" aria-label="Tema visual">
                  <BotonCiclicoTema tema={tema} alCambiarTema={establecerTema} />
                </div>
              </div>
            )}

            {tab === "ia" && <CajaApiKeyIA tokenCsrf={tokenCsrf} compacto />}

            {tab === "integraciones" && (
              <div style={{ display: "grid", gap: "12px" }}>
                <div className="ed-config-inline">
                  <strong style={{ fontSize: "13px" }}>Zotero (Biblioteca personal)</strong>
                  <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                    Conecta mediante OAuth o API Key personal desde la pestaña Zotero en Fuentes.
                  </span>
                  {rutaZotero && (
                    <div>
                      <Link to={rutaZotero} onClick={alCerrar} className="boton boton-secundario" style={{ textDecoration: "none" }}>
                        Gestionar Zotero en Fuentes →
                      </Link>
                    </div>
                  )}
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
              </div>
            )}

            {tab === "seguridad" && (
              <form onSubmit={(e) => void manejarCambioContrasena(e)} style={{ display: "grid", gap: "12px" }}>
                <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                  <span>Contraseña actual</span>
                  <input
                    type="password"
                    className="ed-input"
                    value={contrasenaActual}
                    onChange={(e) => establecerContrasenaActual(e.target.value)}
                    autoComplete="current-password"
                  />
                </label>
                <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                  <span>Nueva contraseña</span>
                  <input
                    type="password"
                    className="ed-input"
                    value={nuevaContrasena}
                    onChange={(e) => establecerNuevaContrasena(e.target.value)}
                    autoComplete="new-password"
                  />
                </label>
                <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                  <span>Confirmar nueva contraseña</span>
                  <input
                    type="password"
                    className="ed-input"
                    value={confirmarContrasena}
                    onChange={(e) => establecerConfirmarContrasena(e.target.value)}
                    autoComplete="new-password"
                  />
                </label>

                {errorClave && <div className="aviso aviso-error">{errorClave}</div>}
                {avisoClave && <div className="ed-badge ok">{avisoClave}</div>}

                <div>
                  <button type="submit" className="boton boton-principal" disabled={guardandoClave}>
                    {guardandoClave ? <IndicadorCarga>Actualizando…</IndicadorCarga> : "Actualizar contraseña"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
