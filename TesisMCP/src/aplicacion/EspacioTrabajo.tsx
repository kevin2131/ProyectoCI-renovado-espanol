import { useEffect, useMemo, useState, type ReactNode } from "react"
import { obtenerEstadoCapitulo } from "../api/capitulos"
import { obtenerEstadoRecorrido } from "../api/recorridos"
import { listarFuentes } from "../api/fuentes"
import { asignarAsesorProyecto } from "../api/proyectos"
import { establecerCargaDirectaDisponible } from "../api/cargas"
import { Link } from "react-router"
import { rutaProyecto } from "./rutas"
import type {
  EstadoCapitulo,
  EstadoProyecto,
  ResumenProyecto,
  UsuarioSesion,
  EstadoRecorrido,
} from "../api/tipos"
import {
  Boton,
  Icono,
  IndicadorCarga,
  InsigniaEstado,
} from "./base"
import { BotonCiclicoTema } from "./BotonCiclicoTema"
import { ModalMiCuenta } from "../funcionalidades/acceso/ModalMiCuenta"
import { ModalPreliminaresUTP } from "../funcionalidades/proyectos/ModalPreliminaresUTP"
import { useTemaEditorial } from "./useTemaEditorial"
import { TITULOS_CAPITULO_CATALOGO, limpiarSaludoNombre } from "./etiquetasComunes"

/** Pantallas del espacio real de trabajo con el shell de la maqueta de Figma. */
export type PantallaApp = "tesis" | "tema" | "editor" | "fuentes" | "asesor" | "revision" | "recorrido" | "ia" | "artefactos"

const elementosNavegacion: { id: PantallaApp; etiqueta: string; iconoMaterial: string }[] = [
  { id: "tesis", etiqueta: "Mi tesis", iconoMaterial: "dashboard" },
  { id: "tema", etiqueta: "Definición del tema", iconoMaterial: "lightbulb" },
  { id: "editor", etiqueta: "Editor", iconoMaterial: "edit_note" },
  { id: "fuentes", etiqueta: "Biblioteca científica", iconoMaterial: "menu_book" },
  { id: "recorrido", etiqueta: "Recorrido metodológico", iconoMaterial: "route" },
  { id: "artefactos", etiqueta: "Datos y figuras", iconoMaterial: "bar_chart" },
  { id: "ia", etiqueta: "Asistente IA", iconoMaterial: "psychology" },
  { id: "asesor", etiqueta: "Panel asesor", iconoMaterial: "rate_review" },
]

const etiquetasSuperiores: Record<PantallaApp, string> = {
  tesis: "Panel principal",
  tema: "Punto 0 · Definición del tema",
  editor: "Editor académico",
  fuentes: "Biblioteca científica",
  asesor: "Revisión académica y asesoría",
  revision: "Revisión del capítulo",
  recorrido: "Recorrido metodológico",
  ia: "Asistente de IA",
  artefactos: "Datos y figuras",
}

function iniciales(nombre: string): string {
  const partes = nombre.trim().split(/\s+/).slice(0, 2)
  return partes.map((p) => p[0]?.toUpperCase() ?? "").join("") || "??"
}

function nivelRol(rol: ResumenProyecto["role"]): string {
  return rol === "ADVISOR" ? "Asesor" : "Tesista"
}

export function EstructuraAplicacionTesis({
  pantalla,
  usuario,
  proyecto,
  detalles,
  tokenCsrf = "",
  alActualizarUsuario,
  alCambiarProyecto,
  alCerrarSesion,
  children,
}: {
  pantalla: PantallaApp
  usuario: UsuarioSesion
  proyecto: ResumenProyecto
  detalles: EstadoProyecto
  tokenCsrf?: string
  alActualizarUsuario?: (usuario: UsuarioSesion) => void
  alCambiarProyecto: () => void
  alCerrarSesion: () => void
  children: ReactNode
}) {
  const [menuUsuarioAbierto, establecerMenuUsuarioAbierto] = useState(false)
  const [modalCuentaAbierto, establecerModalCuentaAbierto] = useState(false)
  const [menuMovilAbierto, establecerMenuMovilAbierto] = useState(false)
  const [sidebarColapsada, establecerSidebarColapsada] = useState(pantalla === "editor")
  const { tema, establecerTema } = useTemaEditorial()
  useEffect(() => {
    establecerMenuMovilAbierto(false)
    establecerMenuUsuarioAbierto(false)
    establecerSidebarColapsada(pantalla === "editor")
  }, [pantalla, proyecto.project_id])
  useEffect(() => {
    if (!menuMovilAbierto) return

    function cerrarConEscape(evento: KeyboardEvent) {
      if (evento.key === "Escape") establecerMenuMovilAbierto(false)
    }

    window.addEventListener("keydown", cerrarConEscape)
    return () => window.removeEventListener("keydown", cerrarConEscape)
  }, [menuMovilAbierto])
  return (
    <div className="aplicacion-contenedor editorial-shell" data-tema={tema}>
      <button
        type="button"
        className={`movil-drawer-fondo ${menuMovilAbierto ? "visible" : ""}`}
        aria-label="Cerrar menú de navegación"
        tabIndex={menuMovilAbierto ? 0 : -1}
        onClick={() => establecerMenuMovilAbierto(false)}
      />
      <aside className={`barra-lateral ${sidebarColapsada ? "colapsada-editor" : ""} ${menuMovilAbierto ? "abierta-movil" : ""}`}>
        <div className="marca" style={sidebarColapsada ? { flexDirection: "column" } : undefined}>
          <div className="marca-marca">
            <Icono nombre="libro" tamano={21} />
          </div>
          <div className="marca-texto">
            <b>TesIA</b>
            <span>Espacio académico</span>
          </div>
          <button
            type="button"
            className="barra-lateral-toggle"
            onClick={() => establecerSidebarColapsada((v) => !v)}
            title={sidebarColapsada ? "Expandir menú lateral" : "Contraer menú lateral"}
            aria-label={sidebarColapsada ? "Expandir menú lateral" : "Contraer menú lateral"}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
              {sidebarColapsada ? "chevron_right" : "chevron_left"}
            </span>
          </button>
        </div>
        <nav className="principal-navegacion">
          {elementosNavegacion
            .map((elemento) => (
              <Link
                key={elemento.id}
                to={rutaProyecto(proyecto.project_id, elemento.id)}
                className={pantalla === elemento.id ? "navegacion-elemento activo" : "navegacion-elemento"}
                aria-current={pantalla === elemento.id ? "page" : undefined}
                aria-label={elemento.id === "asesor" && proyecto.role === "OWNER" ? "Revisión y apoyos" : elemento.etiqueta}
                title={elemento.id === "asesor" && proyecto.role === "OWNER" ? "Revisión y apoyos" : elemento.etiqueta}
              >
                <span className="material-symbols-outlined" style={{ fontSize: 18 }} aria-hidden="true">{elemento.iconoMaterial}</span>
                <span>{elemento.id === "asesor" && proyecto.role === "OWNER" ? "Revisión y apoyos" : elemento.etiqueta}</span>
              </Link>
            ))}
        </nav>
        <div className="barra-lateral-proyecto">
          <span className="sobretitulo">PROYECTO ACTIVO</span>
          <strong>{proyecto.title || proyecto.name}</strong>
          <span>{nivelRol(proyecto.role)}</span>
        </div>
        <div className="barra-lateral-inferior">
          <button className="descarga-proyecto" type="button" onClick={alCambiarProyecto} title="Cambiar proyecto" aria-label="Cambiar proyecto">
            <Icono nombre="proyectos" />
            <span>Cambiar proyecto</span>
          </button>
        </div>
      </aside>

      <div className="aplicacion-principal">
        <header className="barra-superior">
          <div className="ruta-navegacion">
            <button
              type="button"
              className="boton-menu-movil"
              onClick={() => establecerMenuMovilAbierto((v) => !v)}
              aria-label="Abrir menú de navegación"
              aria-expanded={menuMovilAbierto}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
            <span>Proyecto de tesis</span>
            <Icono nombre="flecha" tamano={13} />
            <strong>{etiquetasSuperiores[pantalla]}</strong>
            <span className="ed-badge accent" style={{ marginLeft: "6px" }}>
              Rol: {nivelRol(proyecto.role)}
            </span>
          </div>
          <div className="superior-acciones" style={{ position: "relative" }}>
            <button
              className="perfil-activador"
              type="button"
              onClick={() => establecerMenuUsuarioAbierto((abierto) => !abierto)}
              aria-expanded={menuUsuarioAbierto}
              aria-haspopup="menu"
              title="Menú de usuario"
            >
              <span className="avatar">{iniciales(usuario.display_name)}</span>
              <span>{usuario.display_name} ▾</span>
            </button>
            {menuUsuarioAbierto && (
              <div className="menu-perfil" role="menu">
                <div className="menu-perfil-identidad">
                  <div className="menu-perfil-nombre">{usuario.display_name}</div>
                  <div className="menu-perfil-correo">{usuario.email}</div>
                </div>
                <div className="menu-perfil-apariencia">
                  <span className="menu-perfil-apariencia-titulo">Apariencia</span>
                  <div className="menu-perfil-temas" role="group" aria-label="Tema visual">
                    <BotonCiclicoTema
                      tema={tema}
                      alCambiarTema={establecerTema}
                      className="ed-btn tema-editorial-boton ed-btn-primary"
                    />
                  </div>
                </div>
                <button
                  type="button"
                  role="menuitem"
                  className="boton boton-secundario menu-perfil-accion"
                  onClick={() => {
                    establecerMenuUsuarioAbierto(false)
                    establecerModalCuentaAbierto(true)
                  }}
                >
                  Mi cuenta y perfil
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="boton boton-secundario menu-perfil-accion menu-perfil-cerrar-sesion"
                  onClick={() => {
                    establecerMenuUsuarioAbierto(false)
                    alCerrarSesion()
                  }}
                >
                  Cerrar sesión
                </button>
              </div>
            )}
          </div>
        </header>
        {children}
        {modalCuentaAbierto && (
          <ModalMiCuenta
            usuario={usuario}
            rolProyecto={nivelRol(proyecto.role)}
            rutaZotero={`${rutaProyecto(proyecto.project_id, "fuentes")}?tab=zotero`}
            tokenCsrf={tokenCsrf}
            alActualizarUsuario={(actualizado) => alActualizarUsuario?.(actualizado)}
            alCerrarSesion={() => {
              establecerModalCuentaAbierto(false)
              alCerrarSesion()
            }}
            alCerrar={() => establecerModalCuentaAbierto(false)}
          />
        )}
      </div>
    </div>
  )
}

const etiquetaPorEstado: Record<string, string> = {
  DRAFT: "Borrador",
  READY: "En revisión",
  CHANGES_REQUESTED: "Con observaciones",
  APPROVED: "Aprobado",
}

function saludoParaHora(): string {
  const hora = new Date().getHours()
  if (hora < 12) return "Buenos días"
  if (hora < 19) return "Buenas tardes"
  return "Buenas noches"
}

function mensajeDe(causa: unknown): string {
  return causa instanceof Error
    ? causa.message
    : "No se pudo cargar el avance del proyecto."
}

type CapituloVista = {
  numero: number
  etiqueta: string
  subtitulo: string
}

export function PanelPrincipal({
  usuario,
  proyecto,
  detalles,
  alContinuar,
  alRecorrido,
  alTema,
  alFuentes,
  alDescargarBorrador,
  tokenCsrf,
}: {
  usuario: UsuarioSesion
  proyecto: ResumenProyecto
  detalles: EstadoProyecto
  alContinuar: (numeroCapitulo?: number) => void
  alRecorrido: () => void
  alTema?: () => void
  alFuentes: () => void
  alDescargarBorrador: () => void
  tokenCsrf: string
}) {
  const [modalPreliminaresAbierto, establecerModalPreliminaresAbierto] = useState(false)
  const [recorridoLocal, establecerRecorrido] = useState<EstadoRecorrido | null>(null)
  const [estados, establecerEstados] = useState<Array<{ numero: number; estado: EstadoCapitulo | null }>>([])
  const [totalFuentes, establecerTotalFuentes] = useState<number | null>(null)
  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerError] = useState("")
  const [correoAsesor, establecerCorreoAsesor] = useState("")
  const [asesorAsignado, establecerAsesorAsignado] = useState<string | null>(detalles.advisor_email ?? null)
  const [mensajeAsesor, establecerMensajeAsesor] = useState("")
  const [asignandoAsesor, establecerAsignandoAsesor] = useState(false)

  useEffect(() => {
    establecerAsesorAsignado(detalles.advisor_email ?? null)
    establecerCargaDirectaDisponible(detalles.direct_upload_enabled)
  }, [detalles.advisor_email, detalles.direct_upload_enabled])

  useEffect(() => {
    let vigente = true
    async function cargar() {
      establecerCargando(true)
      establecerError("")
      const proyectoId = proyecto.project_id
      const w = await obtenerEstadoRecorrido(proyectoId)
      const tareasActivas = (w.published?.tasks ?? [])
        .filter((t) => t.is_active)
        .sort((a, b) => a.order_index - b.order_index)
      const numeros = Array.from(
        new Set(
          tareasActivas
            .map((t) => t.chapter_no)
            .filter((n): n is number => typeof n === "number"),
        ),
      ).sort((a, b) => a - b)
      const resultados = await Promise.allSettled(
        numeros.map((n) => obtenerEstadoCapitulo(proyectoId, n)),
      )
      if (!vigente) return
      establecerRecorrido(w)
      establecerEstados(
        numeros.map((numero, indice) => ({
          numero,
          estado:
            resultados[indice].status === "fulfilled"
              ? (resultados[indice] as PromiseFulfilledResult<EstadoCapitulo>).value
              : null,
        })),
      )
      establecerCargando(false)
    }
    cargar().catch((causa) => {
      if (vigente) {
        establecerError(mensajeDe(causa))
        establecerCargando(false)
      }
    })
    listarFuentes(proyecto.project_id)
      .then((lista) => {
        if (vigente) establecerTotalFuentes(lista.length)
      })
      .catch(() => {
        if (vigente) establecerTotalFuentes(null)
      })
    return () => {
      vigente = false
    }
  }, [proyecto.project_id, detalles.state_version])

  const { totalActivas, completadas, proximo, capitulos, avisoP2627, p04Completado } =
    useMemo(() => {
      const tareasActivas = (recorridoLocal?.published?.tasks ?? [])
        .filter((t) => t.is_active)
        .sort((a, b) => a.order_index - b.order_index)
      const completadosPorCodigo = new Set<string>()
      for (const elemento of estados) {
        if (!elemento.estado) continue
        for (const paso of elemento.estado.steps) {
          if (paso.status === "COMPLETED") completadosPorCodigo.add(paso.step_code)
        }
      }
      const pasoActualPorCapitulo = new Map<number, string>()
      for (const tareaLocal of tareasActivas) {
        if (
          tareaLocal.chapter_no !== null &&
          !completadosPorCodigo.has(tareaLocal.legacy_step_code) &&
          !pasoActualPorCapitulo.has(tareaLocal.chapter_no)
        ) {
          pasoActualPorCapitulo.set(tareaLocal.chapter_no, tareaLocal.title)
        }
      }
      const vistas: CapituloVista[] = estados.map(({ numero, estado }) => {
        const completados = (estado?.steps ?? []).filter(
          (p) => p.status === "COMPLETED",
        ).length
        let etiqueta = "No iniciado"
        if (estado) {
          etiqueta = etiquetaPorEstado[estado.status] ?? estado.status
          if (estado.status === "DRAFT" && completados > 0) etiqueta = "En progreso"
        }
        return {
          numero,
          etiqueta,
          subtitulo: pasoActualPorCapitulo.has(numero)
            ? `Paso actual: ${pasoActualPorCapitulo.get(numero)}`
            : completados > 0
              ? `${completados} ${completados === 1 ? "paso completado" : "pasos completados"}`
              : "—",
        }
      })
      const primeroPendiente = tareasActivas.find(
        (t) => !completadosPorCodigo.has(t.legacy_step_code),
      )
      return {
        totalActivas: tareasActivas.length,
        completadas: tareasActivas.filter((t) =>
          completadosPorCodigo.has(t.legacy_step_code),
        ).length,
        proximo: primeroPendiente ?? null,
        capitulos: vistas,
        avisoP2627: tareasActivas.some(
          (t) => t.legacy_step_code === "P26" || t.legacy_step_code === "P27",
        ),
        p04Completado: completadosPorCodigo.has("P04"),
      }
    }, [recorridoLocal, estados])

  if (cargando) {
    return (
      <main className="pagina">
        <div className="estado-pantalla" role="status">
          <IndicadorCarga>Cargando el avance real del proyecto…</IndicadorCarga>
        </div>
      </main>
    )
  }

  const publicado = recorridoLocal?.published
  const indiceProximo =
    proximo !== null
      ? (publicado?.tasks ?? [])
          .filter((t) => t.is_active)
          .sort((a, b) => a.order_index - b.order_index)
          .findIndex((t) => t.task_id === proximo.task_id)
      : -1

  async function asignarAsesor(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (proyecto.role !== "OWNER" || !correoAsesor.trim() || asignandoAsesor) return
    establecerAsignandoAsesor(true)
    establecerMensajeAsesor("")
    establecerError("")
    try {
      const resultado = await asignarAsesorProyecto(proyecto.project_id, correoAsesor.trim(), tokenCsrf)
      establecerCorreoAsesor("")
      establecerAsesorAsignado(resultado.advisor_email)
      establecerMensajeAsesor(`Asesor asignado: ${resultado.advisor_email}`)
    } catch (causa) {
      establecerError(mensajeDe(causa))
    } finally {
      establecerAsignandoAsesor(false)
    }
  }

  const capitulosAprobados = capitulos.filter((c) => c.etiqueta === "Aprobado").length

  return (
    <main className="editorial-scroll">
      <div className="editorial-container">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
          <div>
            <span className="ed-badge accent" style={{ marginBottom: "6px" }}>
              {p04Completado && detalles.title && detalles.title !== "Título por definir" ? "Título oficial" : "Título provisional"} · Rol: {nivelRol(proyecto.role)} · Estado v{detalles.state_version}
            </span>
            <h1 className="editorial-page-title">{detalles.title || detalles.name}</h1>
            <p className="editorial-page-sub">
              {saludoParaHora()}, {limpiarSaludoNombre(usuario.display_name)}. Resumen ejecutivo del avance metodológico y estructura oficial UTP.
            </p>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            {alTema && (
              <button type="button" className="ed-btn ed-btn-ghost" onClick={alTema}>
                Punto 0 · Tema
              </button>
            )}
            <button type="button" className="ed-btn ed-btn-ghost" onClick={() => establecerModalPreliminaresAbierto(true)}>
              Preliminares UTP (Carátula y Resumen)
            </button>
            <button type="button" className="ed-btn ed-btn-ghost" onClick={alDescargarBorrador}>
              Descargar tesis UTP (.docx)
            </button>
            <button type="button" className="ed-btn ed-btn-ghost" onClick={alFuentes}>
              Buscar fuentes
            </button>
            <button type="button" className="ed-btn ed-btn-primary" onClick={() => alContinuar()}>
              {proyecto.role === "OWNER" ? "Continuar redactando" : "Ver documento"}
            </button>
          </div>
        </div>

        {errorLocal && (
          <div className="aviso aviso-error" role="alert">
            {errorLocal}
          </div>
        )}

        <div className="ed-kpi-grid">
          <div className="ed-kpi-card">
            <span>Avance metodológico</span>
            <strong>{completadas} / {totalActivas} pasos</strong>
            <div style={{ height: "4px", borderRadius: "999px", background: "var(--ed-border)", overflow: "hidden", marginTop: "4px" }}>
              <div
                style={{
                  height: "100%",
                  width: `${totalActivas > 0 ? Math.min(100, Math.round((completadas / totalActivas) * 100)) : 0}%`,
                  background: "var(--ed-accent)",
                }}
              />
            </div>
            <small>{publicado ? `Recorrido v${publicado.version_no}` : "Sin recorrido publicado"}</small>
          </div>
          <div className="ed-kpi-card">
            <span>Fuentes verificadas</span>
            <strong>{totalFuentes === null ? "—" : `${totalFuentes} fuente${totalFuentes === 1 ? "" : "s"}`}</strong>
            <small>Biblioteca del proyecto</small>
          </div>
          <div className="ed-kpi-card">
            <span>Capítulos activos</span>
            <strong>{capitulos.length} capítulos</strong>
            <small>{capitulosAprobados} aprobado{capitulosAprobados === 1 ? "" : "s"}</small>
          </div>
          <div className="ed-kpi-card">
            <span>Asesor asignado</span>
            <strong style={{ fontSize: asesorAsignado ? "14px" : "20px", wordBreak: "break-word" }}>
              {asesorAsignado || "Sin asignar"}
            </strong>
            <small>{avisoP2627 ? "P26–P27 requiere revisión conjunta" : "Gobernanza humana"}</small>
          </div>
        </div>

        <div className="linear-group">
          <div className="linear-group-header">
            <span>Estado por capítulo</span>
            <button type="button" className="ed-btn ed-btn-ghost" style={{ height: "24px", fontSize: "11.5px" }} onClick={alRecorrido}>
              Ver recorrido P01–P32 →
            </button>
          </div>
          {capitulos.length === 0 ? (
            <div className="linear-row">
              <span style={{ color: "var(--ed-muted)" }}>El recorrido publicado no asigna capítulos con número.</span>
            </div>
          ) : (
            capitulos.map((capitulo) => {
              const badgeClass =
                capitulo.etiqueta === "Aprobado" ? "ok" : capitulo.etiqueta === "Con observaciones" ? "warn" : ""
              return (
                <button
                  key={capitulo.numero}
                  type="button"
                  className="linear-row"
                  style={{
                    width: "100%",
                    border: "none",
                    borderBottom: "1px solid var(--ed-border)",
                    background: "transparent",
                    textAlign: "left",
                    cursor: "pointer",
                  }}
                  onClick={() => alContinuar(capitulo.numero)}
                >
                  <div className="linear-row-left">
                    <span
                      style={{
                        fontFamily: '"Source Serif 4", Georgia, serif',
                        fontWeight: 700,
                        fontSize: "13px",
                        color: "var(--ed-muted)",
                        minWidth: "24px",
                      }}
                    >
                      0{capitulo.numero}
                    </span>
                    <div>
                      <div style={{ fontWeight: 500, color: "var(--ed-text)" }}>
                        Capítulo {capitulo.numero}{TITULOS_CAPITULO_CATALOGO[capitulo.numero] ? ` · ${TITULOS_CAPITULO_CATALOGO[capitulo.numero]}` : ""}
                      </div>
                      <div style={{ fontSize: "12px", color: "var(--ed-muted)" }}>{capitulo.subtitulo}</div>
                    </div>
                  </div>
                  <span className={`ed-badge ${badgeClass}`}>{capitulo.etiqueta}</span>
                </button>
              )
            })
          )}
        </div>

        {proximo && (
          <div className="ed-config-inline">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
              <div>
                <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
                  Próximo paso recomendado · Paso {indiceProximo + 1} de {totalActivas}
                </span>
                <div style={{ fontWeight: 600, fontSize: "14px", marginTop: "2px" }}>{proximo.title}</div>
                <div style={{ fontSize: "12.5px", color: "var(--ed-muted)", marginTop: "2px" }}>{proximo.description}</div>
              </div>
              <button type="button" className="ed-btn ed-btn-primary" onClick={() => alContinuar(proximo.chapter_no ?? undefined)}>
                {proyecto.role === "OWNER" ? "Comenzar paso" : "Ver capítulo"}
              </button>
            </div>
          </div>
        )}

        {proyecto.role === "OWNER" && (
          <form className="ed-config-inline" onSubmit={(evento) => void asignarAsesor(evento)}>
            <strong style={{ fontSize: "13px" }}>Asignar o actualizar asesor del proyecto</strong>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
              <input
                id="id-proyecto-correo-asesor"
                type="email"
                className="ed-input"
                style={{ flex: "1 1 260px" }}
                value={correoAsesor}
                onChange={(evento) => establecerCorreoAsesor(evento.target.value)}
                required
                placeholder="asesor@institucion.edu"
              />
              <button className="ed-btn ed-btn-ghost" type="submit" disabled={asignandoAsesor || !tokenCsrf}>
                {asignandoAsesor ? "Asignando…" : "Asignar asesor"}
              </button>
            </div>
            {mensajeAsesor && <span className="ed-badge ok" role="status">{mensajeAsesor}</span>}
          </form>
        )}
        {modalPreliminaresAbierto && (
          <ModalPreliminaresUTP
            idProyecto={proyecto.project_id}
            puedeEditar={proyecto.role === "OWNER"}
            tokenCsrf={tokenCsrf}
            alCerrar={() => establecerModalPreliminaresAbierto(false)}
          />
        )}
      </div>
    </main>
  )
}
