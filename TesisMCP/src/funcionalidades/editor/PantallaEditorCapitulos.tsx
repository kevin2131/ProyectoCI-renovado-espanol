import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import { ErrorAPI } from "../../api/cliente"
import { obtenerDocumentoCapitulo, obtenerEstadoCapitulo, guardarDocumentoCapitulo } from "../../api/capitulos"
import { descargarCapituloAprobadoDOCX, descargarBorradorCapituloDOCX, type EstiloExportacion } from "../../api/exportaciones"
import SelectorArtefactos from "./SelectorArtefactos"
import type { EleccionArtefacto } from "./SelectorArtefactos"
import type { BloqueCapitulo, CitaCapitulo, ArbolContenidoCapitulo, DocumentoCapitulo, EstadoCapitulo, ResumenProyecto, UsuarioSesion } from "../../api/tipos"
import { vistaPreviaTextoBorrador, motivoDocumentoNoAdmitido } from "./documento_editor"

interface PropiedadesPantallaEditorCapitulos {
  proyecto: ResumenProyecto; usuario: UsuarioSesion; tokenCsrf: string
  alVolver: () => void; alNoAutorizado: () => void; alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>; alCerrarSesion: () => Promise<void>
}
type CapituloCargado = { estado: EstadoCapitulo; documento: DocumentoCapitulo }
type CitaParaGuardar = { group_id: string; block_id: string; position: number; sources: Array<{ source_id: string; locator: string }> }
type GuardadoPendiente = { content_tree: ArbolContenidoCapitulo; citations: CitaParaGuardar[]; expected_version: number; idempotency_key: string }
const CAPITULOS_DISPONIBLES = [1, 2, 3, 4, 5, 6, 7] // La cantidad real de pasos se deriva hoy del catálogo.

function esArtefacto(bloque: BloqueCapitulo): bloque is Extract<BloqueCapitulo, { type: "data_table" | "figure" }> {
  return bloque.type === "data_table" || bloque.type === "figure"
}
function citasEditables(citas: CitaCapitulo[] | undefined): CitaParaGuardar[] {
  return (citas ?? []).map(({ group_id, block_id, position, sources }) => ({
    group_id, block_id, position, sources: sources.map(({ source_id, locator }) => ({ source_id, locator })),
  }))
}
function mismosAnclajesCitas(izquierda: CitaCapitulo[] | undefined, derecha: CitaCapitulo[] | undefined): boolean {
  const ordenarCitas = (citas: CitaCapitulo[] | undefined) => citasEditables(citas)
    .sort((a, b) => a.group_id.localeCompare(b.group_id))
  return JSON.stringify(ordenarCitas(izquierda)) === JSON.stringify(ordenarCitas(derecha))
}

export default function PantallaEditorCapitulos({ proyecto, usuario, tokenCsrf, alVolver, alNoAutorizado, alPerderAcceso, alActualizarCsrf, alCerrarSesion }: PropiedadesPantallaEditorCapitulos) {
  const [numeroCapitulo, establecerNumeroCapitulo] = useState(1)
  const [cargado, establecerCargado] = useState<CapituloCargado | null>(null)
  const [borrador, establecerBorrador] = useState<ArbolContenidoCapitulo | null>(null)
  const [cargando, establecerCargando] = useState(true)
  const [guardando, establecerGuardando] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [pendiente, establecerPendiente] = useState<GuardadoPendiente | null>(null)
  const [escrituraBloqueada, establecerEscrituraBloqueada] = useState(false)
  const [versionServidor, establecerVersionServidor] = useState<string | null>(null)
  const [documentoServidor, establecerDocumentoServidor] = useState<DocumentoCapitulo | null>(null)
  const [estiloExportacion, establecerEstiloExportacion] = useState<EstiloExportacion>(() => {
    try { return localStorage.getItem(`tesismcp:export-style:${proyecto.project_id}`) === "IEEE" ? "IEEE" : "APA_7" }
    catch { return "APA_7" }
  })
  const [selectorArtefactos, establecerSelectorArtefactos] = useState<"data_table" | "figure" | null>(null)
  const secuenciaCarga = useRef(0)
  const modificado = !!cargado && !!borrador && JSON.stringify(borrador) !== JSON.stringify(cargado.documento.content_tree)
  const tieneTrabajoLocal = modificado || pendiente !== null
  const necesitaGuardado = modificado || !!cargado?.documento.is_stale || (!!cargado && cargado.documento.revision_id === null)
  const editable = !!cargado && !!borrador && !escrituraBloqueada && proyecto.role === "OWNER" && proyecto.permissions.can_edit_document
    && (cargado.estado.status === "DRAFT" || cargado.estado.status === "CHANGES_REQUESTED")
  const ocupado = cargando || guardando

  useEffect(() => {
    if (!tieneTrabajoLocal) return
    const advertir = (evento: BeforeUnloadEvent) => { evento.preventDefault(); evento.returnValue = "" }
    window.addEventListener("beforeunload", advertir)
    return () => window.removeEventListener("beforeunload", advertir)
  }, [tieneTrabajoLocal])

  const cargarCapitulo = useCallback(async (numeroLocal: number) => {
    const secuencia = ++secuenciaCarga.current
    establecerCargando(true); establecerError(null); establecerAviso(null); establecerPendiente(null); establecerEscrituraBloqueada(false); establecerVersionServidor(null); establecerDocumentoServidor(null)
    try {
      const [estadoLocal, documentoLocal] = await Promise.all([
        obtenerEstadoCapitulo(proyecto.project_id, numeroLocal), obtenerDocumentoCapitulo(proyecto.project_id, numeroLocal),
      ])
      if (secuencia !== secuenciaCarga.current) return
      if (estadoLocal.chapter_no !== numeroLocal || documentoLocal.chapter_no !== numeroLocal) throw new Error("El backend respondió con otro capítulo.")
      const noAdmitido = motivoDocumentoNoAdmitido(documentoLocal)
      establecerCargado({ estado: estadoLocal, documento: documentoLocal })
      establecerBorrador(noAdmitido ? null : structuredClone(documentoLocal.content_tree))
      if (noAdmitido) establecerError(noAdmitido)
    } catch (causa) {
      if (secuencia !== secuenciaCarga.current) return
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
      establecerCargado(null); establecerBorrador(null); establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el capítulo.")
    } finally { if (secuencia === secuenciaCarga.current) establecerCargando(false) }
  }, [proyecto.project_id, alNoAutorizado, alPerderAcceso])
  useEffect(() => { void cargarCapitulo(numeroCapitulo) }, [numeroCapitulo, cargarCapitulo])

  const citasPorBloque = useMemo(() => {
    const map = new Map<string, CitaCapitulo[]>()
    for (const citaLocal of cargado?.documento.citations ?? []) map.set(citaLocal.block_id, [...(map.get(citaLocal.block_id) ?? []), citaLocal])
    return map
  }, [cargado])

  function establecerBloque(idBloque: string, actualizacionLocal: (bloque: BloqueCapitulo) => BloqueCapitulo) {
    establecerBorrador((arbol) => arbol ? { ...arbol, blocks: arbol.blocks.map((bloque) => bloque.id === idBloque ? actualizacionLocal(bloque) : bloque) } : arbol)
    establecerPendiente(null); establecerAviso(null)
  }
  function agregarBloque(tipoLocalParametro: "heading" | "paragraph" | "blockquote" | "code_block" | "bullet_list" | "ordered_list") {
    if (!borrador) return
    const bloque: BloqueCapitulo = tipoLocalParametro === "heading" ? { type: tipoLocalParametro, id: crypto.randomUUID(), level: 2, text: "Nuevo encabezado" }
      : tipoLocalParametro === "bullet_list" || tipoLocalParametro === "ordered_list" ? { type: tipoLocalParametro, id: crypto.randomUUID(), items: ["Nuevo elemento"] }
        : { type: tipoLocalParametro, id: crypto.randomUUID(), text: tipoLocalParametro === "code_block" ? "" : "Nuevo texto" }
    establecerBorrador({ ...borrador, blocks: [...borrador.blocks, bloque] }); establecerPendiente(null)
  }
  function agregarBloqueArtefacto(tipoLocalParametro: "data_table" | "figure") {
    if (!borrador || !editable || ocupado || borrador.blocks.length >= 1000) return
    establecerSelectorArtefactos(tipoLocalParametro)
  }
  function insertarArtefacto(eleccion: EleccionArtefacto) {
    if (!borrador || !editable || ocupado || borrador.blocks.length >= 1000 || eleccion.type !== selectorArtefactos) return
    const identificador = crypto.randomUUID()
    const bloque: BloqueCapitulo = eleccion.type === "data_table"
      ? { type: "data_table", id: identificador, table_version_id: eleccion.version.version_id,
          result_sha256: eleccion.version.result_sha256, caption: eleccion.caption }
      : { type: "figure", id: identificador, figure_version_id: eleccion.version.version_id,
          output_sha256: eleccion.version.output_sha256, caption: eleccion.caption }
    establecerBorrador({ ...borrador, schema_version: borrador.schema_version, blocks: [...borrador.blocks, bloque] })
    establecerPendiente(null)
    establecerAviso(null)
    establecerSelectorArtefactos(null)
  }
  async function manejarExportacionRapidaBorrador() {
    try {
      if (modificado || !cargado?.documento.revision_id) {
        establecerError("Guarda primero la versión vigente del capítulo para exportar ese contenido.")
        return
      }
      establecerAviso(`Generando capítulo DOCX con perfil ${estiloExportacion === "IEEE" ? "IEEE" : "APA 7"}…`)
      const nombre = await descargarBorradorCapituloDOCX(proyecto.project_id, numeroCapitulo, estiloExportacion)
      establecerAviso(`Borrador descargado como '${nombre}'.`)
    } catch (errorCapturado) {
      establecerError(errorCapturado instanceof Error ? errorCapturado.message : "Error al descargar borrador DOCX.")
    }
  }
  async function manejarExportacionRapidaAprobado() {
    try {
      establecerAviso(`Generando capítulo ${numeroCapitulo} aprobado DOCX...`)
      const nombre = await descargarCapituloAprobadoDOCX(proyecto.project_id, numeroCapitulo, estiloExportacion)
      establecerAviso(`Capítulo ${numeroCapitulo} descargado como '${nombre}'.`)
    } catch (errorCapturado) {
      establecerError(errorCapturado instanceof Error ? errorCapturado.message : `No se pudo descargar el capítulo ${numeroCapitulo}. Asegúrate de que el asesor lo haya aprobado formalmente.`)
    }
  }
  function moverBloque(indice: number, desplazamientoCambio: -1 | 1) {
    if (!borrador) return
    const destino = indice + desplazamientoCambio
    if (destino < 0 || destino >= borrador.blocks.length) return
    const bloques = [...borrador.blocks]; [bloques[indice], bloques[destino]] = [bloques[destino], bloques[indice]]
    establecerBorrador({ ...borrador, blocks: bloques }); establecerPendiente(null)
  }
  function cambiarCapituloLocal(numeroLocal: number) {
    if (numeroLocal === numeroCapitulo) return
    if (tieneTrabajoLocal && !window.confirm("Hay cambios sin guardar o un guardado pendiente de confirmar. Al cambiar de capítulo se descartará el borrador. ¿Continuar?")) return
    secuenciaCarga.current += 1
    establecerSelectorArtefactos(null)
    establecerCargado(null); establecerBorrador(null)
    establecerNumeroCapitulo(numeroLocal)
  }
  async function guardar() {
    if (!cargado || !borrador || !editable || ocupado || !necesitaGuardado) return
    const intentoLocal = pendiente ?? {
      content_tree: structuredClone(borrador), citations: citasEditables(cargado.documento.citations),
      expected_version: cargado.documento.document_version, idempotency_key: crypto.randomUUID(),
    }
    establecerPendiente(intentoLocal); establecerGuardando(true); establecerError(null); establecerAviso(null)
    let envioConfirmado = false
    try {
      const resultado = await guardarDocumentoCapitulo(proyecto.project_id, numeroCapitulo, intentoLocal, tokenCsrf)
      envioConfirmado = true
      // El reintento idempotente puede devolver una revisión histórica si hubo otro guardado después.
      const [estadoLocal, actual] = await Promise.all([
        obtenerEstadoCapitulo(proyecto.project_id, numeroCapitulo), obtenerDocumentoCapitulo(proyecto.project_id, numeroCapitulo),
      ])
      if (actual.revision_id !== resultado.revision_id) {
        establecerEscrituraBloqueada(true)
        establecerVersionServidor(`Versión vigente ${actual.document_version} · ${estadoLocal.status}`)
        establecerDocumentoServidor(actual)
        establecerError("El servidor confirmó tu intento, pero existe una versión posterior. Se conserva tu borrador para revisarlo antes de continuar.")
        return
      }
      const noAdmitido = motivoDocumentoNoAdmitido(actual)
      if (noAdmitido) {
        establecerEscrituraBloqueada(true); establecerError(noAdmitido); return
      }
      establecerCargado({ estado: estadoLocal, documento: actual })
      establecerBorrador(structuredClone(actual.content_tree)); establecerPendiente(null); establecerVersionServidor(null); establecerDocumentoServidor(null)
      establecerEscrituraBloqueada(estadoLocal.status !== "DRAFT" && estadoLocal.status !== "CHANGES_REQUESTED")
      establecerAviso(resultado.idempotent ? "El servidor confirmó este intento y su versión vigente." : "Cambios guardados y versión vigente comprobada.")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) { alNoAutorizado(); return }
      if (causa instanceof ErrorAPI && causa.status === 404) { alPerderAcceso(); return }
      if (envioConfirmado) {
        establecerEscrituraBloqueada(true)
        establecerError("El servidor confirmó el guardado, pero no se pudo consultar la versión vigente. Conservamos el intento para revalidarlo.")
      } else if (causa instanceof ErrorAPI && causa.kind === "csrf") {
        try { await alActualizarCsrf() } catch { /* conservar borrador */ }
        establecerError("Falló la protección CSRF. El borrador se conserva; vuelve a guardar para reintentar.")
      } else if (causa instanceof ErrorAPI && causa.status === 409) {
        establecerEscrituraBloqueada(true)
        establecerError("El documento cambió en el servidor o ya no admite edición. Tu borrador se conserva; recarga solo si deseas descartarlo.")
      } else if (causa instanceof ErrorAPI && causa.kind === "permission") {
        establecerEscrituraBloqueada(true)
        establecerError("Ya no tienes permiso para modificar este documento. El borrador se conserva solo en esta página.")
      } else establecerError(causa instanceof Error ? causa.message : "No se confirmó el guardado. El borrador se conserva.")
    } finally { establecerGuardando(false) }
  }
  async function comprobarVersionServidor() {
    if (!cargado || !borrador || ocupado) return
    establecerCargando(true)
    try {
      const [estadoLocal, actual] = await Promise.all([
        obtenerEstadoCapitulo(proyecto.project_id, numeroCapitulo), obtenerDocumentoCapitulo(proyecto.project_id, numeroCapitulo),
      ])
      establecerVersionServidor(`Versión vigente ${actual.document_version} · ${estadoLocal.status}`)
      establecerDocumentoServidor(actual)
      const mismoArbolLocal = JSON.stringify(actual.content_tree) === JSON.stringify(borrador)
      const mismasCitasLocales = mismosAnclajesCitas(actual.citations, cargado.documento.citations)
      const baseAunVigente = actual.revision_id === cargado?.documento.revision_id
        && actual.document_version === cargado.documento.document_version
      if (mismoArbolLocal && mismasCitasLocales && (!pendiente || !baseAunVigente) && !motivoDocumentoNoAdmitido(actual)) {
        establecerCargado({ estado: estadoLocal, documento: actual }); establecerBorrador(structuredClone(actual.content_tree)); establecerPendiente(null); establecerDocumentoServidor(null)
        establecerEscrituraBloqueada(estadoLocal.status !== "DRAFT" && estadoLocal.status !== "CHANGES_REQUESTED")
        establecerError(null); establecerAviso("El contenido local coincide con la versión vigente del servidor.")
      } else if (baseAunVigente && (estadoLocal.status === "DRAFT" || estadoLocal.status === "CHANGES_REQUESTED")) {
        establecerEscrituraBloqueada(false)
        establecerError("El servidor aún muestra la versión anterior. Puedes reintentar el mismo guardado con su clave conservada.")
      } else {
        establecerEscrituraBloqueada(true)
        establecerError("La versión vigente difiere de tu borrador. Este sigue local; recarga solo si aceptas descartarlo.")
      }
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) { alNoAutorizado(); return }
      if (causa instanceof ErrorAPI && causa.status === 404) { alPerderAcceso(); return }
      establecerError(causa instanceof Error ? causa.message : "No se pudo consultar la versión vigente.")
    } finally { establecerCargando(false) }
  }
  async function cerrarSesion() {
    if (guardando) return
    if (tieneTrabajoLocal && !window.confirm("Tienes cambios sin guardar o pendientes de confirmar. Cerrar sesión descartará el borrador. ¿Continuar?")) return
    try { await alCerrarSesion() } catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo cerrar la sesión.") }
  }

  return <div className="conectado-aplicacion-contenedor editor-aplicacion-contenedor">
    <aside className="barra-lateral conectado-barra-lateral">
      <div className="marca"><div className="marca-marca" aria-hidden="true">T</div><div><b>TesIA</b><span>Espacio académico</span></div></div>
      <div className="conectado-proyecto-barra-lateral"><span className="sobretitulo">PROYECTO ACTIVO</span><strong>{proyecto.name}</strong><span>{proyecto.role === "OWNER" ? "Tesista" : "Asesor"}</span></div>
      <div className="barra-lateral-inferior"><button className="navegacion-elemento conectado-cambio-proyecto" disabled={guardando} onClick={() => { if (!tieneTrabajoLocal || window.confirm("Se descartará el borrador local o el guardado pendiente de confirmar. ¿Volver al proyecto?")) alVolver() }}>Volver al proyecto</button><div className="perfil"><div className="avatar">{(usuario.display_name || usuario.email).slice(0, 1).toUpperCase()}</div><div><b>{usuario.display_name || usuario.email}</b><span>{proyecto.role === "OWNER" ? "Tesista" : "Asesor"}</span></div></div></div>
    </aside>
    <div className="aplicacion-principal"><header className="barra-superior"><div className="ruta-navegacion"><span>{proyecto.name}</span><strong>Editor de capítulos</strong></div><div className="superior-acciones"><span className="real-conexion-insignia"><i />API conectada</span><button className="boton boton-secundario" disabled={guardando} onClick={() => void cerrarSesion()}>Cerrar sesión</button></div></header>
      <main className="capitulo-editor-pagina">
        <div className="capitulo-editor-titulo"><div><span className="sobretitulo azul">DOCUMENTO VERSIONADO</span><h1>Editor del capítulo</h1><p>Edición por bloques conectada al documento canónico del proyecto.</p></div><div className="capitulo-editor-preferencias"><label className="capitulo-selector">Capítulo<select value={numeroCapitulo} disabled={ocupado} onChange={(evento) => cambiarCapituloLocal(Number(evento.target.value))}>{CAPITULOS_DISPONIBLES.map((numeroLocal) => <option key={numeroLocal} value={numeroLocal}>{numeroLocal}</option>)}</select></label><label className="capitulo-selector">Formato de exportación<select value={estiloExportacion} onChange={(evento) => { const valor = evento.target.value as EstiloExportacion; establecerEstiloExportacion(valor); try { localStorage.setItem(`tesismcp:export-style:${proyecto.project_id}`, valor) } catch { /* La preferencia vive en memoria si el navegador bloquea almacenamiento. */ } }}><option value="APA_7">APA 7.ª edición</option><option value="IEEE">IEEE · dos columnas</option></select></label></div><p className="capitulo-formato-ayuda">{estiloExportacion === "IEEE" ? "IEEE: cuerpo a dos columnas, Times New Roman 10 pt y espacio sencillo. Se exportan citas numéricas y referencias disponibles." : "APA 7: una columna, Times New Roman 12 pt, doble espacio y referencias autor-fecha."} La plataforma aplica este perfil base al capítulo; verifica los metadatos y las reglas específicas de tu institución/publicación antes de entregar.</p></div>
        {errorLocal && <div className="capitulo-alerta" role="alert">{errorLocal}</div>}{aviso && <div className="capitulo-aviso" role="status">{aviso}</div>}
        {versionServidor && <div className="capitulo-informacion" role="status">{versionServidor}</div>}
        {cargando && <section className="capitulo-vacio" role="status"><IndicadorCarga>Cargando estado y documento del capítulo…</IndicadorCarga></section>}
        {!cargando && cargado && !borrador && <section className="capitulo-vacio"><p>Documento en solo lectura: este editor no reconoce toda su estructura.</p><pre className="capitulo-no-admitido-texto">{cargado.documento.content_md}</pre></section>}
        {!cargando && cargado && borrador && <>
          <section className="capitulo-estado-fila"><span className={`estado ${cargado.estado.status === "APPROVED" ? "estado-exito" : cargado.estado.status === "READY" ? "estado-violeta" : "estado-azul"}`}>{cargado.estado.status}</span><span>Versión {cargado.documento.document_version}</span><span>{cargado.documento.is_legacy_projection ? "Proyección de revisiones anteriores" : cargado.documento.revision_no ? `Revisión ${cargado.documento.revision_no}` : "Sin revisión guardada"}</span>{modificado ? <strong className="capitulo-modificado">Cambios sin guardar</strong> : <span className="capitulo-guardado">{aviso ? "Confirmado por el servidor" : "Sin cambios locales"}</span>}</section>
          {cargado.documento.is_stale && <div className="capitulo-alerta" role="status">El documento se creó con un estado anterior del proyecto. Revisa su contenido antes de enviarlo a revisión.</div>}
          {!editable && <div className="capitulo-alerta" role="status">{proyecto.role !== "OWNER" ? "El asesor puede consultar el documento, pero no editarlo." : "Este capítulo está en estado de solo lectura."}</div>}
          {cargado.documento.is_legacy_projection && <div className="capitulo-informacion">El texto procede de revisiones anteriores. Al guardar, el backend creará la primera revisión del documento canónico.</div>}
          {documentoServidor && <section className="capitulo-comparar" aria-label="Comparación de versiones"><div><h2>Versión vigente del servidor</h2><small>Versión {documentoServidor.document_version} · {documentoServidor.citations?.length ?? 0} grupos de citas</small><pre>{documentoServidor.content_md}</pre></div><div><h2>Tu borrador local</h2><small>{cargado.documento.citations?.length ?? 0} grupos de citas heredados del borrador</small><pre>{vistaPreviaTextoBorrador(borrador)}</pre></div></section>}
          {borrador.blocks.length === 0 && <section className="capitulo-vacio">Este capítulo aún no tiene texto guardado.</section>}
          <section className="capitulo-bloque-lista" aria-label="Bloques del documento">{borrador.blocks.map((bloque, indice) => {
            const citasLocalesAux = citasPorBloque.get(bloque.id) ?? []; const citado = citasLocalesAux.length > 0
            return <article className="capitulo-bloque-tarjeta" key={bloque.id}>
              <div className="capitulo-bloque-barra-herramientas"><span>{esArtefacto(bloque) ? bloque.type === "data_table" ? "Tabla vinculada" : "Figura vinculada" : bloque.type.replace(/_/g, " ")}{citado && <b className="cita-bloqueo"> · cita anclada</b>}{esArtefacto(bloque) && <b className="cita-bloqueo"> · artefacto protegido</b>}</span><div><button aria-label="Mover bloque arriba" disabled={!editable || ocupado || indice === 0} onClick={() => moverBloque(indice, -1)}>↑</button><button aria-label="Mover bloque abajo" disabled={!editable || ocupado || indice === borrador.blocks.length - 1} onClick={() => moverBloque(indice, 1)}>↓</button><button aria-label="Eliminar bloque" title={esArtefacto(bloque) ? "Los artefactos vinculados se preservan en este paso" : citado ? "No se puede eliminar mientras tenga citas" : "Eliminar bloque"} disabled={!editable || ocupado || citado || esArtefacto(bloque)} onClick={() => { if (borrador && !esArtefacto(bloque) && !citado) { establecerBorrador({ ...borrador, blocks: borrador.blocks.filter((elemento) => elemento.id !== bloque.id) }); establecerPendiente(null) } }}>×</button></div></div>
              {esArtefacto(bloque) ? <div className="capitulo-artefacto"><b>{bloque.type === "data_table" ? "Tabla" : "Figura"}: {bloque.caption}</b><small>Artefacto preservado · {bloque.type === "data_table" ? bloque.table_version_id : bloque.figure_version_id}</small></div>
                : bloque.type === "heading" ? <div className="capitulo-titulo-campos"><select aria-label="Nivel del encabezado" value={bloque.level} disabled={!editable || ocupado || citado} onChange={(evento) => establecerBloque(bloque.id, (elemento) => elemento.type === "heading" ? { ...elemento, level: Number(evento.target.value) } : elemento)}>{[1, 2, 3, 4, 5, 6].map((nivelLocal) => <option key={nivelLocal} value={nivelLocal}>Nivel {nivelLocal}</option>)}</select><textarea aria-label="Texto del encabezado" value={bloque.text} maxLength={20000} disabled={!editable || ocupado || citado} onChange={(evento) => establecerBloque(bloque.id, (elemento) => elemento.type === "heading" ? { ...elemento, text: evento.target.value } : elemento)} /></div>
                  : "items" in bloque ? <textarea aria-label="Elementos de lista, uno por línea" value={bloque.items.join("\n")} disabled={!editable || ocupado} onChange={(evento) => establecerBloque(bloque.id, (elemento) => "items" in elemento ? { ...elemento, items: evento.target.value.split("\n") } : elemento)} />
                    : <textarea aria-label="Texto del bloque" value={bloque.text} maxLength={20000} disabled={!editable || ocupado || citado} onChange={(evento) => establecerBloque(bloque.id, (elemento) => "text" in elemento ? { ...elemento, text: evento.target.value } : elemento)} />}
              {citado && <div className="capitulo-citas"><b>Citas y anclas conservadas</b>{citasLocalesAux.map((citaLocal) => <div key={citaLocal.group_id}>Posición {citaLocal.position}: {citaLocal.sources.map((fuente) => { const tituloLocal = fuente.reference?.title; return `${typeof tituloLocal === "string" ? tituloLocal : fuente.source_id}${fuente.locator ? ` · ${fuente.locator}` : ""}` }).join("; ")}</div>)}<small>El texto está bloqueado para no desplazar el offset Unicode de la cita.</small></div>}
            </article>
          })}</section>
          {editable && <div className="capitulo-editor-acciones"><div className="capitulo-agregar-acciones">{([[
            "heading", "Encabezado"], ["paragraph", "Párrafo"], ["blockquote", "Cita textual"],
            ["code_block", "Código"], ["bullet_list", "Lista"], ["ordered_list", "Lista numerada"],
          ] as const).map(([type, label]) => <button key={type} className="boton boton-secundario" disabled={ocupado || borrador.blocks.length >= 1000} onClick={() => agregarBloque(type)}>+ {label}</button>)}<button className="boton boton-secundario" disabled={ocupado || borrador.blocks.length >= 1000} onClick={() => agregarBloqueArtefacto("data_table")}>+ Tabla</button><button className="boton boton-secundario" disabled={ocupado || borrador.blocks.length >= 1000} onClick={() => agregarBloqueArtefacto("figure")}>+ Figura</button></div><div className="capitulo-guardar-y-exportacion"><button className="boton boton-secundario" disabled={ocupado || modificado || !cargado.documento.revision_id} onClick={() => void manejarExportacionRapidaBorrador()} title="Exporta la versión guardada de este capítulo con el perfil seleccionado">Exportar DOCX · {estiloExportacion === "IEEE" ? "IEEE" : "APA 7"}</button>          <button className="boton boton-principal" disabled={ocupado || !necesitaGuardado} onClick={() => void guardar()}>{guardando ? <IndicadorCarga>Guardando…</IndicadorCarga> : pendiente ? "Reintentar guardado" : "Guardar versión"}</button></div></div>}
          {cargado.estado.status === "APPROVED" && <div className="capitulo-guardar-y-exportacion"><button className="boton boton-secundario" disabled={ocupado} onClick={() => void manejarExportacionRapidaAprobado()}>Exportar instantánea aprobada · {estiloExportacion === "IEEE" ? "IEEE" : "APA 7"}</button><span className="campo-indicacion">El contenido exportado corresponde a la instantánea aprobada del asesor.</span></div>}
          {errorLocal && <div className="capitulo-recuperacion-acciones"><button className="boton boton-secundario" disabled={ocupado} onClick={() => void comprobarVersionServidor()}>Consultar versión vigente</button><button className="boton boton-secundario capitulo-recarga" disabled={ocupado} onClick={() => { if (!tieneTrabajoLocal || window.confirm("Se descartarán los cambios locales o el intento pendiente. ¿Recargar del servidor?")) void cargarCapitulo(numeroCapitulo) }}>Recargar y descartar borrador</button></div>}
        </>}
      </main>
    </div>
    {selectorArtefactos && <SelectorArtefactos
      idProyecto={proyecto.project_id}
      type={selectorArtefactos}
      alSeleccionar={insertarArtefacto}
      alCancelar={() => establecerSelectorArtefactos(null)}
    />}
  </div>
}
