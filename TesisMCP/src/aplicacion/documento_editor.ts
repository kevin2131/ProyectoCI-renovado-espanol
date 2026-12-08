import type { ArbolContenidoCapitulo, DocumentoCapitulo } from "../api/tipos"

/**
 * Copia literal de funcionalidades/editor/editorDocument.ts (decisión del prompt R3:
 * «copia la función, no reescribas el contrato»). Valida el árbol content_tree
 * antes de permitir edición o guardado; si el backend evoluciona el esquema,
 * el editor evita enviar un árbol que no comprende.
 */

const camposLocales: Record<string, string[]> = {
  heading: ["type", "id", "level", "text"],
  paragraph: ["type", "id", "text"],
  blockquote: ["type", "id", "text"],
  code_block: ["type", "id", "text"],
  bullet_list: ["type", "id", "items"],
  ordered_list: ["type", "id", "items"],
  data_table: ["type", "id", "table_version_id", "result_sha256", "caption"],
  figure: ["type", "id", "figure_version_id", "output_sha256", "caption"],
}

function esRegistro(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === "object" && valor !== null && !Array.isArray(valor)
}

/** Si el backend evoluciona el esquema, el editor evita enviar un árbol que no comprende. */
export function motivoDocumentoNoAdmitido(documento: DocumentoCapitulo): string | null {
  const arbol: unknown = documento.content_tree
  if (!esRegistro(arbol) || typeof arbol.schema_version !== "number" || ![1, 2, 3].includes(arbol.schema_version)
    || arbol.schema_version !== documento.schema_version || !Array.isArray(arbol.blocks)) {
    return "La versión del árbol documental no es compatible con este editor."
  }
  if (Object.keys(arbol).sort().join() !== "blocks,schema_version") return "El árbol tiene campos que este editor no reconoce."
  const ids = new Set<string>()
  const parrafos = new Map<string, string>()
  for (const bloque of arbol.blocks) {
    if (!esRegistro(bloque) || typeof bloque.type !== "string" || !camposLocales[bloque.type]
      || typeof bloque.id !== "string" || ids.has(bloque.id)
      || (arbol.schema_version === 1 && (bloque.type === "data_table" || bloque.type === "figure"))) {
      return "El documento contiene un bloque desconocido o incompatible."
    }
    ids.add(bloque.id)
    if (Object.keys(bloque).sort().join() !== [...camposLocales[bloque.type]].sort().join()) {
      return "Un bloque contiene campos no reconocidos."
    }
    if (bloque.type === "heading" && (typeof bloque.text !== "string" || !Number.isInteger(bloque.level) || Number(bloque.level) < 1 || Number(bloque.level) > 6)) return "Hay un encabezado incompatible."
    if (["paragraph", "blockquote", "code_block"].includes(bloque.type) && typeof bloque.text !== "string") return "Hay un bloque de texto incompatible."
    if (bloque.type === "paragraph") parrafos.set(bloque.id, bloque.text as string)
    if (["bullet_list", "ordered_list"].includes(bloque.type)
      && (!Array.isArray(bloque.items) || !bloque.items.every((elemento) => typeof elemento === "string"))) return "Hay una lista incompatible."
    if (bloque.type === "data_table" && (typeof bloque.table_version_id !== "string" || typeof bloque.result_sha256 !== "string" || typeof bloque.caption !== "string")) return "Hay una tabla incompatible."
    if (bloque.type === "figure" && (typeof bloque.figure_version_id !== "string" || typeof bloque.output_sha256 !== "string" || typeof bloque.caption !== "string")) return "Hay una figura incompatible."
  }
  if (documento.revision_id !== null && !Array.isArray(documento.citations)) {
    return "La respuesta omitió las citas de una revisión canónica; se bloqueó la edición para protegerlas."
  }
  if (documento.citations !== undefined) {
    if (!Array.isArray(documento.citations)) return "Las citas del documento son incompatibles."
    for (const citaLocal of documento.citations) {
      if (!esRegistro(citaLocal) || typeof citaLocal.group_id !== "string" || typeof citaLocal.block_id !== "string"
        || !Number.isInteger(citaLocal.position) || !Array.isArray(citaLocal.sources)
        || !parrafos.has(citaLocal.block_id) || Number(citaLocal.position) < 0
        || Number(citaLocal.position) > Array.from(parrafos.get(citaLocal.block_id) ?? "").length
        || citaLocal.sources.length < 1
        || !citaLocal.sources.every((fuente: unknown) => esRegistro(fuente) && typeof fuente.source_id === "string" && typeof fuente.locator === "string")) {
        return "Las citas del documento son incompatibles."
      }
    }
  }
  return null
}

/** Vista orientativa para comparar borradores; el PUT siempre usa content_tree. */
export function vistaPreviaTextoBorrador(arbol: ArbolContenidoCapitulo): string {
  return arbol.blocks.map((bloque) => {
    if (bloque.type === "heading") return `${"#".repeat(bloque.level)} ${bloque.text}`
    if (bloque.type === "bullet_list") return bloque.items.map((elemento) => `• ${elemento}`).join("\n")
    if (bloque.type === "ordered_list") return bloque.items.map((elemento, indice) => `${indice + 1}. ${elemento}`).join("\n")
    if (bloque.type === "data_table") return `[Tabla: ${bloque.caption}]`
    if (bloque.type === "figure") return `[Figura: ${bloque.caption}]`
    return "text" in bloque ? bloque.text : ""
  }).join("\n\n")
}
