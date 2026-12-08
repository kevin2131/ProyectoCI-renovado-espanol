import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import { ErrorAPI } from "../../api/cliente"
import { guardarDocumentoCapitulo, obtenerDocumentoCapitulo, obtenerEstadoCapitulo } from "../../api/capitulos"
import { obtenerProyecto } from "../../api/proyectos"
import {
  ejecutarTareaPersonalizadaRecorrido,
  obtenerPromptVigente,
  obtenerEstadoRecorrido,
  publicarBorradorRecorrido,
  restaurarVersionRecorrido,
  guardarPaso,
  actualizarBorradorRecorrido,
  validarBorradorRecorrido,
} from "../../api/recorridos"
import type {
  EstadoCapitulo,
  PromptVigente,
  EstadoProyecto,
  ResumenProyecto,
  UsuarioSesion,
  EntradaBorradorRecorrido,
  EstadoRecorrido,
  TareaRecorrido,
  ResultadoValidacionRecorrido,
} from "../../api/tipos"
import { TITULOS_CAPITULO_CATALOGO } from "../../aplicacion/etiquetasComunes"
import { useIndicadorPestanas } from "../../aplicacion/useIndicadorPestanas"
import {
  esPasoConFormularioVisual,
  FormularioPasoP01P05,
  traducirErrorValidacionPaso,
} from "./FormulariosPasosP01P05"

interface PropiedadesPantallaRecorrido {
  proyecto: ResumenProyecto
  detalles: EstadoProyecto
  usuario: UsuarioSesion
  tokenCsrf: string
  alVolver: () => void
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>
  alCerrarSesion: () => Promise<void>
}

type PestanaRecorrido = "resumen" | "editor" | "historial"

export default function PantallaRecorrido({
  proyecto,
  tokenCsrf,
  alNoAutorizado,
  alPerderAcceso,
}: PropiedadesPantallaRecorrido) {
  const [pestana, establecerPestana] = useState<PestanaRecorrido>("resumen")
  const refPestanas = useIndicadorPestanas<HTMLElement>(pestana)
  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [estadoRecorrido, establecerEstadoRecorrido] = useState<EstadoRecorrido | null>(null)
  const [pasosCapitulo, establecerPasosCapitulo] = useState<Map<string, { status: string; output_json: Record<string, unknown> }>>(new Map())

  // Filters
  const [filtrarCapitulo, establecerFiltrarCapitulo] = useState<string>("ALL")
  const [consultaBusqueda, establecerConsultaBusqueda] = useState("")

  // Ventana del prompt.
  const [promptSeleccionado, establecerPromptSeleccionado] = useState<PromptVigente | null>(null)
  const [cargandoPrompt, establecerCargandoPrompt] = useState(false)
  const [tareaInspectorId, establecerTareaInspectorId] = useState<string | null>(null)

  // Ventana para ejecutar o guardar el paso.
  const [tareaModalPaso, establecerTareaModalPaso] = useState<TareaRecorrido | null>(null)
  const [contenidoMdPaso, establecerContenidoMdPaso] = useState("")
  const [textoJsonSalidaPaso, establecerTextoJsonSalidaPaso] = useState("{}")
  const [textoJsonEntradaPaso, establecerTextoJsonEntradaPaso] = useState("{}")
  const [guardandoPaso, establecerGuardandoPaso] = useState(false)
  const [errorModalPaso, establecerErrorModalPaso] = useState<string | null>(null)

  // Estado local del editor de borrador.
  const [tareasBorrador, establecerTareasBorrador] = useState<TareaRecorrido[]>([])
  const [borradorModificado, establecerBorradorModificado] = useState(false)
  const [guardandoBorrador, establecerGuardandoBorrador] = useState(false)
  const [resultadoValidacion, establecerResultadoValidacion] = useState<ResultadoValidacionRecorrido | null>(null)
  const [validandoBorrador, establecerValidandoBorrador] = useState(false)

  // Publish / Restore modals
  const [mostrarModalPublicacion, establecerMostrarModalPublicacion] = useState(false)
  const [resumenPublicacion, establecerResumenPublicacion] = useState("")
  const [publicando, establecerPublicando] = useState(false)

  const [versionDestinoRestauracion, establecerVersionDestinoRestauracion] = useState<number | null>(null)
  const [resumenRestauracion, establecerResumenRestauracion] = useState("")
  const [restaurando, establecerRestaurando] = useState(false)

  // Ventana de nueva tarea personalizada.
  const [mostrarModalNuevaTarea, establecerMostrarModalNuevaTarea] = useState(false)
  const [idNuevaTarea, establecerIdNuevaTarea] = useState("USR_NUEVA_TAREA")
  const [tituloNuevaTarea, establecerTituloNuevaTarea] = useState("")
  const [promptNuevaTarea, establecerPromptNuevaTarea] = useState("")
  const [capituloNuevaTarea, establecerCapituloNuevaTarea] = useState<number | null>(1)
  const [errorNuevaTarea, establecerErrorNuevaTarea] = useState<string | null>(null)

  const secuenciaCarga = useRef(0)
  const puedeGestionar = proyecto.role === "OWNER" && proyecto.permissions.can_manage_workflow

  // Carga el recorrido y los estados de capítulo.
  const recargarDatos = useCallback(async () => {
    const secuenciaLocal = ++secuenciaCarga.current
    establecerCargando(true)
    establecerError(null)
    try {
      const estadoLocal = await obtenerEstadoRecorrido(proyecto.project_id)
      if (secuenciaLocal !== secuenciaCarga.current) return
      establecerEstadoRecorrido(estadoLocal)

      // Inicializa la edición del borrador si existe; de lo contrario, usa las tareas publicadas.
      const tareasFuente = estadoLocal.draft?.tasks ?? estadoLocal.published?.tasks ?? []
      establecerTareasBorrador(structuredClone(tareasFuente))
      establecerBorradorModificado(false)

      // Fetch progress across chapters 1-7
      const mapaPasos = new Map<string, { status: string; output_json: Record<string, unknown> }>()
      const promesasCapitulos = [1, 2, 3, 4, 5, 6, 7].map(async (capituloLocal) => {
        try {
          const datosCapitulo = await obtenerEstadoCapitulo(proyecto.project_id, capituloLocal)
          for (const s of datosCapitulo.steps) {
            mapaPasos.set(s.step_code, { status: s.status, output_json: s.output_json })
          }
        } catch {
// Puede que el capítulo todavía no exista; en ese caso, continuar.
        }
      })
      await Promise.all(promesasCapitulos)
      if (secuenciaLocal !== secuenciaCarga.current) return
      establecerPasosCapitulo(mapaPasos)
    } catch (causa) {
      if (secuenciaLocal !== secuenciaCarga.current) return
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
      else establecerError(causa instanceof Error ? causa.message : "Error al cargar el recorrido")
    } finally {
      if (secuenciaLocal === secuenciaCarga.current) establecerCargando(false)
    }
  }, [proyecto.project_id, alNoAutorizado, alPerderAcceso])

  useEffect(() => {
    void recargarDatos()
  }, [recargarDatos])

// Evitar salir si hay cambios del borrador sin guardar.
  useEffect(() => {
    if (!borradorModificado) return
    const advertir = (evento: BeforeUnloadEvent) => {
      evento.preventDefault()
      evento.returnValue = ""
    }
    window.addEventListener("beforeunload", advertir)
    return () => window.removeEventListener("beforeunload", advertir)
  }, [borradorModificado])

  // Real progress calculation
  const estadisticasProgreso = useMemo(() => {
    const publicadoLocal = estadoRecorrido?.published
    if (!publicadoLocal) return { totalActive: 0, completed: 0, percentage: 0 }
    const tareasActivas = publicadoLocal.tasks.filter((t) => t.is_active)
    let completado = 0
    for (const t of tareasActivas) {
      if (t.legacy_step_code && pasosCapitulo.get(t.legacy_step_code)?.status === "COMPLETED") {
        completado++
      }
    }
    const totalActivos = tareasActivas.length
    const porcentaje = totalActivos > 0 ? Math.round((completado / totalActivos) * 100) : 0
    return { totalActive: totalActivos, completed: completado, percentage: porcentaje }
  }, [estadoRecorrido, pasosCapitulo])

// Tareas filtradas para la vista actual.
  const tareasMostradas = useMemo(() => {
    const tareasLocales = estadoRecorrido?.published?.tasks ?? []
    return tareasLocales.filter((t) => {
      if (filtrarCapitulo !== "ALL") {
        if (filtrarCapitulo === "NONE" && t.chapter_no !== null) return false
        if (filtrarCapitulo !== "NONE" && String(t.chapter_no) !== filtrarCapitulo) return false
      }
      if (consultaBusqueda.trim()) {
        const q = consultaBusqueda.toLowerCase()
        return (
          t.task_id.toLowerCase().includes(q) ||
          t.title.toLowerCase().includes(q) ||
          t.description.toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [estadoRecorrido, filtrarCapitulo, consultaBusqueda])

// Controlador de la vista del prompt.
  async function manejarVistaPrompt(idTarea: string) {
    establecerCargandoPrompt(true)
    establecerError(null)
    try {
      const promptLocal = await obtenerPromptVigente(proyecto.project_id, idTarea)
      establecerPromptSeleccionado(promptLocal)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo consultar el prompt.")
    } finally {
      establecerCargandoPrompt(false)
    }
  }

  // Abre la ventana para ejecutar o guardar el paso.
  function manejarAperturaModalPaso(tarea: TareaRecorrido) {
    establecerTareaModalPaso(tarea)
    establecerErrorModalPaso(null)
    if (tarea.legacy_step_code) {
      const existente = pasosCapitulo.get(tarea.legacy_step_code)
      establecerContenidoMdPaso("")
      establecerTextoJsonSalidaPaso(existente ? JSON.stringify(existente.output_json, null, 2) : "{}")
    } else {
      establecerTextoJsonEntradaPaso("{}")
      establecerTextoJsonSalidaPaso("{}")
    }
  }

  // Envía la ejecución o el guardado del paso.
  async function manejarEnvioPasoGuardado() {
    if (!tareaModalPaso) return
    establecerGuardandoPaso(true)
    establecerErrorModalPaso(null)
    let salidaProcesada: Record<string, unknown>
    try {
      salidaProcesada = JSON.parse(textoJsonSalidaPaso)
    } catch {
      establecerErrorModalPaso("El JSON de salida estructurada tiene un error de sintaxis.")
      establecerGuardandoPaso(false)
      return
    }

    try {
      if (tareaModalPaso.legacy_step_code) {
        if (!contenidoMdPaso.trim()) {
          establecerErrorModalPaso("El contenido en Markdown de la revisión no puede estar vacío.")
          establecerGuardandoPaso(false)
          return
        }
        const proyectoActual = await obtenerProyecto(proyecto.project_id)
        await guardarPaso(
          proyecto.project_id,
          tareaModalPaso.legacy_step_code,
          {
            content_md: contenidoMdPaso,
            output_data: salidaProcesada,
            expected_version: proyectoActual.state_version,
            idempotency_key: crypto.randomUUID(),
          },
          tokenCsrf,
        )
        let notaSincronizacion = ""
        if (tareaModalPaso.chapter_no !== null) {
          try {
            const docCap = await obtenerDocumentoCapitulo(proyecto.project_id, tareaModalPaso.chapter_no)
            const bloquesActuales = Array.isArray(docCap.content_tree?.blocks) ? [...docCap.content_tree.blocks] : []
            const codigo = tareaModalPaso.legacy_step_code
            const encabezadoTexto = `${codigo}. ${tareaModalPaso.title}`
            const idxExistente = bloquesActuales.findIndex(
              (b) => b.type === "heading" && "text" in b && b.text.toUpperCase().startsWith(`${codigo.toUpperCase()}.`),
            )
            const nuevoParrafo = {
              type: "paragraph" as const,
              id: `sync-${codigo.toLowerCase()}-body-${Date.now()}`,
              text: contenidoMdPaso.trim(),
            }
            if (idxExistente >= 0) {
              const siguiente = bloquesActuales[idxExistente + 1]
              if (siguiente && siguiente.type === "paragraph") {
                bloquesActuales[idxExistente + 1] = { ...siguiente, text: contenidoMdPaso.trim() }
              } else {
                bloquesActuales.splice(idxExistente + 1, 0, nuevoParrafo)
              }
            } else {
              bloquesActuales.push(
                { type: "heading" as const, id: `sync-${codigo.toLowerCase()}-head-${Date.now()}`, level: 2, text: encabezadoTexto },
                nuevoParrafo,
              )
            }
            await guardarDocumentoCapitulo(
              proyecto.project_id,
              tareaModalPaso.chapter_no,
              {
                content_tree: { schema_version: docCap.content_tree?.schema_version ?? 2, blocks: bloquesActuales },
                citations: (docCap.citations ?? []).map((c) => ({
                  group_id: c.group_id,
                  block_id: c.block_id,
                  position: c.position,
                  sources: (c.sources ?? []).map((s) => ({ source_id: s.source_id, locator: s.locator ?? "" })),
                })),
                expected_version: docCap.document_version,
                idempotency_key: crypto.randomUUID(),
              },
              tokenCsrf,
            )
            notaSincronizacion = ` y sincronizado con el Capítulo ${tareaModalPaso.chapter_no}`
          } catch {
            notaSincronizacion = ` (el Capítulo ${tareaModalPaso.chapter_no} está bloqueado o en revisión; sincronízalo cuando sea editable)`
          }
        }
        establecerAviso(`Paso ${tareaModalPaso.legacy_step_code} guardado con éxito${notaSincronizacion}.`)
      } else {
        let entradaProcesada = {}
        try {
          entradaProcesada = JSON.parse(textoJsonEntradaPaso)
        } catch {
          establecerErrorModalPaso("El JSON de entrada tiene un error de sintaxis.")
          establecerGuardandoPaso(false)
          return
        }
        await ejecutarTareaPersonalizadaRecorrido(
          proyecto.project_id,
          tareaModalPaso.task_id,
          {
            input_data: entradaProcesada,
            output_data: salidaProcesada,
            idempotency_key: crypto.randomUUID(),
          },
          tokenCsrf,
        )
        establecerAviso(`Tarea ${tareaModalPaso.task_id} ejecutada y guardada.`)
      }
      establecerTareaModalPaso(null)
      void recargarDatos()
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 409) {
        establecerErrorModalPaso("Conflicto de versión (409): el perfil cambió o la versión esperada no coincide. Tu texto se conserva aquí; recarga los datos si es necesario.")
      } else if (causa instanceof ErrorAPI && causa.detail.includes("PREREQUISITE_LOCKED")) {
        establecerErrorModalPaso(`Bloqueado por prerrequisito: ${causa.detail}`)
      } else {
        const msgCrudo = causa instanceof Error ? causa.message : "Error al guardar el paso."
        establecerErrorModalPaso(traducirErrorValidacionPaso(msgCrudo))
      }
    } finally {
      establecerGuardandoPaso(false)
    }
  }

// Operaciones del borrador.
  function manejarAlternanciaActivo(idTarea: string) {
    establecerTareasBorrador((anteriorLocal) =>
      anteriorLocal.map((t) => {
        if (t.task_id !== idTarea) return t
        if (t.is_protected) return t
        return { ...t, is_active: !t.is_active }
      }),
    )
    establecerBorradorModificado(true)
    establecerResultadoValidacion(null)
  }

  function manejarAlternanciaOpcional(idTarea: string) {
    establecerTareasBorrador((anteriorLocal) =>
      anteriorLocal.map((t) => {
        if (t.task_id !== idTarea) return t
        if (t.is_protected) return t
        return { ...t, is_optional: !t.is_optional }
      }),
    )
    establecerBorradorModificado(true)
    establecerResultadoValidacion(null)
  }

  function manejarMoverTarea(indice: number, desplazamientoCambio: -1 | 1) {
    const destino = indice + desplazamientoCambio
    if (destino < 0 || destino >= tareasBorrador.length) return
    const siguiente = [...tareasBorrador]
    const temporal = siguiente[indice]
    siguiente[indice] = siguiente[destino]
    siguiente[destino] = temporal
    // Recalculate order_index
    const reordenado = siguiente.map((t, idx) => ({ ...t, order_index: idx + 1 }))
    establecerTareasBorrador(reordenado)
    establecerBorradorModificado(true)
    establecerResultadoValidacion(null)
  }

  function manejarActualizacionTextoPrompt(idTarea: string, nuevoTexto: string) {
    establecerTareasBorrador((anteriorLocal) =>
      anteriorLocal.map((t) => {
        if (t.task_id !== idTarea) return t
        const promptActual = t.prompt ?? {
          prompt_text: "",
          prompt_version: 1,
          provenance: "USER_EDITED",
          parameters_schema: {},
        }
        return {
          ...t,
          prompt: { ...promptActual, prompt_text: nuevoTexto },
        }
      }),
    )
    establecerBorradorModificado(true)
    establecerResultadoValidacion(null)
  }

  async function manejarGuardadoBorrador() {
    if (!estadoRecorrido) return
    establecerGuardandoBorrador(true)
    establecerError(null)
    establecerAviso(null)
    const versionEsperada = estadoRecorrido.draft?.lock_version ?? 0
    const cargaUtil: EntradaBorradorRecorrido = {
      tasks: tareasBorrador.map((t) => ({
        task_id: t.task_id,
        title: t.title,
        description: t.description,
        chapter_no: t.chapter_no,
        order_index: t.order_index,
        is_active: t.is_active,
        is_optional: t.is_optional,
        prompt_text: t.prompt?.prompt_text,
      })),
      dependencies: estadoRecorrido.draft?.dependencies ?? estadoRecorrido.published?.dependencies ?? [],
      expected_version: versionEsperada,
    }

    try {
      const actualizado = await actualizarBorradorRecorrido(proyecto.project_id, cargaUtil, tokenCsrf)
      establecerEstadoRecorrido(actualizado)
      establecerBorradorModificado(false)
      establecerAviso("Borrador del recorrido guardado con éxito.")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 409) {
        establecerError("Conflicto de concurrencia (409): el borrador cambió en el servidor. Tus cambios no se han borrado de la pantalla; verifica antes de sobreescribir.")
      } else {
        establecerError(causa instanceof Error ? causa.message : "Error al guardar el borrador.")
      }
    } finally {
      establecerGuardandoBorrador(false)
    }
  }

  async function manejarValidacionBorrador() {
    establecerValidandoBorrador(true)
    establecerError(null)
    try {
      const respuestaAuxiliar = await validarBorradorRecorrido(proyecto.project_id, tokenCsrf)
      establecerResultadoValidacion(respuestaAuxiliar)
      if (respuestaAuxiliar.valid) {
        establecerAviso("El borrador es estructuralmente válido (sin ciclos ni infracciones de núcleo).")
      }
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al validar el borrador.")
    } finally {
      establecerValidandoBorrador(false)
    }
  }

  async function manejarPublicacionBorrador() {
    if (!estadoRecorrido?.draft) return
    establecerPublicando(true)
    establecerError(null)
    try {
      const actualizado = await publicarBorradorRecorrido(
        proyecto.project_id,
        {
          change_summary: resumenPublicacion.trim() || "Nueva versión publicada",
          expected_version: estadoRecorrido.draft.lock_version,
        },
        tokenCsrf,
      )
      establecerEstadoRecorrido(actualizado)
      establecerMostrarModalPublicacion(false)
      establecerResumenPublicacion("")
      establecerBorradorModificado(false)
      establecerAviso(`Versión ${actualizado.published?.version_no} publicada exitosamente.`)
      establecerPestana("resumen")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 409) {
        establecerError("Conflicto al publicar: el borrador cambió antes de confirmarlo.")
      } else {
        establecerError(causa instanceof Error ? causa.message : "Error al publicar el recorrido.")
      }
    } finally {
      establecerPublicando(false)
    }
  }

  async function manejarRestauracionVersion() {
    if (versionDestinoRestauracion === null) return
    establecerRestaurando(true)
    establecerError(null)
    try {
      const actualizado = await restaurarVersionRecorrido(
        proyecto.project_id,
        {
          target_version_no: versionDestinoRestauracion,
          change_summary: resumenRestauracion.trim() || `Restaurado a versión ${versionDestinoRestauracion}`,
        },
        tokenCsrf,
      )
      establecerEstadoRecorrido(actualizado)
      establecerVersionDestinoRestauracion(null)
      establecerResumenRestauracion("")
      establecerAviso(`Se restauró la versión ${versionDestinoRestauracion} como nueva versión publicada.`)
      establecerPestana("resumen")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al restaurar la versión.")
    } finally {
      establecerRestaurando(false)
    }
  }

  function manejarAgregarTareaPersonalizada() {
    establecerErrorNuevaTarea(null)
    const identificador = idNuevaTarea.trim()
    if (!identificador.startsWith("USR_") || identificador.length < 8) {
      establecerErrorNuevaTarea("El ID de la tarea personalizada debe comenzar con USR_ y tener al menos 8 caracteres (ej. USR_ENTREVISTAS).")
      return
    }
    if (!tituloNuevaTarea.trim()) {
      establecerErrorNuevaTarea("El título de la tarea no puede estar vacío.")
      return
    }
    if (!promptNuevaTarea.trim()) {
      establecerErrorNuevaTarea("El prompt inicial no puede estar vacío.")
      return
    }
    if (tareasBorrador.some((t) => t.task_id === identificador)) {
      establecerErrorNuevaTarea("Ya existe una tarea con ese ID en el recorrido.")
      return
    }

    const nuevaTareaLocal: TareaRecorrido = {
      task_id: identificador,
      legacy_step_code: "",
      title: tituloNuevaTarea.trim(),
      description: "Tarea metodológica personalizada",
      chapter_no: capituloNuevaTarea,
      order_index: tareasBorrador.length + 1,
      is_active: true,
      is_optional: true,
      is_protected: false,
      contract_name: "",
      branch_condition: "",
      prompt: {
        prompt_text: promptNuevaTarea.trim(),
        prompt_version: 1,
        provenance: "USER_EDITED",
        parameters_schema: {},
      },
    }

    establecerTareasBorrador((anteriorLocal) => [...anteriorLocal, nuevaTareaLocal])
    establecerBorradorModificado(true)
    establecerMostrarModalNuevaTarea(false)
    establecerIdNuevaTarea("USR_NUEVA_TAREA")
    establecerTituloNuevaTarea("")
    establecerPromptNuevaTarea("")
    establecerCapituloNuevaTarea(1)
  }

  const tareaInspector = useMemo(
    () => tareasMostradas.find((t) => t.task_id === tareaInspectorId) ?? tareasMostradas[0] ?? null,
    [tareasMostradas, tareaInspectorId],
  )

  const gruposCapitulos = useMemo(() => {
    const mapa = new Map<string, { etiqueta: string; tareas: TareaRecorrido[] }>()
    for (const t of tareasMostradas) {
      const clave = t.chapter_no ? `cap-${t.chapter_no}` : "sin-cap"
      const etiqueta = t.chapter_no ? `Capítulo ${t.chapter_no}` : "Transversal / Sin capítulo"
      const grupo = mapa.get(clave) ?? { etiqueta, tareas: [] }
      grupo.tareas.push(t)
      mapa.set(clave, grupo)
    }
    return Array.from(mapa.values())
  }, [tareasMostradas])

  return (
    <div className="editorial-workspace recorrido-editorial-workspace">
      <main className="editorial-scroll">
        <div className="editorial-container" style={{ gap: "8px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
            <div>
              <h1 className="editorial-page-title">Recorrido Metodológico</h1>
              <p className="editorial-page-sub">
                Etapas desacopladas P01–P32 agrupadas por capítulo. Selecciona un paso para ver prerrequisitos o editarlo.
              </p>
            </div>
            <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
              <span className="ed-badge accent">
                {estadisticasProgreso.completed} / {estadisticasProgreso.totalActive} pasos ({estadisticasProgreso.percentage}%)
              </span>
              {estadoRecorrido?.published && (
                <span className="ed-badge ok">v{estadoRecorrido.published.version_no} publicada</span>
              )}
            </div>
          </div>

          {errorLocal && <div className="capitulo-alerta" role="alert">{errorLocal}</div>}
          {aviso && <div className="capitulo-aviso" role="status">{aviso}</div>}

          {/* Navigation tabs */}
          <nav ref={refPestanas} className="recorrido-navegacion-pestanas" aria-label="Secciones del recorrido" style={{ marginBottom: 0 }}>
            <button
              className={`recorrido-navegacion-pestana ${pestana === "resumen" ? "activo" : ""}`}
              onClick={() => establecerPestana("resumen")}
              type="button"
            >
              Tareas y dependencias ({estadoRecorrido?.published?.tasks.length ?? 0})
            </button>
            <button
              className={`recorrido-navegacion-pestana ${pestana === "editor" ? "activo" : ""}`}
              onClick={() => establecerPestana("editor")}
              type="button"
            >
              Editor del recorrido {borradorModificado ? "●" : ""}
            </button>
            <button
              className={`recorrido-navegacion-pestana ${pestana === "historial" ? "activo" : ""}`}
              onClick={() => establecerPestana("historial")}
              type="button"
            >
              Historial de versiones ({estadoRecorrido?.history.length ?? 0})
            </button>
          </nav>

          {cargando ? (
            <div className="ed-config-inline"><IndicadorCarga>Cargando estado del recorrido…</IndicadorCarga></div>
          ) : (
            <>
              {/* TAB 1: OVERVIEW — Lista agrupada estilo Linear */}
              {pestana === "resumen" && (
                <div className="pestana-contenido" style={{ display: "grid", gap: "16px" }}>
                  <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}>
                    <label htmlFor="filter-chapter" className="sr-solo">Filtrar por capítulo</label>
                    <select
                      id="filter-chapter"
                      className="ed-input"
                      style={{ maxWidth: "280px" }}
                      value={filtrarCapitulo}
                      onChange={(evento) => establecerFiltrarCapitulo(evento.target.value)}
                    >
                      <option value="ALL">Todos los capítulos</option>
                      {Object.entries(TITULOS_CAPITULO_CATALOGO).map(([num, titulo]) => (
                        <option key={num} value={num}>
                          Capítulo {num}: {titulo}
                        </option>
                      ))}
                      <option value="NONE">Sin capítulo asignado</option>
                    </select>

                    <label htmlFor="search-tasks" style={{ display: "grid", gap: "4px", flex: "1 1 240px", fontSize: "12px", fontWeight: 600, color: "var(--ed-muted)" }}>
                      Buscar tarea
                      <input
                        id="search-tasks"
                        type="search"
                        className="ed-input"
                        placeholder="Buscar por ID, título o descripción…"
                        value={consultaBusqueda}
                        onChange={(evento) => establecerConsultaBusqueda(evento.target.value)}
                      />
                    </label>
                  </div>

                  {gruposCapitulos.map((grupo) => (
                    <div key={grupo.etiqueta} className="linear-group">
                      <div className="linear-group-header">
                        <span>{grupo.etiqueta}</span>
                        <span>{grupo.tareas.length} pasos</span>
                      </div>
                      {grupo.tareas.map((t) => {
                        const completado = t.legacy_step_code
                          ? pasosCapitulo.get(t.legacy_step_code)?.status === "COMPLETED"
                          : false
                        const esActiva = tareaInspector?.task_id === t.task_id
                        const dotClass = completado ? "done" : t.is_active ? "progress" : "todo"
                        const badgeClass = completado ? "ok" : t.is_active ? "accent" : "warn"
                        const estadoEtiqueta = completado ? "Completado" : t.is_active ? "Pendiente" : "Inactivo"

                        return (
                          <div
                            key={t.task_id}
                            className="linear-row"
                            style={{
                              cursor: "pointer",
                              background: esActiva ? "var(--ed-accent-soft)" : undefined,
                              opacity: t.is_active ? 1 : 0.65,
                            }}
                            onClick={() => establecerTareaInspectorId(t.task_id)}
                          >
                            <div className="linear-row-left">
                              <span className={`linear-dot ${dotClass}`} />
                              <span className="linear-code">{t.task_id}</span>
                              <span style={{ fontWeight: 500, color: "var(--ed-text)" }}>{t.title}</span>
                            </div>
                            <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                              {t.is_optional && <span className="ed-badge">Opcional</span>}
                              <span className={`ed-badge ${badgeClass}`}>{estadoEtiqueta}</span>
                            </div>
                          </div>
                        )
                      })}
                    </div>
                  ))}
                </div>
              )}

              {/* TAB 2: EDITOR */}
              {pestana === "editor" && (
                <div className="pestana-contenido">
                  {!puedeGestionar ? (
                    <div className="capitulo-informacion">
                      <strong>Modo de consulta (Asesor / Rol sin gestión de flujo):</strong> Solo el
                      tesista titular con permisos puede modificar el orden, activar o desactivar tareas
                      y publicar nuevas versiones del recorrido.
                    </div>
                  ) : (
                    <div>
                      <div className="capitulo-informacion" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
                        <div>
                          <strong>Versión borrador editable</strong>
                          <p style={{ margin: "4px 0 0", fontSize: "11px" }}>
                            {estadoRecorrido?.draft
                              ? `Borrador activo (lock_version: ${estadoRecorrido.draft.lock_version}). Puedes reordenar, activar/desactivar y ajustar prompts.`
                              : "No hay borrador pendiente. Al guardar cualquier cambio se creará una versión borrador clonada de la versión publicada."}
                          </p>
                        </div>
                        <div style={{ display: "flex", gap: "8px" }}>
                          <button
                            className="boton boton-secundario"
                            type="button"
                            onClick={() => establecerMostrarModalNuevaTarea(true)}
                          >
                            + Tarea personalizada (USR_)
                          </button>
                          <button
                            className="boton boton-secundario"
                            type="button"
                            onClick={() => void manejarValidacionBorrador()}
                            disabled={validandoBorrador}
                          >
                            {validandoBorrador ? <IndicadorCarga>Validando…</IndicadorCarga> : "Validar borrador"}
                          </button>
                          <button
                            className="boton boton-principal"
                            type="button"
                            onClick={() => void manejarGuardadoBorrador()}
                            disabled={guardandoBorrador || !borradorModificado}
                          >
                            {guardandoBorrador ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Guardar borrador"}
                          </button>
                          <button
                            className="boton boton-principal"
                            type="button"
                            onClick={() => establecerMostrarModalPublicacion(true)}
                            disabled={!estadoRecorrido?.draft || borradorModificado}
                          >
                            Publicar recorrido
                          </button>
                        </div>
                      </div>

                      {/* Validation results banner */}
                      {resultadoValidacion && (
                        <div
                          className={resultadoValidacion.valid ? "capitulo-aviso" : "capitulo-alerta"}
                          style={{ margin: "14px 0" }}
                        >
                          <strong>{resultadoValidacion.valid ? "✓ Validación exitosa" : "✗ Errores de validación estructural:"}</strong>
                          {resultadoValidacion.errors.length > 0 && (
                            <ul style={{ margin: "6px 0 0", paddingLeft: "18px" }}>
                              {resultadoValidacion.errors.map((errorCapturado, i) => (
                                <li key={i}>{errorCapturado}</li>
                              ))}
                            </ul>
                          )}
                          {resultadoValidacion.warnings.length > 0 && (
                            <ul style={{ margin: "6px 0 0", paddingLeft: "18px", color: "var(--ambar)" }}>
                              {resultadoValidacion.warnings.map((w, i) => (
                                <li key={i}>Advertencia: {w}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      )}

                      {/* Tasks editor list */}
                      <div className="recorrido-tarea-cuadricula" style={{ marginTop: "16px" }}>
                        {tareasBorrador.map((t, idx) => (
                          <div
                            key={t.task_id}
                            className={`recorrido-tarea-tarjeta ${!t.is_active ? "inactivo" : ""}`}
                          >
                            <div className="recorrido-tarea-superior">
                              <div className="recorrido-tarea-titulo-grupo">
                                <span className="recorrido-tarea-id-insignia">{t.task_id}</span>
                                <strong>{t.title}</strong>
                                <span style={{ fontSize: "11px", color: "var(--atenuado)" }}>
                                  Orden: #{t.order_index}
                                </span>
                              </div>
                              <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                                <button
                                  className="boton boton-secundario"
                                  style={{ minHeight: "28px", padding: "0 8px" }}
                                  disabled={idx === 0}
                                  onClick={() => manejarMoverTarea(idx, -1)}
                                  type="button"
                                  title="Subir orden"
                                >
                                  ▲
                                </button>
                                <button
                                  className="boton boton-secundario"
                                  style={{ minHeight: "28px", padding: "0 8px" }}
                                  disabled={idx === tareasBorrador.length - 1}
                                  onClick={() => manejarMoverTarea(idx, 1)}
                                  type="button"
                                  title="Bajar orden"
                                >
                                  ▼
                                </button>
                              </div>
                            </div>

                            <div style={{ display: "flex", gap: "16px", margin: "12px 0 8px", flexWrap: "wrap", fontSize: "12px" }}>
                              <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                                <input
                                  type="checkbox"
                                  checked={t.is_active}
                                  disabled={t.is_protected}
                                  onChange={() => manejarAlternanciaActivo(t.task_id)}
                                />
                                Activa
                                {t.is_protected && <small style={{ color: "var(--atenuado)" }}> (Protegida)</small>}
                              </label>

                              <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                                <input
                                  type="checkbox"
                                  checked={t.is_optional}
                                  disabled={t.is_protected}
                                  onChange={() => manejarAlternanciaOpcional(t.task_id)}
                                />
                                Opcional
                              </label>
                            </div>

{/* Fragmento del editor de prompts */}
                            <div style={{ marginTop: "10px" }}>
                              <label style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-text)", display: "block", marginBottom: "4px" }}>
                                Prompt de la tarea {t.prompt ? `(v${t.prompt.prompt_version})` : ""}:
                              </label>
                              <textarea
                                style={{ width: "100%", minHeight: "64px", fontSize: "12px", padding: "8px", border: "1px solid var(--linea)", borderRadius: "6px" }}
                                value={t.prompt?.prompt_text ?? ""}
                                onChange={(evento) => manejarActualizacionTextoPrompt(t.task_id, evento.target.value)}
                                placeholder="Escribe las instrucciones del prompt para esta tarea…"
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: HISTORY */}
              {pestana === "historial" && (
                <div className="pestana-contenido">
                  <div className="capitulo-informacion">
                    <strong>Inmutabilidad y trazabilidad académica:</strong> Cada publicación genera una
                    versión inmutable con su hash SHA-256 de contenido. Puedes restaurar una versión
                    anterior creando una nueva publicación sin alterar las revisiones pasadas.
                  </div>

                  <div style={{ marginTop: "16px" }}>
                    {estadoRecorrido?.history.map((h) => (
                      <div key={h.version_no} className="recorrido-historial-elemento">
                        <div className="recorrido-historial-informacion">
                          <b>Versión {h.version_no} · {h.status}</b>
                          <span>Resumen: {h.change_summary || "Sin resumen"}</span>
                          <div style={{ marginTop: "4px", fontSize: "10px", color: "var(--atenuado)" }}>
                            Hash SHA-256: <code>{h.content_sha256 ? `${h.content_sha256.slice(0, 16)}…` : "—"}</code> · Fecha: {new Date(h.created_at).toLocaleString()}
                          </div>
                        </div>
                        {puedeGestionar && h.status !== "DRAFT" && (
                          <button
                            className="boton boton-secundario"
                            type="button"
                            onClick={() => {
                              establecerVersionDestinoRestauracion(h.version_no)
                              establecerResumenRestauracion(`Restauración a versión ${h.version_no}`)
                            }}
                          >
                            Restaurar versión
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}

{/* VENTANA DEL PROMPT */}
          {promptSeleccionado && (
            <div className="recorrido-modal-fondo" onClick={() => establecerPromptSeleccionado(null)}>
              <div className="recorrido-modal-tarjeta" onClick={(evento) => evento.stopPropagation()}>
                <span className="sobretitulo azul">PROMPT EFECTIVO · VERSIÓN {promptSeleccionado.prompt_version}</span>
                <h2>{promptSeleccionado.task_id} — {promptSeleccionado.title}</h2>
                <p>
                  Origen: <b>{promptSeleccionado.provenance}</b> · Recorrido versión #{promptSeleccionado.workflow_version_no}
                  {promptSeleccionado.is_protected ? " · Núcleo protegido UTP" : ""}
                </p>
                <textarea
                  readOnly
                  value={promptSeleccionado.prompt_text || "Esta tarea no tiene texto de prompt asignado."}
                />
                <div style={{ marginTop: "18px", display: "flex", justifyContent: "flex-end" }}>
                  <button className="boton boton-principal" type="button" onClick={() => establecerPromptSeleccionado(null)}>
                    Cerrar
                  </button>
                </div>
              </div>
            </div>
          )}

{/* VENTANA DE EJECUCIÓN Y GUARDADO DEL PASO */}
          {tareaModalPaso && (
            <div className="recorrido-modal-fondo" onClick={() => establecerTareaModalPaso(null)}>
              <div className="recorrido-modal-tarjeta" onClick={(evento) => evento.stopPropagation()}>
                <span className="sobretitulo azul">
                  {tareaModalPaso.legacy_step_code ? "GUARDAR PASO METODOLÓGICO" : "EJECUTAR TAREA PERSONALIZADA"}
                </span>
                <h2>{tareaModalPaso.task_id} — {tareaModalPaso.title}</h2>
                <p>
                  {tareaModalPaso.legacy_step_code
                    ? `Paso P01–P32 enlazado al Capítulo ${tareaModalPaso.chapter_no}. Requiere contenido Markdown y salida JSON validada.`
                    : "Tarea personalizada USR_. Registra una ejecución con contrato estructurado JSON."}
                </p>

                {errorModalPaso && <div className="capitulo-alerta" role="alert">{errorModalPaso}</div>}

                {tareaModalPaso.legacy_step_code ? (
                  esPasoConFormularioVisual(tareaModalPaso.legacy_step_code) ? (
                    <FormularioPasoP01P05
                      codigoPaso={tareaModalPaso.legacy_step_code}
                      tituloProyecto={proyecto.title || ""}
                      pasosPrevios={pasosCapitulo}
                      contenidoMd={contenidoMdPaso}
                      alCambiarMd={establecerContenidoMdPaso}
                      textoJson={textoJsonSalidaPaso}
                      alCambiarJson={establecerTextoJsonSalidaPaso}
                    />
                  ) : (
                    <>
                      <div style={{ marginBottom: "14px" }}>
                        <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                          Contenido en Markdown de la revisión académica:
                        </label>
                        <textarea
                          value={contenidoMdPaso}
                          onChange={(evento) => establecerContenidoMdPaso(evento.target.value)}
                          placeholder="# Avance metodológico&#10;&#10;Redacta aquí el texto del paso…"
                          style={{ minHeight: "120px" }}
                        />
                      </div>
                      <div style={{ marginBottom: "14px" }}>
                        <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                          Salida estructurada (JSON validado por contrato Pydantic):
                        </label>
                        <textarea
                          value={textoJsonSalidaPaso}
                          onChange={(evento) => establecerTextoJsonSalidaPaso(evento.target.value)}
                          style={{ minHeight: "120px" }}
                        />
                      </div>
                    </>
                  )
                ) : (
                  <>
                    <div style={{ marginBottom: "14px" }}>
                      <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                        Entrada (JSON input_data):
                      </label>
                      <textarea
                        value={textoJsonEntradaPaso}
                        onChange={(evento) => establecerTextoJsonEntradaPaso(evento.target.value)}
                        style={{ minHeight: "80px" }}
                      />
                    </div>
                    <div style={{ marginBottom: "14px" }}>
                      <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                        Salida producida (JSON output_data):
                      </label>
                      <textarea
                        value={textoJsonSalidaPaso}
                        onChange={(evento) => establecerTextoJsonSalidaPaso(evento.target.value)}
                        style={{ minHeight: "120px" }}
                      />
                    </div>
                  </>
                )}

                <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px", marginTop: "16px" }}>
                  <button
                    className="boton boton-secundario"
                    type="button"
                    onClick={() => establecerTareaModalPaso(null)}
                    disabled={guardandoPaso}
                  >
                    Cancelar
                  </button>
                  <button
                    className="boton boton-principal"
                    type="button"
                    onClick={() => void manejarEnvioPasoGuardado()}
                    disabled={guardandoPaso}
                  >
                    {guardandoPaso ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Guardar en backend"}
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* PUBLISH MODAL */}
          {mostrarModalPublicacion && (
            <div className="recorrido-modal-fondo" onClick={() => establecerMostrarModalPublicacion(false)}>
              <div className="recorrido-modal-tarjeta" onClick={(evento) => evento.stopPropagation()}>
                <span className="sobretitulo azul">CONFIRMACIÓN INMUTABLE</span>
                <h2>Publicar nueva versión del recorrido</h2>
                <p>
                  Se validará la consistencia del grafo, se calculará el hash criptográfico del recorrido
                  y se activará el modo de grafo configurable en el perfil de investigación.
                </p>
                <div style={{ marginBottom: "16px" }}>
                  <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                    Resumen de cambios para la auditoría:
                  </label>
                  <input
                    type="text"
                    value={resumenPublicacion}
                    onChange={(evento) => establecerResumenPublicacion(evento.target.value)}
                    placeholder="Ej. Reordenamiento de literatura y nueva tarea de entrevista"
                    style={{ width: "100%", height: "38px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px" }}
                  />
                </div>
                <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px" }}>
                  <button
                    className="boton boton-secundario"
                    type="button"
                    onClick={() => establecerMostrarModalPublicacion(false)}
                    disabled={publicando}
                  >
                    Cancelar
                  </button>
                  <button
                    className="boton boton-principal"
                    type="button"
                    onClick={() => void manejarPublicacionBorrador()}
                    disabled={publicando}
                  >
                    {publicando ? "Publicando…" : "Confirmar publicación"}
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* RESTORE MODAL */}
          {versionDestinoRestauracion !== null && (
            <div className="recorrido-modal-fondo" onClick={() => establecerVersionDestinoRestauracion(null)}>
              <div className="recorrido-modal-tarjeta" onClick={(evento) => evento.stopPropagation()}>
                <span className="sobretitulo azul">RESTAURACIÓN HISTÓRICA</span>
                <h2>Restaurar a versión {versionDestinoRestauracion}</h2>
                <p>
                  Esta acción clonará la configuración histórica de la versión {versionDestinoRestauracion} y
                  la publicará como una nueva versión inmutable sin alterar el historial existente.
                </p>
                <div style={{ marginBottom: "16px" }}>
                  <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                    Motivo o resumen de restauración:
                  </label>
                  <input
                    type="text"
                    value={resumenRestauracion}
                    onChange={(evento) => establecerResumenRestauracion(evento.target.value)}
                    style={{ width: "100%", height: "38px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px" }}
                  />
                </div>
                <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px" }}>
                  <button
                    className="boton boton-secundario"
                    type="button"
                    onClick={() => establecerVersionDestinoRestauracion(null)}
                    disabled={restaurando}
                  >
                    Cancelar
                  </button>
                  <button
                    className="boton boton-principal"
                    type="button"
                    onClick={() => void manejarRestauracionVersion()}
                    disabled={restaurando}
                  >
                    {restaurando ? "Restaurando…" : "Confirmar restauración"}
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* NEW CUSTOM TASK MODAL */}
          {mostrarModalNuevaTarea && (
            <div className="recorrido-modal-fondo" onClick={() => establecerMostrarModalNuevaTarea(false)}>
              <div className="recorrido-modal-tarjeta" onClick={(evento) => evento.stopPropagation()}>
                <span className="sobretitulo azul">NUEVA TAREA PERSONALIZADA</span>
                <h2>Crear tarea USR_</h2>
                <p>
                  Agrega una tarea personalizada al borrador. Requiere un ID con prefijo <code>USR_</code>,
                  título y prompt inicial.
                </p>

                {errorNuevaTarea && <div className="capitulo-alerta" role="alert">{errorNuevaTarea}</div>}

                <div style={{ display: "grid", gap: "12px" }}>
                  <div>
                    <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                      Identificador único (ID):
                    </label>
                    <input
                      type="text"
                      value={idNuevaTarea}
                      onChange={(evento) => establecerIdNuevaTarea(evento.target.value.toUpperCase())}
                      placeholder="USR_ENTREVISTA_PILOTO"
                      style={{ width: "100%", height: "36px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px" }}
                    />
                  </div>

                  <div>
                    <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                      Título de la tarea:
                    </label>
                    <input
                      type="text"
                      value={tituloNuevaTarea}
                      onChange={(evento) => establecerTituloNuevaTarea(evento.target.value)}
                      placeholder="Ej. Entrevistas semiestructuradas a docentes"
                      style={{ width: "100%", height: "36px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px" }}
                    />
                  </div>

                  <div>
                    <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                      Capítulo asociado (opcional):
                    </label>
                    <select
                      value={capituloNuevaTarea ?? ""}
                      onChange={(evento) => establecerCapituloNuevaTarea(evento.target.value ? Number(evento.target.value) : null)}
                      style={{ width: "100%", height: "36px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px" }}
                    >
                      <option value="">Sin capítulo asignado</option>
                      {Object.entries(TITULOS_CAPITULO_CATALOGO).map(([num, titulo]) => (
                        <option key={num} value={num}>
                          Capítulo {num}: {titulo}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                      Prompt de la tarea:
                    </label>
                    <textarea
                      value={promptNuevaTarea}
                      onChange={(evento) => establecerPromptNuevaTarea(evento.target.value)}
                      placeholder="Instrucciones metodológicas que orientan esta tarea…"
                      style={{ minHeight: "100px" }}
                    />
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px", marginTop: "18px" }}>
                  <button
                    className="boton boton-secundario"
                    type="button"
                    onClick={() => establecerMostrarModalNuevaTarea(false)}
                  >
                    Cancelar
                  </button>
                  <button
                    className="boton boton-principal"
                    type="button"
                    onClick={manejarAgregarTareaPersonalizada}
                  >
                    Agregar al borrador
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </main>

      {/* Drawer derecho estilo Linear para el paso seleccionado */}
      {pestana === "resumen" && tareaInspector && (() => {
        const completado = tareaInspector.legacy_step_code
          ? pasosCapitulo.get(tareaInspector.legacy_step_code)?.status === "COMPLETED"
          : false
        const deps = estadoRecorrido?.published?.dependencies.filter((d) => d.source === tareaInspector.task_id) ?? []
        const esP26P27 = tareaInspector.task_id === "P26" || tareaInspector.task_id === "P27"

        return (
          <aside className="scispace-drawer" aria-label="Detalle del paso metodológico">
            <div className="scispace-drawer-header">
              <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
                <span className="linear-code">{tareaInspector.task_id}</span>
                {tareaInspector.chapter_no && (
                  <span className="ed-badge">Cap. {tareaInspector.chapter_no}</span>
                )}
                <span className={`ed-badge ${completado ? "ok" : tareaInspector.is_active ? "accent" : "warn"}`}>
                  {completado ? "Completado" : tareaInspector.is_active ? "Pendiente" : "Inactivo"}
                </span>
              </div>
            </div>

            <div>
              <h2 style={{ margin: "0 0 6px", fontSize: "15.5px", lineHeight: 1.4 }}>
                {tareaInspector.title}
              </h2>
              {tareaInspector.description && (
                <p className="editorial-page-sub" style={{ margin: 0, lineHeight: 1.55 }}>
                  {tareaInspector.description}
                </p>
              )}
            </div>

            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              {tareaInspector.is_protected && <span className="ed-badge accent">Núcleo protegido</span>}
              {tareaInspector.is_optional && <span className="ed-badge">Opcional</span>}
            </div>

            {esP26P27 && (
              <div className="ed-config-inline">
                <strong style={{ fontSize: "12px", color: "var(--ed-warn)" }}>
                  Definición pendiente con el asesor
                </strong>
                <span style={{ fontSize: "12px", color: "var(--ed-text-secondary)" }}>
                  El piloto se detiene antes de aplicar instrumentos; requiere acuerdo explícito.
                </span>
              </div>
            )}

            {deps.length > 0 && (
              <div className="ed-config-inline">
                <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
                  Prerrequisitos de entrada
                </span>
                <div style={{ display: "grid", gap: "6px" }}>
                  {deps.map((d, idx) => (
                    <div key={idx} style={{ fontSize: "12px", color: "var(--ed-text-secondary)" }}>
                      <span className="ed-badge" style={{ marginRight: "6px" }}>{d.target}</span>
                      {d.blocking ? "Bloqueante" : "Informativo"}
                      {d.reason ? ` · ${d.reason}` : ""}
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div style={{ display: "flex", gap: "8px", marginTop: "auto", flexWrap: "wrap" }}>
              <button
                type="button"
                className="ed-btn ed-btn-ghost"
                style={{ flex: 1 }}
                onClick={() => void manejarVistaPrompt(tareaInspector.task_id)}
                disabled={cargandoPrompt}
              >
                Ver prompt
              </button>
              {proyecto.role === "OWNER" && tareaInspector.is_active && (
                <button
                  type="button"
                  className="ed-btn ed-btn-primary"
                  style={{ flex: 1 }}
                  onClick={() => manejarAperturaModalPaso(tareaInspector)}
                >
                  {completado ? "Actualizar paso" : "Guardar paso"}
                </button>
              )}
            </div>
          </aside>
        )
      })()}
    </div>
  )
}
