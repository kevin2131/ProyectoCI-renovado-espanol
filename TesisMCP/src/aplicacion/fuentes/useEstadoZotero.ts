import { useCallback, useEffect, useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import {
  conectarZoteroApiKey,
  desconectarZotero,
  obtenerEstadoZotero,
  importarElementoZotero,
  listarElementosZotero,
} from "../../api/fuentes"
import type { EstadoConexionZotero } from "../../api/tipos"

/** Registro bibliográfico de la biblioteca personal de Zotero: campos
 * literales de la respuesta del backend (backend/thesis/servicios/zotero.py, listar_elementos_zotero). */
export type ElementoZotero = {
  item_key: string
  item_type: string | null
  title: string
  authors: string[]
  date: string
  doi: string
  publication_venue: string
  url: string
  abstract: string
}

export type ListadoZotero = {
  items: ElementoZotero[]
  start: number
  limit: number
  total_results: number | null
  last_modified_version: number | null
}

/**
 * Estado y acciones de la integración Zotero: estado real de la conexión
 * OAuth del usuario, búsqueda en la biblioteca personal, importación de
 * registros (owner_only) y desconexión. No simula ningún estado: lo que el
 * backend no configura (OAuth, conexión) se reporta como error textual del
 * propio backend.
 */
export function useEstadoZotero(args: {
  idProyecto: string
  tokenCsrf: string
  puedeImportar: boolean
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alImportar: () => void
}) {
  const { idProyecto, tokenCsrf, puedeImportar, alNoAutorizado, alPerderAcceso, alImportar } = args
  const [estado, establecerEstado] = useState<EstadoConexionZotero | null>(null)
  const [cargandoEstado, establecerCargandoEstado] = useState(true)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [consulta, establecerConsulta] = useState("")
  const [listado, establecerListado] = useState<ListadoZotero | null>(null)
  const [cargandoElementos, establecerCargandoElementos] = useState(false)
  const [importando, establecerImportando] = useState<string | null>(null)
  const [desconectando, establecerDesconectando] = useState(false)
  const [conectandoClave, establecerConectandoClave] = useState(false)

  const recargarEstado = useCallback(async () => {
    establecerCargandoEstado(true)
    establecerError(null)
    try {
      establecerEstado(await obtenerEstadoZotero())
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
        return
      }
      establecerEstado(null)
      establecerError(causa instanceof Error ? causa.message : "No se pudo consultar el estado de Zotero.")
    } finally {
      establecerCargandoEstado(false)
    }
  }, [alNoAutorizado])

  useEffect(() => {
    void recargarEstado()
  }, [recargarEstado])

  async function buscar(evento: { preventDefault: () => void }, inicio = 0, acumular = false) {
    evento.preventDefault()
    establecerCargandoElementos(true)
    establecerError(null)
    try {
      const respuestaAuxiliar = (await listarElementosZotero(idProyecto, consulta.trim(), inicio, 25)) as ListadoZotero
      establecerListado((previo) =>
        acumular && previo ? { ...respuestaAuxiliar, items: [...previo.items, ...respuestaAuxiliar.items] } : respuestaAuxiliar,
      )
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else if (causa instanceof ErrorAPI && causa.status === 404) {
        alPerderAcceso()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo listar la biblioteca de Zotero.")
      }
    } finally {
      establecerCargandoElementos(false)
    }
  }

  async function importar(elemento: ElementoZotero) {
    if (!puedeImportar || importando !== null) return
    establecerImportando(elemento.item_key)
    establecerError(null)
    establecerAviso(null)
    try {
      const respuestaAuxiliar = (await importarElementoZotero(idProyecto, elemento.item_key, tokenCsrf)) as { created?: boolean }
      establecerAviso(
        respuestaAuxiliar.created
          ? `Registro importado a la biblioteca: ${elemento.title}`
          : `El registro ya estaba en la biblioteca: ${elemento.title}`,
      )
      alImportar()
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo importar el registro.")
      }
    } finally {
      establecerImportando(null)
    }
  }

  async function desconectar() {
    if (desconectando) return
    establecerDesconectando(true)
    establecerError(null)
    try {
      await desconectarZotero(tokenCsrf)
      await recargarEstado()
      establecerListado(null)
      establecerAviso("Conexión Zotero cerrada.")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo cerrar la conexión.")
      }
    } finally {
      establecerDesconectando(false)
    }
  }

  async function conectarConApiKey(apiKey: string, userId?: string) {
    establecerConectandoClave(true)
    establecerError(null)
    establecerAviso(null)
    try {
      await conectarZoteroApiKey(apiKey, tokenCsrf, userId)
      await recargarEstado()
      establecerAviso("Cuenta Zotero conectada con API Key personal.")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo validar la API Key de Zotero.")
      }
    } finally {
      establecerConectandoClave(false)
    }
  }

  /** Página siguiente con el mismo filtro (paginación por start/limit). */
  async function cargarMas(evento: { preventDefault(): void }) {
    const inicio = listado ? listado.start + listado.limit : 0
    await buscar(evento, inicio, true)
  }

  return {
    estado,
    cargandoEstado,
    error: errorLocal,
    aviso: aviso,
    consulta,
    establecerConsulta: establecerConsulta,
    listado,
    cargandoElementos,
    importando,
    desconectando,
    conectandoClave,
    conectado: estado?.connected === true,
    recargarEstado,
    conectarConApiKey,
    buscar,
    cargarMas,
    importar,
    desconectar,
  }
}
