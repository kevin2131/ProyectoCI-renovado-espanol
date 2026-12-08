import type { Dispatch, SetStateAction } from "react"
import type { BloqueCapitulo, ArbolContenidoCapitulo } from "../../api/tipos"
import { limpiarBorradorLocal } from "./persistenciaLocal"
import type { ContextoEditor, GuardadoPendiente } from "./tipos"

/** Cambio de capítulo con confirmación honesta cuando hay trabajo local sin
 * guardar (borrador o intento pendiente): incrementa la secuencia de carga
 * para invalidar respuestas atrasadas y limpia el documento abierto. */
export function cambiarCapitulo(contexto: ContextoEditor, numero: number) {
  if (numero === contexto.numeroCapitulo) return
  if (
    contexto.tieneTrabajoLocal &&
    !window.confirm(
      "Hay cambios sin guardar o un guardado pendiente de confirmar. Al cambiar de capítulo se descartará el borrador. ¿Continuar?",
    )
  ) {
    return
  }
  if (contexto.numeroCapitulo !== null) {
    limpiarBorradorLocal(contexto.proyecto.project_id, contexto.numeroCapitulo)
  }
  contexto.secuenciaCarga.current += 1
  contexto.establecerCargado(null)
  contexto.establecerBorrador(null)
  contexto.establecerNumeroCapitulo(numero)
}

/** Operaciones de edición de bloques del borrador: actualizar, agregar,
 * quitar y reordenar. Quedan como funciones sobre el árbol y sus setters;
 * toda edición anula el intento de guardado pendiente. */
export function operacionesBloque(args: {
  borrador: ArbolContenidoCapitulo | null
  establecerBorrador: Dispatch<SetStateAction<ArbolContenidoCapitulo | null>>
  establecerPendiente: Dispatch<SetStateAction<GuardadoPendiente | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
}) {
  const { borrador, establecerBorrador, establecerPendiente, establecerAviso } =
    args

  function establecerBloque(
    idBloque: string,
    actualizacionLocal: (bloque: BloqueCapitulo) => BloqueCapitulo,
  ) {
    establecerBorrador((arbol) =>
      arbol
        ? {
            ...arbol,
            blocks: arbol.blocks.map((b) =>
              b.id === idBloque ? actualizacionLocal(b) : b,
            ),
          }
        : arbol,
    )
    establecerPendiente(null)
    establecerAviso(null)
  }

  function agregarBloque(
    tipoLocalParametro: "heading" | "paragraph" | "blockquote" | "code_block" | "bullet_list" | "ordered_list",
  ) {
    if (!borrador) return
    if (borrador.blocks.length >= 1000) {
      establecerAviso("El capítulo alcanzó el límite de 1000 bloques.")
      return
    }
    const bloque: BloqueCapitulo =
      tipoLocalParametro === "heading"
        ? {
            type: tipoLocalParametro,
            id: crypto.randomUUID(),
            level: 2,
            text: "",
          }
        : tipoLocalParametro === "bullet_list" ||
            tipoLocalParametro === "ordered_list"
          ? { type: tipoLocalParametro, id: crypto.randomUUID(), items: [""] }
          : { type: tipoLocalParametro, id: crypto.randomUUID(), text: "" }
    const lienzo = document.querySelector<HTMLElement>(".lienzo-gdocs")
    const nodoAncla = window.getSelection()?.anchorNode
    const elementoAncla =
      nodoAncla instanceof HTMLElement ? nodoAncla : nodoAncla?.parentElement
    const idBloqueActivo =
      lienzo && nodoAncla && lienzo.contains(nodoAncla)
        ? elementoAncla?.closest<HTMLElement>("[data-block-id]")?.dataset
            .blockId
        : document.activeElement?.closest<HTMLElement>("[data-editor-block-id]")
            ?.dataset.editorBlockId
    const indiceActivo = borrador.blocks.findIndex(
      (elemento) => elemento.id === idBloqueActivo,
    )
    const indiceInsercion =
      indiceActivo >= 0 ? indiceActivo + 1 : borrador.blocks.length
    const blocks = [
      ...borrador.blocks.slice(0, indiceInsercion),
      bloque,
      ...borrador.blocks.slice(indiceInsercion),
    ]
    establecerBorrador({ ...borrador, blocks })
    requestAnimationFrame(() => {
      const lienzoActual = document.querySelector<HTMLElement>(".lienzo-gdocs")
      const bloqueDom = lienzoActual?.querySelector<HTMLElement>(
        `[data-block-id="${bloque.id}"]`,
      )
      if (lienzoActual && bloqueDom) {
        lienzoActual.focus()
        const rango = document.createRange()
        rango.selectNodeContents(bloqueDom)
        rango.collapse(false)
        const seleccion = window.getSelection()
        seleccion?.removeAllRanges()
        seleccion?.addRange(rango)
        return
      }
      const campoLocal = document.querySelector<HTMLTextAreaElement>(
        `[data-editor-block-id="${bloque.id}"]`,
      )
      campoLocal?.focus()
      campoLocal?.setSelectionRange(
        campoLocal.value.length,
        campoLocal.value.length,
      )
    })
    establecerPendiente(null)
    establecerAviso(null)
  }

  function quitarBloque(idBloque: string) {
    if (!borrador) return
    establecerBorrador({
      ...borrador,
      blocks: borrador.blocks.filter((b) => b.id !== idBloque),
    })
    establecerPendiente(null)
  }

  function moverBloque(indice: number, desplazamientoCambio: -1 | 1) {
    if (!borrador) return
    const destino = indice + desplazamientoCambio
    if (destino < 0 || destino >= borrador.blocks.length) return
    const bloques = [...borrador.blocks]
    const [elemento] = bloques.splice(indice, 1)
    bloques.splice(destino, 0, elemento)
    establecerBorrador({ ...borrador, blocks: bloques })
    establecerPendiente(null)
  }

  return { establecerBloque, agregarBloque, quitarBloque, moverBloque }
}
