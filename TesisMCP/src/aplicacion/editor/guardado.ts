import { ErrorAPI } from "../../api/cliente"
import { obtenerDocumentoCapitulo, obtenerEstadoCapitulo, guardarDocumentoCapitulo } from "../../api/capitulos"
import { motivoDocumentoNoAdmitido } from "../documento_editor"
import { citasEfectivas } from "./citas"
import { citasEditables } from "./etiquetas"
import { limpiarBorradorLocal } from "./persistenciaLocal"
import type { ContextoEditor, GuardadoPendiente } from "./tipos"

/**
 * Guardado del borrador con `expected_version` e `Idempotency-Key`: envía el
 * intento, verifica la versión vigente del servidor y, ante cualquier
 * desalineación (409, CSRF, permiso, confirmación sin verificación), conserva
 * el borrador local y bloquea la escritura en lugar de descartar trabajo.
 */
export async function guardar(contexto: ContextoEditor) {
  const {
    cargado: loaded,
    borrador: draft,
    editable: writable,
    ocupado: busy,
    necesitaGuardado: needsSave,
    numeroCapitulo,
    pendiente: pending,
    citasLocales,
    proyecto,
    tokenCsrf,
  } = contexto
  if (!loaded || !draft || !writable || busy || !needsSave || numeroCapitulo === null) return
  const intento: GuardadoPendiente =
    pending ?? {
      content_tree: structuredClone(draft),
      citations: citasEfectivas(loaded, citasLocales),
      expected_version: loaded.documento.document_version,
      idempotency_key: crypto.randomUUID(),
    }
  contexto.establecerPendiente(intento)
  contexto.establecerGuardando(true)
  contexto.establecerError(null)
  contexto.establecerAviso(null)
  let confirmado = false
  try {
    const resultado = await guardarDocumentoCapitulo(
      proyecto.project_id,
      numeroCapitulo,
      intento,
      tokenCsrf,
    )
    confirmado = true
    const [estadoLocal, actual] = await Promise.all([
      obtenerEstadoCapitulo(proyecto.project_id, numeroCapitulo),
      obtenerDocumentoCapitulo(proyecto.project_id, numeroCapitulo),
    ])
    if (actual.revision_id !== resultado.revision_id) {
      contexto.establecerEscrituraBloqueada(true)
      contexto.establecerDocumentoServidor(actual)
      contexto.establecerError(
        "El servidor confirmó tu intento, pero existe una versión posterior. Se conserva tu borrador para revisarlo antes de continuar.",
      )
      return
    }
    const incompatibleLocal = motivoDocumentoNoAdmitido(actual)
    if (incompatibleLocal) {
      contexto.establecerEscrituraBloqueada(true)
      contexto.establecerError(incompatibleLocal)
      return
    }
    contexto.establecerCargado({ estado: estadoLocal, documento: actual })
    contexto.establecerBorrador(structuredClone(actual.content_tree))
    contexto.establecerCitasLocales(null)
    contexto.establecerPendiente(null)
    limpiarBorradorLocal(proyecto.project_id, numeroCapitulo)
    contexto.establecerDocumentoServidor(null)
    contexto.establecerEscrituraBloqueada(estadoLocal.status !== "DRAFT" && estadoLocal.status !== "CHANGES_REQUESTED")
    contexto.establecerAviso(
      resultado.idempotent
        ? "El servidor confirmó este intento y su versión vigente."
        : "Cambios guardados y versión vigente comprobada.",
    )
  } catch (causa) {
    if (causa instanceof ErrorAPI && causa.status === 401) {
      contexto.alNoAutorizado()
      return
    }
    if (causa instanceof ErrorAPI && causa.status === 404) {
      contexto.alPerderAcceso()
      return
    }
    if (confirmado) {
      contexto.establecerEscrituraBloqueada(true)
      contexto.establecerError("El servidor confirmó el guardado, pero no se pudo consultar la versión vigente. Conservamos el intento para revalidarlo.")
    } else if (causa instanceof ErrorAPI && causa.kind === "csrf") {
      try {
        await contexto.alActualizarCsrf()
      } catch {
        /* conservar borrador */
      }
      contexto.establecerError("Falló la protección CSRF. El borrador se conserva; vuelve a guardar para reintentar.")
    } else if (causa instanceof ErrorAPI && causa.status === 409) {
      contexto.establecerEscrituraBloqueada(true)
      contexto.establecerError("El documento cambió en el servidor o ya no admite edición. Tu borrador se conserva; recarga solo si deseas descartarlo.")
    } else if (causa instanceof ErrorAPI && causa.kind === "permission") {
      contexto.establecerEscrituraBloqueada(true)
      contexto.establecerError("Ya no tienes permiso para modificar este documento. El borrador se conserva solo en esta página.")
    } else {
      contexto.establecerError(causa instanceof Error ? causa.message : "No se confirmó el guardado. El borrador se conserva.")
    }
  } finally {
    contexto.establecerGuardando(false)
  }
}

/**
 * Verificación honesta del conflicto: compara el borrador local con la versión
 * vigente del servidor y solo descarta el intento pendiente cuando el
 * contenido coincide exactamente (árbol + citas).
 */
export async function consultarVersionVigente(contexto: ContextoEditor) {
  const { cargado: loaded, borrador: draft, ocupado: busy, numeroCapitulo, pendiente: pending, citasLocales, proyecto } = contexto
  if (!loaded || !draft || busy || numeroCapitulo === null) return
  contexto.establecerCargando(true)
  try {
    const [estadoLocal, actual] = await Promise.all([
      obtenerEstadoCapitulo(proyecto.project_id, numeroCapitulo),
      obtenerDocumentoCapitulo(proyecto.project_id, numeroCapitulo),
    ])
    contexto.establecerDocumentoServidor(actual)
    const mismoArbol = JSON.stringify(actual.content_tree) === JSON.stringify(draft)
    const mismasCitas =
      JSON.stringify(citasEditables(actual.citations)) ===
      JSON.stringify(citasEfectivas(loaded, citasLocales))
    const baseVigente =
      actual.revision_id === loaded.documento.revision_id &&
      actual.document_version === loaded.documento.document_version
    if (
      mismoArbol &&
      mismasCitas &&
      (!pending || !baseVigente) &&
      !motivoDocumentoNoAdmitido(actual)
    ) {
      contexto.establecerCargado({ estado: estadoLocal, documento: actual })
      contexto.establecerBorrador(structuredClone(actual.content_tree))
      contexto.establecerCitasLocales(null)
      contexto.establecerPendiente(null)
      limpiarBorradorLocal(proyecto.project_id, numeroCapitulo)
      contexto.establecerDocumentoServidor(null)
      contexto.establecerEscrituraBloqueada(estadoLocal.status !== "DRAFT" && estadoLocal.status !== "CHANGES_REQUESTED")
      contexto.establecerError(null)
      contexto.establecerAviso("El contenido local coincide con la versión vigente del servidor.")
    } else if (baseVigente && (estadoLocal.status === "DRAFT" || estadoLocal.status === "CHANGES_REQUESTED")) {
      contexto.establecerEscrituraBloqueada(false)
      contexto.establecerError("El servidor aún muestra la versión anterior. Puedes reintentar el mismo guardado con su clave conservada.")
    } else {
      contexto.establecerEscrituraBloqueada(true)
      contexto.establecerError("La versión vigente difiere de tu borrador. Este sigue local; recarga solo si aceptas descartarlo.")
    }
  } catch (causa) {
    if (causa instanceof ErrorAPI && causa.status === 401) {
      contexto.alNoAutorizado()
      return
    }
    if (causa instanceof ErrorAPI && causa.status === 404) {
      contexto.alPerderAcceso()
      return
    }
    contexto.establecerError(causa instanceof Error ? causa.message : "No se pudo consultar la versión vigente.")
  } finally {
    contexto.establecerCargando(false)
  }
}
