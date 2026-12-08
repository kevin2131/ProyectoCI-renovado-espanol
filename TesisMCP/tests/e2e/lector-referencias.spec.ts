import { expect, test, type Page, type Route } from "@playwright/test"

const csrf = "csrf-corte2-sintetico"
const proyectoId = "00000000-0000-4000-8000-000000000001"
const fuenteId = "00000000-0000-4000-8000-000000000002"
const hashPdf = "a".repeat(64)
const hashAnalisis = "b".repeat(64)
const hashExtracto = "c".repeat(64)
const candidato = "[1] Smith, A. (2020). Título sintético de referencia para revisión."
const extractoTexto = "📚 Texto previo. Smith, A. (2020). Referencia sintética para selección manual. Texto posterior."

type CapturaAPI = {
  paths: string[]
  reviewBody?: Record<string, unknown>
  lookupBody?: Record<string, unknown>
  decisionBody?: Record<string, unknown>
  lookups?: Array<Record<string, unknown>>
  role?: string
  evidenceLinks?: Array<Record<string, unknown>>
  evidenceBody?: Record<string, unknown>
  evidenceReviewBody?: Record<string, unknown>
}

function vinculoSintetico(estado: "CANDIDATE" | "CONFIRMED" = "CANDIDATE") {
  return {
    evidence_link_id: 900,
    project_id: proyectoId,
    revision_id: null,
    source_id: fuenteId,
    source_title: "Artículo sintético",
    physical_page: 2,
    excerpt_id: 44,
    passage_id: 88,
    claim_text: "La afirmación sintética requiere contraste documental.",
    matched_text: "El pasaje físico sintético aparece en la página dos.",
    start_char: 4,
    end_char: 59,
    excerpt_sha256: "c".repeat(64),
    source_sha256: "a".repeat(64),
    extraction_sha256: "b".repeat(64),
    passage_sha256: "f".repeat(64),
    creation_channel: "WEB",
    agent_connection_id: null,
    status: estado,
    reviewed_by_id: estado === "CONFIRMED" ? 19 : null,
    review_note: estado === "CONFIRMED" ? "Revisión sintética del asesor." : "",
    automatically_verified: false,
    idempotent_replay: false,
  }
}

function fuenteSintetica(estado: { verification_status?: string; extraction_state?: string } = {}) {
  return {
    source_id: fuenteId,
    project_id: proyectoId,
    kind: "UPLOAD",
    record_provider: "OTHER",
    provider_record_id: "",
    title: null,
    abstract: null,
    publication_venue: null,
    display_label: "PDF sintético de prueba",
    original_filename: "referencias-sinteticas.pdf",
    metadata_origin: "USER_UPLOADED_FILE",
    title_verified_against_cover: false,
    authors: [],
    publication_year: null,
    doi: null,
    record_url: "",
    landing_page_url: "",
    pdf_url: "",
    openalex_retracted: null,
    verification_status: estado.verification_status ?? "TEXT_CHECKED",
    physical_page_count: 3,
    ocr_page_limit: 10,
    pdf_layout_page_limit: 10,
    pdf_layout_available: false,
    text_extraction_method: "POPPLER",
    extraction_state: estado.extraction_state ?? "EXTRACTED",
    extraction_details: {},
    full_text_extracted: true,
    verification_level: "TEXT_EXTRACTED_UNVERIFIED",
    cover_metadata_verified: false,
    scientific_claims_verified: false,
    excerpt_count: 1,
    segment_count: 0,
  }
}

function analisisSintetico(sectionFound: boolean) {
  return {
    source_id: fuenteId,
    engine: "tesismcp-excerpts-regex-layout",
    engine_version: "2.1.0",
    input_sha256: hashPdf,
    output_sha256: hashAnalisis,
    extracted_title: "",
    extracted_authors: [],
    metadata_origin: "PDF_INFO",
    analysis_details: {
      physical_page_count: 3,
      section_found: sectionFound,
      section_start_page: sectionFound ? 2 : null,
      extracted_text_sha256: hashExtracto,
      extracted_excerpt_count: 1,
      warnings: sectionFound ? ["REFERENCE_BOUNDARIES_HEURISTIC"] : ["NO_BIBLIOGRAPHY_SECTION"],
    },
    reference_count: sectionFound ? 1 : 0,
    reference_offset: 0,
    references: sectionFound ? [{
      reference_id: "ref-0001",
      physical_page: 2,
      physical_pages: [2],
      raw_text: candidato,
      context_before: "Referencias",
      context_after: "Agradecimientos",
      boundary_confidence: "HEURISTIC",
      title: "Título sintético de referencia para revisión",
      authors: ["Smith, A."],
      year: "2020",
      doi: null,
      verified_against_original: false,
      registry_match: { status: "NOT_CHECKED" },
    }] : [],
    api_requests: [],
    verification_level: "MACHINE_EXTRACTED_UNVERIFIED",
    cover_metadata_verified: false,
    references_verified: false,
    analysis_status: sectionFound ? "ANALYZED" : "NO_REFERENCES_FOUND",
  }
}

async function prepararAPI(
  page: Page,
  sectionFound: boolean,
  captura: CapturaAPI,
  estadoFuente: { verification_status?: string; extraction_state?: string } = {},
  rol = "OWNER",
) {
  await page.route("**/api/v1/**", async (route: Route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    captura.paths.push(`${request.method()} ${path}`)

    if (path === "/api/v1/auth/session/") {
      await route.fulfill({ status: 200, json: {
        authenticated: true,
        user: { id: "7", email: "tesista@example.test", display_name: "Tesista sintético" },
        csrf_token: csrf,
      } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}`) {
      await route.fulfill({ status: 200, json: {
        project_id: proyectoId, name: "Proyecto sintético", title: "Ensayo del lector", status: "ACTIVE",
        idea_provisional: "", state_version: 1,
      } })
      return
    }
    if (path === "/api/v1/projects") {
      await route.fulfill({ status: 200, json: {
        projects: [{
          project_id: proyectoId, name: "Proyecto sintético", title: "Ensayo del lector", status: "ACTIVE",
          role: rol, permissions: {
            can_read_project: true, can_edit_document: true, can_manage_workflow: true, can_review_chapters: true,
          },
        }], offset: 0, limit: 100, has_more: false,
      } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/sources`) {
      await route.fulfill({ status: 200, json: [fuenteSintetica(estadoFuente)] })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/sources/${fuenteId}/bibliography` && request.method() === "GET") {
      await route.fulfill({ status: 200, json: analisisSintetico(sectionFound) })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/sources/${fuenteId}/bibliography` && request.method() === "POST") {
      await route.fulfill({ status: 202, json: { job_id: "job-bibliography-synthetic", project_id: proyectoId, source_id: fuenteId, kind: "BIBLIOGRAPHY", status: "QUEUED" } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/jobs/job-bibliography-synthetic/run-bibliography` && request.method() === "POST") {
      expect(request.headers()["x-csrftoken"]).toBe(csrf)
      await route.fulfill({ status: 200, json: { job_id: "job-bibliography-synthetic", project_id: proyectoId, source_id: fuenteId, kind: "BIBLIOGRAPHY", status: "SUCCEEDED", result: { reference_count: 1 } } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/sources/${fuenteId}/bibliography/reviews` && request.method() === "GET") {
      await route.fulfill({ status: 200, json: {
        source_id: fuenteId, input_sha256: hashPdf, output_sha256: hashAnalisis,
        offset: 0, limit: 50, total: 0, reviews: [],
      } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/sources/${fuenteId}/bibliography/reviews` && request.method() === "POST") {
      expect(request.headers()["x-csrftoken"]).toBe(csrf)
      captura.reviewBody = request.postDataJSON() as Record<string, unknown>
      await route.fulfill({ status: 201, json: {
        review_id: "revision-sintetica-1",
        reference_id: captura.reviewBody.reference_id ?? null,
        excerpt_id: captura.reviewBody.excerpt_id ?? null,
        excerpt_sha256: captura.reviewBody.excerpt_sha256 ?? null,
        physical_page: 2,
        physical_pages: [2],
        start_char: captura.reviewBody.start_char ?? null,
        end_char: captura.reviewBody.end_char ?? null,
        input_sha256: hashPdf,
        output_sha256: hashAnalisis,
        original_text: captura.reviewBody.reference_id ? candidato : Array.from(extractoTexto).slice(
          Number(captura.reviewBody.start_char), Number(captura.reviewBody.end_char),
        ).join(""),
        reviewed_text: captura.reviewBody.reviewed_text,
        decision: captura.reviewBody.reviewed_text === candidato ? "SELECTED" : "CORRECTED",
        verification_level: "HUMAN_TEXT_REVIEW_UNVERIFIED",
        created_at: "2026-11-14T12:00:00Z",
        idempotent_replay: false,
      } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/sources/${fuenteId}/bibliography/lookups` && request.method() === "GET") {
      await route.fulfill({ status: 200, json: {
        source_id: fuenteId, input_sha256: hashPdf, output_sha256: hashAnalisis,
        offset: 0, limit: 50, total: captura.lookups?.length ?? 0,
        lookups: captura.lookups ?? [], warning: "Comparaciones literales no verifican referencias.",
      } })
      return
    }
    if (/\/bibliography\/reviews\/[^/]+\/crossref$/.test(path) && request.method() === "POST") {
      expect(request.headers()["x-csrftoken"]).toBe(csrf)
      captura.lookupBody = request.postDataJSON() as Record<string, unknown>
      const cotejo = {
        lookup_id: "lookup-sintetico-1", review_id: "revision-sintetica-1",
        analysis_input_sha256: hashPdf, analysis_output_sha256: hashAnalisis,
        provider: "CROSSREF", query_kind: "bibliographic_reference_text",
        query_sha256: "d".repeat(64), query_characters: candidato.length,
        sent_pdf: false, status: "COMPLETED", error_code: null,
        candidates: [{
          candidate_id: "candidate-sintetico-1", doi: "10.5555/synthetic-reference",
          title: "Título sintético de referencia para revisión", authors: ["Smith, A."],
          year: 2020, publication_venue: "Revista sintética", url: "https://doi.org/10.5555/synthetic-reference",
          type: "journal-article", verified: false, verification_level: "CROSSREF_CANDIDATE_UNVERIFIED",
          differences: [{ field: "doi", status: "MISSING_FROM_EXTRACTED_REFERENCE", extracted_value: null, crossref_value: "10.5555/synthetic-reference" }],
        }],
        decisions: [], verification_level: "EXTERNAL_METADATA_CANDIDATES_UNVERIFIED",
        verified: false, idempotent_replay: false, requested_at: "2026-11-14T12:00:00Z",
        completed_at: "2026-11-14T12:00:01Z",
      }
      captura.lookups = [cotejo]
      await route.fulfill({ status: 200, json: cotejo })
      return
    }
    if (/\/bibliography\/lookups\/[^/]+\/decisions$/.test(path) && request.method() === "POST") {
      expect(request.headers()["x-csrftoken"]).toBe(csrf)
      captura.decisionBody = request.postDataJSON() as Record<string, unknown>
      const decision = {
        decision_id: `decision-sintetica-${(captura.lookups?.[0]?.decisions as unknown[] | undefined)?.length ?? 0}`,
        lookup_id: "lookup-sintetico-1", decision: captura.decisionBody.decision,
        candidate_id: captura.decisionBody.candidate_id ?? null,
        corrected_metadata: captura.decisionBody.corrected_metadata ?? {}, note: "",
        actor_id: 7, request_sha256: "e".repeat(64), verification_level: "HUMAN_DECISION_UNVERIFIED",
        created_at: "2026-11-14T12:00:02Z", idempotent_replay: false,
      }
      const anterior = captura.lookups?.[0] ?? {}
      captura.lookups = [{ ...anterior, decisions: [...((anterior.decisions as unknown[]) ?? []), decision] }]
      await route.fulfill({ status: 201, json: decision })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/sources/${fuenteId}/excerpts`) {
      await route.fulfill({ status: 200, json: {
        source: fuenteSintetica(estadoFuente),
        excerpts: [{ excerpt_id: 44, physical_page: 2, text: extractoTexto, text_sha256: hashExtracto }],
      } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/evidence-links` && request.method() === "GET") {
      await route.fulfill({ status: 200, json: captura.evidenceLinks ?? [] })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/passages/search` && request.method() === "POST") {
      expect(request.headers()["x-csrftoken"]).toBe(csrf)
      await route.fulfill({ status: 200, json: {
        query: request.postDataJSON().query,
        search_status: "CANDIDATES_ONLY",
        results: [{
          source_id: fuenteId, source_title: "Artículo sintético", passage_id: 88,
          excerpt_id: 44, segment_id: null, physical_page: 2,
          locator: { physical_page: 2 }, locator_kind: "PDF_PAGE", start_char: 4,
          text: "El pasaje físico sintético aparece en la página dos.",
          text_sha256: "f".repeat(64), cosine_distance: 0.125,
          embedding_model: "modelo-sintetico-384", supports_claim_verified: false,
        }],
      } })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/evidence-links/from-passage` && request.method() === "POST") {
      expect(request.headers()["x-csrftoken"]).toBe(csrf)
      captura.evidenceBody = request.postDataJSON() as Record<string, unknown>
      const vínculo = {
        ...vinculoSintetico(),
        claim_text: captura.evidenceBody.claim_text,
        passage_id: captura.evidenceBody.passage_id,
      }
      captura.evidenceLinks = [vínculo, ...(captura.evidenceLinks ?? [])]
      await route.fulfill({ status: 201, json: vínculo })
      return
    }
    if (path === `/api/v1/projects/${proyectoId}/evidence-links/900/review` && request.method() === "POST") {
      expect(request.headers()["x-csrftoken"]).toBe(csrf)
      captura.evidenceReviewBody = request.postDataJSON() as Record<string, unknown>
      const revisado = {
        ...vinculoSintetico(captura.evidenceReviewBody.decision === "CONFIRMED" ? "CONFIRMED" : "CANDIDATE"),
        review_note: captura.evidenceReviewBody.note,
      }
      captura.evidenceLinks = [revisado]
      await route.fulfill({ status: 200, json: revisado })
      return
    }
    await route.fulfill({ status: 404, json: { detail: `Ruta no prevista en prueba sintética: ${path}` } })
  })
}

test("el lector ejecuta un solo trabajo bibliográfico local bajo demanda", async ({ page }) => {
  const captura: { paths: string[]; reviewBody?: Record<string, unknown> } = { paths: [] }
  await prepararAPI(page, true, captura)
  await page.goto(`/proyectos/${proyectoId}/fuentes`)
  await page.getByRole("button", { name: "Analizar referencias (local)" }).click()

  await expect(page.getByRole("heading", { name: "Lector de referencias" })).toBeVisible()
  expect(captura.paths).toContain(`POST /api/v1/projects/${proyectoId}/sources/${fuenteId}/bibliography`)
  expect(captura.paths).toContain(`POST /api/v1/projects/${proyectoId}/jobs/job-bibliography-synthetic/run-bibliography`)
  expect(captura.paths.some((path) => /grobid|crossref|doi-check|semantic-scholar/i.test(path))).toBe(false)
})

test("selecciona y corrige una sugerencia sin verificarla ni llamar servicios externos", async ({ page }) => {
  const captura: { paths: string[]; reviewBody?: Record<string, unknown> } = { paths: [] }
  await prepararAPI(page, true, captura)
  await page.goto(`/proyectos/${proyectoId}/fuentes`)
  await page.getByRole("button", { name: "Ver análisis bibliográfico previo" }).click()
  await expect(page.getByRole("heading", { name: "Lector de referencias" })).toBeVisible()
  const pdf = page.getByRole("region", { name: "Lector de referencias" }).getByRole("link", { name: "Abrir PDF original" })
  await expect(pdf).toHaveAttribute("href", `/api/v1/projects/${proyectoId}/sources/${fuenteId}/file`)
  await expect(pdf).toHaveAttribute("target", "_blank")
  await expect(page.getByText("Frontera sugerida: HEURISTIC · no verificada")).toBeVisible()
  await page.getByRole("button", { name: "Seleccionar o corregir este texto" }).click()
  const textoCorregido = `${candidato} Corrección humana sintética.`
  await page.getByLabel("Texto seleccionado/corregido").fill(textoCorregido)
  await page.getByRole("button", { name: "Guardar revisión humana" }).click()

  await expect(page.getByText("Revisión humana guardada; no verifica la referencia contra su fuente oficial.")).toBeVisible()
  await expect(page.getByText("HUMAN_TEXT_REVIEW_UNVERIFIED · hash")).toBeVisible()
  expect(captura.reviewBody).toMatchObject({
    input_sha256: hashPdf,
    output_sha256: hashAnalisis,
    reference_id: "ref-0001",
    reviewed_text: textoCorregido,
  })
  expect(captura.paths.some((path) => /grobid|crossref|doi-check|semantic-scholar/i.test(path))).toBe(false)
})

test("consulta Crossref solo tras seleccionar una referencia y guarda decisión y corrección", async ({ page }) => {
  const captura: { paths: string[]; reviewBody?: Record<string, unknown>; lookupBody?: Record<string, unknown>; decisionBody?: Record<string, unknown>; lookups?: Array<Record<string, unknown>> } = { paths: [] }
  await prepararAPI(page, true, captura)
  await page.goto(`/proyectos/${proyectoId}/fuentes`)
  await page.getByRole("button", { name: "Ver análisis bibliográfico previo" }).click()
  await page.getByRole("button", { name: "Seleccionar o corregir este texto" }).click()
  await page.getByRole("button", { name: "Guardar revisión humana" }).click()
  await expect(page.getByRole("button", { name: "Consultar Crossref / DataCite para esta referencia" })).toBeVisible()
  expect(captura.paths.some((path) => /\/crossref(?:\s|$)/.test(path))).toBe(false)

  await page.getByRole("button", { name: "Consultar Crossref / DataCite para esta referencia" }).click()
  await expect(page.getByText("Candidato no verificado")).toBeVisible()
  await expect(page.getByText(/doi: MISSING FROM EXTRACTED REFERENCE/i)).toBeVisible()
  expect(captura.lookupBody).toEqual({ idempotency_key: expect.any(String) })
  expect(captura.paths.filter((path) => /\/crossref(?:\s|$)/.test(path))).toHaveLength(1)

  await page.getByRole("button", { name: "Elegir este candidato" }).click()
  await expect(page.getByText(/Decisión humana: ACCEPT_CANDIDATE/)).toBeVisible()
  await page.getByText("Corregir metadatos manualmente").click()
  await page.getByLabel("Título", { exact: true }).fill("Título corregido por el tesista")
  await page.getByRole("button", { name: "Guardar corrección humana" }).click()
  await expect(page.getByText(/Decisión humana: CORRECT_METADATA/)).toBeVisible()
  expect(captura.decisionBody).toMatchObject({
    decision: "CORRECT_METADATA",
    candidate_id: "candidate-sintetico-1",
    corrected_metadata: { title: "Título corregido por el tesista", year: "2020" },
  })
  expect(captura.paths.filter((path) => /\/crossref(?:\s|$)/.test(path))).toHaveLength(1)
})

test("si no hay sección permite navegar a página física y guardar una selección manual", async ({ page }) => {
  const captura: { paths: string[]; reviewBody?: Record<string, unknown> } = { paths: [] }
  await prepararAPI(page, false, captura)
  await page.goto(`/proyectos/${proyectoId}/fuentes`)
  await page.getByRole("button", { name: "Ver análisis bibliográfico previo" }).click()
  await expect(page.getByText("No se detectó la sección «Referencias».")).toBeVisible()
  await page.getByRole("button", { name: "Mostrar página" }).click()
  const parrafo = page.locator(".lector-referencias-pagina article p").filter({ hasText: "Smith, A. (2020). Referencia sintética" })
  await expect(parrafo).toBeVisible()
  const seleccionada = "Smith, A. (2020). Referencia sintética para selección manual."
  await parrafo.evaluate((elemento, texto) => {
    const nodo = elemento.firstChild
    if (!nodo) throw new Error("No se encontró el nodo de texto sintético")
    const inicio = (nodo.textContent || "").indexOf(texto)
    if (inicio < 0) throw new Error("No se encontró el texto sintético a seleccionar")
    const rango = document.createRange()
    rango.setStart(nodo, inicio)
    rango.setEnd(nodo, inicio + texto.length)
    const seleccion = window.getSelection()
    seleccion?.removeAllRanges()
    seleccion?.addRange(rango)
    elemento.dispatchEvent(new KeyboardEvent("keyup", { key: "ArrowRight", bubbles: true }))
  }, seleccionada)
  await expect(page.getByLabel("Texto seleccionado/corregido")).toHaveValue(seleccionada)
  const correccion = `${seleccionada} Corrección manual.`
  await page.getByLabel("Texto seleccionado/corregido").fill(correccion)
  await page.getByRole("button", { name: "Guardar revisión humana" }).click()

  await expect(page.getByText("Revisión humana guardada; no verifica la referencia contra su fuente oficial.")).toBeVisible()
  expect(captura.reviewBody).toMatchObject({
    input_sha256: hashPdf,
    output_sha256: hashAnalisis,
    excerpt_id: 44,
    excerpt_sha256: hashExtracto,
    start_char: Array.from(extractoTexto.slice(0, extractoTexto.indexOf(seleccionada))).length,
    end_char: Array.from(extractoTexto.slice(0, extractoTexto.indexOf(seleccionada))).length + Array.from(seleccionada).length,
    reviewed_text: correccion,
  })
  expect(captura.paths.some((path) => /grobid|crossref|doi-check|semantic-scholar/i.test(path))).toBe(false)
})

test("el tesista vincula un pasaje PDF con página y el asesor registra su revisión", async ({ page }) => {
  const captura: CapturaAPI = { paths: [] }
  await prepararAPI(page, false, captura)
  await page.goto(`/proyectos/${proyectoId}/fuentes`)
  await page.getByRole("button", { name: "Consulta de pasajes (NotebookLM)" }).click()

  const afirmacion = "La afirmación sintética requiere contraste documental."
  await page.getByLabel("Afirmación escrita por el tesista").fill(afirmacion)
  await page.getByRole("button", { name: "Buscar pasajes" }).click()
  await expect(page.getByText("Artículo sintético · Página física #2")).toBeVisible()
  await expect(page.getByRole("link", { name: "Abrir PDF original en página #2" }).first())
    .toHaveAttribute("href", `/api/v1/projects/${proyectoId}/sources/${fuenteId}/file#page=2`)
  await page.getByRole("button", { name: "Vincular a la afirmación" }).click()
  await expect(page.getByText(/Vínculo candidato guardado con fuente, página y hashes/)).toBeVisible()
  await expect(page.getByText("Artículo sintético · página física #2 · Candidato pendiente")).toBeVisible()
  expect(captura.evidenceBody).toMatchObject({ passage_id: 88, claim_text: afirmacion, idempotency_key: expect.any(String) })
  expect(captura.paths.some((path) => /crossref|grobid|docling/i.test(path))).toBe(false)

  const capturaAsesor: CapturaAPI = {
    paths: [],
    role: "ADVISOR",
    evidenceLinks: [vinculoSintetico()],
  }
  await page.unrouteAll({ behavior: "wait" })
  await prepararAPI(page, false, capturaAsesor, {}, "ADVISOR")
  await page.reload()
  await page.getByRole("button", { name: "Consulta de pasajes (NotebookLM)" }).click()
  await expect(page.getByText("Artículo sintético · página física #2 · Candidato pendiente")).toBeVisible()
  await page.getByLabel("Nota de revisión").fill("Revisado manualmente con el PDF sintético.")
  await page.getByRole("button", { name: "Asesor: respalda" }).click()
  await expect(page.getByText("Artículo sintético · página física #2 · Confirmado: respalda")).toBeVisible()
  expect(capturaAsesor.evidenceReviewBody).toEqual({ decision: "CONFIRMED", note: "Revisado manualmente con el PDF sintético." })
})

test("muestra procedencia MCP y conexión BYOA sin marcar respaldo automático", async ({ page }) => {
  const captura: CapturaAPI = {
    paths: [],
    evidenceLinks: [{
      ...vinculoSintetico(),
      creation_channel: "MCP",
      agent_connection_id: "12345678-abcd-4000-8000-000000000001",
    }],
  }
  await prepararAPI(page, false, captura)
  await page.goto(`/proyectos/${proyectoId}/fuentes`)
  await page.getByRole("button", { name: "Consulta de pasajes (NotebookLM)" }).click()

  await expect(page.getByText("Artículo sintético · página física #2 · Candidato pendiente")).toBeVisible()
  await expect(page.getByText("Intervención registrada mediante MCP · conexión BYOA 12345678.")).toBeVisible()
  await expect(page.getByRole("button", { name: "Asesor: respalda" })).toHaveCount(0)
})

test("un miembro del proyecto puede consultar candidatos, pero no mutar vínculos", async ({ page }) => {
  const captura: CapturaAPI = { paths: [], role: "MEMBER" }
  await prepararAPI(page, false, captura, {}, "MEMBER")
  await page.goto(`/proyectos/${proyectoId}/fuentes`)
  await page.getByRole("button", { name: "Consulta de pasajes (NotebookLM)" }).click()
  await page.getByLabel("Afirmación escrita por el tesista").fill("Afirmación sintética solo para lectura.")
  await page.getByRole("button", { name: "Buscar pasajes" }).click()
  await expect(page.getByText("Artículo sintético · Página física #2")).toBeVisible()
  await expect(page.getByRole("button", { name: "Vincular a la afirmación" })).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Asesor: respalda" })).toHaveCount(0)
  expect(captura.paths.some((path) => path.startsWith("POST ") && path.includes("evidence-links"))).toBe(false)
})

test("PDF sin texto explica OCR pendiente y no ofrece selección de contenido", async ({ page }) => {
  const captura: { paths: string[]; reviewBody?: Record<string, unknown> } = { paths: [] }
  await prepararAPI(page, false, captura, { verification_status: "OCR_REQUIRED", extraction_state: "NO_TEXT" })
  await page.goto(`/proyectos/${proyectoId}/fuentes`)

  await expect(page.getByText(/Este PDF todavía no tiene texto completo/)).toBeVisible()
  await expect(page.getByRole("button", { name: "Encolar OCR seleccionado" })).toBeVisible()
  await expect(page.getByRole("button", { name: "Guardar revisión humana" })).toHaveCount(0)
  expect(captura.paths.some((path) => /\/ocr(?:\/|$)|\/jobs\/ocr/i.test(path))).toBe(false)
})
