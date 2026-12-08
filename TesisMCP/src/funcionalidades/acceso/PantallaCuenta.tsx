import { useEffect, useState, type FormEvent } from "react"
import { ErrorAPI } from "../../api/cliente"
import { aceptarInvitacionCuenta, confirmarRestablecimiento, solicitarRestablecimiento, verificarInvitacionCuenta } from "../../api/autenticacion"
import { IndicadorCarga } from "../../aplicacion/base"

export type RutaCuenta =
  | { tipo: "invitacion"; token: string | null }
  | { tipo: "restablecimiento"; uid: string | null; token: string | null }
  | { tipo: "solicitud-restablecimiento" }

const RUTAS_CUENTA = new Set([
  "/cuenta/aceptar-invitacion",
  "/cuenta/restablecer-contrasena",
  "/cuenta/solicitar-restablecimiento",
])

export function convertirHashCuentaHeredado(hash: string): { pathname: string; hash: string } | null {
  const contenido = hash.replace(/^#/, "")
  if (!contenido.startsWith("/cuenta/")) return null
  const separador = contenido.indexOf("?")
  const pathname = separador < 0 ? contenido : contenido.slice(0, separador)
  if (!RUTAS_CUENTA.has(pathname)) return null
  const consulta = separador < 0 ? "" : contenido.slice(separador + 1)
  const originales = new URLSearchParams(consulta)
  const parametrosSeguros = new URLSearchParams()
  if (pathname === "/cuenta/aceptar-invitacion") {
    const token = originales.get("token")
    if (token) parametrosSeguros.set("token", token)
  } else if (pathname === "/cuenta/restablecer-contrasena") {
    const uid = originales.get("uid")
    const token = originales.get("token")
    if (uid) parametrosSeguros.set("uid", uid)
    if (token) parametrosSeguros.set("token", token)
  }
  const fragmentoSeguro = parametrosSeguros.toString()
  return { pathname, hash: fragmentoSeguro ? `#${fragmentoSeguro}` : "" }
}

export function leerRutaCuenta(
  pathname = window.location.pathname,
  fragmento = window.location.hash,
): RutaCuenta | null {
  let ruta = pathname
  let consulta = fragmento.replace(/^#/, "")
  if (consulta.startsWith("/cuenta/")) {
    const separador = consulta.indexOf("?")
    ruta = separador < 0 ? consulta : consulta.slice(0, separador)
    consulta = separador < 0 ? "" : consulta.slice(separador + 1)
  }
  const parametros = new URLSearchParams(consulta)
  if (ruta === "/cuenta/aceptar-invitacion") {
    return { tipo: "invitacion", token: parametros.get("token") }
  }
  if (ruta === "/cuenta/restablecer-contrasena") {
    return { tipo: "restablecimiento", uid: parametros.get("uid"), token: parametros.get("token") }
  }
  if (ruta === "/cuenta/solicitar-restablecimiento") {
    return { tipo: "solicitud-restablecimiento" }
  }
  return null
}

interface PropiedadesPantallaCuenta {
  ruta: RutaCuenta
  tokenCsrf: string
  haySesionActiva: boolean
  alCerrarSesion: () => Promise<void>
  alVolverAlAcceso: () => void
}

function limpiarSecretoDeLaDireccion() {
  window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`)
}

function ErrorVisible({ mensaje }: { mensaje: string | null }) {
  return mensaje ? <div className="autenticacion-alerta" role="alert">{mensaje}</div> : null
}

function mensajeSeguroDeError(causa: unknown, ruta: RutaCuenta): string {
  const contieneToken = (ruta.tipo === "invitacion" || ruta.tipo === "restablecimiento") && Boolean(ruta.token)
  if (contieneToken && causa instanceof ErrorAPI) {
    if (causa.kind === "csrf") return "La protección de la sesión venció. Recarga la página e inténtalo de nuevo."
    if (causa.status === 429) return "Se superó el límite de intentos. Espera antes de volver a intentarlo."
    return "El enlace no es válido, venció o ya se utilizó. Solicita una nueva invitación o recuperación."
  }
  return causa instanceof Error ? causa.message : "No se pudo completar la solicitud."
}

export default function PantallaCuenta({
  ruta,
  tokenCsrf,
  haySesionActiva,
  alCerrarSesion,
  alVolverAlAcceso,
}: PropiedadesPantallaCuenta) {
  const [correoInvitacion, establecerCorreoInvitacion] = useState<string | null>(null)
  const [invitacionCargando, establecerInvitacionCargando] = useState(ruta.tipo === "invitacion")
  const [invitacionCompletada, establecerInvitacionCompletada] = useState(false)
  const [restablecimientoCompletado, establecerRestablecimientoCompletado] = useState(false)
  const [solicitudCompletada, establecerSolicitudCompletada] = useState(false)
  const [nombreVisible, establecerNombreVisible] = useState("")
  const [correo, establecerCorreo] = useState("")
  const [contrasena, establecerContrasena] = useState("")
  const [confirmacion, establecerConfirmacion] = useState("")
  const [errorLocal, establecerErrorLocal] = useState<string | null>(null)
  const [enviando, establecerEnviando] = useState(false)

  useEffect(() => {
    establecerInvitacionCompletada(false)
    establecerRestablecimientoCompletado(false)
    establecerSolicitudCompletada(false)
    establecerErrorLocal(null)
    establecerContrasena("")
    establecerConfirmacion("")
    if (ruta.tipo !== "invitacion") {
      establecerInvitacionCargando(false)
      return
    }
    let montado = true
    establecerInvitacionCargando(true)
    if (!ruta.token) {
      establecerCorreoInvitacion(null)
      establecerInvitacionCargando(false)
      return
    }
    void verificarInvitacionCuenta(ruta.token, tokenCsrf)
      .then((respuesta) => {
        if (montado) establecerCorreoInvitacion(respuesta.valida ? respuesta.correo ?? null : null)
      })
      .catch(() => {
        if (montado) establecerCorreoInvitacion(null)
      })
      .finally(() => {
        if (montado) establecerInvitacionCargando(false)
      })
    return () => { montado = false }
  }, [ruta, tokenCsrf])

  async function manejarEnvio(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (enviando) return
    establecerErrorLocal(null)
    establecerEnviando(true)
    try {
      if (ruta.tipo === "invitacion") {
        if (haySesionActiva) throw new Error("Cierra la sesión actual antes de aceptar la invitación.")
        if (!ruta.token || !correoInvitacion) throw new Error("La invitación no es válida o ya venció.")
        if (contrasena !== confirmacion) throw new Error("Las contraseñas no coinciden.")
        await aceptarInvitacionCuenta(ruta.token, nombreVisible.trim(), contrasena, tokenCsrf)
        limpiarSecretoDeLaDireccion()
        establecerContrasena("")
        establecerConfirmacion("")
        establecerInvitacionCompletada(true)
      } else if (ruta.tipo === "restablecimiento") {
        if (!ruta.uid || !ruta.token) throw new Error("El enlace no es válido o ya venció.")
        if (contrasena !== confirmacion) throw new Error("Las contraseñas no coinciden.")
        await confirmarRestablecimiento(ruta.uid, ruta.token, contrasena, tokenCsrf)
        limpiarSecretoDeLaDireccion()
        establecerContrasena("")
        establecerConfirmacion("")
        establecerRestablecimientoCompletado(true)
      } else {
        const respuesta = await solicitarRestablecimiento(correo.trim(), tokenCsrf)
        establecerErrorLocal(respuesta.detail)
        establecerSolicitudCompletada(true)
      }
    } catch (causa) {
      establecerErrorLocal(mensajeSeguroDeError(causa, ruta))
    } finally {
      establecerEnviando(false)
    }
  }

  async function manejarCierreSesionInvitacion() {
    if (enviando) return
    establecerErrorLocal(null)
    establecerEnviando(true)
    try {
      await alCerrarSesion()
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo cerrar la sesión.")
    } finally {
      establecerEnviando(false)
    }
  }

  let titulo = "Recuperar contraseña"
  let descripcion = "Escribe el correo asociado a tu cuenta. Si existe una cuenta activa, enviaremos instrucciones."
  if (ruta.tipo === "invitacion") {
    titulo = invitacionCompletada ? "Cuenta creada" : "Aceptar invitación"
    descripcion = invitacionCompletada
      ? "Tu correo quedó verificado. Ya puedes iniciar sesión; la cuenta no recibe acceso automático a ningún proyecto."
      : "El enlace confirma que tienes acceso a este correo. Completa tus datos para crear una cuenta."
  } else if (ruta.tipo === "restablecimiento") {
    titulo = restablecimientoCompletado ? "Contraseña actualizada" : "Crear una nueva contraseña"
    descripcion = restablecimientoCompletado
      ? "La contraseña se actualizó. Inicia sesión con la nueva contraseña."
      : "Elige una contraseña nueva para recuperar el acceso a tu cuenta."
  } else if (solicitudCompletada) {
    titulo = "Revisa tu correo"
    descripcion = "Si existe una cuenta activa con ese correo, recibirás instrucciones para recuperar el acceso."
  }

  const puedeEnviar = Boolean(tokenCsrf) && !enviando
  const mostrarInvitacionInvalida = ruta.tipo === "invitacion" && !invitacionCargando && !correoInvitacion && !invitacionCompletada
  const mostrarEnlaceInvalido = ruta.tipo === "restablecimiento" && (!ruta.uid || !ruta.token) && !restablecimientoCompletado

  return (
    <main className="inicio-sesion-pantalla">
      <section className="inicio-sesion-marca-panel">
        <div className="inicio-sesion-marca">
          <div className="marca-marca" aria-hidden="true">T</div>
          <div><b>TesIA</b><span>Escritura e investigación académica</span></div>
        </div>
        <div className="inicio-sesion-promesa">
          <span className="sobretitulo">ACCESO SEGURO</span>
          <h1>Tu cuenta, bajo tu control.</h1>
          <p>Las invitaciones verifican el correo. El acceso a cada tesis sigue dependiendo de su membresía.</p>
        </div>
        <div className="inicio-sesion-funcion-lista">
          <span>Invitaciones de un solo uso</span>
          <span>Recuperación sin revelar cuentas</span>
          <span>Permisos comprobados por proyecto</span>
        </div>
      </section>
      <section className="inicio-sesion-formulario-panel">
        <div className="inicio-sesion-tarjeta">
          <span className="sobretitulo azul">Cuenta TesIA</span>
          <h2>{titulo}</h2>
          <p>{ruta.tipo === "invitacion" && invitacionCargando ? "Comprobando la invitación…" : descripcion}</p>

          {ruta.tipo === "invitacion" && invitacionCompletada ? (
            <div className="apoyo-invitar-inicio-sesion-nota" role="status">Tu cuenta se creó y el correo quedó verificado.</div>
          ) : ruta.tipo === "restablecimiento" && restablecimientoCompletado ? (
            <div className="apoyo-invitar-inicio-sesion-nota" role="status">La contraseña ya se actualizó.</div>
          ) : ruta.tipo === "solicitud-restablecimiento" && solicitudCompletada ? (
            <div className="apoyo-invitar-inicio-sesion-nota" role="status">{errorLocal}</div>
          ) : mostrarInvitacionInvalida || mostrarEnlaceInvalido ? (
            <div className="autenticacion-alerta" role="alert">El enlace no es válido, ya venció o ya se utilizó. Solicita una nueva invitación o recuperación.</div>
          ) : ruta.tipo === "invitacion" && haySesionActiva ? (
            <>
              <div className="apoyo-invitar-inicio-sesion-nota" role="status">Cierra la sesión actual para crear la cuenta invitada.</div>
              <ErrorVisible mensaje={errorLocal} />
              <button className="boton boton-principal" type="button" disabled={enviando} onClick={() => void manejarCierreSesionInvitacion()}>
                {enviando ? <IndicadorCarga>Cerrando sesión…</IndicadorCarga> : "Cerrar sesión y continuar"}
              </button>
            </>
          ) : ruta.tipo === "invitacion" && invitacionCargando ? null : (
            <form onSubmit={(evento) => void manejarEnvio(evento)}>
              {ruta.tipo === "invitacion" && (
                <>
                  <label className="inicio-sesion-campo">
                    Correo invitado
                    <input type="email" value={correoInvitacion ?? ""} readOnly />
                  </label>
                  <label className="inicio-sesion-campo">
                    Nombre visible
                    <input value={nombreVisible} onChange={(evento) => establecerNombreVisible(evento.target.value)} autoComplete="name" maxLength={150} required />
                  </label>
                </>
              )}
              {ruta.tipo === "solicitud-restablecimiento" ? (
                <label className="inicio-sesion-campo">
                  Correo electrónico
                  <input type="email" value={correo} onChange={(evento) => establecerCorreo(evento.target.value)} autoComplete="email" required />
                </label>
              ) : (
                <>
                  <label className="inicio-sesion-campo">
                    Nueva contraseña
                    <input type="password" value={contrasena} onChange={(evento) => establecerContrasena(evento.target.value)} autoComplete="new-password" required disabled={ruta.tipo === "invitacion" && !correoInvitacion} />
                  </label>
                  <label className="inicio-sesion-campo">
                    Repite la contraseña
                    <input type="password" value={confirmacion} onChange={(evento) => establecerConfirmacion(evento.target.value)} autoComplete="new-password" required disabled={ruta.tipo === "invitacion" && !correoInvitacion} />
                  </label>
                </>
              )}
              <ErrorVisible mensaje={errorLocal} />
              <button className="boton boton-principal acceso-enviar" type="submit" disabled={!puedeEnviar || (ruta.tipo === "invitacion" && !correoInvitacion)}>
                {enviando ? <IndicadorCarga>Procesando…</IndicadorCarga> : ruta.tipo === "invitacion" ? "Crear cuenta" : ruta.tipo === "restablecimiento" ? "Actualizar contraseña" : "Enviar instrucciones"}
              </button>
            </form>
          )}
          <button type="button" className="texto-enlace" onClick={alVolverAlAcceso}>Volver al inicio de sesión</button>
        </div>
      </section>
    </main>
  )
}
