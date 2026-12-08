import { useEffect, useState, type FormEvent } from "react"
import { ErrorAPI } from "../../api/cliente"
import type { RespuestaSesion } from "../../api/tipos"
import { Icono, IndicadorCarga } from "../../aplicacion/base"
import { BotonCiclicoTema } from "../../aplicacion/BotonCiclicoTema"
import { useTemaEditorial } from "../../aplicacion/useTemaEditorial"

interface PropiedadesPantallaAcceso {
  tokenCsrf: string | null
  errorConexion: string | null
  alReintentarConexion: () => void
  alActualizarCsrf: () => Promise<void>
  alIniciarSesion: (correo: string, contrasena: string, tokenCsrf: string) => Promise<RespuestaSesion>
  alRegistrarCuenta?: (nombre: string, correo: string, contrasena: string, tokenCsrf: string) => Promise<RespuestaSesion>
  alAutenticar: (session: RespuestaSesion) => void
  alEntrarDemostracion: () => void
  alSolicitarRecuperacion: () => void
  avisoInvitacionApoyo?: string | null
}

export function PantallaTransicionAcceso({
  mensaje,
  className,
}: {
  mensaje?: string
  className: string
}) {
  return (
    <div className={`ed-auth-transition-screen ${className}`} role="status" aria-live="polite">
      <div className="ed-auth-transition-brand">
        <span className="ed-auth-transition-kicker">Tu espacio académico</span>
        <div className="ed-auth-transition-icon" aria-hidden="true">
          <Icono nombre="libro" tamano={48} />
        </div>
        <strong>TesIA</strong>
        <span>Espacio académico trazable</span>
        <div className="ed-auth-startup-status" aria-hidden="true">
          <span>Preparando tu espacio</span>
          <span className="ed-auth-startup-progress"><span /></span>
        </div>
        {mensaje && <small>{mensaje}</small>}
      </div>
    </div>
  )
}

export default function PantallaAcceso({
  tokenCsrf,
  errorConexion,
  alReintentarConexion,
  alActualizarCsrf,
  alIniciarSesion,
  alRegistrarCuenta,
  alAutenticar,
  alSolicitarRecuperacion,
  avisoInvitacionApoyo,
}: PropiedadesPantallaAcceso) {
  const [faseInicio, establecerFaseInicio] = useState<"splash" | "saliendo" | "acceso">("splash")
  const [modo, establecerModo] = useState<"login" | "registro">("login")
  const [nombre, establecerNombre] = useState("")
  const [correo, establecerCorreo] = useState("")
  const [contrasena, establecerContrasena] = useState("")
  const [mostrarContrasena, establecerMostrarContrasena] = useState(false)
  const [confirmarContrasena, establecerConfirmarContrasena] = useState("")
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [enviando, establecerEnviando] = useState(false)
  const { tema, establecerTema } = useTemaEditorial()

  useEffect(() => {
    const temporizadorSalida = window.setTimeout(() => establecerFaseInicio("saliendo"), 2000)
    const temporizadorAcceso = window.setTimeout(() => establecerFaseInicio("acceso"), 2500)
    return () => {
      window.clearTimeout(temporizadorSalida)
      window.clearTimeout(temporizadorAcceso)
    }
  }, [])

  async function manejarEnvio(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!tokenCsrf || enviando) return
    establecerError(null)
    if (modo === "registro") {
      if (!nombre.trim()) {
        establecerError("Ingresa tu nombre completo.")
        return
      }
      if (contrasena !== confirmarContrasena) {
        establecerError("Las contraseñas no coinciden.")
        return
      }
    }
    establecerEnviando(true)
    try {
      const respuesta = modo === "registro" && alRegistrarCuenta
        ? await alRegistrarCuenta(nombre.trim(), correo.trim(), contrasena, tokenCsrf)
        : await alIniciarSesion(correo.trim(), contrasena, tokenCsrf)
      if (!respuesta.authenticated || !respuesta.user) {
        throw new Error("El servidor no devolvió una sesión autenticada.")
      }
      establecerContrasena("")
      establecerConfirmarContrasena("")
      alAutenticar(respuesta)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.kind === "csrf") {
        try {
          await alActualizarCsrf()
          establecerError("Actualizamos la protección de la sesión. Pulsa «Iniciar sesión» para volver a intentarlo.")
        } catch {
          establecerError("No se pudo actualizar la protección CSRF. Recarga la página e inténtalo de nuevo.")
        }
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo iniciar sesión.")
      }
    } finally {
      establecerEnviando(false)
    }
  }

  return (
    <>
    <main
      className={`ed-auth-shell ${faseInicio === "acceso" ? "ed-auth-shell--visible" : "ed-auth-shell--oculto"}`}
      aria-hidden={faseInicio !== "acceso"}
    >
      <div className="ed-auth-theme-control">
        <div className="ed-segmented" role="group" aria-label="Tema visual">
          <BotonCiclicoTema tema={tema} alCambiarTema={establecerTema} soloIcono />
        </div>
      </div>
      <section className="ed-auth-brand">
        <div className="ed-auth-brand-logo">
          <div className="marca-marca" aria-hidden="true">
            <Icono nombre="libro" tamano={21} />
          </div>
          <div>
            <strong style={{ display: "block", fontSize: "17px" }}>TesIA</strong>
            <span style={{ fontSize: "12px" }}>Espacio académico trazable</span>
          </div>
        </div>

        <div className="ed-auth-brand-copy">
          <span className="ed-auth-brand-kicker">Investigación con acompañamiento</span>
          <h1 className="ed-auth-brand-title">
            Redacta con rigor.
            <span>Avanza con confianza.</span>
          </h1>
          <p>
            Verifica fuentes primarias, organiza tu tesis y coordina con tu asesor. También puedes acompañar proyectos de otros estudiantes con citas verificadas por huella SHA-256.
          </p>
        </div>

        <div className="ed-auth-brand-points">
          <span>Sin autoaprobaciones de IA</span>
          <span>Evidencia literal comprobable</span>
          <span>APA 7 · IEEE</span>
        </div>
      </section>

      <section className="ed-auth-panel">
        <div className="ed-auth-stack">
          <div className="ed-auth-mobile-header">
            <div className="ed-auth-mobile-mark" aria-hidden="true">
              <Icono nombre="libro" tamano={23} />
            </div>
            <div className="ed-auth-mobile-brand-copy">
              <strong>TesIA</strong>
              <span>Espacio académico trazable</span>
            </div>
          </div>

          <div className="ed-auth-card">
            <div className="ed-auth-mobile-welcome">
              <strong>Tu tesis, organizada y acompañada.</strong>
              <span>Investiga con fuentes verificables, organiza tus ideas y coordina con tu asesor.</span>
            </div>

            {errorConexion && (
              <div className="autenticacion-alerta" role="alert">
                <span>{errorConexion}</span>
                <button type="button" className="texto-enlace" onClick={alReintentarConexion}>Reintentar conexión</button>
              </div>
            )}

            <div>
              <h2 className="ed-auth-title">
                {modo === "registro" ? "Crear cuenta académica" : "Iniciar sesión"}
              </h2>
              <p className="editorial-page-sub" style={{ margin: 0 }}>
                {modo === "registro"
                  ? "Crea tu cuenta académica; podrás crear tus tesis o aceptar invitaciones como asesor."
                  : "Ingresa con tu correo institucional para continuar."}
              </p>
            </div>

            {alRegistrarCuenta && (
              <div className="ed-segmented" style={{ width: "100%" }} role="tablist" aria-label="Modo de acceso">
                <button
                  type="button"
                  className={modo === "login" ? "activo" : ""}
                  style={{ flex: 1 }}
                  onClick={() => { establecerModo("login"); establecerError(null) }}
                >
                  Ingresar
                </button>
                <button
                  type="button"
                  className={modo === "registro" ? "activo" : ""}
                  style={{ flex: 1 }}
                  onClick={() => { establecerModo("registro"); establecerError(null) }}
                >
                  Registrarse
                </button>
              </div>
            )}

            {avisoInvitacionApoyo && <div className="apoyo-invitar-inicio-sesion-nota" role="status">{avisoInvitacionApoyo}</div>}

            <form className={`ed-auth-form ed-auth-form--${modo}`} onSubmit={manejarEnvio}>
              {modo === "registro" && (
                <div className="ed-auth-field">
                  <label htmlFor="auth-display-name">Nombre completo</label>
                  <input
                    className="ed-input"
                    type="text"
                    id="auth-display-name"
                    name="display_name"
                    autoComplete="name"
                    value={nombre}
                    onChange={(evento) => establecerNombre(evento.target.value)}
                    required
                    maxLength={150}
                    disabled={!tokenCsrf || enviando}
                  />
                </div>
              )}
              <div className="ed-auth-field">
                <label htmlFor="auth-email">Correo electrónico</label>
                <span className="ed-auth-input-wrap">
                  <svg className="ed-auth-input-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <rect x="3" y="5" width="18" height="14" rx="2" />
                    <path d="m4 7 8 6 8-6" />
                  </svg>
                  <input
                    className="ed-input"
                    type="email"
                    id="auth-email"
                    name="email"
                    autoComplete="username"
                    value={correo}
                    onChange={(evento) => establecerCorreo(evento.target.value)}
                    required
                    disabled={!tokenCsrf || enviando}
                  />
                </span>
              </div>
              <div className="ed-auth-field">
                <label htmlFor="auth-password">Contraseña</label>
                <span className="ed-auth-input-wrap">
                  <svg className="ed-auth-input-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <rect x="4" y="10" width="16" height="11" rx="2" />
                    <path d="M8 10V7a4 4 0 1 1 8 0v3M12 14v3" />
                  </svg>
                  <input
                    className="ed-input"
                    type={mostrarContrasena ? "text" : "password"}
                    id="auth-password"
                    name="password"
                    autoComplete={modo === "registro" ? "new-password" : "current-password"}
                    value={contrasena}
                    onChange={(evento) => establecerContrasena(evento.target.value)}
                    required
                    disabled={!tokenCsrf || enviando}
                  />
                  <button
                    className="ed-auth-password-toggle"
                    type="button"
                    aria-label={mostrarContrasena ? "Ocultar contraseña" : "Mostrar contraseña"}
                    aria-pressed={mostrarContrasena}
                    onClick={() => establecerMostrarContrasena((visible) => !visible)}
                    disabled={!tokenCsrf || enviando}
                  >
                    {mostrarContrasena ? "Ocultar" : "Mostrar"}
                  </button>
                </span>
              </div>
              {modo === "registro" && (
                <div className="ed-auth-field">
                  <label htmlFor="auth-confirm-password">Confirmar contraseña</label>
                  <input
                    className="ed-input"
                    type="password"
                    id="auth-confirm-password"
                    name="confirm_password"
                    autoComplete="new-password"
                    value={confirmarContrasena}
                    onChange={(evento) => establecerConfirmarContrasena(evento.target.value)}
                    required
                    disabled={!tokenCsrf || enviando}
                  />
                </div>
              )}
              {errorLocal && <div className="autenticacion-alerta" role="alert">{errorLocal}</div>}
              <button className="ed-btn ed-btn-primary acceso-enviar" type="submit" disabled={!tokenCsrf || enviando}>
                {enviando
                  ? <IndicadorCarga>{modo === "registro" ? "Creando cuenta…" : "Validando…"}</IndicadorCarga>
                  : (modo === "registro" ? "Crear cuenta y entrar" : "Iniciar sesión")}
              </button>
            </form>

            {modo === "login" && (
              <button type="button" className="ed-btn ed-btn-ghost ed-auth-forgot" onClick={alSolicitarRecuperacion}>
                Olvidé mi contraseña
              </button>
            )}
            <small className="autenticacion-alcance">Si eres asesor, solicita al administrador un enlace de invitación.</small>
          </div>
        </div>
      </section>
    </main>
    {faseInicio !== "acceso" && (
      <PantallaTransicionAcceso
        className={`ed-auth-transition-screen--inicio ${faseInicio === "saliendo" ? "is-exiting" : ""}`}
      />
    )}
    </>
  )
}
