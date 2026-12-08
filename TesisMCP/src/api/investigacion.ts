import { descargarAPI, solicitudAPI } from "./cliente"
import { cargarArchivoDirecto } from "./cargas"
import type {
  ConjuntoDatosInvestigacion,
  VersionConjuntoDatosInvestigacion,
  FiguraInvestigacion,
  VersionFiguraInvestigacion,
  RecetaTabla,
  VersionRecetaTabla,
} from "./tipos"

const datasetVersionNoPorId = new Map<string, number>()
const recetaMetaPorId = new Map<string, { datasetId: string; datasetVersionNo: number; name: string }>()
const tableVersionMetaPorId = new Map<string, { datasetId: string; recipeId: string; tableVersionNo: number }>()
const figuraMetaPorId = new Map<string, { datasetId: string; recipeId: string; tableVersionNo: number; name: string }>()

function normalizarConjuntoDatos(raw: Record<string, unknown>): ConjuntoDatosInvestigacion {
  const ultimo = raw.latest_version && typeof raw.latest_version === "object"
    ? (raw.latest_version as Record<string, unknown>)
    : null
  const datasetId = String(raw.dataset_id ?? raw.id ?? "")
  const versionNo = Number(raw.current_version_no ?? ultimo?.version_no ?? (typeof raw.latest_version === "number" ? raw.latest_version : 1))
  if (ultimo?.id && Number.isFinite(versionNo)) {
    datasetVersionNoPorId.set(String(ultimo.id), versionNo)
  }
  return {
    dataset_id: datasetId,
    name: String(raw.name ?? ""),
    description: String(raw.description ?? ""),
    current_version_no: Number.isFinite(versionNo) ? versionNo : 1,
    created_at: String(raw.created_at ?? ""),
  }
}

function normalizarVersionConjuntoDatos(raw: Record<string, unknown>, datasetIdFallback = ""): VersionConjuntoDatosInvestigacion {
  const colsRaw = Array.isArray(raw.column_names)
    ? raw.column_names.map((c) => String(c))
    : Array.isArray(raw.columns)
      ? raw.columns.map((c) => (c && typeof c === "object" ? String((c as Record<string, unknown>).name ?? "") : String(c))).filter(Boolean)
      : []
  const importMeta = raw.import_metadata && typeof raw.import_metadata === "object"
    ? (raw.import_metadata as Record<string, unknown>)
    : {}
  const versionId = String(raw.version_id ?? raw.id ?? "")
  const versionNo = Number(raw.version_no ?? 1)
  if (versionId) datasetVersionNoPorId.set(versionId, versionNo)
  return {
    version_id: versionId,
    dataset_id: String(raw.dataset_id ?? datasetIdFallback),
    version_no: versionNo,
    original_filename: String(raw.original_filename ?? ""),
    sheet_name: raw.sheet_name != null
      ? String(raw.sheet_name)
      : (importMeta.selected_sheet != null ? String(importMeta.selected_sheet) : null),
    file_sha256: String(raw.file_sha256 ?? raw.sha256 ?? ""),
    row_count: Number(raw.row_count ?? 0),
    column_names: colsRaw,
    created_at: String(raw.created_at ?? ""),
  }
}

function normalizarRecetaTabla(
  raw: Record<string, unknown>,
  datasetId: string,
  datasetVersionNo: number,
): RecetaTabla {
  const recipeId = String(raw.recipe_id ?? raw.id ?? "")
  const name = String(raw.name ?? "")
  const versionNo = Number(raw.current_version_no ?? raw.latest_version ?? 1)
  if (recipeId) recetaMetaPorId.set(recipeId, { datasetId, datasetVersionNo, name })
  return {
    recipe_id: recipeId,
    dataset_id: String(raw.dataset_id ?? datasetId),
    name,
    current_version_no: Number.isFinite(versionNo) ? versionNo : 1,
    created_at: String(raw.created_at ?? ""),
  }
}

function normalizarVersionRecetaTabla(
  raw: Record<string, unknown>,
  recipeMeta?: { id?: string; dataset_version_id?: string; name?: string },
  datasetIdFallback = "",
): VersionRecetaTabla {
  const resultado = raw.result && typeof raw.result === "object" ? (raw.result as Record<string, unknown>) : {}
  const recipeId = String(raw.recipe_id ?? recipeMeta?.id ?? "")
  const metaCache = recetaMetaPorId.get(recipeId)
  const datasetVersionNo = Number(
    raw.dataset_version_no
    ?? (recipeMeta?.dataset_version_id ? datasetVersionNoPorId.get(String(recipeMeta.dataset_version_id)) : undefined)
    ?? metaCache?.datasetVersionNo
    ?? 1,
  )
  const datasetId = String(raw.dataset_id ?? metaCache?.datasetId ?? datasetIdFallback)
  const versionId = String(raw.version_id ?? raw.id ?? "")
  const versionNo = Number(raw.version_no ?? 1)
  if (versionId && datasetId && recipeId) {
    tableVersionMetaPorId.set(versionId, { datasetId, recipeId, tableVersionNo: versionNo })
  }
  const resultColumns = Array.isArray(raw.result_columns)
    ? raw.result_columns.map((c) => String(c))
    : Array.isArray(resultado.columns) ? resultado.columns.map((c) => String(c)) : []
  const rows = Array.isArray(raw.rows)
    ? (raw.rows as Record<string, unknown>[])
    : Array.isArray(resultado.rows) ? (resultado.rows as Record<string, unknown>[]) : []
  return {
    version_id: versionId,
    recipe_id: recipeId,
    dataset_id: datasetId,
    dataset_version_no: datasetVersionNo,
    version_no: versionNo,
    name: String(raw.name ?? recipeMeta?.name ?? metaCache?.name ?? ""),
    spec: (raw.spec && typeof raw.spec === "object" ? raw.spec : {}) as Record<string, unknown>,
    spec_sha256: String(raw.spec_sha256 ?? ""),
    result_sha256: String(raw.result_sha256 ?? ""),
    result_columns: resultColumns,
    row_count: Number(raw.row_count ?? resultado.row_count ?? rows.length),
    matched_row_count: Number(raw.matched_row_count ?? resultado.matched_row_count ?? rows.length),
    truncated: Boolean(raw.truncated ?? resultado.truncated ?? false),
    rows,
    created_at: String(raw.created_at ?? ""),
  }
}

function normalizarFigura(
  raw: Record<string, unknown>,
  datasetId: string,
  recipeId: string,
  tableVersionNo: number,
): FiguraInvestigacion {
  const figureId = String(raw.figure_id ?? raw.id ?? "")
  const name = String(raw.name ?? "")
  const versionNo = Number(raw.current_version_no ?? raw.latest_version ?? 1)
  if (figureId) figuraMetaPorId.set(figureId, { datasetId, recipeId, tableVersionNo, name })
  return {
    figure_id: figureId,
    dataset_id: String(raw.dataset_id ?? datasetId),
    recipe_id: String(raw.recipe_id ?? recipeId),
    name,
    current_version_no: Number.isFinite(versionNo) ? versionNo : 1,
    created_at: String(raw.created_at ?? ""),
  }
}

function normalizarVersionFigura(
  raw: Record<string, unknown>,
  figureMeta?: { id?: string; table_version_id?: string; name?: string },
  datasetIdFallback = "",
): VersionFiguraInvestigacion {
  const figureId = String(raw.figure_id ?? figureMeta?.id ?? "")
  const figCache = figuraMetaPorId.get(figureId)
  const tblCache = figureMeta?.table_version_id ? tableVersionMetaPorId.get(String(figureMeta.table_version_id)) : undefined
  return {
    version_id: String(raw.version_id ?? raw.id ?? ""),
    figure_id: figureId,
    dataset_id: String(raw.dataset_id ?? figCache?.datasetId ?? tblCache?.datasetId ?? datasetIdFallback),
    recipe_id: String(raw.recipe_id ?? figCache?.recipeId ?? tblCache?.recipeId ?? ""),
    table_recipe_version_no: Number(raw.table_recipe_version_no ?? figCache?.tableVersionNo ?? tblCache?.tableVersionNo ?? 1),
    version_no: Number(raw.version_no ?? 1),
    name: String(raw.name ?? figureMeta?.name ?? figCache?.name ?? ""),
    spec: (raw.spec && typeof raw.spec === "object" ? raw.spec : {}) as Record<string, unknown>,
    output_sha256: String(raw.output_sha256 ?? ""),
    image_mime_type: String(raw.image_mime_type ?? raw.mime_type ?? "image/png"),
    image_width_px: Number(raw.image_width_px ?? raw.width ?? 0),
    image_height_px: Number(raw.image_height_px ?? raw.height ?? 0),
    created_at: String(raw.created_at ?? ""),
  }
}

export async function listarConjuntosDatos(idProyecto: string): Promise<ConjuntoDatosInvestigacion[]> {
  const respuestaAuxiliar = await solicitudAPI<{ datasets: Array<Record<string, unknown>> }>(
    `/projects/${idProyecto}/datasets`,
  )
  return (respuestaAuxiliar.datasets ?? []).map(normalizarConjuntoDatos)
}

export async function crearConjuntoDatos(
  idProyecto: string,
  datosFormulario: FormData,
  tokenCsrf?: string,
): Promise<{ created: boolean; dataset: ConjuntoDatosInvestigacion; version: VersionConjuntoDatosInvestigacion; idempotent?: boolean }> {
  const archivo = datosFormulario.get("file")
  if (!(archivo instanceof File)) throw new Error("Seleccione un archivo de dataset válido.")
  const bruto = await cargarArchivoDirecto<{ created: boolean; dataset: Record<string, unknown>; version: Record<string, unknown>; idempotent?: boolean }>(idProyecto, "DATASET", archivo, {
    name: String(datosFormulario.get("name") ?? ""),
    description: String(datosFormulario.get("description") ?? ""),
    idempotency_key: String(datosFormulario.get("idempotency_key") ?? crypto.randomUUID()),
    sheet_name: String(datosFormulario.get("sheet_name") ?? ""),
  }, tokenCsrf ?? "")
  const dataset = normalizarConjuntoDatos(bruto.dataset ?? {})
  return {
    ...bruto,
    dataset,
    version: normalizarVersionConjuntoDatos(bruto.version ?? {}, dataset.dataset_id),
  }
}

export async function listarVersionesConjuntoDatos(
  idProyecto: string,
  idConjuntoDatos: string,
): Promise<VersionConjuntoDatosInvestigacion[]> {
  const respuestaAuxiliar = await solicitudAPI<{ versions: Array<Record<string, unknown>> }>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/versions`,
  )
  return (respuestaAuxiliar.versions ?? []).map((v) => normalizarVersionConjuntoDatos(v, idConjuntoDatos))
}

export async function obtenerVersionConjuntoDatos(
  idProyecto: string,
  idConjuntoDatos: string,
  numeroVersion: number,
): Promise<VersionConjuntoDatosInvestigacion> {
  const raw = await solicitudAPI<Record<string, unknown>>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/versions/${numeroVersion}`,
  )
  const ver = raw.version && typeof raw.version === "object" ? (raw.version as Record<string, unknown>) : raw
  return normalizarVersionConjuntoDatos(ver, idConjuntoDatos)
}

export async function agregarVersionConjuntoDatos(
  idProyecto: string,
  idConjuntoDatos: string,
  datosFormulario: FormData,
  tokenCsrf?: string,
): Promise<{ created: boolean; dataset: ConjuntoDatosInvestigacion; version: VersionConjuntoDatosInvestigacion; idempotent?: boolean }> {
  const archivo = datosFormulario.get("file")
  if (!(archivo instanceof File)) throw new Error("Seleccione un archivo de dataset válido.")
  const bruto = await cargarArchivoDirecto<{ created: boolean; dataset: Record<string, unknown>; version: Record<string, unknown>; idempotent?: boolean }>(
    idProyecto,
    "DATASET_VERSION",
    archivo,
    {
      dataset_id: idConjuntoDatos,
      expected_version: Number(datosFormulario.get("expected_version")),
      idempotency_key: String(datosFormulario.get("idempotency_key") ?? crypto.randomUUID()),
      sheet_name: String(datosFormulario.get("sheet_name") ?? ""),
    },
    tokenCsrf ?? "",
  )
  const dataset = normalizarConjuntoDatos(bruto.dataset ?? {})
  return {
    ...bruto,
    dataset,
    version: normalizarVersionConjuntoDatos(bruto.version ?? {}, idConjuntoDatos),
  }
}

export async function descargarArchivoConjuntoDatos(
  idProyecto: string,
  idConjuntoDatos: string,
  numeroVersion: number,
): Promise<{ blob: Blob; filename?: string }> {
  return descargarAPI(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/versions/${numeroVersion}/download`,
  )
}

export async function listarRecetasTabla(
  idProyecto: string,
  idConjuntoDatos: string,
  numeroVersion: number,
): Promise<RecetaTabla[]> {
  const respuestaAuxiliar = await solicitudAPI<{ dataset_version_id?: string; recipes: Array<Record<string, unknown>> }>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/versions/${numeroVersion}/table-recipes`,
  )
  if (respuestaAuxiliar.dataset_version_id) {
    datasetVersionNoPorId.set(String(respuestaAuxiliar.dataset_version_id), numeroVersion)
  }
  return (respuestaAuxiliar.recipes ?? []).map((r) => normalizarRecetaTabla(r, idConjuntoDatos, numeroVersion))
}

export async function crearRecetaTabla(
  idProyecto: string,
  idConjuntoDatos: string,
  numeroVersion: number,
  cargaUtil: {
    name: string
    spec: Record<string, unknown>
    idempotency_key: string
    expected_version?: number
  },
  tokenCsrf?: string,
): Promise<{ created: boolean; recipe_id: string; version_no: number; recipe_version: VersionRecetaTabla }> {
  const raw = await solicitudAPI<Record<string, unknown>>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/versions/${numeroVersion}/table-recipes`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
  const recipe = raw.recipe && typeof raw.recipe === "object" ? (raw.recipe as Record<string, unknown>) : {}
  const versionRaw = (raw.recipe_version ?? raw.version ?? {}) as Record<string, unknown>
  const versionNorm = normalizarVersionRecetaTabla(
    { ...versionRaw, dataset_version_no: versionRaw.dataset_version_no ?? numeroVersion },
    { id: String(recipe.id ?? raw.recipe_id ?? ""), name: String(recipe.name ?? cargaUtil.name), dataset_version_id: recipe.dataset_version_id ? String(recipe.dataset_version_id) : undefined },
    idConjuntoDatos,
  )
  return {
    created: Boolean(raw.created),
    recipe_id: versionNorm.recipe_id,
    version_no: versionNorm.version_no,
    recipe_version: versionNorm,
  }
}

export async function listarVersionesRecetaTabla(
  idProyecto: string,
  idConjuntoDatos: string,
  idReceta: string,
): Promise<VersionRecetaTabla[]> {
  const respuestaAuxiliar = await solicitudAPI<{ recipe?: { id?: string; dataset_version_id?: string; name?: string }; versions: Array<Record<string, unknown>> }>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/table-recipes/${idReceta}/versions`,
  )
  return (respuestaAuxiliar.versions ?? []).map((v) =>
    normalizarVersionRecetaTabla(v, respuestaAuxiliar.recipe, idConjuntoDatos),
  )
}

export async function obtenerVersionRecetaTabla(
  idProyecto: string,
  idConjuntoDatos: string,
  idReceta: string,
  numeroVersion: number,
): Promise<VersionRecetaTabla> {
  const raw = await solicitudAPI<Record<string, unknown>>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/table-recipes/${idReceta}/versions/${numeroVersion}`,
  )
  const recipe = raw.recipe && typeof raw.recipe === "object" ? (raw.recipe as { id?: string; dataset_version_id?: string; name?: string }) : undefined
  const ver = raw.version && typeof raw.version === "object" ? (raw.version as Record<string, unknown>) : raw
  return normalizarVersionRecetaTabla(ver, recipe, idConjuntoDatos)
}

export async function listarFiguras(
  idProyecto: string,
  idConjuntoDatos: string,
  idReceta: string,
  tableVersionNo: number,
): Promise<FiguraInvestigacion[]> {
  const respuestaAuxiliar = await solicitudAPI<{ figures: Array<Record<string, unknown>> }>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/table-recipes/${idReceta}/versions/${tableVersionNo}/figures`,
  )
  return (respuestaAuxiliar.figures ?? []).map((f) => normalizarFigura(f, idConjuntoDatos, idReceta, tableVersionNo))
}

export async function crearFigura(
  idProyecto: string,
  idConjuntoDatos: string,
  idReceta: string,
  tableVersionNo: number,
  cargaUtil: {
    name: string
    spec: Record<string, unknown>
    idempotency_key: string
    expected_version?: number
    accept_truncated_input?: boolean
  },
  tokenCsrf?: string,
): Promise<{ created: boolean; figure_id: string; version_no: number; figure_version: VersionFiguraInvestigacion }> {
  const raw = await solicitudAPI<Record<string, unknown>>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/table-recipes/${idReceta}/versions/${tableVersionNo}/figures`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
  const figure = raw.figure && typeof raw.figure === "object" ? (raw.figure as Record<string, unknown>) : {}
  const versionRaw = (raw.figure_version ?? raw.version ?? {}) as Record<string, unknown>
  const versionNorm = normalizarVersionFigura(
    { ...versionRaw, recipe_id: versionRaw.recipe_id ?? idReceta, table_recipe_version_no: versionRaw.table_recipe_version_no ?? tableVersionNo },
    { id: String(figure.id ?? raw.figure_id ?? ""), name: String(figure.name ?? cargaUtil.name), table_version_id: figure.table_version_id ? String(figure.table_version_id) : undefined },
    idConjuntoDatos,
  )
  return {
    created: Boolean(raw.created),
    figure_id: versionNorm.figure_id,
    version_no: versionNorm.version_no,
    figure_version: versionNorm,
  }
}

export async function listarVersionesFigura(
  idProyecto: string,
  idConjuntoDatos: string,
  idFigura: string,
): Promise<VersionFiguraInvestigacion[]> {
  const respuestaAuxiliar = await solicitudAPI<{ figure?: { id?: string; table_version_id?: string; name?: string }; versions: Array<Record<string, unknown>> }>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/figures/${idFigura}/versions`,
  )
  return (respuestaAuxiliar.versions ?? []).map((v) =>
    normalizarVersionFigura(v, respuestaAuxiliar.figure, idConjuntoDatos),
  )
}

export async function obtenerVersionFigura(
  idProyecto: string,
  idConjuntoDatos: string,
  idFigura: string,
  numeroVersion: number,
): Promise<VersionFiguraInvestigacion> {
  const raw = await solicitudAPI<Record<string, unknown>>(
    `/projects/${idProyecto}/datasets/${idConjuntoDatos}/figures/${idFigura}/versions/${numeroVersion}`,
  )
  const figure = raw.figure && typeof raw.figure === "object" ? (raw.figure as { id?: string; table_version_id?: string; name?: string }) : undefined
  const ver = raw.version && typeof raw.version === "object" ? (raw.version as Record<string, unknown>) : raw
  return normalizarVersionFigura(ver, figure, idConjuntoDatos)
}

export function obtenerURLVistaPreviaFigura(
  idProyecto: string,
  idConjuntoDatos: string,
  idFigura: string,
  numeroVersion: number,
): string {
  return `/api/v1/projects/${idProyecto}/datasets/${idConjuntoDatos}/figures/${idFigura}/versions/${numeroVersion}/preview.png`
}

export type CitaPropuestaArtefacto = {
  source_id: string
  page_no: number
  evidence_quote: string
}

export type PropuestaArtefactoFuentes = {
  artifact_kind: "TABLE" | "FIGURE" | "MERMAID"
  title: string
  summary: string
  columns: string[]
  rows: Array<Record<string, string | number | null>>
  chart_type: "BAR" | "HORIZONTAL_BAR" | "LINE" | "SCATTER" | "HISTOGRAM" | "BOXPLOT" | "PIE" | ""
  x_column: string
  y_column: string
  diagrama_mermaid: string
  source_citations: CitaPropuestaArtefacto[]
}

export type RespuestaProponerArtefactoFuentes = {
  proposal: PropuestaArtefactoFuentes
  sources_used: Array<{
    source_id: string
    title: string
    passages_used: number
    tables_used: number
  }>
  provider: string
  model: string
}

export async function proponerArtefactoDesdeFuentes(
  idProyecto: string,
  cargaUtil: {
    source_ids: string[]
    prompt_text: string
    artifact_kind: "TABLE" | "FIGURE" | "MERMAID"
  },
  tokenCsrf?: string,
): Promise<RespuestaProponerArtefactoFuentes> {
  return solicitudAPI<RespuestaProponerArtefactoFuentes>(
    `/projects/${encodeURIComponent(idProyecto)}/artifacts/propose-from-sources`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
}

export type RespuestaMaterializarTablaFuentes = {
  dataset: Record<string, unknown>
  table: Record<string, unknown>
  figure?: Record<string, unknown> | null
}

export async function materializarTablaDesdePropuesta(
  idProyecto: string,
  cargaUtil: {
    name: string
    columns: string[]
    rows: Array<Record<string, unknown>>
    idempotency_key: string
    description?: string
    chart_spec?: Record<string, unknown> | null
    accept_truncated_input?: boolean
  },
  tokenCsrf?: string,
): Promise<RespuestaMaterializarTablaFuentes> {
  return solicitudAPI<RespuestaMaterializarTablaFuentes>(
    `/projects/${encodeURIComponent(idProyecto)}/artifacts/materialize-table`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
}
