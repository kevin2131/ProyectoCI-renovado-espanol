import { useEffect, useRef, useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import { aceptarInvitacionApoyo, descargarFuenteApoyo, obtenerEspacioApoyo, enviarContribucionApoyo } from "../../api/apoyos"
import { iniciarDescargaBlob } from "../../api/exportaciones"
import { traducirEtiquetaEstado } from "../../aplicacion/etiquetasComunes"
import { IndicadorCarga } from "../../aplicacion/base"
import type { UsuarioSesion, EspacioApoyo } from "../../api/tipos"

type PropiedadesEspacioApoyos = {
  idInvitacion: string
  tokenInvitacion: string | null
  tokenCsrf: string
  usuario: UsuarioSesion
  alConsumirToken: () => void
  alNoAutorizado: () => void
  alCerrarSesion: () => Promise<void>
}

export default function PantallaEspacioApoyos({ idInvitacion, tokenInvitacion, tokenCsrf, usuario, alConsumirToken, alNoAutorizado, alCerrarSesion }: PropiedadesEspacioApoyos) {
  const [espacioTrabajo, establecerEspacioTrabajo] = useState<EspacioApoyo | null>(null)
  const [extractosSeleccionados, establecerExtractosSeleccionados] = useState<number[]>([])
  const [textoRespuesta, establecerTextoRespuesta] = useState("")
  const [cargando, establecerCargando] = useState(true)
  const [enviando, establecerEnviando] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const aceptacionesPendientes = useRef(new Map<string, Promise<void>>())

  useEffect(() => {
    let activo = true
    async function cargar() {
      establecerCargando(true)
      establecerError(null)
      try {
        if (tokenInvitacion) {
          let aceptacion = aceptacionesPendientes.current.get(tokenInvitacion)
          if (!aceptacion) {
            aceptacion = aceptarInvitacionApoyo(idInvitacion, tokenInvitacion, tokenCsrf).then(() => undefined)
            aceptacionesPendientes.current.set(tokenInvitacion, aceptacion)
          }
          try {
            await aceptacion
          } catch (causa) {
            aceptacionesPendientes.current.delete(tokenInvitacion)
            throw causa
          }
          if (!activo) return
          aceptacionesPendientes.current.delete(tokenInvitacion)
          alConsumirToken()
        }
        const datos = await obtenerEspacioApoyo(idInvitacion)
        if (activo) establecerEspacioTrabajo(datos)
      } catch (causa) {
        if (!activo) return
        if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
        else if (tokenInvitacion && causa instanceof ErrorAPI) {
          establecerError(causa.status === 403
            ? "La sesión de seguridad venció o el enlace no se pudo validar. Recarga la página e inténtalo de nuevo."
            : "El enlace de apoyo no es válido, venció o ya se utilizó.")
        } else establecerError(causa instanceof Error ? causa.message : "No se pudo abrir el espacio de apoyo.")
      } finally {
        if (activo) establecerCargando(false)
      }
    }
    if (tokenCsrf) void cargar()
    return () => { activo = false }
  }, [idInvitacion, tokenInvitacion, tokenCsrf, alConsumirToken, alNoAutorizado])

  function alternarExtracto(idExtracto: string) {
    const identificador = Number(idExtracto)
    if (!Number.isSafeInteger(identificador)) return
    establecerExtractosSeleccionados((actual) => actual.includes(identificador) ? actual.filter((elemento) => elemento !== identificador) : [...actual, identificador])
  }

  async function manejarDescarga(idFuente: string, titulo: string) {
    establecerError(null)
    try {
      const archivo = await descargarFuenteApoyo(idInvitacion, idFuente)
      iniciarDescargaBlob(archivo.blob, archivo.filename || `${titulo.replace(/[^\p{L}\p{N}._-]+/gu, "_")}.bin`)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo descargar el documento.")
    }
  }

  async function manejarEnvio(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!textoRespuesta.trim() || enviando) return
    establecerEnviando(true)
    establecerError(null)
    establecerAviso(null)
    try {
      await enviarContribucionApoyo(idInvitacion, { response_text: textoRespuesta.trim(), source_excerpt_ids: extractosSeleccionados, idempotency_key: crypto.randomUUID() }, tokenCsrf)
      establecerTextoRespuesta("")
      establecerExtractosSeleccionados([])
      establecerAviso("Tu aporte quedó registrado y vinculado a esta invitación.")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo registrar el aporte.")
    } finally {
      establecerEnviando(false)
    }
  }

  async function manejarClicCerrarSesion() {
    try { await alCerrarSesion() }
    catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo cerrar la sesión.") }
  }

  return (
    <main className="apoyo-espacio-trabajo-pagina">
      <header className="apoyo-espacio-trabajo-encabezado"><div><b>TesIA</b><span>Espacio de colaboración puntual</span></div>
        <div className="apoyo-espacio-trabajo-cuenta"><span>{usuario.email}</span><button className="boton boton-secundario" type="button" onClick={() => void manejarClicCerrarSesion()}>Cerrar sesión</button></div>
      </header>
      <div className="apoyo-espacio-trabajo-contenido">
        <div className="apoyo-espacio-trabajo-sobretitulo">INVITACIÓN DE APOYO</div>
        <h1>{espacioTrabajo?.task_title || "Espacio de apoyo"}</h1>
        <p className="apoyo-espacio-trabajo-introduccion">Este acceso se limita a la tarea y los materiales compartidos aquí. No concede acceso al proyecto ni a la tesis completa.</p>
        {errorLocal && <div className="autenticacion-alerta" role="alert">{errorLocal}</div>}{aviso && <div className="apoyo-espacio-trabajo-aviso" role="status">{aviso}</div>}
        {cargando ? <section className="seccion-tarjeta"><IndicadorCarga>Validando invitación y cargando recursos…</IndicadorCarga></section> : espacioTrabajo && <>
          <section className="apoyo-espacio-trabajo-tarea seccion-tarjeta"><div><span className="sobretitulo azul">TAREA {espacioTrabajo.task_id}</span><h2>Instrucciones</h2><p>{espacioTrabajo.task_instructions}</p>
            {espacioTrabajo.task_description && <details><summary>Descripción metodológica</summary><p>{espacioTrabajo.task_description}</p></details>}</div><small>Vence: {new Date(espacioTrabajo.expires_at).toLocaleString()}</small></section>
          <section className="apoyo-espacio-trabajo-recursos"><div className="apoyo-espacio-trabajo-seccion-titulo"><div><span className="sobretitulo">MATERIAL AUTORIZADO</span><h2>Fuentes compartidas</h2></div><span>{espacioTrabajo.resources.length} fuentes</span></div>
            {espacioTrabajo.resources.length === 0 ? <div className="seccion-tarjeta">No se compartieron fuentes documentales.</div> : espacioTrabajo.resources.map((fuente) => <article className="apoyo-recurso-tarjeta" key={fuente.source_id}>
              <div className="apoyo-recurso-titulo"><div><h3>{fuente.title}</h3><p>{[fuente.record_provider, fuente.publication_year, fuente.doi && `DOI ${fuente.doi}`].filter(Boolean).join(" · ")}</p></div>
                {fuente.download_available && <button type="button" className="boton boton-secundario" onClick={() => void manejarDescarga(fuente.source_id, fuente.title)}>Descargar documento</button>}</div>
              <small>Estado documental: {traducirEtiquetaEstado(fuente.verification_status)}{fuente.page_count ? ` · ${fuente.page_count} páginas` : ""}</small>
              {fuente.excerpts_truncated && <p className="apoyo-recurso-nota">Se muestran extractos parciales de la fuente.</p>}
              {fuente.excerpts.length ? <div className="apoyo-extractos">{fuente.excerpts.map((extracto) => { const idExtracto = Number(extracto.excerpt_id); return <label className="apoyo-extracto" key={extracto.excerpt_id}>
                <input type="checkbox" checked={extractosSeleccionados.includes(idExtracto)} onChange={() => alternarExtracto(extracto.excerpt_id)} />
                <span><small>{extracto.physical_page ? `Página física ${extracto.physical_page}` : "Localizador no disponible"}</small><span>{extracto.text}</span></span>
              </label> })}</div> : <p className="apoyo-recurso-nota">No hay extractos indexados para mostrar.</p>}
            </article>)}
          </section>
          <form className="apoyo-contribucion-formulario seccion-tarjeta" onSubmit={(evento) => void manejarEnvio(evento)}><span className="sobretitulo azul">ENTREGA</span><h2>Registrar aporte</h2>
            <p>Describe la contribución para la tarea. Puedes vincular los extractos que consultaste.</p>
            <textarea value={textoRespuesta} onChange={(evento) => establecerTextoRespuesta(evento.target.value)} maxLength={10000} required placeholder="Escribe tu análisis o respuesta…" />
            <div className="apoyo-formulario-pie"><small>{textoRespuesta.length}/10000 caracteres · {extractosSeleccionados.length} extractos vinculados</small><button className="boton boton-principal" type="submit" disabled={enviando || !textoRespuesta.trim()}>{enviando ? "Registrando…" : "Enviar aporte"}</button></div>
          </form>
        </>}
      </div>
    </main>
  )
}
