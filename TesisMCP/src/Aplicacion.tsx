import { lazy, useCallback, useEffect, useMemo, useRef, useState } from "react"
import { useLocation, useNavigate } from "react-router"
import { ErrorAPI } from "./api/cliente"
import { obtenerSesion, iniciarSesion, cerrarSesion, registrarCuenta } from "./api/autenticacion"
import { obtenerProyecto, listarProyectos } from "./api/proyectos"
import { establecerCargaDirectaDisponible } from "./api/cargas"
import type { EstadoProyecto, ResumenProyecto, RespuestaSesion, UsuarioSesion } from "./api/tipos"
import PantallaAcceso, { PantallaTransicionAcceso } from "./funcionalidades/acceso/PantallaAcceso"
import PantallaCuenta, { convertirHashCuentaHeredado, leerRutaCuenta } from "./funcionalidades/acceso/PantallaCuenta"
import { EstructuraAplicacionTesis, PanelPrincipal, type PantallaApp } from "./aplicacion/EspacioTrabajo"
import { IndicadorCarga } from "./aplicacion/base"
import { descargarBorradorDOCX } from "./api/exportaciones"
import { identificarRutaPantalla, rutaProyecto, type IdRutaPantalla } from "./aplicacion/rutas"

const PantallaRecorrido = lazy(() => import("./funcionalidades/recorrido/PantallaRecorrido"))
const PantallaDefinicionTema = lazy(() => import("./funcionalidades/recorrido/PantallaDefinicionTema"))
const PantallaBiblioteca = lazy(() => import("./funcionalidades/biblioteca/PantallaBiblioteca"))
const PantallaAsesor = lazy(() => import("./funcionalidades/asesoria/PantallaAsesor"))
const PantallaAsistenteIA = lazy(() => import("./funcionalidades/ia/PantallaAsistenteIA").then((modulo) => ({ default: modulo.PantallaAsistenteIA })))
const PantallaArtefactosInvestigacion = lazy(() => import("./funcionalidades/artefactos/PantallaArtefactosInvestigacion").then((modulo) => ({ default: modulo.PantallaArtefactosInvestigacion })))
const PantallaSeleccionProyecto = lazy(() => import("./funcionalidades/proyectos/PantallaSeleccionProyecto"))
const AplicacionDemostracion = lazy(() => import("./AplicacionDemo"))
const VistaPreviewEditorial = lazy(() => import("./redisenio_editorial/VistaPreviewEditorial"))
const VistaRevision = lazy(() => import("./aplicacion/VistaRevision").then((modulo) => ({ default: modulo.VistaRevision })))
const VistaEditor = lazy(() => import("./aplicacion/VistaEditor").then((modulo) => ({ default: modulo.VistaEditor })))
const PantallaEspacioApoyos = lazy(() => import("./funcionalidades/apoyos/PantallaEspacioApoyos"))

type DisponibilidadSesion = "comprobando" | "disponible" | "no_disponible"
type ErrorCargaProyecto = { projectId: string; status: number | null; mensaje: string }

const PANTALLAS_PROYECTO: Partial<Record<IdRutaPantalla, PantallaApp>> = {
  tesis: "tesis",
  tema: "tema",
  editor: "editor",
  fuentes: "fuentes",
  recorrido: "recorrido",
  revision: "revision",
  asesor: "asesor",
  ia: "ia",
  artefactos: "artefactos",
}

const RUTAS_PROTEGIDAS = new Set<IdRutaPantalla>([
  "proyectos",
  "inicio_proyecto",
  "tesis",
  "tema",
  "editor",
  "fuentes",
  "recorrido",
  "revision",
  "asesor",
  "ia",
  "artefactos",
  "apoyo",
])
const RUTAS_CUENTA = new Set<IdRutaPantalla>(["cuenta_solicitar", "cuenta_aceptar", "cuenta_restablecer"])

function leerTokenDeFragmento(fragmento: string): string | null {
  return new URLSearchParams(fragmento.replace(/^#/, "")).get("token")
}

function fragmentoConToken(token: string | null): string {
  if (!token) return ""
  const parametros = new URLSearchParams()
  parametros.set("token", token)
  return `#${parametros.toString()}`
}

function leerInvitacionApoyoHeredada(ruta: string, busqueda: string): { invitationId: string; token: string | null } | null {
  if (ruta !== "/") return null
  const parametros = new URLSearchParams(busqueda)
  const invitationId = parametros.get("support_invitation")
  if (!invitationId) return null
  return { invitationId, token: parametros.get("token") }
}

function destinoSeguroTrasAcceso(estado: unknown): string | null {
  if (!estado || typeof estado !== "object" || !("from" in estado)) return null
  const desde = (estado as { from?: unknown }).from
  if (!desde || typeof desde !== "object" || !("pathname" in desde)) return null
  const pathname = (desde as { pathname?: unknown }).pathname
  if (typeof pathname !== "string" || !pathname.startsWith("/") || pathname.startsWith("//")) return null
  const ruta = identificarRutaPantalla(pathname)
  if (!RUTAS_PROTEGIDAS.has(ruta.id)) return null
  if (ruta.id === "apoyo") {
    const hash = "hash" in desde && typeof (desde as { hash?: unknown }).hash === "string"
      ? (desde as { hash: string }).hash
      : ""
    return `${pathname}${fragmentoConToken(leerTokenDeFragmento(hash))}`
  }
  return pathname
}

async function buscarResumenAutorizado(projectId: string): Promise<ResumenProyecto | null> {
  let desplazamiento = 0
  while (true) {
    const pagina = await listarProyectos(desplazamiento, 100)
    const resumen = pagina.projects.find((proyecto) => proyecto.project_id === projectId)
    if (resumen) return resumen
    if (!pagina.has_more) return null
    const siguiente = pagina.offset + pagina.limit
    if (pagina.limit <= 0 || siguiente <= desplazamiento) {
      throw new Error("El servidor devolvió una paginación de proyectos no válida.")
    }
    desplazamiento = siguiente
  }
}

function cargarEstado(mensaje: string) {
  return (
    <main className="acceso-cargando" role="status">
      <div style={{ display: "inline-flex", alignItems: "center", gap: "10px", padding: "12px 18px", borderRadius: "10px", background: "var(--ed-surface, #ffffff)", border: "1px solid var(--ed-border, #e5e0d6)", boxShadow: "0 2px 10px rgba(56,42,35,.06)", fontSize: "13px", color: "var(--ed-text, #1c1b19)" }}>
        <IndicadorCarga>{mensaje}</IndicadorCarga>
      </div>
    </main>
  )
}

type FaseTransicionPostAcceso = "inactiva" | "visible" | "saliendo"

export default function Aplicacion() {
  const [faseTransicionPostAcceso, establecerFaseTransicionPostAcceso] =
    useState<FaseTransicionPostAcceso>("inactiva")

  useEffect(() => {
    if (faseTransicionPostAcceso === "inactiva") return
    const temporizador = window.setTimeout(
      () => establecerFaseTransicionPostAcceso(faseTransicionPostAcceso === "visible" ? "saliendo" : "inactiva"),
      faseTransicionPostAcceso === "visible" ? 1560 : 420,
    )
    return () => window.clearTimeout(temporizador)
  }, [faseTransicionPostAcceso])

  const iniciarTransicionPostAcceso = useCallback(() => {
    establecerFaseTransicionPostAcceso("visible")
  }, [])

  return (
    <>
      <AplicacionContenido alIniciarTransicionPostAcceso={iniciarTransicionPostAcceso} />
      {faseTransicionPostAcceso !== "inactiva" && (
        <PantallaTransicionAcceso
          mensaje="Iniciando sesión…"
          className={`ed-auth-transition-screen--post ${faseTransicionPostAcceso === "saliendo" ? "is-exiting" : ""}`}
        />
      )}
    </>
  )
}

function AplicacionContenido({
  alIniciarTransicionPostAcceso,
}: {
  alIniciarTransicionPostAcceso: () => void
}) {
  const location = useLocation()
  const navigate = useNavigate()
  const rutaActual = identificarRutaPantalla(location.pathname)
  const pantallaProyecto = PANTALLAS_PROYECTO[rutaActual.id] ?? null
  const idProyectoRuta = pantallaProyecto ? rutaActual.projectId : null
  const hashCuentaHeredado = useMemo(() => convertirHashCuentaHeredado(location.hash), [location.hash])
  const invitacionApoyoHeredada = useMemo(
    () => leerInvitacionApoyoHeredada(location.pathname, location.search),
    [location.pathname, location.search],
  )
  const rutaCuenta = useMemo(
    () => RUTAS_CUENTA.has(rutaActual.id) ? leerRutaCuenta(location.pathname, location.hash) : null,
    [rutaActual.id, location.pathname, location.hash],
  )
  const invitacionApoyo = useMemo(() => {
    if (rutaActual.id === "apoyo" && rutaActual.invitationId) {
      return { invitationId: rutaActual.invitationId, token: leerTokenDeFragmento(location.hash) }
    }
    return invitacionApoyoHeredada
  }, [rutaActual.id, rutaActual.invitationId, invitacionApoyoHeredada, location.hash])

  const [disponibilidadSesion, establecerDisponibilidadSesion] = useState<DisponibilidadSesion>("comprobando")
  const [versionSesion, establecerVersionSesion] = useState(0)
  const [usuarioSesion, establecerUsuarioSesion] = useState<UsuarioSesion | null>(null)
  const [tokenCsrf, setCsrfToken] = useState<string | null>(null)
  const [errorConexion, establecerErrorConexion] = useState<string | null>(null)
  const [avisoProyecto, establecerAvisoProyecto] = useState<string | null>(null)
  const [recargarProyectos, establecerRecargaProyectos] = useState(0)
  const [idProyectoAbriendo, establecerIdProyectoAbriendo] = useState<string | null>(null)
  const [proyectoSeleccionado, establecerProyectoSeleccionado] = useState<ResumenProyecto | null>(null)
  const [detallesProyecto, establecerDetallesProyecto] = useState<EstadoProyecto | null>(null)
  const [cargandoProyecto, establecerCargandoProyecto] = useState(false)
  const [errorCargaProyecto, establecerErrorCargaProyecto] = useState<ErrorCargaProyecto | null>(null)
  const [cerrandoSesion, establecerCerrandoSesion] = useState(false)
  const cierreSesionEnCursoRef = useRef(false)

  const actualizarSesion = useCallback(async () => {
    establecerDisponibilidadSesion("comprobando")
    establecerErrorConexion(null)
    try {
      const respuesta = await obtenerSesion()
      setCsrfToken(respuesta.csrf_token)
      establecerUsuarioSesion(respuesta.authenticated ? respuesta.user : null)
      establecerDisponibilidadSesion("disponible")
      establecerVersionSesion((version) => version + 1)
    } catch (causa) {
      setCsrfToken(null)
      establecerUsuarioSesion(null)
      establecerDisponibilidadSesion("no_disponible")
      establecerVersionSesion((version) => version + 1)
      establecerErrorConexion(causa instanceof Error ? causa.message : "No se pudo conectar con Django.")
    }
  }, [])

  useEffect(() => {
    void actualizarSesion()
  }, [actualizarSesion])

  useEffect(() => {
    if (hashCuentaHeredado) {
      navigate({ pathname: hashCuentaHeredado.pathname, search: "", hash: hashCuentaHeredado.hash }, { replace: true })
      return
    }
    if (invitacionApoyoHeredada) {
      navigate({
        pathname: `/apoyos/invitaciones/${encodeURIComponent(invitacionApoyoHeredada.invitationId)}`,
        search: "",
        hash: fragmentoConToken(invitacionApoyoHeredada.token),
      }, { replace: true })
    }
  }, [hashCuentaHeredado, invitacionApoyoHeredada, navigate])

  useEffect(() => {
    if (hashCuentaHeredado || invitacionApoyoHeredada || disponibilidadSesion === "comprobando") return
    if (rutaActual.id === "inicio") {
      navigate(usuarioSesion ? "/proyectos" : "/acceso", { replace: true })
      return
    }
    if (rutaActual.id === "inicio_proyecto" && rutaActual.projectId) {
      navigate(rutaProyecto(rutaActual.projectId, "tesis"), { replace: true })
      return
    }
    if (rutaActual.id === "acceso" && !usuarioSesion) {
      cierreSesionEnCursoRef.current = false
    }
    if (rutaActual.id === "acceso" && usuarioSesion) {
      navigate(destinoSeguroTrasAcceso(location.state) ?? "/proyectos", { replace: true })
      return
    }
    if (RUTAS_PROTEGIDAS.has(rutaActual.id) && !usuarioSesion && !cierreSesionEnCursoRef.current) {
      navigate("/acceso", {
        replace: true,
        state: { from: { pathname: location.pathname, search: location.search, hash: location.hash } },
      })
    }
  }, [
    disponibilidadSesion,
    hashCuentaHeredado,
    invitacionApoyoHeredada,
    location.hash,
    location.pathname,
    location.search,
    location.state,
    navigate,
    rutaActual.id,
    rutaActual.projectId,
    usuarioSesion,
  ])

  const manejarAccesoNoAutorizado = useCallback(() => {
    const desde = { pathname: window.location.pathname, search: window.location.search, hash: window.location.hash }
    establecerUsuarioSesion(null)
    establecerIdProyectoAbriendo(null)
    establecerProyectoSeleccionado(null)
    establecerDetallesProyecto(null)
    establecerErrorCargaProyecto(null)
    navigate("/acceso", { replace: true, state: { from: desde } })
    void actualizarSesion()
  }, [actualizarSesion, navigate])

  useEffect(() => {
    let vigente = true
    if (!idProyectoRuta || disponibilidadSesion !== "disponible" || !usuarioSesion) {
      establecerIdProyectoAbriendo(null)
      establecerProyectoSeleccionado(null)
      establecerDetallesProyecto(null)
      establecerCargandoProyecto(false)
      establecerErrorCargaProyecto(null)
      return () => { vigente = false }
    }

    const mismoProyectoCargado =
      proyectoSeleccionado?.project_id === idProyectoRuta &&
      detallesProyecto?.project_id === idProyectoRuta
    if (!mismoProyectoCargado) {
      establecerProyectoSeleccionado(null)
      establecerDetallesProyecto(null)
    }
    establecerErrorCargaProyecto(null)
    establecerCargandoProyecto(!mismoProyectoCargado)

    void (async () => {
      try {
        const [detalles, resumen] = await Promise.all([
          obtenerProyecto(idProyectoRuta),
          buscarResumenAutorizado(idProyectoRuta),
        ])
        if (!vigente) return
        if (detalles.project_id !== idProyectoRuta) {
          throw new Error("El servidor devolvió un proyecto distinto al solicitado.")
        }
        if (!resumen) {
          throw new ErrorAPI(403, "El proyecto no aparece entre los proyectos autorizados para esta cuenta.", "permission")
        }
        establecerProyectoSeleccionado(resumen)
        establecerDetallesProyecto(detalles)
        establecerCargaDirectaDisponible(detalles.direct_upload_enabled)
      } catch (causa) {
        if (!vigente) return
        if (causa instanceof ErrorAPI && causa.status === 401) {
          manejarAccesoNoAutorizado()
        } else if (causa instanceof ErrorAPI) {
          establecerErrorCargaProyecto({
            projectId: idProyectoRuta,
            status: causa.status,
            mensaje: causa.status === 403
              ? "Tu cuenta no tiene permiso para abrir este proyecto."
              : causa.status === 404 || causa.status === 422
                ? "El proyecto no existe o el acceso fue revocado."
                : causa.message,
          })
        } else {
          establecerErrorCargaProyecto({ projectId: idProyectoRuta, status: null, mensaje: causa instanceof Error ? causa.message : "No se pudo cargar el proyecto." })
        }
      } finally {
        if (vigente) establecerCargandoProyecto(false)
      }
    })()

    return () => { vigente = false }
  }, [disponibilidadSesion, idProyectoRuta, manejarAccesoNoAutorizado, usuarioSesion?.id, versionSesion])

  const manejarAutenticacion = useCallback((respuesta: RespuestaSesion) => {
    alIniciarTransicionPostAcceso()
    cierreSesionEnCursoRef.current = false
    establecerIdProyectoAbriendo(null)
    setCsrfToken(respuesta.csrf_token)
    establecerUsuarioSesion(respuesta.user)
    establecerDisponibilidadSesion("disponible")
    establecerErrorConexion(null)
    establecerAvisoProyecto(null)
    navigate(destinoSeguroTrasAcceso(location.state) ?? "/proyectos", { replace: true })
  }, [alIniciarTransicionPostAcceso, location.state, navigate])

  const actualizarCsrf = useCallback(async () => {
    const respuesta = await obtenerSesion()
    setCsrfToken(respuesta.csrf_token)
    establecerDisponibilidadSesion("disponible")
    establecerVersionSesion((version) => version + 1)
    establecerErrorConexion(null)
    establecerUsuarioSesion(respuesta.authenticated ? respuesta.user : null)
  }, [])

  const manejarCierreSesion = useCallback(async (destinoTrasCierre = "/acceso") => {
    if (!tokenCsrf) throw new Error("No hay un token de seguridad disponible. Recarga la sesión antes de cerrar.")
    if (cerrandoSesion) return
    establecerCerrandoSesion(true)
    try {
      const respuesta = await cerrarSesion(tokenCsrf)
      if (respuesta.authenticated) throw new Error("El servidor no confirmó el cierre de sesión.")
      cierreSesionEnCursoRef.current = true
      navigate(destinoTrasCierre, { replace: true, state: null })
      establecerIdProyectoAbriendo(null)
      establecerUsuarioSesion(null)
      establecerProyectoSeleccionado(null)
      establecerDetallesProyecto(null)
      establecerAvisoProyecto(null)
    } catch (causa) {
      cierreSesionEnCursoRef.current = false
      if (causa instanceof ErrorAPI && causa.kind === "csrf") {
        try {
          await actualizarCsrf()
        } catch {
          throw new Error("No se pudo actualizar la protección CSRF. Recarga la página para cerrar sesión.")
        }
        throw new Error("Se actualizó la protección CSRF. Pulsa «Cerrar sesión» de nuevo.")
      }
      throw causa
    } finally {
      establecerCerrandoSesion(false)
    }
  }, [tokenCsrf, cerrandoSesion, actualizarCsrf, navigate])

  const manejarAperturaProyecto = useCallback(async (proyecto: ResumenProyecto) => {
    establecerIdProyectoAbriendo(proyecto.project_id)
    establecerAvisoProyecto(null)
    navigate(rutaProyecto(proyecto.project_id, "tesis"))
    return true
  }, [navigate])

  const manejarCambioProyecto = useCallback(() => {
    establecerProyectoSeleccionado(null)
    establecerDetallesProyecto(null)
    establecerAvisoProyecto(null)
    establecerIdProyectoAbriendo(null)
    establecerRecargaProyectos((clave) => clave + 1)
    navigate("/proyectos")
  }, [navigate])

  const manejarPerdidaAcceso = useCallback(() => {
    establecerIdProyectoAbriendo(null)
    establecerProyectoSeleccionado(null)
    establecerDetallesProyecto(null)
    establecerErrorCargaProyecto(null)
    establecerAvisoProyecto("El proyecto o capítulo dejó de estar disponible. Se actualizó la lista de proyectos.")
    establecerRecargaProyectos((clave) => clave + 1)
    navigate("/proyectos")
  }, [navigate])

  const manejarCierreSesionSeguro = useCallback(() => {
    void (async () => {
      try {
        await manejarCierreSesion()
      } catch (causa) {
        establecerAvisoProyecto(causa instanceof Error ? causa.message : "No se pudo cerrar la sesión.")
      }
    })()
  }, [manejarCierreSesion])

  const manejarVolverAlAcceso = useCallback(() => {
    navigate("/acceso", { replace: true })
    void actualizarSesion()
  }, [actualizarSesion, navigate])

  const manejarSolicitudRecuperacion = useCallback(() => {
    navigate("/cuenta/solicitar-restablecimiento")
  }, [navigate])

  const manejarConsumoTokenApoyo = useCallback(() => {
    navigate({ pathname: location.pathname, search: "", hash: "" }, { replace: true })
  }, [location.pathname, navigate])

  if (hashCuentaHeredado || invitacionApoyoHeredada) {
    return cargarEstado("Preparando el enlace de acceso…")
  }

  if (RUTAS_CUENTA.has(rutaActual.id) && rutaCuenta) {
    if (!tokenCsrf) {
      return (
        <main className="acceso-cargando" role="status">
          <p>{errorConexion ?? "Conectando para proteger esta solicitud…"}</p>
          <button type="button" className="texto-enlace" onClick={() => void actualizarSesion()}>Reintentar conexión</button>
        </main>
      )
    }
    return (
      <PantallaCuenta
        ruta={rutaCuenta}
        tokenCsrf={tokenCsrf}
        haySesionActiva={Boolean(usuarioSesion)}
        alCerrarSesion={() => manejarCierreSesion(`${location.pathname}${location.search}${location.hash}`)}
        alVolverAlAcceso={manejarVolverAlAcceso}
      />
    )
  }

  if (rutaActual.id === "demostracion") {
    return <AplicacionDemostracion alSalirDemostracion={() => navigate("/acceso", { replace: true })} />
  }

  if (rutaActual.id === "preview_ui") {
    return <VistaPreviewEditorial />
  }

  if (rutaActual.id === "acceso") {
    if (disponibilidadSesion === "comprobando") return cargarEstado("Comprobando la sesión…")
    if (usuarioSesion) return cargarEstado("Abriendo tus proyectos…")
    return (
      <PantallaAcceso
        tokenCsrf={tokenCsrf}
        errorConexion={errorConexion}
        alReintentarConexion={() => void actualizarSesion()}
        alActualizarCsrf={actualizarCsrf}
        alIniciarSesion={(correo, contrasena, csrf) => iniciarSesion(correo, contrasena, csrf)}
        alRegistrarCuenta={(nombre, correo, contrasena, csrf) => registrarCuenta(nombre, correo, contrasena, csrf)}
        alAutenticar={manejarAutenticacion}
        alEntrarDemostracion={() => navigate("/demostracion")}
        alSolicitarRecuperacion={manejarSolicitudRecuperacion}
      />
    )
  }

  if (RUTAS_PROTEGIDAS.has(rutaActual.id)) {
    if (disponibilidadSesion === "comprobando") return cargarEstado("Comprobando la sesión…")
    if (!usuarioSesion) {
      return cargarEstado(disponibilidadSesion === "no_disponible" ? "No se pudo comprobar tu sesión. Reintenta la conexión." : "Abriendo el acceso…")
    }
  }

  if (rutaActual.id === "proyectos" && usuarioSesion) {
    return (
      <PantallaSeleccionProyecto
        key={`${usuarioSesion.id}:${recargarProyectos}`}
        usuario={usuarioSesion}
        tokenCsrf={tokenCsrf ?? ""}
        aviso={avisoProyecto}
        claveRecarga={recargarProyectos}
        idProyectoAbriendose={idProyectoAbriendo}
        alAbrirProyecto={manejarAperturaProyecto}
        alNoAutorizado={manejarAccesoNoAutorizado}
        alActualizarCsrf={actualizarCsrf}
        alCerrarSesion={manejarCierreSesion}
      />
    )
  }

  if (rutaActual.id === "apoyo" && invitacionApoyo && usuarioSesion) {
    return (
      <PantallaEspacioApoyos
        idInvitacion={invitacionApoyo.invitationId}
        tokenInvitacion={invitacionApoyo.token}
        tokenCsrf={tokenCsrf ?? ""}
        usuario={usuarioSesion}
        alConsumirToken={manejarConsumoTokenApoyo}
        alNoAutorizado={manejarAccesoNoAutorizado}
        alCerrarSesion={manejarCierreSesion}
      />
    )
  }

  if (pantallaProyecto && idProyectoRuta && usuarioSesion) {
    if (errorCargaProyecto?.projectId === idProyectoRuta) {
      const estado = errorCargaProyecto.status === 403 ? "Acceso denegado" : errorCargaProyecto.status === 404 ? "Proyecto no disponible" : "No se pudo abrir el proyecto"
      return (
        <main className="pagina" role="main">
          <section className="seccion-tarjeta estado-pantalla" aria-labelledby="error-proyecto-titulo">
            <span className="sobretitulo">PROYECTO</span>
            <h1 id="error-proyecto-titulo">{estado}</h1>
            <p role="alert">{errorCargaProyecto.mensaje}</p>
            <button className="boton boton-principal" type="button" onClick={manejarCambioProyecto}>Volver a proyectos</button>
          </section>
        </main>
      )
    }
    if (!proyectoSeleccionado || !detallesProyecto ||
      proyectoSeleccionado.project_id !== idProyectoRuta || detallesProyecto.project_id !== idProyectoRuta) {
      return cargarEstado("Verificando la sesión y el acceso al proyecto…")
    }

    const manejarDescargarTesis = () => {
      let estiloExportacion: "APA_7" | "IEEE" = "APA_7"
      try {
        if (localStorage.getItem(`tesismcp:export-style:${detallesProyecto.project_id}`) === "IEEE") estiloExportacion = "IEEE"
      } catch { /* Usa APA 7 si el navegador bloquea el almacenamiento. */ }
      void descargarBorradorDOCX(detallesProyecto.project_id, estiloExportacion).catch((causa) =>
        establecerAvisoProyecto(causa instanceof Error ? causa.message : "No se pudo descargar la tesis."),
      )
    }

    return (
      <EstructuraAplicacionTesis
        pantalla={pantallaProyecto}
        usuario={usuarioSesion}
        proyecto={proyectoSeleccionado}
        detalles={detallesProyecto}
        tokenCsrf={tokenCsrf ?? ""}
        alActualizarUsuario={(actualizado) => establecerUsuarioSesion(actualizado)}
        alCambiarProyecto={manejarCambioProyecto}
        alCerrarSesion={manejarCierreSesionSeguro}
      >
        {avisoProyecto && (
          <div className="aviso aviso-error" role="alert" style={{ margin: "10px 18px 0" }}>
            {avisoProyecto}
          </div>
        )}
        {pantallaProyecto === "tema" ? (
          <PantallaDefinicionTema
            proyecto={proyectoSeleccionado}
            detalles={detallesProyecto}
            tokenCsrf={tokenCsrf ?? ""}
            alIrIntroduccion={() => navigate(`${rutaProyecto(idProyectoRuta, "editor")}?capitulo=1`)}
            alCambiarVersionEstado={(nuevaVersion) =>
              establecerDetallesProyecto((anterior) => (anterior ? { ...anterior, state_version: nuevaVersion } : null))
            }
          />
        ) : pantallaProyecto === "recorrido" ? (
          <PantallaRecorrido
            proyecto={proyectoSeleccionado}
            detalles={detallesProyecto}
            usuario={usuarioSesion}
            tokenCsrf={tokenCsrf ?? ""}
            alVolver={() => navigate(rutaProyecto(idProyectoRuta, "tesis"))}
            alNoAutorizado={manejarAccesoNoAutorizado}
            alPerderAcceso={manejarPerdidaAcceso}
            alActualizarCsrf={actualizarCsrf}
            alCerrarSesion={manejarCierreSesion}
          />
        ) : pantallaProyecto === "asesor" ? (
          <PantallaAsesor
            proyecto={proyectoSeleccionado}
            detalles={detallesProyecto}
            usuario={usuarioSesion}
            tokenCsrf={tokenCsrf ?? ""}
            alVolver={() => navigate(rutaProyecto(idProyectoRuta, "tesis"))}
            alNoAutorizado={manejarAccesoNoAutorizado}
            alPerderAcceso={manejarPerdidaAcceso}
            alCerrarSesion={manejarCierreSesion}
          />
        ) : pantallaProyecto === "fuentes" ? (
          <PantallaBiblioteca
            proyecto={proyectoSeleccionado}
            detalles={detallesProyecto}
            usuario={usuarioSesion}
            tokenCsrf={tokenCsrf ?? ""}
            alVolver={() => navigate(rutaProyecto(idProyectoRuta, "tesis"))}
            alNoAutorizado={manejarAccesoNoAutorizado}
            alPerderAcceso={manejarPerdidaAcceso}
            alCerrarSesion={manejarCierreSesion}
          />
        ) : pantallaProyecto === "ia" ? (
          <PantallaAsistenteIA
            idProyecto={proyectoSeleccionado.project_id}
            nombreProyecto={detallesProyecto.name || proyectoSeleccionado.name}
            puedeEscribir={proyectoSeleccionado.role === "OWNER"}
            tokenCsrf={tokenCsrf ?? ""}
            versionEstado={detallesProyecto.state_version}
            alVolver={() => navigate(rutaProyecto(idProyectoRuta, "tesis"))}
            alCambiarVersionEstado={(nuevaVersion) => establecerDetallesProyecto((anterior) => anterior ? { ...anterior, state_version: nuevaVersion } : null)}
          />
        ) : pantallaProyecto === "artefactos" ? (
          <PantallaArtefactosInvestigacion
            idProyecto={proyectoSeleccionado.project_id}
            nombreProyecto={detallesProyecto.name || proyectoSeleccionado.name}
            puedeEscribir={proyectoSeleccionado.role === "OWNER"}
            tokenCsrf={tokenCsrf ?? ""}
            versionEstado={detallesProyecto.state_version}
            alVolver={() => navigate(rutaProyecto(idProyectoRuta, "tesis"))}
          />
        ) : pantallaProyecto === "revision" ? (
          <VistaRevision proyecto={proyectoSeleccionado} />
        ) : pantallaProyecto === "editor" ? (
          <VistaEditor
            proyecto={proyectoSeleccionado}
            usuario={usuarioSesion}
            versionEstado={detallesProyecto.state_version}
            tokenCsrf={tokenCsrf ?? ""}
            alNoAutorizado={manejarAccesoNoAutorizado}
            alPerderAcceso={manejarPerdidaAcceso}
            alActualizarCsrf={actualizarCsrf}
            alCambiarVersionEstado={(nuevaVersion) => establecerDetallesProyecto((anterior) => anterior ? { ...anterior, state_version: nuevaVersion } : null)}
          />
        ) : (
          <PanelPrincipal
            usuario={usuarioSesion}
            proyecto={proyectoSeleccionado}
            detalles={detallesProyecto}
            tokenCsrf={tokenCsrf ?? ""}
            alContinuar={(numeroCapitulo) =>
              navigate(
                numeroCapitulo
                  ? `${rutaProyecto(idProyectoRuta, "editor")}?capitulo=${numeroCapitulo}`
                  : rutaProyecto(idProyectoRuta, "editor"),
              )
            }
            alRecorrido={() => navigate(rutaProyecto(idProyectoRuta, "recorrido"))}
            alTema={() => navigate(rutaProyecto(idProyectoRuta, "tema"))}
            alFuentes={() => navigate(rutaProyecto(idProyectoRuta, "fuentes"))}
            alDescargarBorrador={manejarDescargarTesis}
          />
        )}
      </EstructuraAplicacionTesis>
    )
  }

  return (
    <main className="pagina" role="main">
      <section className="seccion-tarjeta estado-pantalla" aria-labelledby="ruta-no-encontrada-titulo">
        <span className="sobretitulo">TesIA</span>
        <h1 id="ruta-no-encontrada-titulo">No encontramos esta pantalla</h1>
        <p>La dirección no corresponde a una pantalla disponible.</p>
        <button
          className="boton boton-principal"
          type="button"
          onClick={() => navigate(usuarioSesion ? "/proyectos" : "/acceso", { replace: true })}
        >
          Volver a TesIA
        </button>
      </section>
    </main>
  )
}
