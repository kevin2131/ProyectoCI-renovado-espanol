import { useEffect, useState, type FormEvent } from "react"
import { ErrorAPI } from "../../api/cliente"
import { crearProyecto, listarProyectos } from "../../api/proyectos"
import type { ResumenProyecto, UsuarioSesion } from "../../api/tipos"
import { Icono, IndicadorCarga } from "../../aplicacion/base"
import { BotonCiclicoTema } from "../../aplicacion/BotonCiclicoTema"
import { useTemaEditorial } from "../../aplicacion/useTemaEditorial"

interface PropiedadesSeleccionProyecto {
  usuario: UsuarioSesion
  tokenCsrf: string
  aviso: string | null
  claveRecarga: number
  idProyectoAbriendose: string | null
  alAbrirProyecto: (proyecto: ResumenProyecto) => Promise<boolean>
  alNoAutorizado: () => void
  alActualizarCsrf: () => Promise<void>
  alCerrarSesion: () => Promise<void>
}

const PROYECTOS_POR_PAGINA_MOVIL = 4

function mostrarRol(rol: ResumenProyecto["role"]): string {
  return rol === "OWNER" ? "Tesista" : "Asesor"
}

function mensajeError(causa: unknown, mensajeAlternativo: string): string {
  return causa instanceof Error ? causa.message : mensajeAlternativo
}

export default function PantallaSeleccionProyecto({
  usuario,
  tokenCsrf,
  aviso,
  claveRecarga,
  idProyectoAbriendose,
  alAbrirProyecto,
  alNoAutorizado,
  alActualizarCsrf,
  alCerrarSesion,
}: PropiedadesSeleccionProyecto) {
  const [proyectosLocales, establecerProyectos] = useState<ResumenProyecto[]>([])
  const [esVistaMovil, establecerVistaMovil] = useState(false)
  const [paginaMovil, establecerPaginaMovil] = useState(0)
  const [desplazamiento, establecerDesplazamiento] = useState(0)
  const [hayMas, establecerHayMas] = useState(false)
  const [cargando, establecerCargando] = useState(true)
  const [cargandoMas, establecerCargandoMas] = useState(false)
  const [recargaLista, establecerRecargaLista] = useState(0)
  const [errorLista, establecerErrorLista] = useState<string | null>(null)
  const [errorAccion, establecerErrorAccion] = useState<string | null>(null)
  const [formularioAbierto, establecerFormularioAbierto] = useState(false)
  const [nombreProyecto, establecerNombreProyecto] = useState("")
  const [tituloProyecto, establecerTituloProyecto] = useState("")
  const [idProyectoCreado, establecerIdProyectoCreado] = useState<string | null>(null)
  const [creacionIncierta, establecerCreacionIncierta] = useState(false)
  const [creandoLocal, establecerCreando] = useState(false)
  const [cerrandoSesion, establecerCerrandoSesion] = useState(false)
  const { tema, establecerTema } = useTemaEditorial()

  useEffect(() => {
    const consultaMovil = window.matchMedia("(max-width: 620px)")
    const actualizarVistaMovil = (evento?: MediaQueryListEvent) => {
      const esMovil = evento?.matches ?? consultaMovil.matches
      establecerVistaMovil(esMovil)
      if (!esMovil) establecerPaginaMovil(0)
    }

    actualizarVistaMovil()
    consultaMovil.addEventListener("change", actualizarVistaMovil)
    return () => consultaMovil.removeEventListener("change", actualizarVistaMovil)
  }, [])

  useEffect(() => {
    let activo = true
    establecerCargando(true)
    establecerErrorLista(null)
    establecerProyectos([])
    establecerPaginaMovil(0)
    establecerDesplazamiento(0)
    establecerHayMas(false)
    listarProyectos().then((pagina) => {
      if (!activo) return
      establecerProyectos(pagina.projects)
      establecerDesplazamiento(pagina.offset + pagina.limit)
      establecerHayMas(pagina.has_more)
    }).catch((causa: unknown) => {
      if (!activo) return
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else {
        establecerErrorLista(mensajeError(causa, "No se pudieron cargar los proyectos."))
      }
    }).finally(() => {
      if (activo) establecerCargando(false)
    })
    return () => { activo = false }
  }, [usuario.id, claveRecarga, recargaLista, alNoAutorizado])

  const proyectosVisibles = esVistaMovil
    ? proyectosLocales.slice(
        paginaMovil * PROYECTOS_POR_PAGINA_MOVIL,
        (paginaMovil + 1) * PROYECTOS_POR_PAGINA_MOVIL,
      )
    : proyectosLocales
  const paginasMovil = Math.ceil(proyectosLocales.length / PROYECTOS_POR_PAGINA_MOVIL)

  function actualizarLista() {
    if (cargando) return
    establecerRecargaLista((valor) => valor + 1)
  }

  async function cargarMas() {
    if (cargandoMas || !hayMas) return
    establecerCargandoMas(true)
    establecerErrorAccion(null)
    try {
      const pagina = await listarProyectos(desplazamiento)
      establecerProyectos((actual) => {
        const conocido = new Set(actual.map((proyecto) => proyecto.project_id))
        return [...actual, ...pagina.projects.filter((proyecto) => !conocido.has(proyecto.project_id))]
      })
      establecerDesplazamiento(pagina.offset + pagina.limit)
      establecerHayMas(pagina.has_more)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerErrorAccion(mensajeError(causa, "No se pudieron cargar más proyectos."))
    } finally {
      establecerCargandoMas(false)
    }
  }

  async function buscarProyectoNuevo(idProyecto: string): Promise<ResumenProyecto | null> {
    let desplazamientoActual = 0
    while (true) {
      const pagina = await listarProyectos(desplazamientoActual, 100)
      const encontrado = pagina.projects.find((proyecto) => proyecto.project_id === idProyecto)
      if (encontrado) return encontrado
      if (!pagina.has_more) return null
      desplazamientoActual = pagina.offset + pagina.limit
    }
  }

  async function abrirProyectoCreado(idProyecto: string) {
    try {
      const resumenLocal = await buscarProyectoNuevo(idProyecto)
      if (!resumenLocal) {
        establecerErrorAccion("El proyecto ya se creó, pero no apareció en el listado autorizado. Actualiza la lista antes de continuar.")
        return
      }
      const abierto = await alAbrirProyecto(resumenLocal)
      if (!abierto) {
        establecerErrorAccion("El proyecto ya se creó, pero no se pudo abrir. Pulsa «Buscar proyecto creado» para intentarlo de nuevo sin repetir la creación.")
        establecerRecargaLista((valor) => valor + 1)
        return
      }
      establecerIdProyectoCreado(null)
      establecerNombreProyecto("")
      establecerTituloProyecto("")
      establecerFormularioAbierto(false)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else {
        establecerErrorAccion(`El proyecto ya se creó, pero no pudimos cargarlo: ${mensajeError(causa, "error de consulta")}. Pulsa «Buscar proyecto creado» para reintentar sin crearlo otra vez.`)
      }
    }
  }

  async function manejarCreacion(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (creandoLocal || creacionIncierta || errorLista) return
    establecerCreando(true)
    establecerErrorAccion(null)
    try {
      if (idProyectoCreado) {
        await abrirProyectoCreado(idProyectoCreado)
        return
      }
      let idCreado: string
      try {
        const creado = await crearProyecto(nombreProyecto.trim(), tituloProyecto.trim() || undefined, tokenCsrf)
        if (typeof creado.project_id !== "string" || !creado.project_id) {
          throw new Error("El servidor no devolvió el identificador del proyecto creado.")
        }
        idCreado = creado.project_id
        establecerIdProyectoCreado(idCreado)
      } catch (causa) {
        if (causa instanceof ErrorAPI && causa.status === 401) {
          alNoAutorizado()
        } else if (causa instanceof ErrorAPI && causa.kind === "csrf") {
          try {
            await alActualizarCsrf()
            establecerErrorAccion("La protección CSRF rechazó la creación. Actualizamos la sesión; pulsa «Crear y abrir» para volver a intentarlo.")
          } catch {
            establecerErrorAccion("No se pudo actualizar la protección CSRF. Recarga la página antes de crear el proyecto.")
          }
        } else if (causa instanceof ErrorAPI && causa.status < 500) {
          establecerErrorAccion(causa.message)
        } else {
// Una respuesta perdida o un error del servidor no demuestran si se confirmó el POST.
          establecerCreacionIncierta(true)
          establecerErrorAccion("No pudimos confirmar si el proyecto se creó. Revisa tus proyectos antes de decidir si quieres enviarlo de nuevo.")
        }
        return
      }
      await abrirProyectoCreado(idCreado)
    } finally {
      establecerCreando(false)
    }
  }

  async function manejarCierreSesion() {
    if (cerrandoSesion) return
    establecerCerrandoSesion(true)
    establecerErrorAccion(null)
    try {
      await alCerrarSesion()
    } catch (causa) {
      establecerErrorAccion(mensajeError(causa, "No se pudo cerrar la sesión."))
    } finally {
      establecerCerrandoSesion(false)
    }
  }

  return (
    <div className="editorial-shell" data-tema={tema} style={{ flexDirection: "column" }}>
      <header className="editorial-topbar">
        <div className="editorial-breadcrumb">
          <div className="ed-segmented" role="group" aria-label="Tema visual">
            <BotonCiclicoTema tema={tema} alCambiarTema={establecerTema} soloIcono />
          </div>
          <strong>TesIA</strong>
          <span>/</span>
          <strong>Proyectos</strong>
        </div>
        <div className="editorial-topbar-actions">
          <span className="ed-badge">{usuario.display_name || usuario.email}</span>
          <button
            className="ed-btn ed-btn-ghost editorial-topbar-icon-button"
            type="button"
            onClick={manejarCierreSesion}
            disabled={cerrandoSesion}
            aria-label={cerrandoSesion ? "Cerrando sesión" : "Cerrar sesión"}
            title={cerrandoSesion ? "Cerrando sesión" : "Cerrar sesión"}
          >
            <span className={`material-symbols-outlined${cerrandoSesion ? " indicador-carga-icono" : ""}`} aria-hidden="true">
              {cerrandoSesion ? "progress_activity" : "logout"}
            </span>
          </button>
        </div>
      </header>

      <main className="editorial-scroll">
        <div className="editorial-container">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            <div>
              <h1 className="editorial-page-title">Proyectos</h1>
              <p className="editorial-page-sub">
                Una misma cuenta puede participar como Tesista en sus tesis y como Asesor en proyectos de otros estudiantes.
              </p>
            </div>
            <button
              className="ed-btn ed-btn-primary"
              type="button"
              onClick={() => {
                establecerFormularioAbierto((abiertoLocal) => !abiertoLocal)
                establecerErrorAccion(null)
              }}
              disabled={Boolean(errorLista) && !formularioAbierto}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                {formularioAbierto ? "close" : "add"}
              </span>
              {formularioAbierto ? "Cancelar" : "Nueva tesis"}
            </button>
          </div>

          {aviso && <div className="autenticacion-alerta" role="status">{aviso}</div>}
          {errorAccion && <div className="autenticacion-alerta" role="alert">{errorAccion}</div>}

          {formularioAbierto && (
            <form className="ed-config-inline" style={{ maxWidth: "560px" }} onSubmit={manejarCreacion}>
              <strong style={{ fontSize: "13.5px" }}>{idProyectoCreado ? "Proyecto creado" : "Crear nuevo proyecto de tesis"}</strong>
              <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                Nombre del proyecto
                <input
                  className="ed-input"
                  value={nombreProyecto}
                  onChange={(evento) => establecerNombreProyecto(evento.target.value)}
                  required
                  maxLength={160}
                  disabled={creandoLocal || Boolean(idProyectoCreado)}
                  placeholder="Ej. Tesis de Ingeniería 2026"
                />
              </label>
              <label style={{ display: "grid", gap: "4px", fontSize: "12px" }}>
                Título provisional (opcional)
                <input
                  className="ed-input"
                  value={tituloProyecto}
                  onChange={(evento) => establecerTituloProyecto(evento.target.value)}
                  maxLength={300}
                  disabled={creandoLocal || Boolean(idProyectoCreado)}
                  placeholder="Título tentativo de la investigación…"
                />
              </label>
              {creacionIncierta && (
                <div className="creacion-incierto" role="status">
                  <p>La respuesta de creación no llegó o falló el servidor. Actualiza la lista y revisa si el proyecto figura allí antes de permitir otro envío.</p>
                  <button className="ed-btn ed-btn-ghost" type="button" onClick={actualizarLista} disabled={cargando}>Actualizar lista</button>
                  <button className="ed-btn ed-btn-ghost" type="button" onClick={() => { establecerCreacionIncierta(false); establecerErrorAccion(null) }} disabled={cargando || Boolean(errorLista)}>Ya revisé la lista; permitir otro intento</button>
                </div>
              )}
              <div style={{ display: "flex", gap: "8px" }}>
                <button className="ed-btn ed-btn-primary" type="submit" disabled={creandoLocal || creacionIncierta || Boolean(errorLista) || (!idProyectoCreado && !nombreProyecto.trim())}>
                  {creandoLocal ? <IndicadorCarga>Procesando…</IndicadorCarga> : idProyectoCreado ? "Buscar proyecto creado" : "Crear y abrir"}
                </button>
              </div>
            </form>
          )}

          {cargando ? (
            <div className="ed-config-inline" role="status"><IndicadorCarga>Cargando tus proyectos…</IndicadorCarga></div>
          ) : errorLista ? (
            <div className="ed-config-inline" role="alert">
              <strong>No se pudo cargar la lista de proyectos</strong>
              <p style={{ margin: 0, fontSize: "12.5px", color: "var(--ed-muted)" }}>{errorLista}</p>
              <div>
                <button className="ed-btn ed-btn-ghost" type="button" onClick={actualizarLista}>Reintentar carga</button>
              </div>
            </div>
          ) : proyectosLocales.length === 0 ? (
            <div className="ed-config-inline">
              <strong>Aún no tienes proyectos asignados</strong>
              <p style={{ margin: 0, fontSize: "12.5px", color: "var(--ed-muted)" }}>
                Si eres tesista, puedes crear uno. Para trabajar como asesor, la persona titular debe asignarte a un proyecto con una cuenta institucional existente.
              </p>
              <div>
                <button className="ed-btn ed-btn-primary" type="button" onClick={() => { establecerFormularioAbierto(true); establecerErrorAccion(null) }}>
                  Crear mi primer proyecto
                </button>
              </div>
            </div>
          ) : (
            <div className="proyectos-catalogo" aria-label="Proyectos disponibles">
              <div className="linear-group-header">
                <span>Mis tesis y supervisiones</span>
                <span>{proyectosLocales.length} proyecto{proyectosLocales.length === 1 ? "" : "s"}</span>
              </div>
              <div className={`proyectos-cartas-grid${proyectosLocales.length > 1 ? " proyectos-cartas-grid--multiples" : ""}`}>
                {proyectosVisibles.map((proyecto) => (
                  <button
                    key={proyecto.project_id}
                    type="button"
                    className="proyecto-carta"
                    style={{ cursor: idProyectoAbriendose !== null ? "wait" : "pointer" }}
                    onClick={() => {
                      if (idProyectoAbriendose === null) void alAbrirProyecto(proyecto)
                    }}
                  >
                    <span className="proyecto-carta-portada" aria-hidden="true">
                      <span className="proyecto-carta-documento">
                        <span className="proyecto-carta-documento-hoja">
                          <span className="proyecto-carta-documento-titulo">{proyecto.title || proyecto.name}</span>
                          <span className="proyecto-carta-documento-linea" />
                          <span className="proyecto-carta-documento-encabezado" />
                          <span className="proyecto-carta-documento-linea corta" />
                          <span className="proyecto-carta-documento-linea" />
                          <span className="proyecto-carta-documento-linea" />
                          <span className="proyecto-carta-documento-linea media" />
                          <span className="proyecto-carta-documento-linea" />
                        </span>
                      </span>
                    </span>
                    <span className="proyecto-carta-cuerpo">
                      <span className="proyecto-carta-titulo">{proyecto.title || proyecto.name}</span>
                      <span className="proyecto-carta-nombre">{proyecto.name}</span>
                      <span className="proyecto-carta-pie">
                        <span className="ed-badge accent">{mostrarRol(proyecto.role)}</span>
                        <span className="ed-btn ed-btn-ghost proyecto-carta-accion">
                          {idProyectoAbriendose === proyecto.project_id ? "Abriendo…" : "Abrir →"}
                        </span>
                      </span>
                    </span>
                  </button>
                ))}
              </div>
              {esVistaMovil && proyectosLocales.length > PROYECTOS_POR_PAGINA_MOVIL && (
                <nav className="proyectos-paginacion-movil" aria-label="Páginas de proyectos">
                  <button
                    className="ed-btn ed-btn-ghost"
                    type="button"
                    disabled={paginaMovil === 0}
                    onClick={() => establecerPaginaMovil((pagina) => Math.max(0, pagina - 1))}
                  >
                    Anterior
                  </button>
                  <span aria-live="polite">
                    {paginaMovil * PROYECTOS_POR_PAGINA_MOVIL + 1}–{Math.min((paginaMovil + 1) * PROYECTOS_POR_PAGINA_MOVIL, proyectosLocales.length)} de {proyectosLocales.length}{hayMas ? "+" : ""}
                  </span>
                  <button
                    className="ed-btn ed-btn-ghost"
                    type="button"
                    disabled={paginaMovil >= paginasMovil - 1}
                    onClick={() => establecerPaginaMovil((pagina) => Math.min(paginasMovil - 1, pagina + 1))}
                  >
                    Siguiente
                  </button>
                </nav>
              )}
            </div>
          )}

          {!cargando && !errorLista && hayMas && (
            <div>
              <button className="ed-btn ed-btn-ghost" type="button" onClick={() => void cargarMas()} disabled={cargandoMas}>
                {cargandoMas ? <IndicadorCarga>Cargando…</IndicadorCarga> : "Cargar más proyectos"}
              </button>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
