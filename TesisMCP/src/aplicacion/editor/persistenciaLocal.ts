import type { ArbolContenidoCapitulo } from "../../api/tipos"
import type { CitaParaGuardar } from "./tipos"

export interface BorradorLocalGuardado {
  revision_id: string | null
  document_version: number
  borrador: ArbolContenidoCapitulo
  citasLocales: CitaParaGuardar[] | null
}

function almacenamientoSeguro(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.sessionStorage : null
  } catch {
    return null
  }
}

export function claveCapituloActivo(idProyecto: string): string {
  return `tesismcp:editor:chapter:${idProyecto}`
}

export function claveBorradorCapitulo(idProyecto: string, numeroCapitulo: number): string {
  return `tesismcp:editor:draft:${idProyecto}:${numeroCapitulo}`
}

export function leerCapituloActivoLocal(idProyecto: string): number | null {
  const storage = almacenamientoSeguro()
  if (!storage) return null
  const raw = storage.getItem(claveCapituloActivo(idProyecto))
  if (!raw) return null
  const parsed = Number(raw)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null
}

export function guardarCapituloActivoLocal(idProyecto: string, numeroCapitulo: number): void {
  const storage = almacenamientoSeguro()
  if (!storage) return
  try {
    storage.setItem(claveCapituloActivo(idProyecto), String(numeroCapitulo))
  } catch {
    /* ignorar cuota o modo privado */
  }
}

export function leerBorradorLocal(idProyecto: string, numeroCapitulo: number): BorradorLocalGuardado | null {
  const storage = almacenamientoSeguro()
  if (!storage) return null
  const raw = storage.getItem(claveBorradorCapitulo(idProyecto, numeroCapitulo))
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as Partial<BorradorLocalGuardado>
    if (
      !parsed ||
      typeof parsed.document_version !== "number" ||
      !parsed.borrador ||
      !Array.isArray(parsed.borrador.blocks)
    ) {
      return null
    }
    return {
      revision_id: parsed.revision_id ?? null,
      document_version: parsed.document_version,
      borrador: parsed.borrador,
      citasLocales: Array.isArray(parsed.citasLocales) ? parsed.citasLocales : null,
    }
  } catch {
    return null
  }
}

export function guardarBorradorLocal(
  idProyecto: string,
  numeroCapitulo: number,
  datos: BorradorLocalGuardado,
): void {
  const storage = almacenamientoSeguro()
  if (!storage) return
  try {
    storage.setItem(claveBorradorCapitulo(idProyecto, numeroCapitulo), JSON.stringify(datos))
  } catch {
    /* ignorar cuota o modo privado */
  }
}

export function limpiarBorradorLocal(idProyecto: string, numeroCapitulo: number): void {
  const storage = almacenamientoSeguro()
  if (!storage) return
  try {
    storage.removeItem(claveBorradorCapitulo(idProyecto, numeroCapitulo))
  } catch {
    /* ignorar */
  }
}
