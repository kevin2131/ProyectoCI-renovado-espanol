import { useState, type ReactNode } from "react"

type PantallaDemostracion = "tesista" | "editor" | "biblioteca" | "asesor" | "revision"
type NombreIconoDemostracion = "libro" | "flecha" | "comentario" | "documento" | "descargar" | "editar" | "inicio" | "biblioteca" | "mas" | "personas" | "agregar" | "buscar" | "configuracion" | "destello" | "subir" | "cerrar"

const rutasIconos: Record<NombreIconoDemostracion, ReactNode> = {
  inicio: (
    <>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5.5 9.5V21h13V9.5M9 21v-7h6v7" />
    </>
  ),
  documento: (
    <>
      <path d="M6 2.5h8l4 4V21H6z" />
      <path d="M14 2.5v4h4M9 11h6M9 15h6" />
    </>
  ),
  biblioteca: (
    <>
      <path d="M4 4h4v16H4zM10 4h4v16h-4zM16.5 5l3.5-1 3.5 15-3.5 1z" />
    </>
  ),
  personas: (
    <>
      <circle cx="9" cy="8" r="3" />
      <path d="M3 20c0-4 2-6 6-6s6 2 6 6M16 4.5a3 3 0 0 1 0 6M17 14c2.7.4 4 2.4 4 5" />
    </>
  ),
  comentario: <path d="M4 4h16v12H9l-5 4z" />,
  configuracion: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3A1.7 1.7 0 0 0 10 3v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z" />
    </>
  ),
  flecha: <path d="m9 18 6-6-6-6" />,
  agregar: <path d="M12 5v14M5 12h14" />,
  buscar: (
    <>
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-4-4" />
    </>
  ),
  editar: (
    <>
      <path d="m4 20 4.2-1 10.9-10.9-3.2-3.2L5 15.8zM14.8 6l3.2 3.2" />
    </>
  ),
  destello: (
    <>
      <path d="m12 3 1.4 4.1L17.5 8.5l-4.1 1.4L12 14l-1.4-4.1-4.1-1.4 4.1-1.4zM18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z" />
    </>
  ),
  libro: (
    <>
      <path d="M3 5.5A4.5 4.5 0 0 1 7.5 4H11v16H7.5A4.5 4.5 0 0 0 3 21.5zM21 5.5A4.5 4.5 0 0 0 16.5 4H13v16h3.5a4.5 4.5 0 0 1 4.5 1.5z" />
    </>
  ),
  subir: (
    <>
      <path d="M12 16V4M7 9l5-5 5 5M4 15v5h16v-5" />
    </>
  ),
  descargar: (
    <>
      <path d="M12 4v12M7 11l5 5 5-5M4 20h16" />
    </>
  ),
  mas: (
    <>
      <circle cx="5" cy="12" r="1" />
      <circle cx="12" cy="12" r="1" />
      <circle cx="19" cy="12" r="1" />
    </>
  ),
  cerrar: <path d="m6 6 12 12M18 6 6 18" />,
}

function Icono({
  nombre,
  tamano = 18,
}: {
  nombre: NombreIconoDemostracion
  tamano?: number
}) {
  return (
    <svg
      className="icono"
      width={tamano}
      height={tamano}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {rutasIconos[nombre]}
    </svg>
  )
}

function Boton({
  children,
  variante = "principal",
  icono,
  deshabilitado,
  onClick,
}: {
  children: ReactNode
  variante?: "principal" | "secundario" | "peligro" | "discreto"
  icono?: NombreIconoDemostracion
  deshabilitado?: boolean
  onClick?: () => void
}) {
  return (
    <button
      className={`boton boton-${variante}`}
      disabled={deshabilitado}
      onClick={onClick}
    >
      {icono && <Icono nombre={icono} tamano={16} />}
      <span>{children}</span>
    </button>
  )
}

const mapaEstados: Record<string, string> = {
  "No iniciado": "neutro",
  "En progreso": "azul",
  "En revisión": "violeta",
  "Con observaciones": "peligro",
  Aprobado: "exito",
  Pendiente: "advertencia",
  "Texto completo disponible": "azul",
  "Texto completo disponible (demo)": "azul",
  "Pendiente de revisión (demo)": "advertencia",
  "Solo metadatos (demo)": "neutro",
  "Solo metadatos": "neutro",
  "Pendiente de revisión": "advertencia",
  Demostración: "advertencia",
}

function InsigniaEstado({
  children,
  punto = true,
}: {
  children: string
  punto?: boolean
}) {
  const tono = mapaEstados[children] || "neutro"
  return (
    <span className={`estado estado-${tono}`}>
      {punto && <span className="punto-estado" />}
      {children}
    </span>
  )
}

function BarraSuperiorDemostracion({
  pantalla,
  alExportar,
  alCerrarSesion,
  alSalirDemostracion,
}: {
  pantalla: PantallaDemostracion
  alExportar: () => void
  alCerrarSesion: () => void
  alSalirDemostracion: () => void
}) {
  const etiquetas: Record<PantallaDemostracion, string> = {
    tesista: "Panel principal",
    editor: "Editor metodológico",
    biblioteca: "Biblioteca científica",
    asesor: "Supervisión de tesistas",
    revision: "Revisión del capítulo",
  }
  return (
    <header className="barra-superior">
      <div className="ruta-navegacion">
        <span>Proyecto de tesis</span>
        <Icono nombre="flecha" tamano={13} />
        <strong>{etiquetas[pantalla]}</strong>
      </div>
      <div className="superior-acciones">
        <span className="demostracion-insignia">MODO DEMOSTRACIÓN</span>
        <button
          className="demostracion-salida-boton"
          type="button"
          onClick={alSalirDemostracion}
        >
          Salir de demostración
        </button>
        <span className="guardar-indicador">
          <span className="guardar-punto" />
          Guardado hace unos segundos
        </span>
        {pantalla === "editor" && (
          <Boton variante="secundario" icono="descargar" onClick={alExportar}>
            Exportar
          </Boton>
        )}
        <button className="icono-boton" aria-label="Más opciones">
          <Icono nombre="mas" />
        </button>
        <button
          className="perfil-activador"
          onClick={alCerrarSesion}
          title="Cerrar sesión"
        >
          <span className="avatar">LC</span>
          <span>Cerrar sesión</span>
        </button>
      </div>
    </header>
  )
}

const elementosNavegacion: {
  id: PantallaDemostracion
  etiqueta: string
  icono: NombreIconoDemostracion
}[] = [
  { id: "tesista", etiqueta: "Mi tesis", icono: "inicio" },
  { id: "editor", etiqueta: "Editor", icono: "documento" },
  { id: "biblioteca", etiqueta: "Fuentes", icono: "biblioteca" },
  { id: "asesor", etiqueta: "Panel asesor", icono: "personas" },
  { id: "revision", etiqueta: "Revisión", icono: "comentario" },
]

function BarraLateralDemostracion({
  pantalla,
  establecerPantalla,
  alCerrarSesion,
}: {
  pantalla: PantallaDemostracion
  establecerPantalla: (pantallaLocal: PantallaDemostracion) => void
  alCerrarSesion: () => void
}) {
  return (
    <aside className="barra-lateral">
      <div className="marca">
        <div className="marca-marca">
          <Icono nombre="libro" tamano={21} />
        </div>
        <div>
          <b>TesisMCP</b>
          <span>Espacio académico</span>
        </div>
      </div>
      <nav className="principal-navegacion">
        {elementosNavegacion.map((elemento) => (
          <button
            key={elemento.id}
            className={
              pantalla === elemento.id
                ? "navegacion-elemento activo"
                : "navegacion-elemento"
            }
            onClick={() => establecerPantalla(elemento.id)}
          >
            <Icono nombre={elemento.icono} />
            <span>{elemento.etiqueta}</span>
            {elemento.id === "revision" && (
              <span className="navegacion-cantidad">3</span>
            )}
          </button>
        ))}
      </nav>
      <div className="barra-lateral-proyecto">
        <span className="sobretitulo">PROYECTO ACTIVO · DEMO</span>
        <strong>Adopción de plataformas digitales en estudiantes</strong>
        <span>Licenciatura · 2025</span>
      </div>
      <div className="barra-lateral-inferior">
        <a className="descarga-proyecto" href="/TesisMCP-source.zip" download>
          <Icono nombre="descargar" />
          <span>Descargar código</span>
        </a>
        <button className="navegacion-elemento">
          <Icono nombre="configuracion" />
          <span>Configuración</span>
        </button>
        <button
          className="perfil"
          onClick={alCerrarSesion}
          title="Cerrar sesión"
        >
          <div className="avatar">LC</div>
          <div>
            <b>Lucía Campos</b>
            <span>Tesista · Cerrar sesión</span>
          </div>
        </button>
      </div>
    </aside>
  )
}

const capitulos = [
  ["1", "Planteamiento del problema", "Aprobado"],
  ["2", "Marco teórico", "En progreso"],
  ["3", "Marco metodológico", "Con observaciones"],
  ["4", "Resultados", "No iniciado"],
  ["5", "Discusión", "No iniciado"],
  ["6", "Conclusiones", "No iniciado"],
  ["7", "Referencias y anexos", "No iniciado"],
]

function PanelTesista({ alAbrirEditor }: { alAbrirEditor: () => void }) {
  const [metodologiaAbierta, establecerMetodologiaAbierta] = useState(false)
  return (
    <main className="pagina panel-pagina">
      <div className="demostracion-aviso">
        <Icono nombre="destello" tamano={16} />
        <span>
          <b>Vista de demostración.</b> El avance, las actividades y las
          observaciones mostradas son datos de ejemplo, no datos del backend.
        </span>
      </div>
      <div className="pagina-titulo">
        <div>
          <span className="sobretitulo azul">PROYECTO DE TESIS</span>
          <h1>Buenos días, Lucía</h1>
          <p>Continúa con tu investigación desde el último avance guardado.</p>
        </div>
        <Boton icono="editar" onClick={alAbrirEditor}>
          Continuar redactando
        </Boton>
      </div>
      <section className="proyecto-resumen">
        <div>
          <span className="sobretitulo">TÍTULO PROVISIONAL</span>
          <h2>
            Adopción de plataformas digitales y hábitos de estudio en
            estudiantes universitarios
          </h2>
          <div className="meta-fila">
            <span>Universidad Nacional</span>
            <span>Educación</span>
            <span>Asesor: Dr. Roberto Salas</span>
          </div>
        </div>
        <div className="progreso-bloque">
          <div className="progreso-numero">
            8 <span>de 32 pasos</span>
          </div>
          <div className="progreso-seguimiento">
            <span />
          </div>
          <small>Ruta metodológica completada</small>
        </div>
      </section>
      {metodologiaAbierta && (
        <section className="metodologia-configuracion">
          <div className="seccion-titulo">
            <div>
              <span className="sobretitulo azul">
                CONFIGURACIÓN DE DEMOSTRACIÓN
              </span>
              <h2>Recorrido metodológico del proyecto</h2>
              <p>
                Versión demo-v3 · 7 pasos activos de un catálogo disponible de
                32
              </p>
            </div>
            <Boton
              variante="secundario"
              onClick={() => establecerMetodologiaAbierta(false)}
            >
              Cerrar
            </Boton>
          </div>
          <div className="metodologia-advertencia">
            <Icono nombre="comentario" tamano={16} />
            Cambiar el orden puede afectar dependencias y versiones ya enviadas.
            En producción esta acción requerirá permisos y una confirmación.
          </div>
          <div className="metodologia-pasos">
            {[
              ["P08", "Bases teóricas", "Depende de P04 · Activo"],
              ["P12", "Hipótesis y categorías", "Depende de P08 · Activo"],
              ["P18", "Diseño metodológico", "Depende de P12 · Activo"],
              ["P26", "Definición pendiente con profesor", "Sin decisión"],
              ["P27", "Definición pendiente con profesor", "Sin decisión"],
            ].map(([code, name, dependency]) => (
              <div key={code}>
                <span className="paso-control">⋮⋮</span>
                <b>{code}</b>
                <span>{name}</span>
                <small>{dependency}</small>
                <button>Editar prompt</button>
              </div>
            ))}
          </div>
          <p className="permiso-nota">
            Vista de tesista: puede proponer ajustes. La edición definitiva
            queda sujeta a los permisos configurados en el backend.
          </p>
        </section>
      )}
      <div className="panel-cuadricula">
        <section className="seccion-tarjeta capitulos-tarjeta">
          <div className="seccion-titulo">
            <div>
              <h2>Avance por capítulos</h2>
              <p>Estado actual de la estructura de tu tesis</p>
            </div>
            <button className="texto-enlace">
              Ver metodología <Icono nombre="flecha" tamano={14} />
            </button>
          </div>
          <div className="capitulo-lista">
            {capitulos.map(([n, title, status]) => (
              <button
                className="capitulo-fila"
                key={n}
                onClick={status === "En progreso" ? alAbrirEditor : undefined}
              >
                <span className="capitulo-numero">{n}</span>
                <div>
                  <strong>{title}</strong>
                  <small>
                    {n === "2"
                      ? "Paso actual: Bases teóricas"
                      : n === "1"
                        ? "6 pasos completados"
                        : "—"}
                  </small>
                </div>
                <InsigniaEstado>{status}</InsigniaEstado>
                <Icono nombre="flecha" tamano={15} />
              </button>
            ))}
          </div>
        </section>
        <aside className="panel-lateral">
          <section className="siguiente-paso">
            <div className="paso-icono">
              <Icono nombre="destello" />
            </div>
            <span className="sobretitulo azul">PRÓXIMO PASO RECOMENDADO</span>
            <h3>Construye las bases teóricas</h3>
            <p>
              Define los conceptos centrales y compáralos usando las fuentes
              verificadas de tu biblioteca.
            </p>
            <div className="paso-meta">
              <span>Paso 9 de 32</span>
              <span>Capítulo 2</span>
            </div>
            <Boton onClick={alAbrirEditor}>Comenzar paso</Boton>
          </section>
          <section className="metodologia-tarjeta">
            <span className="sobretitulo azul">RECORRIDO VIGENTE · DEMO</span>
            <h3>7 pasos seleccionados del catálogo de 32</h3>
            <p>
              El orden y las dependencias pertenecen al proyecto. P26 y P27
              quedan señalados para definición conjunta con el profesor.
            </p>
            <button
              className="texto-enlace"
              onClick={() => establecerMetodologiaAbierta(true)}
            >
              Revisar recorrido y prompts <Icono nombre="flecha" tamano={14} />
            </button>
          </section>
          <section className="rapido-acceso">
            <h3>Accesos rápidos</h3>
            <button>
              <Icono nombre="biblioteca" />
              <span>
                <b>Fuentes</b>
                <small>12 documentos de ejemplo · demo</small>
              </span>
              <Icono nombre="flecha" />
            </button>
            <button>
              <Icono nombre="comentario" />
              <span>
                <b>Observaciones</b>
                <small>3 pendientes de atender</small>
              </span>
              <span className="cantidad-insignia">3</span>
            </button>
          </section>
        </aside>
      </div>
    </main>
  )
}

const fuentes = [
  [
    "Documento académico de ejemplo A.pdf",
    "Texto completo disponible",
    "Contenido demo",
    true,
  ],
  [
    "Documento académico de ejemplo B.pdf",
    "Texto completo disponible",
    "Contenido demo",
    true,
  ],
  [
    "Competencias digitales docentes.pdf",
    "Pendiente de revisión",
    "16 págs.",
    false,
  ],
  ["Informe regional de educación 2023", "Solo metadatos", "Referencia", false],
]

function FilaFuente({
  fuente,
  compacta = false,
}: {
  fuente: (string | boolean)[]
  compacta?: boolean
}) {
  const [nombre, estadoCodigo, detalleLocal, marcado] = fuente
  return (
    <label className={`fuente-fila ${compacta ? "compact" : ""}`}>
      <input type="checkbox" defaultChecked={Boolean(marcado)} />
      <span className="pdf-icono">PDF</span>
      <span className="fuente-copia">
        <b>{String(nombre)}</b>
        <small>{String(detalleLocal)}</small>
        <InsigniaEstado punto={false}>{String(estadoCodigo)}</InsigniaEstado>
      </span>
      <button className="fila-mas">
        <Icono nombre="mas" tamano={17} />
      </button>
    </label>
  )
}

function MensajeAsistente() {
  return (
    <div className="asistente-mensaje">
      <div className="mensaje-autor">
        <div className="asistente-avatar">
          <Icono nombre="destello" tamano={15} />
        </div>
        <b>Asistente metodológico</b>
      </div>
      <span className="demostracion-respuesta-etiqueta">
        INTERACCIÓN DE DEMOSTRACIÓN
      </span>
      <p>
        El servicio de respuesta automática todavía no está conectado. Cuando
        exista un contrato validado, aquí aparecerán propuestas separadas de la
        evidencia localizada.
      </p>
      <blockquote>
        No hay un pasaje, autor ni página verificados para esta afirmación.
      </blockquote>
      <small className="ia-nota">
        Ningún cambio se insertará en el documento sin una decisión explícita
        del usuario.
      </small>
      <div className="mensaje-acciones">
        <Boton variante="secundario" deshabilitado>
          Esperando servicio
        </Boton>
      </div>
    </div>
  )
}

function ComentarioAsesor({ resuelto = false }: { resuelto?: boolean }) {
  return (
    <article className={`asesor-comentario ${resuelto ? "resuelto" : ""}`}>
      <div className="comentario-encabezado">
        <div className="avatar asesor-avatar">RS</div>
        <div>
          <b>Dr. Roberto Salas</b>
          <span>{resuelto ? "Atendida · 14 may." : "Hoy, 09:42"}</span>
        </div>
        <InsigniaEstado punto={false}>
          {resuelto ? "Aprobado" : "Pendiente"}
        </InsigniaEstado>
      </div>
      <p>
        {resuelto
          ? "Bien resuelta la delimitación. Mantén este criterio en el resto del capítulo."
          : "Precisa qué entiendes por “uso planificado” y vincúlalo con la dimensión de autonomía definida en el marco teórico."}
      </p>
      {!resuelto && (
        <>
          <div className="anclado-cita">
            “...el uso planificado de plataformas digitales...”
          </div>
          <textarea placeholder="Responder al asesor..." />
          <div className="comentario-acciones">
            <Boton variante="secundario">Responder</Boton>
            <button className="texto-enlace">Marcar como atendida</button>
          </div>
        </>
      )}
    </article>
  )
}

function CambioRegistrado({
  alAceptar,
  alDescartar,
}: {
  alAceptar: () => void
  alDescartar: () => void
}) {
  return (
    <div className="seguimiento-cambio">
      <div className="cambio-etiqueta">
        <Icono nombre="destello" tamano={14} /> Sugerencia de redacción
      </div>
      <p>
        <span className="eliminado">
          Las plataformas digitales son muy importantes para todos los
          estudiantes hoy.
        </span>{" "}
        <span className="insertado">
          Las plataformas digitales constituyen un entorno relevante para la
          organización y el desarrollo autónomo del aprendizaje universitario.
        </span>
      </p>
      <div className="cambio-acciones">
        <Boton onClick={alAceptar}>Aceptar</Boton>
        <Boton variante="secundario" onClick={alDescartar}>
          Descartar
        </Boton>
      </div>
    </div>
  )
}

function EditorDemostracion({ alAbrirCita }: { alAbrirCita: () => void }) {
  const [pestanaIzquierda, establecerPestanaIzquierda] =
    useState<"estructura" | "fuentes">("estructura")
  const [pestanaDerecha, establecerPestanaDerecha] =
    useState<"fuentes" | "asistente" | "comentarios">("fuentes")
  const [mostrarCambio, establecerMostrarCambio] = useState(true)
  const [izquierdaAbierta, establecerIzquierdaAbierta] = useState(true)
  const [derechaAbierta, establecerDerechaAbierta] = useState(true)
  const [modoDocumentoLocal, establecerModoDocumento] =
    useState<"borrador" | "enviado" | "instantanea">("borrador")
  return (
    <main className="editor-pagina">
      <div className="editor-barra-titulo">
        <div>
          <b>Capítulo 2. Marco teórico</b>
          <span>Versión de demostración</span>
          <div className="documento-modos">
            <button
              className={modoDocumentoLocal === "borrador" ? "activo" : ""}
              onClick={() => establecerModoDocumento("borrador")}
            >
              Borrador editable
            </button>
            <button
              className={modoDocumentoLocal === "enviado" ? "activo" : ""}
              onClick={() => establecerModoDocumento("enviado")}
            >
              Enviada al asesor
            </button>
            <button
              className={modoDocumentoLocal === "instantanea" ? "activo" : ""}
              onClick={() => establecerModoDocumento("instantanea")}
            >
              Snapshot
            </button>
          </div>
        </div>
        <div className="documento-estado">
          <span className="guardar-punto" />
          Guardado local · demo
        </div>
      </div>
      <div className="editor-barra-herramientas">
        <div
          className="editor-toolbar-group editor-toolbar-group-navigation"
          role="group"
          aria-label="Navegación"
        >
          <button
            className="barra-herramientas-etiqueta"
            onClick={() => establecerIzquierdaAbierta(!izquierdaAbierta)}
            aria-label="Plegar panel izquierdo"
            title={
              izquierdaAbierta ? "Ocultar navegación" : "Mostrar navegación"
            }
          >
            <Icono nombre="biblioteca" tamano={16} />
            Estructura
          </button>
        </div>
        <div
          className="editor-toolbar-group editor-toolbar-group-block"
          role="group"
          aria-label="Estilo de bloque"
        >
          <select aria-label="Estilo de bloque" defaultValue="Normal">
            <option>Normal</option>
            <option>Título 1</option>
            <option>Título 2</option>
          </select>
        </div>
        <div
          className="editor-toolbar-group editor-toolbar-group-text"
          role="group"
          aria-label="Formato del texto"
        >
          <button aria-label="Negrita" title="Negrita">
            <b>B</b>
          </button>
          <button aria-label="Cursiva" title="Cursiva">
            <i>I</i>
          </button>
          <button aria-label="Lista con viñetas" title="Lista con viñetas">
            ≡
          </button>
          <button aria-label="Lista numerada" title="Lista numerada">
            1.
          </button>
        </div>
        <div
          className="editor-toolbar-group editor-toolbar-group-communication"
          role="group"
          aria-label="Citas y comentarios"
        >
          <button
            type="button"
            className="barra-herramientas-etiqueta"
            onClick={alAbrirCita}
          >
            <Icono nombre="libro" tamano={16} /> Insertar cita
          </button>
          <button
            type="button"
            className="barra-herramientas-etiqueta"
            aria-label="Comentar"
            title="Comentar"
          >
            <Icono nombre="comentario" tamano={16} /> Comentar
          </button>
        </div>
        <div
          className="editor-toolbar-group editor-toolbar-group-panel"
          role="group"
          aria-label="Panel de asistencia"
        >
          <button
            className="barra-herramientas-etiqueta panel-alternar-derecha"
            onClick={() => establecerDerechaAbierta(!derechaAbierta)}
            aria-label="Plegar panel derecho"
            title={derechaAbierta ? "Ocultar asistencia" : "Mostrar asistencia"}
          >
            <Icono nombre="destello" tamano={16} />
            {derechaAbierta ? "Ocultar asistencia" : "Mostrar asistencia"}
          </button>
        </div>
      </div>
      <div
        className={`editor-espacio-trabajo ${
          !izquierdaAbierta ? "izquierda-contraida" : ""
        } ${!derechaAbierta ? "derecha-contraida" : ""}`}
      >
        {izquierdaAbierta && (
          <aside className="editor-izquierda">
            <div className="panel-pestanas">
              <button
                className={pestanaIzquierda === "estructura" ? "activo" : ""}
                onClick={() => establecerPestanaIzquierda("estructura")}
              >
                Estructura
              </button>
              <button
                className={pestanaIzquierda === "fuentes" ? "activo" : ""}
                onClick={() => establecerPestanaIzquierda("fuentes")}
              >
                Fuentes <span>4</span>
              </button>
            </div>
            {pestanaIzquierda === "estructura" ? (
              <div className="esquema-arbol">
                <div className="esquema-progreso">
                  <span>8 de 32 pasos</span>
                  <div>
                    <i />
                  </div>
                </div>
                <button className="esquema-capitulo hecho">
                  <Icono nombre="flecha" tamano={13} />
                  <span>
                    <b>1. Planteamiento del problema</b>
                    <small>6 de 6 pasos</small>
                  </span>
                </button>
                <button className="esquema-capitulo activo">
                  <Icono nombre="flecha" tamano={13} />
                  <span>
                    <b>2. Marco teórico</b>
                    <small>2 de 7 pasos</small>
                  </span>
                </button>
                <div className="esquema-pasos">
                  <button className="hecho">
                    <span>✓</span>2.1 Antecedentes
                  </button>
                  <button className="actual">
                    <span>2</span>2.2 Bases teóricas
                  </button>
                  <button>
                    <span>3</span>2.3 Definición de términos
                  </button>
                  <button>
                    <span>4</span>2.4 Hipótesis
                  </button>
                </div>
                {[
                  "3. Marco metodológico",
                  "4. Resultados",
                  "5. Discusión",
                  "6. Conclusiones",
                  "7. Referencias y anexos",
                ].map((titulo) => (
                  <button className="esquema-capitulo" key={titulo}>
                    <Icono nombre="flecha" tamano={13} />
                    <span>
                      <b>{titulo}</b>
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="fuentes-panel">
                <p>Activa las fuentes que puede consultar el asistente.</p>
                {fuentes.map((fuente, i) => (
                  <FilaFuente key={i} fuente={fuente} compacta />
                ))}
                <Boton variante="secundario" icono="agregar">
                  Añadir fuente
                </Boton>
              </div>
            )}
          </aside>
        )}
        <section className="documento-area">
          <div className="pagina-regla">
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>
          <article
            className={`hoja ${
              modoDocumentoLocal !== "borrador" ? "solo-lectura" : ""
            }`}
            contentEditable={modoDocumentoLocal === "borrador"}
            suppressContentEditableWarning
          >
            {modoDocumentoLocal !== "borrador" && (
              <div className="franja-solo-lectura">
                {modoDocumentoLocal === "enviado"
                  ? "Versión enviada: solo lectura"
                  : "Instantánea histórica: solo lectura"}
              </div>
            )}
            <span className="pagina-numero">24</span>
            <p className="hoja-sobretitulo">CAPÍTULO II</p>
            <h1>Marco teórico</h1>
            <h2>2.2 Bases teóricas</h2>
            <h3>2.2.1 Plataformas digitales y aprendizaje autónomo</h3>
            <p>
              La incorporación de plataformas digitales en la educación superior
              ha modificado las formas en que los estudiantes organizan, acceden
              y desarrollan sus actividades académicas. Estas herramientas no
              solo facilitan la disponibilidad de contenidos, sino que también
              configuran nuevos espacios para la interacción y el seguimiento
              del aprendizaje.
            </p>
            {mostrarCambio ? (
              <CambioRegistrado
                alAceptar={() => establecerMostrarCambio(false)}
                alDescartar={() => establecerMostrarCambio(false)}
              />
            ) : (
              <p>
                Las plataformas digitales constituyen un entorno relevante para
                la organización y el desarrollo autónomo del aprendizaje
                universitario.
              </p>
            )}
            <p>
              Desde una perspectiva pedagógica, la autonomía se comprende como
              la capacidad del estudiante para establecer metas, seleccionar
              estrategias y evaluar sus propios resultados. En este proceso, la
              mediación tecnológica puede ampliar las oportunidades de
              autorregulación siempre que exista una intención formativa clara{" "}
              <span className="en-linea-cita">
                [Referencia IEEE pendiente de revisión]
              </span>
              .
            </p>
            <div className="seleccionado-texto">
              El uso planificado de plataformas digitales contribuye a
              fortalecer hábitos de estudio sostenidos.
              <div className="seleccion-menu">
                <button>
                  <Icono nombre="destello" tamano={14} />
                  Mejorar redacción
                </button>
                <button>Sintetizar</button>
                <button>Buscar respaldo</button>
                <button onClick={alAbrirCita}>Insertar cita</button>
              </div>
            </div>
            <p>
              Por tanto, su valor no depende únicamente de la disponibilidad
              técnica, sino de las prácticas académicas que orientan su uso.
            </p>
          </article>
        </section>
        {derechaAbierta && (
          <aside className="editor-derecha">
            <div className="panel-pestanas derecha-pestanas">
              <button
                className={pestanaDerecha === "fuentes" ? "activo" : ""}
                onClick={() => establecerPestanaDerecha("fuentes")}
              >
                Consultar fuentes
              </button>
              <button
                className={pestanaDerecha === "asistente" ? "activo" : ""}
                onClick={() => establecerPestanaDerecha("asistente")}
              >
                Propuestas
              </button>
              <button
                className={pestanaDerecha === "comentarios" ? "activo" : ""}
                onClick={() => establecerPestanaDerecha("comentarios")}
              >
                Observaciones <span>3</span>
              </button>
            </div>
            {pestanaDerecha === "fuentes" ? (
              <div className="fuente-consulta">
                <div className="contexto-franja">
                  <Icono nombre="biblioteca" tamano={15} />
                  <span>
                    <b>2 documentos seleccionados · demo</b>
                    <small>Sin servicio de consulta conectado</small>
                  </span>
                </div>
                <div className="consulta-vacio">
                  <div className="paso-icono">
                    <Icono nombre="buscar" />
                  </div>
                  <h3>Busca respaldo para una afirmación</h3>
                  <p>
                    Selecciona texto en la hoja para localizar evidencia en los
                    documentos activos. Primero se mostrará la fuente
                    localizada, luego la propuesta del agente y finalmente tu
                    decisión.
                  </p>
                  <div className="evidencia-etapas">
                    <span>1 · Fuente localizada</span>
                    <span>2 · Propuesta del agente</span>
                    <span>3 · Decisión del usuario</span>
                  </div>
                  <Boton variante="secundario" deshabilitado>
                    Consulta no conectada
                  </Boton>
                </div>
                <div className="chat-entrada">
                  <textarea
                    disabled
                    placeholder="Conecta el servicio para preguntar sobre las fuentes..."
                  />
                  <div>
                    <span>Demostración · sin respuesta automática</span>
                  </div>
                </div>
              </div>
            ) : pestanaDerecha === "asistente" ? (
              <>
                <div className="contexto-franja">
                  <Icono nombre="biblioteca" tamano={15} />
                  <span>
                    <b>Agente opcional · no conectado</b>
                    <small>Las propuestas requieren confirmación</small>
                  </span>
                  <button>Gestionar</button>
                </div>
                <div className="chat-cuerpo">
                  <div className="usuario-mensaje">
                    ¿Cómo puedo sustentar mejor la relación entre plataformas
                    digitales y autonomía?
                  </div>
                  <MensajeAsistente />
                </div>
                <div className="chat-entrada">
                  <textarea placeholder="Pregunta sobre tu capítulo o fuentes..." />
                  <div>
                    <span>Solo fuentes activas</span>
                    <button aria-label="Enviar">
                      <Icono nombre="flecha" tamano={17} />
                    </button>
                  </div>
                </div>
              </>
            ) : (
              <>
                <div className="comentarios-resumen">
                  <b>3 observaciones abiertas</b>
                  <span>Capítulo 2 · Versión 12</span>
                </div>
                <div className="comentarios-lista">
                  <ComentarioAsesor />
                  <ComentarioAsesor resuelto />
                </div>
              </>
            )}
          </aside>
        )}
      </div>
    </main>
  )
}

const filasBiblioteca = [
  [
    "Documento académico de ejemplo A",
    "Autoría no conectada",
    "—",
    "Carga local de demostración",
    "Nacional",
    "Texto completo disponible (demo)",
  ],
  [
    "Documento académico de ejemplo B",
    "Autoría no conectada",
    "—",
    "Carga local de demostración",
    "Local",
    "Texto completo disponible (demo)",
  ],
  [
    "Resultado pendiente de revisar",
    "Metadatos de ejemplo",
    "—",
    "Importación asistida",
    "Nacional",
    "Pendiente de revisión (demo)",
  ],
  [
    "Resultado con metadatos únicamente",
    "Metadatos de ejemplo",
    "—",
    "Catálogo de demostración",
    "Internacional",
    "Solo metadatos (demo)",
  ],
]

function BibliotecaDemostracion() {
  const [seleccionado, establecerSeleccionado] = useState(0)
  return (
    <main className="pagina biblioteca-pagina">
      <div className="demostracion-aviso">
        <Icono nombre="destello" tamano={16} />
        <span>
          <b>Biblioteca de demostración.</b> Los documentos, autores, pasajes y
          estados de esta vista son ejemplos visuales. No representan resultados
          recuperados de Scopus, Web of Science o Zotero.
        </span>
      </div>
      <div className="pagina-titulo">
        <div>
          <h1>Biblioteca científica</h1>
          <p>Busca, verifica y organiza las fuentes de tu investigación.</p>
        </div>
        <div className="titulo-acciones">
          <Boton variante="secundario">Conectar Zotero</Boton>
          <Boton icono="subir">Subir PDF</Boton>
        </div>
      </div>
      <div className="busqueda-caja">
        <Icono nombre="buscar" />
        <input placeholder="Buscar por título, autor, institución o palabra clave" />
        <Boton>Buscar</Boton>
      </div>
      <div className="filtro-barra">
        <span>Filtrar por</span>
        {["Autor", "Año", "Institución", "Ámbito", "Nivel de verificación"].map(
          (x) => (
            <button key={x}>
              {x}
              <span>⌄</span>
            </button>
          ),
        )}
        <button className="texto-enlace">Limpiar filtros</button>
      </div>
      <div className="biblioteca-diseno">
        <section className="resultados-panel">
          <div className="resultados-encabezado">
            <div>
              <h2>Resultados de búsqueda</h2>
              <p>4 fuentes encontradas · sin referencias generadas</p>
            </div>
            <select>
              <option>Más relevantes</option>
              <option>Más recientes</option>
            </select>
          </div>
          <div className="fuente-tabla">
            <div className="tabla-encabezado">
              <span>Título y autoría</span>
              <span>Año</span>
              <span>Procedencia</span>
              <span>Verificación</span>
            </div>
            {filasBiblioteca.map((fila, i) => (
              <button
                className={`tabla-fila ${
                  seleccionado === i ? "seleccionado" : ""
                }`}
                key={fila[0]}
                onClick={() => establecerSeleccionado(i)}
              >
                <div>
                  <b>{fila[0]}</b>
                  <small>{fila[1]}</small>
                </div>
                <span>{fila[2]}</span>
                <div>
                  <b>{fila[3]}</b>
                  <small>{fila[4]}</small>
                </div>
                <InsigniaEstado>{fila[5]}</InsigniaEstado>
              </button>
            ))}
          </div>
        </section>
        <aside className="vista-previa-panel">
          <div className="vista-previa-encabezado">
            <div>
              <span className="pdf-icono">PDF</span>
              <div>
                <b>Vista previa</b>
                <small>
                  Documento de demostración · ubicación no disponible
                </small>
              </div>
            </div>
            <button className="icono-boton">
              <Icono nombre="mas" />
            </button>
          </div>
          <div className="pdf-vista-previa">
            <div className="falso-pdf">
              <b>Vista de documento pendiente de conexión</b>
              <span />
              <span />
              <span className="breve" />
              <p>
                No hay texto extraído ni pasajes verificables en la
                demostración.
              </p>
              <span />
              <span className="breve" />
              <small>47</small>
            </div>
          </div>
          <div className="fragmento">
            <span className="sobretitulo">EVIDENCIA</span>
            <p>
              La ubicación y el pasaje aparecerán aquí únicamente después de
              procesar un documento real.
            </p>
            <span>Sin página física verificada</span>
          </div>
          <Boton variante="secundario" icono="agregar">
            Añadir al proyecto
          </Boton>
        </aside>
      </div>
    </main>
  )
}

const estudiantes = [
  [
    "AM",
    "Andrea Morales",
    "Cap. 4 · Resultados",
    "18 de 32 pasos",
    "Hoy, 08:20",
    "En revisión",
  ],
  [
    "JP",
    "Javier Paredes",
    "Cap. 3 · Metodología",
    "14 de 32 pasos",
    "Ayer, 16:45",
    "Con observaciones",
  ],
  [
    "LC",
    "Lucía Campos",
    "Cap. 2 · Marco teórico",
    "8 de 32 pasos",
    "Ayer, 11:30",
    "En progreso",
  ],
  [
    "CV",
    "Camila Vega",
    "Cap. 5 · Discusión",
    "24 de 32 pasos",
    "12 may.",
    "En revisión",
  ],
  [
    "DR",
    "Diego Ríos",
    "Cap. 1 · Problema",
    "5 de 32 pasos",
    "10 may.",
    "Aprobado",
  ],
]

function PanelAsesorDemostracion({
  alAbrirRevision,
}: {
  alAbrirRevision: () => void
}) {
  return (
    <main className="pagina asesor-pagina">
      <div className="pagina-titulo">
        <div>
          <span className="sobretitulo azul">ESPACIO DEL ASESOR</span>
          <h1>Supervisión de tesistas</h1>
          <p>Seguimiento académico y revisiones pendientes.</p>
        </div>
        <div className="fecha-etiqueta">Periodo 2025-I</div>
      </div>
      <div className="asesor-resumen">
        <div>
          <span>TESISTAS ASIGNADOS</span>
          <strong>5</strong>
          <small>Todos con actividad reciente</small>
        </div>
        <div>
          <span>CAPÍTULOS POR REVISAR</span>
          <strong>2</strong>
          <small>Andrea y Camila</small>
        </div>
        <div>
          <span>OBSERVACIONES ABIERTAS</span>
          <strong>7</strong>
          <small>En 3 documentos</small>
        </div>
      </div>
      <section className="asesor-contenido">
        <div className="asesor-principal">
          <div className="seccion-titulo">
            <div>
              <h2>Tesistas asignados</h2>
              <p>Progreso metodológico y actividad reciente</p>
            </div>
            <div className="simple-filtros">
              <button className="activo">Todos</button>
              <button>En revisión</button>
              <button>Con observaciones</button>
            </div>
          </div>
          <div className="tesista-tabla">
            <div className="tesista-tabla-encabezado">
              <span>Tesista</span>
              <span>Avance actual</span>
              <span>Pasos</span>
              <span>Última actividad</span>
              <span>Estado</span>
            </div>
            {estudiantes.map((s, i) => (
              <button
                className="tesista-fila"
                key={s[1]}
                onClick={i === 0 ? alAbrirRevision : undefined}
              >
                <div>
                  <span className="avatar pequeno">{s[0]}</span>
                  <b>{s[1]}</b>
                </div>
                <span>{s[2]}</span>
                <span>{s[3]}</span>
                <span>{s[4]}</span>
                <InsigniaEstado>{s[5]}</InsigniaEstado>
                <Icono nombre="flecha" tamano={15} />
              </button>
            ))}
          </div>
        </div>
        <aside className="revision-bandeja">
          <div className="seccion-titulo">
            <div>
              <h2>Pendientes</h2>
              <p>Por orden de envío</p>
            </div>
            <span className="cantidad-insignia">2</span>
          </div>
          <button onClick={alAbrirRevision}>
            <div>
              <span className="avatar pequeno">AM</span>
              <span>
                <b>Andrea Morales</b>
                <small>Capítulo 4 · Resultados</small>
              </span>
            </div>
            <p>Enviado hoy a las 08:20</p>
            <InsigniaEstado>En revisión</InsigniaEstado>
          </button>
          <button>
            <div>
              <span className="avatar pequeno">CV</span>
              <span>
                <b>Camila Vega</b>
                <small>Capítulo 5 · Discusión</small>
              </span>
            </div>
            <p>Enviado ayer a las 14:10</p>
            <InsigniaEstado>En revisión</InsigniaEstado>
          </button>
          <p className="bandeja-nota">
            Las revisiones se muestran según la fecha de envío. No se calculan
            métricas de desempeño.
          </p>
        </aside>
      </section>
    </main>
  )
}

function RevisionDemostracion() {
  const [mostrarBloque, establecerMostrarBloque] = useState(false)
  const [versionAbiertaLocal, establecerVersionAbierta] = useState(true)
  return (
    <main className="revision-pagina">
      <div className="revision-demostracion-franja">
        MODO DEMOSTRACIÓN · documento, versiones y observaciones de ejemplo
      </div>
      <div className="revision-encabezado">
        <div>
          <button className="volver-boton">
            <span>‹</span> Volver a pendientes
          </button>
          <div>
            <h1>Capítulo 4. Resultados</h1>
            <p>Andrea Morales · Enviado hoy, 08:20 · Versión 7</p>
          </div>
        </div>
        <div>
          <Boton variante="secundario">Solicitar cambios</Boton>
          <div className="aprobacion-contenedor">
            <Boton deshabilitado onClick={() => establecerMostrarBloque(true)}>
              Aprobar capítulo
            </Boton>
            {mostrarBloque && (
              <div className="aprobacion-consejo">
                <b>No es posible aprobar todavía</b>
                <p>
                  Resuelve o cierra las 2 observaciones abiertas antes de
                  aprobar.
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
      <div className="revision-barra-herramientas">
        <button className="barra-herramientas-etiqueta">
          <Icono nombre="comentario" tamano={16} /> Nueva observación
        </button>
        <span className="barra-herramientas-separador" />
        <button onClick={() => establecerVersionAbierta(!versionAbiertaLocal)}>
          <Icono nombre="documento" tamano={16} /> Historial de versiones
        </button>
        <span className="abierto-comentarios">
          <span />2 observaciones abiertas
        </span>
      </div>
      <div className="revision-espacio-trabajo">
        {versionAbiertaLocal && (
          <aside className="version-panel">
            <div className="panel-titulo">
              <b>Historial de versiones</b>
              <button onClick={() => establecerVersionAbierta(false)}>
                <Icono nombre="cerrar" tamano={16} />
              </button>
            </div>
            {[
              ["Versión 7", "Actual · Hoy, 08:20"],
              ["Versión 6", "12 may., 17:34"],
              ["Versión 5", "8 may., 10:12"],
              ["Versión 4", "2 may., 15:48"],
            ].map((v, i) => (
              <button className={i === 0 ? "activo" : ""} key={v[0]}>
                <span>{v[0]}</span>
                <small>{v[1]}</small>
              </button>
            ))}
          </aside>
        )}
        <section className="revision-documento-area">
          <article className="hoja revision-hoja">
            <span className="pagina-numero">52</span>
            <p className="hoja-sobretitulo">CAPÍTULO IV</p>
            <h1>Resultados</h1>
            <h2>4.1 Presentación de resultados</h2>
            <p>
              En este capítulo se presentan los hallazgos obtenidos a partir de
              la aplicación de los instrumentos de investigación. Los resultados
              se organizan según las dimensiones establecidas para cada variable
              de estudio.
            </p>
            <h3>4.1.1 Uso de plataformas digitales</h3>
            <p>
              Los participantes señalaron que emplean plataformas digitales
              principalmente para acceder a materiales académicos, coordinar
              trabajos colaborativos y registrar sus actividades pendientes.
            </p>
            <div className="revision-seleccion">
              La mayoría de los estudiantes utiliza estas herramientas de forma
              frecuente y considera que contribuyen positivamente a su
              desempeño.
              <button>
                <Icono nombre="comentario" tamano={14} /> Crear observación
              </button>
            </div>
            <p>
              Sin embargo, se identificaron diferencias en las estrategias de
              organización y seguimiento utilizadas por los participantes.
            </p>
          </article>
        </section>
        <aside className="margen-comentarios">
          <div className="comentarios-resumen">
            <b>Comentarios marginales</b>
            <span>2 abiertos</span>
          </div>
          <div className="margen-separador" />
          <ComentarioAsesor />
          <article className="asesor-comentario">
            <div className="comentario-encabezado">
              <div className="avatar asesor-avatar">RS</div>
              <div>
                <b>Dr. Roberto Salas</b>
                <span>Hoy, 10:15</span>
              </div>
              <InsigniaEstado punto={false}>Pendiente</InsigniaEstado>
            </div>
            <p>
              Evita afirmar “la mayoría” sin remitir al resultado específico.
              Indica la tabla o evidencia correspondiente.
            </p>
            <div className="anclado-cita">
              “La mayoría de los estudiantes...”
            </div>
          </article>
        </aside>
      </div>
    </main>
  )
}

function ModalDemostracion({
  tipo,
  alCerrar,
}: {
  tipo: "cita" | "exportacion"
  alCerrar: () => void
}) {
  const citaLocal = tipo === "cita"
  return (
    <div className="modal-fondo" onMouseDown={alCerrar}>
      <div className="modal" onMouseDown={(evento) => evento.stopPropagation()}>
        <div className="modal-encabezado">
          <div>
            <span className="modal-icono">
              <Icono nombre={citaLocal ? "libro" : "descargar"} />
            </span>
            <div>
              <h2>{citaLocal ? "Insertar cita" : "Exportar documento"}</h2>
              <p>
                {citaLocal
                  ? "Busca una fuente activa y selecciona el fragmento."
                  : "Elige el formato y el contenido que deseas incluir."}
              </p>
            </div>
          </div>
          <button className="icono-boton" onClick={alCerrar}>
            <Icono nombre="cerrar" />
          </button>
        </div>
        {citaLocal ? (
          <>
            <div className="modal-busqueda">
              <Icono nombre="buscar" />
              <input placeholder="Buscar en fuentes activas..." />
            </div>
            <div className="cita-fuente">
              <div>
                <span className="pdf-icono">PDF</span>
                <span>
                  <b>Referencia pendiente de localizar</b>
                  <small>Sin autor, año o página verificados</small>
                </span>
                <InsigniaEstado punto={false}>Demostración</InsigniaEstado>
              </div>
              <blockquote>
                No hay un pasaje localizado. Conecta una fuente real antes de
                insertar la cita.
              </blockquote>
              <label>
                Formato de cita
                <select>
                  <option>APA 7.ª edición</option>
                  <option>Vancouver</option>
                </select>
              </label>
            </div>
          </>
        ) : (
          <div className="exportacion-opciones">
            <label className="opcion seleccionado">
              <input type="radio" name="format" defaultChecked />
              <span className="archivo-formato">W</span>
              <span>
                <b>Documento de Word (.docx)</b>
                <small>Conserva títulos, citas y comentarios.</small>
              </span>
            </label>
            <label className="opcion">
              <input type="radio" name="format" />
              <span className="archivo-formato pdf">P</span>
              <span>
                <b>Documento PDF</b>
                <small>Versión lista para lectura.</small>
              </span>
            </label>
            <label className="comprobar-opcion">
              <input type="checkbox" defaultChecked />
              Incluir comentarios del asesor
            </label>
            <label className="comprobar-opcion">
              <input type="checkbox" />
              Incluir control de cambios
            </label>
          </div>
        )}
        <div className="modal-acciones">
          <Boton variante="secundario" onClick={alCerrar}>
            Cancelar
          </Boton>
          <Boton onClick={alCerrar} deshabilitado={citaLocal}>
            {citaLocal ? "Insertar cita" : "Exportar DOCX"}
          </Boton>
        </div>
      </div>
    </div>
  )
}

function PantallaIngresoDemostracion({
  alIngresar,
  alSalirDemostracion,
}: {
  alIngresar: (rol: "tesista" | "asesor") => void
  alSalirDemostracion: () => void
}) {
  const [rolLocal, establecerRol] = useState<"tesista" | "asesor">("tesista")
  return (
    <main className="inicio-sesion-pantalla">
      <section className="inicio-sesion-marca-panel">
        <div className="inicio-sesion-marca">
          <div className="marca-marca">
            <Icono nombre="libro" tamano={24} />
          </div>
          <div>
            <b>TesisMCP</b>
            <span>Escritura e investigación académica</span>
          </div>
        </div>
        <div className="inicio-sesion-promesa">
          <span className="sobretitulo">TU TESIS, EN UN SOLO ESPACIO</span>
          <h1>Investiga, escribe y revisa con trazabilidad.</h1>
          <p>
            Un espacio de trabajo documental para estudiantes, asesores y
            fuentes académicas, preparado para conectarse con Django.
          </p>
        </div>
        <div className="inicio-sesion-funcion-lista">
          <span>
            <Icono nombre="documento" /> Editor académico con versiones
          </span>
          <span>
            <Icono nombre="biblioteca" /> Evidencia y referencias revisables
          </span>
          <span>
            <Icono nombre="comentario" /> Observaciones ancladas al texto
          </span>
        </div>
      </section>
      <section className="inicio-sesion-formulario-panel">
        <div className="demostracion-aviso inicio-sesion-demostracion">
          <Icono nombre="destello" tamano={16} />
          <span>
            <b>Modo demostración.</b> No se validan credenciales ni se consulta
            el backend.
          </span>
        </div>
        <div className="inicio-sesion-tarjeta">
          <span className="sobretitulo azul">ACCESO AL ESPACIO ACADÉMICO</span>
          <h2>Continuar con TesisMCP</h2>
          <p>
            Selecciona una vista de demostración. El inicio de sesión real se
            conectará únicamente después de validar el contrato de sesión.
          </p>
          <div className="rol-selector">
            <button
              className={rolLocal === "tesista" ? "activo" : ""}
              onClick={() => establecerRol("tesista")}
            >
              <Icono nombre="editar" />
              <span>
                <b>Tesista</b>
                <small>Escribir y organizar fuentes</small>
              </span>
            </button>
            <button
              className={rolLocal === "asesor" ? "activo" : ""}
              onClick={() => establecerRol("asesor")}
            >
              <Icono nombre="personas" />
              <span>
                <b>Asesor</b>
                <small>Leer, comentar y decidir</small>
              </span>
            </button>
          </div>
          <label className="inicio-sesion-campo">
            Proyecto de demostración
            <select defaultValue="demo-project">
              <option value="demo-project">
                Adopción de plataformas digitales
              </option>
            </select>
          </label>
          <Boton onClick={() => alIngresar(rolLocal)}>
            Entrar a la demostración como{" "}
            {rolLocal === "tesista" ? "tesista" : "asesor"}
          </Boton>
          <Boton variante="secundario" onClick={alSalirDemostracion}>
            Volver al acceso real
          </Boton>
          <small className="autenticacion-alcance">
            El registro público y la recuperación de contraseña no están
            disponibles en este prototipo.
          </small>
        </div>
      </section>
    </main>
  )
}

export default function AplicacionDemostracion({
  alSalirDemostracion,
}: {
  alSalirDemostracion: () => void
}) {
  const [pantallaLocal, establecerPantalla] =
    useState<PantallaDemostracion>("editor")
  const [autenticado, establecerAutenticado] = useState(false)
  const [modalLocal, establecerModal] = useState<"cita" | "exportacion" | null>(
    null,
  )
  if (!autenticado) {
    return (
      <PantallaIngresoDemostracion
        alSalirDemostracion={alSalirDemostracion}
        alIngresar={(rol) => {
          establecerPantalla(rol === "asesor" ? "asesor" : "tesista")
          establecerAutenticado(true)
        }}
      />
    )
  }
  return (
    <div className="aplicacion-contenedor">
      <BarraLateralDemostracion
        pantalla={pantallaLocal}
        establecerPantalla={establecerPantalla}
        alCerrarSesion={() => establecerAutenticado(false)}
      />
      <div className="aplicacion-principal">
        <BarraSuperiorDemostracion
          pantalla={pantallaLocal}
          alExportar={() => establecerModal("exportacion")}
          alCerrarSesion={() => establecerAutenticado(false)}
          alSalirDemostracion={alSalirDemostracion}
        />
        {pantallaLocal === "tesista" && (
          <PanelTesista alAbrirEditor={() => establecerPantalla("editor")} />
        )}
        {pantallaLocal === "editor" && (
          <EditorDemostracion alAbrirCita={() => establecerModal("cita")} />
        )}
        {pantallaLocal === "biblioteca" && <BibliotecaDemostracion />}
        {pantallaLocal === "asesor" && (
          <PanelAsesorDemostracion
            alAbrirRevision={() => establecerPantalla("revision")}
          />
        )}
        {pantallaLocal === "revision" && <RevisionDemostracion />}
      </div>
      {modalLocal && (
        <ModalDemostracion
          tipo={modalLocal}
          alCerrar={() => establecerModal(null)}
        />
      )}
    </div>
  )
}
