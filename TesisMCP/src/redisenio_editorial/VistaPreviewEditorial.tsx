import { useState } from "react"
import { useNavigate } from "react-router"
import { Icono } from "../aplicacion/base"
import { BotonCiclicoTema } from "../aplicacion/BotonCiclicoTema"
import {
  DATOS_DEMO_EDITORIAL,
  MAPA_CONEXIONES_API,
  type FuenteMatrizDemo,
  type IdSeccionPreview,
  type PasoRecorridoDemo,
} from "./mapaConexiones"
import { ModalCuentaPreview } from "./ModalCuentaPreview"
import { VistaAccesoPreview } from "./VistaAccesoPreview"
import { VistaArtefactosPreview } from "./VistaArtefactosPreview"
import { DrawerBibliotecaSciSpace, VistaBibliotecaPreview } from "./VistaBibliotecaPreview"
import { DrawerEditorContextual, VistaEditorPreview } from "./VistaEditorPreview"
import { VistaResumenTesisPreview } from "./VistaResumenTesisPreview"
import { VistaSupervisionAsesorPreview } from "./VistaSupervisionAsesorPreview"
import "./redisenio.css"

type TemaPreview = "claro" | "oscuro"

const MENU_LATERAL: Array<{
  id: IdSeccionPreview
  etiqueta: string
  iconoMaterial: string
}> = [
  { id: "mi_tesis", etiqueta: "Mi tesis", iconoMaterial: "dashboard" },
  { id: "proyectos", etiqueta: "Proyectos", iconoMaterial: "folder_open" },
  { id: "recorrido", etiqueta: "Recorrido", iconoMaterial: "route" },
  { id: "biblioteca", etiqueta: "Fuentes y Biblioteca", iconoMaterial: "menu_book" },
  { id: "editor", etiqueta: "Editor", iconoMaterial: "edit_note" },
  { id: "artefactos", etiqueta: "Artefactos", iconoMaterial: "bar_chart" },
  { id: "supervision", etiqueta: "Supervisión y Apoyos", iconoMaterial: "rate_review" },
]

function EtiquetaConexion({
  clave,
  visible,
}: {
  clave: string
  visible: boolean
}) {
  if (!visible) return null
  const ref = MAPA_CONEXIONES_API[clave]
  if (!ref) return null
  return (
    <span className="editorial-api-tag" title={`${ref.archivoApi} → ${ref.funcionApi}`}>
      {ref.metodoHttp} {ref.endpoint} · {ref.funcionApi}
    </span>
  )
}

export default function VistaPreviewEditorial() {
  const navigate = useNavigate()
  const [tema, establecerTema] = useState<TemaPreview>("claro")
  const [seccion, establecerSeccion] = useState<IdSeccionPreview>("editor")
  const mostrarConexiones = false
  const [mostrarAcceso, establecerMostrarAcceso] = useState(false)
  const [modalCuentaAbierto, establecerModalCuentaAbierto] = useState(false)
  const [proyectoActivoId, establecerProyectoActivoId] = useState("p-1")

  // Biblioteca
  const [fuentesEstado, establecerFuentesEstado] = useState<FuenteMatrizDemo[]>(DATOS_DEMO_EDITORIAL.fuentesMatriz)
  const [fuenteActivaId, establecerFuenteActivaId] = useState<string | null>(DATOS_DEMO_EDITORIAL.fuentesMatriz[0].id)

  // Editor + IA integrada
  const [panelEditorAbierto, establecerPanelEditorAbierto] = useState(true)
  const [panelEditorTab, establecerPanelEditorTab] = useState<"ia" | "observaciones" | "apoyos" | "calidad">("ia")
  const [promptIa, establecerPromptIa] = useState(
    "Amplía la discusión metodológica citando [1] y precisando la diferencia entre puntos porcentuales absolutos y porcentaje relativo.",
  )

  // Proyectos
  const [creandoProyecto, establecerCreandoProyecto] = useState(false)

  // Recorrido (Linear issue detail)
  const [gruposRecorrido, establecerGruposRecorrido] = useState(DATOS_DEMO_EDITORIAL.recorridoGrupos)
  const [pasoActivoCodigo, establecerPasoActivoCodigo] = useState<string | null>("P05")
  const [guardadoPasoMsg, establecerGuardadoPasoMsg] = useState<string | null>(null)

  const proyectoActivo =
    DATOS_DEMO_EDITORIAL.proyectos.find((p) => p.id === proyectoActivoId) ?? DATOS_DEMO_EDITORIAL.proyectos[0]
  const tituloSeccion = MENU_LATERAL.find((m) => m.id === seccion)?.etiqueta ?? "Inicio"
  const fuenteActiva = fuentesEstado.find((f) => f.id === fuenteActivaId) ?? null
  const todosLosPasos: PasoRecorridoDemo[] = gruposRecorrido.flatMap((g) => g.items)
  const pasoActivo = todosLosPasos.find((p) => p.codigo === pasoActivoCodigo) ?? null

  function alternarEnBiblioteca(id: string) {
    establecerFuentesEstado((prev) =>
      prev.map((f) => (f.id === id ? { ...f, enBiblioteca: !f.enBiblioteca } : f)),
    )
  }

  function actualizarContenidoPaso(codigo: string, nuevoContenido: string) {
    establecerGruposRecorrido((prev) =>
      prev.map((g) => ({
        ...g,
        items: g.items.map((item) => (item.codigo === codigo ? { ...item, contenido: nuevoContenido } : item)),
      })),
    )
    establecerGuardadoPasoMsg(null)
  }

  function cambiarProyectoContextual(id: string) {
    establecerProyectoActivoId(id)
    const elegido = DATOS_DEMO_EDITORIAL.proyectos.find((p) => p.id === id)
    if (elegido?.rol === "Asesor") {
      establecerSeccion("supervision")
    } else {
      establecerSeccion("mi_tesis")
    }
  }

  function renderEtiqueta(clave: string) {
    return <EtiquetaConexion clave={clave} visible={mostrarConexiones} />
  }

  if (mostrarAcceso) {
    return (
      <div className="editorial-shell" data-tema={tema} style={{ display: "block", overflow: "auto" }}>
        <VistaAccesoPreview alEntrar={() => establecerMostrarAcceso(false)} />
      </div>
    )
  }

  return (
    <div className="editorial-shell" data-tema={tema}>
      {/* Barra lateral izquierda intacta (azul marino) */}
      <aside className="barra-lateral" aria-label="Navegación principal">
        <div className="marca">
          <div className="marca-marca" aria-hidden="true">
            <Icono nombre="libro" tamano={21} />
          </div>
          <div>
            <b>TesisMCP</b>
            <span>Espacio académico</span>
          </div>
        </div>

        <nav className="principal-navegacion">
          {MENU_LATERAL.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`navegacion-elemento ${seccion === item.id ? "activo" : ""}`}
              onClick={() => establecerSeccion(item.id)}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 18 }}>
                {item.iconoMaterial}
              </span>
              <span>{item.etiqueta}</span>
            </button>
          ))}
        </nav>

        {/* Selector contextual de proyecto activo (cambia rol Tesista <-> Asesor en la misma cuenta) */}
        <div className="barra-lateral-proyecto">
          <span className="sobretitulo">PROYECTO ACTIVO · {proyectoActivo.rol.toUpperCase()}</span>
          <strong>{proyectoActivo.titulo}</strong>
          <span>{proyectoActivo.avance} · {proyectoActivo.estilo}</span>
          <div style={{ display: "flex", gap: "4px", marginTop: "6px" }}>
            {DATOS_DEMO_EDITORIAL.proyectos.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => cambiarProyectoContextual(p.id)}
                style={{
                  flex: 1,
                  fontSize: "10.5px",
                  padding: "3px 6px",
                  borderRadius: "5px",
                  border: "1px solid rgba(255,255,255,0.18)",
                  background: proyectoActivo.id === p.id ? "var(--ed-accent-soft)" : "transparent",
                  color: "#fafafa",
                  cursor: "pointer",
                }}
              >
                {p.rol}
              </button>
            ))}
          </div>
        </div>

        <div className="barra-lateral-inferior">
          <button
            type="button"
            className="descarga-proyecto"
            style={{ width: "100%", background: "transparent", cursor: "pointer" }}
            onClick={() => navigate("/proyectos")}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 18 }}>
              arrow_back
            </span>
            <span>Volver a la app actual</span>
          </button>
          <button
            type="button"
            className="perfil"
            style={{ width: "100%", background: "transparent", border: 0, cursor: "pointer", textAlign: "left" }}
            onClick={() => establecerModalCuentaAbierto(true)}
            title="Abrir Mi cuenta y configuración"
          >
            <div className="avatar">CA</div>
            <div>
              <b>Carlos Audit</b>
              <span>{proyectoActivo.rol} · Mi cuenta</span>
            </div>
          </button>
        </div>
      </aside>

      {/* Área principal Notion / Linear / Elicit / SciSpace */}
      <div className="editorial-main">
        <header className="editorial-topbar">
          <div className="editorial-breadcrumb">
            <span>TesisMCP</span>
            <span>/</span>
            <strong>{tituloSeccion}</strong>
            <span className="ed-badge accent" style={{ marginLeft: "4px" }}>
              Rol: {proyectoActivo.rol}
            </span>
          </div>

          <div className="editorial-topbar-actions">
            <div className="ed-segmented" role="group" aria-label="Tema visual">
              <BotonCiclicoTema
                tema={tema}
                alCambiarTema={(nuevoTema) => establecerTema(nuevoTema)}
              />
            </div>
          </div>
        </header>

        <div className="editorial-workspace">
          <main className="editorial-scroll">
            <div className="editorial-container">
              {seccion === "mi_tesis" && (
                <VistaResumenTesisPreview
                  proyectoActivo={proyectoActivo}
                  alNavegar={(sec) => establecerSeccion(sec)}
                />
              )}

              {seccion === "biblioteca" && (
                <VistaBibliotecaPreview
                  mostrarConexiones={mostrarConexiones}
                  renderEtiqueta={renderEtiqueta}
                  fuentesEstado={fuentesEstado}
                  fuenteActivaId={fuenteActivaId}
                  establecerFuenteActivaId={establecerFuenteActivaId}
                  alternarEnBiblioteca={alternarEnBiblioteca}
                />
              )}

              {seccion === "editor" && (
                <VistaEditorPreview
                  mostrarConexiones={mostrarConexiones}
                  renderEtiqueta={renderEtiqueta}
                  panelEditorAbierto={panelEditorAbierto}
                  establecerPanelEditorAbierto={establecerPanelEditorAbierto}
                  panelEditorTab={panelEditorTab}
                  establecerPanelEditorTab={establecerPanelEditorTab}
                  promptIa={promptIa}
                  establecerPromptIa={establecerPromptIa}
                  alIrAArtefactos={() => establecerSeccion("artefactos")}
                />
              )}

              {seccion === "artefactos" && (
                <VistaArtefactosPreview
                  mostrarConexiones={mostrarConexiones}
                  renderEtiqueta={renderEtiqueta}
                  alInsertarEnEditor={() => establecerSeccion("editor")}
                />
              )}

              {seccion === "supervision" && (
                <VistaSupervisionAsesorPreview
                  mostrarConexiones={mostrarConexiones}
                  renderEtiqueta={renderEtiqueta}
                  alResolverEnEditor={(promptSugerido) => {
                    establecerPromptIa(promptSugerido)
                    establecerPanelEditorTab("ia")
                    establecerPanelEditorAbierto(true)
                    establecerSeccion("editor")
                  }}
                />
              )}

              {seccion === "recorrido" && (
                <>
                  <div>
                    <h1 className="editorial-page-title">Recorrido Metodológico</h1>
                    <p className="editorial-page-sub">
                      Etapas desacopladas P01–P32 agrupadas por capítulo. Haz clic en un paso para editar su formulario.
                    </p>
                  </div>
                  {mostrarConexiones && renderEtiqueta("recorrido_estado")}
                  {gruposRecorrido.map((g) => (
                    <div key={g.grupo} className="linear-group">
                      <div className="linear-group-header">
                        <span>{g.grupo}</span>
                        <span>{g.items.length} pasos</span>
                      </div>
                      {g.items.map((item) => (
                        <div
                          key={item.codigo}
                          className="linear-row"
                          style={{
                            cursor: "pointer",
                            background: pasoActivoCodigo === item.codigo ? "var(--ed-accent-soft)" : undefined,
                          }}
                          onClick={() => {
                            establecerPasoActivoCodigo(item.codigo)
                            establecerGuardadoPasoMsg(null)
                          }}
                        >
                          <div className="linear-row-left">
                            <span className={`linear-dot ${item.estado}`} />
                            <span className="linear-code">{item.codigo}</span>
                            <span style={{ fontWeight: 500, color: "var(--ed-text)" }}>{item.titulo}</span>
                          </div>
                          <span className="ed-badge">{item.meta}</span>
                        </div>
                      ))}
                    </div>
                  ))}
                </>
              )}

              {seccion === "proyectos" && (
                <>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px" }}>
                    <div>
                      <h1 className="editorial-page-title">Proyectos</h1>
                      <p className="editorial-page-sub">
                        Una misma cuenta puede participar como Tesista en sus tesis y como Asesor en proyectos de otros estudiantes.
                      </p>
                    </div>
                    <button
                      type="button"
                      className="ed-btn ed-btn-primary"
                      onClick={() => establecerCreandoProyecto((v) => !v)}
                    >
                      <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                        add
                      </span>
                      Nueva tesis
                    </button>
                  </div>

                  {mostrarConexiones && (
                    <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                      {renderEtiqueta("proyectos_listar")}
                      {renderEtiqueta("proyectos_crear")}
                    </div>
                  )}

                  {creandoProyecto && (
                    <div className="ed-config-inline" style={{ maxWidth: "560px" }}>
                      <strong style={{ fontSize: "13px" }}>Crear nuevo proyecto de tesis</strong>
                      <input type="text" className="ed-input" placeholder="Título tentativo de la investigación…" />
                      <div style={{ display: "flex", gap: "8px" }}>
                        <select className="ed-input" style={{ maxWidth: "150px" }} defaultValue="APA 7">
                          <option value="APA 7">Estilo APA 7</option>
                          <option value="IEEE">Estilo IEEE</option>
                        </select>
                        <button
                          type="button"
                          className="ed-btn ed-btn-primary"
                          onClick={() => establecerCreandoProyecto(false)}
                        >
                          Crear proyecto
                        </button>
                        <button
                          type="button"
                          className="ed-btn ed-btn-ghost"
                          onClick={() => establecerCreandoProyecto(false)}
                        >
                          Cancelar
                        </button>
                      </div>
                    </div>
                  )}

                  <div className="linear-group">
                    <div className="linear-group-header">
                      <span>Mis tesis y supervisiones</span>
                      <span>{DATOS_DEMO_EDITORIAL.proyectos.length} proyectos</span>
                    </div>
                    {DATOS_DEMO_EDITORIAL.proyectos.map((p) => (
                      <div
                        key={p.id}
                        className="linear-row"
                        style={{ cursor: "pointer" }}
                        onClick={() => cambiarProyectoContextual(p.id)}
                      >
                        <div className="linear-row-left">
                          <span className={`linear-dot ${p.estado}`} />
                          <span className="linear-code">{p.codigo}</span>
                          <span style={{ fontWeight: 500, color: "var(--ed-text)" }}>{p.titulo}</span>
                        </div>
                        <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                          <span className="ed-badge">{p.estilo}</span>
                          <span className="ed-badge accent">{p.rol}</span>
                          <span style={{ fontSize: "12px", color: "var(--ed-muted)" }}>{p.avance}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          </main>

          {/* SCISPACE-STYLE RIGHT INSPECTOR FOR BIBLIOTECA */}
          {seccion === "biblioteca" && fuenteActiva && (
            <DrawerBibliotecaSciSpace
              fuenteActiva={fuenteActiva}
              cerrar={() => establecerFuenteActivaId(null)}
              alternarEnBiblioteca={alternarEnBiblioteca}
            />
          )}

          {/* NOTION/SCISPACE CONTEXTUAL DRAWER FOR EDITOR */}
          {seccion === "editor" && panelEditorAbierto && (
            <DrawerEditorContextual
              panelEditorTab={panelEditorTab}
              establecerPanelEditorTab={establecerPanelEditorTab}
              mostrarConexiones={mostrarConexiones}
              renderEtiqueta={renderEtiqueta}
              promptIa={promptIa}
              establecerPromptIa={establecerPromptIa}
            />
          )}

          {/* LINEAR ISSUE DETAIL DRAWER FOR RECORRIDO */}
          {seccion === "recorrido" && pasoActivo && (
            <aside className="scispace-drawer" aria-label="Detalle del paso metodológico">
              <div className="scispace-drawer-header">
                <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                  <span className="linear-code">{pasoActivo.codigo}</span>
                  <span className="ed-badge accent">{pasoActivo.meta}</span>
                </div>
                <button
                  type="button"
                  className="ed-btn ed-btn-ghost"
                  style={{ height: "26px", padding: "0 6px" }}
                  onClick={() => establecerPasoActivoCodigo(null)}
                  aria-label="Cerrar detalle del paso"
                >
                  <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                    close
                  </span>
                </button>
              </div>

              {mostrarConexiones && renderEtiqueta("recorrido_guardar_paso")}

              <div>
                <h2 style={{ margin: "0 0 6px", fontSize: "15px", lineHeight: 1.4 }}>{pasoActivo.titulo}</h2>
                <p className="editorial-page-sub" style={{ margin: 0 }}>
                  {pasoActivo.objetivo}
                </p>
              </div>

              <div style={{ display: "grid", gap: "6px" }}>
                <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
                  Desarrollo estructurado del paso
                </span>
                <textarea
                  rows={6}
                  className="ed-input"
                  value={pasoActivo.contenido}
                  onChange={(e) => actualizarContenidoPaso(pasoActivo.codigo, e.target.value)}
                  placeholder="Redacta aquí el entregable de este paso metodológico…"
                />
              </div>

              <div style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
                Evidencia vinculada: <strong style={{ color: "var(--ed-text)" }}>{pasoActivo.evidenciaVinculada}</strong>
              </div>

              {guardadoPasoMsg && <span className="ed-badge ok">{guardadoPasoMsg}</span>}

              <div style={{ display: "flex", gap: "8px", marginTop: "auto" }}>
                <button
                  type="button"
                  className="ed-btn ed-btn-primary"
                  style={{ flex: 1 }}
                  onClick={() => establecerGuardadoPasoMsg(`Paso ${pasoActivo.codigo} guardado.`)}
                >
                  Guardar paso
                </button>
                <button
                  type="button"
                  className="ed-btn ed-btn-ghost"
                  onClick={() => establecerSeccion("editor")}
                >
                  Ir al Editor
                </button>
              </div>
            </aside>
          )}
        </div>
      </div>

      {modalCuentaAbierto && (
        <ModalCuentaPreview
          tema={tema}
          alCambiarTema={(t) => establecerTema(t)}
          cerrar={() => establecerModalCuentaAbierto(false)}
          alCerrarSesion={() => establecerMostrarAcceso(true)}
        />
      )}
    </div>
  )
}
