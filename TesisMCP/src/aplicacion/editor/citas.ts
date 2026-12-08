import type { Dispatch, SetStateAction } from "react"
import type { ArbolContenidoCapitulo } from "../../api/tipos"
import { citasEditables } from "./etiquetas"
import type { CapituloCargado, GuardadoPendiente, CitaParaGuardar } from "./tipos"

/**
 * Lógica de citas del editor: el conjunto efectivo de citas es el del documento
 * cargado (base) o, cuando el tesista agregó o retiró citas locales, ese
 * conjunto local (que el guardado envía completo en el PUT, reemplazando el
 * manifiesto del servidor). Reglas del backend verificadas en
 * `backend/thesis/servicios/apariciones_citas.py`: cada cita requiere exactamente
 * {group_id, block_id, position, sources}; `position` es un offset Unicode
 * (puntos de código, no unidades UTF-16) dentro del texto de un bloque
 * `paragraph`; locator de texto de hasta 200 caracteres.
 */

/** Conjunto base: las citas del documento cargado, reducidas al contrato del PUT. */
export function citasBase(cargado: CapituloCargado | null): CitaParaGuardar[] {
  return cargado ? citasEditables(cargado.documento.citations) : []
}

/** Citas con las que se guardará y contra las que se compara la versión vigente. */
export function citasEfectivas(cargado: CapituloCargado | null, citasLocales: CitaParaGuardar[] | null): CitaParaGuardar[] {
  return citasLocales ?? citasBase(cargado)
}

/**
 * Convierte un índice UTF-16 del textarea (selectionStart) en un offset de
 * puntos de código Unicode, que es la unidad que valida el backend para
 * `position` (0..len del párrafo en Python). Índices fuera de rango se recortan.
 */
export function utf16APuntosCodigo(texto: string, indiceUtf16: number): number {
  const recortado = Math.max(0, Math.min(indiceUtf16, texto.length))
  return Array.from(texto.slice(0, recortado)).length
}

/** Agrega una cita local de una sola fuente anclada a un párrafo del borrador.
 * Devuelve false si el bloque no es un párrafo (el backend solo ancla citas a
 * paragraphs) o no hay documento cargado. Toda edición de citas anula el
 * intento de guardado pendiente, igual que las ediciones de bloques. */
export function agregarCita(args: {
  cargado: CapituloCargado | null
  borrador: ArbolContenidoCapitulo | null
  citasLocales: CitaParaGuardar[] | null
  idBloque: string
  /** selectionStart del textarea en unidades UTF-16; null = final del texto. */
  indiceUtf16: number | null
  idFuente: string
  locator: string
  establecerCitasLocales: Dispatch<SetStateAction<CitaParaGuardar[] | null>>
  establecerPendiente: Dispatch<SetStateAction<GuardadoPendiente | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
}): boolean {
  const bloque = args.borrador?.blocks.find((b) => b.id === args.idBloque)
  if (!args.cargado || !bloque || bloque.type !== "paragraph") return false
  const posicion = utf16APuntosCodigo(bloque.text, args.indiceUtf16 ?? bloque.text.length)
  const nueva: CitaParaGuardar = {
    group_id: crypto.randomUUID(),
    block_id: args.idBloque,
    position: posicion,
    sources: [{ source_id: args.idFuente, locator: args.locator.trim().slice(0, 200) }],
  }
  args.establecerCitasLocales([...citasEfectivas(args.cargado, args.citasLocales), nueva])
  args.establecerPendiente(null)
  args.establecerAviso(
    `Cita local preparada en el párrafo (posición ${posicion}). Se confirma en el servidor al guardar la versión.`,
  )
  return true
}

/** Retira una cita (por group_id) del conjunto efectivo: sirve tanto para
 * deshacer una cita local sin guardar como para eliminar una cita ya
 * confirmada (el guardado reemplaza el manifiesto completo). */
export function quitarCita(args: {
  cargado: CapituloCargado | null
  citasLocales: CitaParaGuardar[] | null
  idGrupo: string
  establecerCitasLocales: Dispatch<SetStateAction<CitaParaGuardar[] | null>>
  establecerPendiente: Dispatch<SetStateAction<GuardadoPendiente | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
}): void {
  args.establecerCitasLocales(citasEfectivas(args.cargado, args.citasLocales).filter((c) => c.group_id !== args.idGrupo))
  args.establecerPendiente(null)
  args.establecerAviso("Cita retirada del borrador. El cambio se confirma al guardar la versión.")
}

/** Actualiza el localizador (p. X, sec. X) de una fuente dentro de un grupo de cita. */
export function actualizarLocalizadorCita(args: {
  cargado: CapituloCargado | null
  citasLocales: CitaParaGuardar[] | null
  idGrupo: string
  idFuente: string
  locator: string
  establecerCitasLocales: Dispatch<SetStateAction<CitaParaGuardar[] | null>>
  establecerPendiente: Dispatch<SetStateAction<GuardadoPendiente | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
}): void {
  const limpio = args.locator.trim().slice(0, 200)
  const base = citasEfectivas(args.cargado, args.citasLocales)
  const actualizadas = base.map((c) =>
    c.group_id !== args.idGrupo
      ? c
      : {
          ...c,
          sources: c.sources.map((s) =>
            s.source_id === args.idFuente ? { ...s, locator: limpio } : s,
          ),
        },
  )
  args.establecerCitasLocales(actualizadas)
  args.establecerPendiente(null)
  args.establecerAviso("Localizador de cita actualizado. Guarda la versión para confirmarlo en el servidor.")
}

/** Reemplaza texto exacto en un párrafo desplazando las posiciones Unicode de sus citas ancladas. */
export function reemplazarTextoConCitas(
  texto: string,
  buscar: string,
  reemplazo: string,
  citasDelBloque: CitaParaGuardar[],
): { texto: string; reemplazos: number; citas: CitaParaGuardar[] } {
  if (!buscar || !texto.includes(buscar)) {
    return { texto, reemplazos: 0, citas: citasDelBloque }
  }
  const cpTexto = Array.from(texto)
  const cpBuscar = Array.from(buscar)
  const cpReemplazo = Array.from(reemplazo)
  const lenBuscar = cpBuscar.length
  const lenReemplazo = cpReemplazo.length
  const delta = lenReemplazo - lenBuscar

  const iniciosMatchCp: number[] = []
  let idxTexto = 0
  while (idxTexto <= cpTexto.length - lenBuscar) {
    let coincide = true
    for (let j = 0; j < lenBuscar; j += 1) {
      if (cpTexto[idxTexto + j] !== cpBuscar[j]) {
        coincide = false
        break
      }
    }
    if (coincide) {
      iniciosMatchCp.push(idxTexto)
      idxTexto += lenBuscar
    } else {
      idxTexto += 1
    }
  }

  if (iniciosMatchCp.length === 0) {
    return { texto, reemplazos: 0, citas: citasDelBloque }
  }

  const nuevoTexto = texto.split(buscar).join(reemplazo)
  const maxPos = Array.from(nuevoTexto).length

  const citasAjustadas = citasDelBloque.map((c) => {
    let nuevaPos = c.position
    let acum = 0
    for (const inicio of iniciosMatchCp) {
      const fin = inicio + lenBuscar
      if (c.position >= fin) {
        acum += delta
      } else if (c.position > inicio) {
        nuevaPos = Math.min(maxPos, inicio + lenReemplazo + acum)
        return { ...c, position: Math.max(0, nuevaPos) }
      } else {
        break
      }
    }
    return { ...c, position: Math.max(0, Math.min(maxPos, nuevaPos + acum)) }
  })

  return {
    texto: nuevoTexto,
    reemplazos: iniciosMatchCp.length,
    citas: citasAjustadas,
  }
}
