import { obtenerEstadoRecorrido } from "../../api/recorridos"
import type { BloqueCapitulo, CitaCapitulo, DocumentoFuente, TareaRecorrido } from "../../api/tipos"
import type { GuardadoPendiente, CitaParaGuardar } from "./tipos"

export const TITULOS_CAPITULO: Record<number, string> = {
  1: "Tema, delimitación e introducción",
  2: "Problema, justificación y aporte",
  3: "Objetivos, preguntas e hipótesis",
  4: "Revisión de literatura y antecedentes",
  5: "Marco teórico y conceptual",
  6: "Metodología",
  7: "Instrumentos de recolección",
}

export const etiquetaPorEstado: Record<string, string> = {
  DRAFT: "Borrador",
  READY: "En revisión",
  CHANGES_REQUESTED: "Con observaciones",
  APPROVED: "Aprobado",
}

export function citasEditables(citas: CitaCapitulo[] | undefined): CitaParaGuardar[] {
  return (citas ?? []).map(({ group_id, block_id, position, sources }) => ({
    group_id,
    block_id,
    position,
    sources: sources.map(({ source_id, locator }) => ({ source_id, locator })),
  }))
}

export function esArtefacto(bloque: BloqueCapitulo): bloque is Extract<BloqueCapitulo, { type: "data_table" | "figure" }> {
  return bloque.type === "data_table" || bloque.type === "figure"
}

/** Estado honesto del indicador de guardado (no cosmético: depende de la concurrencia real). */
export function estadoGuardado(args: {
  guardando: boolean
  dirty: boolean
  pendiente: GuardadoPendiente | null
  escrituraBloqueada: boolean
  cambioServidor: boolean
  aviso: string | null
}): string {
  if (args.guardando) return "Guardando…"
  if (args.pendiente && args.cambioServidor) return "Conflicto: existe una versión posterior"
  if (args.pendiente) return "Intento pendiente de confirmar"
  if (args.escrituraBloqueada) return "Solo lectura"
  if (args.dirty) return "Cambios sin guardar"
  if (args.aviso) return "Confirmado por el servidor"
  return "Sin cambios locales"
}

/** Números de capítulo y tareas del recorrido publicado o borrador. */
export async function obtenerRecursosRecorrido(
  idProyecto: string,
): Promise<{ numeros: number[]; tareas: TareaRecorrido[] }> {
  const w = await obtenerEstadoRecorrido(idProyecto)
  const tareas = w.published?.tasks ?? w.draft?.tasks ?? []
  const numeros = Array.from(
    new Set(
      tareas
        .map((t) => t.chapter_no)
        .filter((n): n is number => typeof n === "number"),
    ),
  ).sort((a, b) => a - b)
  return { numeros, tareas }
}

export function etiquetaVerificacion(estado: DocumentoFuente["verification_status"]): string {
  switch (estado) {
    case "TEXT_CHECKED":
      return "Texto completo disponible"
    case "METADATA_CHECKED":
      return "Solo metadatos"
    case "UNVERIFIED_METADATA":
      return "Metadatos sin verificar"
    case "OCR_REQUIRED":
      return "OCR requerido"
    case "PENDING_EXTRACTION":
      return "Pendiente de extracción"
    case "REJECTED":
      return "Rechazado"
    default:
      return estado
  }
}
