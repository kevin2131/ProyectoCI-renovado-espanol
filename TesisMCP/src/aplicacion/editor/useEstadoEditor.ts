import { useEffect, useMemo, useRef, useState } from "react"
import type {
  ArbolContenidoCapitulo,
  BloqueCapitulo,
  DocumentoCapitulo,
  DetalleInstantaneaCapituloAPI,
  ResumenInstantaneaCapituloAPI,
  EstadoCapitulo,
  ResumenProyecto,
  ComentarioRevision,
  DocumentoFuente,
  TareaRecorrido,
} from "../../api/tipos"

export function bloqueEsIgual(a: BloqueCapitulo, b: BloqueCapitulo): boolean {
  if (a === b) return true
  if (a.id !== b.id || a.type !== b.type) return false
  const estilosIguales =
    JSON.stringify("text_styles" in a ? a.text_styles ?? [] : []) ===
    JSON.stringify("text_styles" in b ? b.text_styles ?? [] : [])
  if (a.type === "heading" && b.type === "heading") {
    return a.level === b.level && a.text === b.text && estilosIguales
  }
  if (
    (a.type === "bullet_list" || a.type === "ordered_list") &&
    a.type === b.type
  ) {
    return (
      a.items.length === b.items.length &&
      a.items.every((item, i) => item === b.items[i]) &&
      estilosIguales
    )
  }
  if (a.type === "data_table" && b.type === "data_table") {
    return (
      a.table_version_id === b.table_version_id &&
      a.result_sha256 === b.result_sha256 &&
      a.caption === b.caption
    )
  }
  if (a.type === "figure" && b.type === "figure") {
    return (
      a.figure_version_id === b.figure_version_id &&
      a.output_sha256 === b.output_sha256 &&
      a.caption === b.caption
    )
  }
  if (
    (a.type === "paragraph" ||
      a.type === "blockquote" ||
      a.type === "code_block") &&
    a.type === b.type
  ) {
    return a.text === b.text && estilosIguales
  }
  return false
}

export function bloquesSonIguales(
  a: BloqueCapitulo[],
  b: BloqueCapitulo[],
): boolean {
  return (
    a === b ||
    (a.length === b.length &&
      a.every((bloque, i) => bloqueEsIgual(bloque, b[i])))
  )
}

export function arbolesContenidoIguales(
  a: ArbolContenidoCapitulo,
  b: ArbolContenidoCapitulo,
): boolean {
  return (
    a === b ||
    (a.schema_version === b.schema_version &&
      bloquesSonIguales(a.blocks, b.blocks))
  )
}
import { listarFuentes } from "../../api/fuentes"
import {
  actualizarLocalizadorCita as actualizarLocalizadorCitaHelper,
  agregarCita,
  citasEfectivas,
  quitarCita,
} from "./citas"
import { useCargaCapitulo } from "./carga"
import { estadoGuardado, obtenerRecursosRecorrido } from "./etiquetas"
import { consultarVersionVigente, guardar } from "./guardado"
import { cambiarCapitulo } from "./operaciones"
import {
  guardarBorradorLocal,
  guardarCapituloActivoLocal,
  leerCapituloActivoLocal,
  limpiarBorradorLocal,
} from "./persistenciaLocal"
import type {
  ContextoEditor,
  CapituloCargado,
  ModoDocumento,
  GuardadoPendiente,
  CitaParaGuardar,
} from "./tipos"
import type { PestañaDerecha } from "./PanelAsistencia"
import { abrirModo, resolverObservacion } from "./versiones"

/**
 * Estado y acciones del editor del capítulo: navegación de capítulos, carga
 * del documento, borrador editable, guardado con verificación de versión,
 * snapshots y observaciones. La vista (VistaEditor) solo consume este bundle;
 * la lógica pesada vive en carga/guardado/versiones y el JSX en los paneles.
 */
export function useEstadoEditor(args: {
  proyecto: ResumenProyecto
  tokenCsrf: string
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>
}) {
  const {
    proyecto,
    tokenCsrf,
    alNoAutorizado,
    alPerderAcceso,
    alActualizarCsrf,
  } = args
  const idProyecto = proyecto.project_id

  const [numerosCapitulo, establecerNumerosCapitulo] = useState<number[]>([])
  const [tareasRecorrido, establecerTareasRecorrido] =
    useState<TareaRecorrido[]>([])
  const [numeroCapitulo, establecerNumeroCapitulo] = useState<number | null>(
    null,
  )
  const [cargado, establecerCargado] = useState<CapituloCargado | null>(null)
  const [borrador, establecerBorrador] =
    useState<ArbolContenidoCapitulo | null>(null)
  const [pendiente, establecerPendiente] = useState<GuardadoPendiente | null>(
    null,
  )
  const [escrituraBloqueada, establecerEscrituraBloqueada] = useState(false)
  const [documentoServidor, establecerDocumentoServidor] =
    useState<DocumentoCapitulo | null>(null)
  const [cargando, establecerCargando] = useState(true)
  const [guardando, establecerGuardando] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [instantaneas, establecerInstantaneas] =
    useState<ResumenInstantaneaCapituloAPI[]>([])
  const [detalleInstantanea, establecerDetalleInstantanea] =
    useState<DetalleInstantaneaCapituloAPI | null>(null)
  const [cargandoVersion, establecerCargandoVersion] = useState(false)
  const [comentarios, establecerComentarios] = useState<ComentarioRevision[]>(
    [],
  )
  const [resolviendoId, establecerResolviendoId] = useState<number | null>(null)
  const [fuentes, establecerFuentes] = useState<DocumentoFuente[] | null>(null)
  const [citasLocales, establecerCitasLocales] =
    useState<CitaParaGuardar[] | null>(null)
  const [modalCita, establecerModalCita] = useState<{
    idBloque: string
    indiceUtf16: number | null
  } | null>(null)
  const [modoDocumento, establecerModoDocumento] =
    useState<ModoDocumento>("borrador")
  const [izquierdaAbierta, establecerIzquierdaAbierta] = useState(false)
  const [derechaAbierta, establecerDerechaAbierta] = useState(true)
  const [pestanaIzquierda, establecerPestanaIzquierda] =
    useState<"estructura" | "fuentes">("estructura")
  const [pestanaDerecha, establecerPestanaDerecha] =
    useState<PestañaDerecha>("asistente")
  const secuenciaCarga = useRef(0)

  const modificado =
    !!cargado &&
    !!borrador &&
    !arbolesContenidoIguales(borrador, cargado.documento.content_tree)
  const citasSucias = citasLocales !== null
  const tieneTrabajoLocal = modificado || citasSucias || pendiente !== null
  const necesitaGuardado =
    modificado ||
    citasSucias ||
    !!cargado?.documento.is_stale ||
    (!!cargado && cargado.documento.revision_id === null)
  const editable =
    !!cargado &&
    !!borrador &&
    !escrituraBloqueada &&
    proyecto.role === "OWNER" &&
    proyecto.permissions.can_edit_document &&
    (cargado.estado.status === "DRAFT" ||
      cargado.estado.status === "CHANGES_REQUESTED")
  const ocupado = cargando || guardando
  const servidorCambio = pendiente !== null && documentoServidor !== null

  // Advertencia de trabajo local sin guardar.
  useEffect(() => {
    if (!tieneTrabajoLocal) return
    const advertir = (evento: BeforeUnloadEvent) => {
      evento.preventDefault()
      evento.returnValue = ""
    }
    window.addEventListener("beforeunload", advertir)
    return () => window.removeEventListener("beforeunload", advertir)
  }, [tieneTrabajoLocal])

  // Capítulos con número y tareas a partir del recorrido activo (igual que VistaRevision).
  useEffect(() => {
    let vigente = true
    obtenerRecursosRecorrido(idProyecto).then(({ numeros, tareas }) => {
      if (!vigente) return
      establecerNumerosCapitulo(numeros)
      establecerTareasRecorrido(tareas)
      const capUrlCrudo = new URLSearchParams(window.location.search).get(
        "capitulo",
      )
      const capUrl = capUrlCrudo ? Number(capUrlCrudo) : NaN
      const capGuardado = leerCapituloActivoLocal(idProyecto)
      const inicial =
        Number.isInteger(capUrl) && numeros.includes(capUrl)
          ? capUrl
          : capGuardado !== null && numeros.includes(capGuardado)
            ? capGuardado
            : numeros.length > 0
              ? numeros[0]
              : null
      establecerNumeroCapitulo(inicial)
      if (numeros.length === 0) establecerCargando(false)
    })
    return () => {
      vigente = false
    }
  }, [idProyecto, establecerCargando])

  useEffect(() => {
    if (numeroCapitulo !== null) {
      guardarCapituloActivoLocal(idProyecto, numeroCapitulo)
    }
  }, [idProyecto, numeroCapitulo])

  // Fuentes reales para el panel izquierdo (pestaña Fuentes).
  useEffect(() => {
    let vigente = true
    listarFuentes(idProyecto)
      .then((lista) => {
        if (vigente) establecerFuentes(lista)
      })
      .catch(() => {
        if (vigente) establecerFuentes(null)
      })
    return () => {
      vigente = false
    }
  }, [idProyecto])

  // Persiste borrador no guardado en sessionStorage para sobrevivir cambios de vista en SPA.
  useEffect(() => {
    if (
      numeroCapitulo === null ||
      !cargado ||
      !borrador ||
      cargado.documento.chapter_no !== numeroCapitulo
    ) {
      return
    }
    if (modificado || citasSucias) {
      guardarBorradorLocal(idProyecto, numeroCapitulo, {
        revision_id: cargado.documento.revision_id ?? null,
        document_version: cargado.documento.document_version,
        borrador,
        citasLocales,
      })
    } else {
      limpiarBorradorLocal(idProyecto, numeroCapitulo)
    }
  }, [
    idProyecto,
    numeroCapitulo,
    cargado,
    borrador,
    citasLocales,
    modificado,
    citasSucias,
  ])

  const { cargarCapitulo } = useCargaCapitulo({
    idProyecto,
    alNoAutorizado,
    alPerderAcceso,
    secuenciaCarga: secuenciaCarga,
    establecerCargando: establecerCargando,
    establecerError: establecerError,
    establecerAviso: establecerAviso,
    establecerPendiente: establecerPendiente,
    establecerEscrituraBloqueada: establecerEscrituraBloqueada,
    establecerDocumentoServidor: establecerDocumentoServidor,
    establecerDetalleInstantanea: establecerDetalleInstantanea,
    establecerModoDocumento: establecerModoDocumento,
    establecerCargado: establecerCargado,
    establecerBorrador: establecerBorrador,
    establecerCitasLocales: establecerCitasLocales,
    establecerInstantaneas: establecerInstantaneas,
    establecerComentarios: establecerComentarios,
  })

  useEffect(() => {
    if (numeroCapitulo === null) return
    void cargarCapitulo(numeroCapitulo)
  }, [numeroCapitulo, cargarCapitulo])

  const citasPorBloque = useMemo(() => {
    const map = new Map<string, CitaParaGuardar[]>()
    for (const cita of citasEfectivas(cargado, citasLocales)) {
      map.set(cita.block_id, [...(map.get(cita.block_id) ?? []), cita])
    }
    return map
  }, [cargado, citasLocales])

  // Contexto del render vigente: lo consumen las acciones al producirse el
  // evento, con los mismos valores que un cierre en línea del render actual.
  const contexto: ContextoEditor = {
    proyecto,
    tokenCsrf,
    numeroCapitulo,
    cargado: cargado,
    borrador: borrador,
    pendiente: pendiente,
    citasLocales,
    ocupado: ocupado,
    editable: editable,
    necesitaGuardado: necesitaGuardado,
    tieneTrabajoLocal: tieneTrabajoLocal,
    modoDocumento,
    instantaneas,
    resolviendoId,
    secuenciaCarga: secuenciaCarga,
    cargarCapitulo,
    alNoAutorizado: alNoAutorizado,
    alPerderAcceso: alPerderAcceso,
    alActualizarCsrf: alActualizarCsrf,
    establecerCargado: establecerCargado,
    establecerBorrador: establecerBorrador,
    establecerPendiente: establecerPendiente,
    establecerEscrituraBloqueada: establecerEscrituraBloqueada,
    establecerDocumentoServidor: establecerDocumentoServidor,
    establecerCargando: establecerCargando,
    establecerGuardando: establecerGuardando,
    establecerError: establecerError,
    establecerAviso: establecerAviso,
    establecerInstantaneas: establecerInstantaneas,
    establecerDetalleInstantanea: establecerDetalleInstantanea,
    establecerCargandoVersion: establecerCargandoVersion,
    establecerComentarios: establecerComentarios,
    establecerResolviendoId: establecerResolviendoId,
    establecerModoDocumento: establecerModoDocumento,
    establecerNumeroCapitulo: establecerNumeroCapitulo,
    establecerCitasLocales: establecerCitasLocales,
  }

  const ejecutarGuardado = () => {
    void guardar(contexto)
  }
  const ejecutarConsulta = () => {
    void consultarVersionVigente(contexto)
  }
  const abrirVersion = (modo: ModoDocumento, idInstantanea?: string) => {
    void abrirModo(contexto, modo, idInstantanea)
  }
  const resolver = (c: ComentarioRevision) => {
    void resolverObservacion(contexto, c)
  }
  const recargarBorrador = () => {
    if (
      !tieneTrabajoLocal ||
      window.confirm(
        "Se descartarán los cambios locales o el intento pendiente. ¿Recargar del servidor?",
      )
    ) {
      if (numeroCapitulo !== null) {
        limpiarBorradorLocal(idProyecto, numeroCapitulo)
      }
      void cargarCapitulo(numeroCapitulo as number)
    }
  }

  const insertarCita = (idBloque: string, indiceUtf16: number | null) => {
    establecerModalCita({ idBloque: idBloque, indiceUtf16 })
  }
  const confirmarCita = (idFuente: string, localizador: string) => {
    if (!modalCita) return
    agregarCita({
      cargado: cargado,
      borrador: borrador,
      citasLocales,
      idBloque: modalCita.idBloque,
      indiceUtf16: modalCita.indiceUtf16,
      idFuente,
      locator: localizador,
      establecerCitasLocales: establecerCitasLocales,
      establecerPendiente: establecerPendiente,
      establecerAviso: establecerAviso,
    })
    establecerModalCita(null)
  }
  const insertarCitaDirecta = (
    idBloque: string,
    indiceUtf16: number | null,
    idFuente: string,
    localizador = "",
  ) => {
    agregarCita({
      cargado,
      borrador,
      citasLocales,
      idBloque,
      indiceUtf16,
      idFuente,
      locator: localizador,
      establecerCitasLocales,
      establecerPendiente,
      establecerAviso,
    })
  }
  const retirarCita = (idGrupo: string) => {
    quitarCita({
      cargado: cargado,
      citasLocales,
      idGrupo: idGrupo,
      establecerCitasLocales: establecerCitasLocales,
      establecerPendiente: establecerPendiente,
      establecerAviso: establecerAviso,
    })
  }
  const actualizarLocalizadorCita = (
    idGrupo: string,
    idFuente: string,
    locator: string,
  ) => {
    actualizarLocalizadorCitaHelper({
      cargado,
      citasLocales,
      idGrupo,
      idFuente,
      locator,
      establecerCitasLocales,
      establecerPendiente,
      establecerAviso,
    })
  }

  const abiertas = comentarios.filter((c) => c.status === "OPEN").length
  const modoSoloLectura = modoDocumento !== "borrador" || !editable
  const estadoGuardadoTexto = estadoGuardado({
    guardando: guardando,
    dirty: modificado || citasSucias,
    pendiente: pendiente,
    escrituraBloqueada: escrituraBloqueada,
    cambioServidor: servidorCambio,
    aviso: aviso,
  })

  return {
    numerosCapitulo,
    tareasRecorrido,
    numeroCapitulo,
    fuentes,
    cargado: cargado,
    borrador: borrador,
    pendiente: pendiente,
    tieneTrabajoLocal: tieneTrabajoLocal,
    documentoServidor: documentoServidor,
    modoDocumento,
    detalleInstantanea: detalleInstantanea,
    cargandoVersion,
    cargando: cargando,
    guardando: guardando,
    errorLocal: errorLocal,
    establecerError: establecerError,
    aviso: aviso,
    instantaneas: instantaneas,
    comentarios,
    resolviendoId,
    citasLocales,
    citasPorBloque,
    citasSucias,
    modalCita,
    abiertas,
    necesitaGuardado: necesitaGuardado,
    editable: editable,
    ocupado: ocupado,
    modoSoloLectura,
    estadoGuardadoTexto,
    panelIzquierdoAbierto: izquierdaAbierta,
    establecerPanelIzquierdoAbierto: establecerIzquierdaAbierta,
    panelDerechoAbierto: derechaAbierta,
    establecerPanelDerechoAbierto: establecerDerechaAbierta,
    pestanaIzquierda: pestanaIzquierda,
    establecerPestanaIzquierda: establecerPestanaIzquierda,
    pestanaDerecha: pestanaDerecha,
    establecerPestanaDerecha: establecerPestanaDerecha,
    // setters que la vista enlaza a las operaciones de bloques del borrador
    establecerBorrador: establecerBorrador,
    establecerCitasLocales: establecerCitasLocales,
    establecerPendiente: establecerPendiente,
    establecerAviso: establecerAviso,
    cambiar: (numero: number) => cambiarCapitulo(contexto, numero),
    ejecutarGuardado,
    ejecutarConsulta,
    abrirVersion,
    resolver,
    recargarBorrador,
    insertarCita,
    confirmarCita,
    insertarCitaDirecta,
    actualizarLocalizadorCita,
    retirarCita,
    cerrarModalCita: () => establecerModalCita(null),
  }
}
