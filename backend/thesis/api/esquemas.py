"""Contratos de entrada de la API; comportamiento conservado del módulo original."""

from datetime import date
from uuid import UUID
from typing import Literal

from ninja import Schema
from pydantic import ConfigDict, Field, StrictInt


class PermisosProyectoSalida(Schema):
    can_read_project: bool
    can_edit_document: bool
    can_manage_workflow: bool
    can_review_chapters: bool


class ResumenProyectoSalida(Schema):
    project_id: UUID
    name: str
    title: str
    status: Literal["ACTIVE"]
    role: Literal["OWNER", "ADVISOR"]
    permissions: PermisosProyectoSalida


class ListaProyectosSalida(Schema):
    projects: list[ResumenProyectoSalida]
    offset: int
    limit: int
    has_more: bool


class CrearProyectoEntrada(Schema):
    name: str
    title: str | None = None

class RegistrarIdeaEntrada(Schema):
    description: str
    expected_version: int


class ActualizarPreliminaresEntrada(Schema):
    universidad: str | None = None
    facultad: str | None = None
    carrera: str | None = None
    grado_optar: str | None = None
    tipo_documento: str | None = None
    autor_nombre: str | None = None
    asesor_nombre: str | None = None
    ciudad: str | None = None
    pais: str | None = None
    anio: str | None = None
    dedicatoria: str | None = None
    agradecimiento: str | None = None
    resumen: str | None = None
    palabras_clave: list[str] | str | None = None
    abstract: str | None = None
    keywords: list[str] | str | None = None


class GenerarResumenAbstractEntrada(Schema):
    guardar: bool = False

class ImportarFuenteEntrada(Schema):
    openalex_id: str


class IniciarCargaArchivoEntrada(Schema):
    purpose: Literal["SOURCE", "MANUSCRIPT", "DATASET", "DATASET_VERSION"]
    filename: str
    size_bytes: StrictInt = Field(gt=0)
    content_type: str | None = None
    metadata: dict = Field(default_factory=dict)


class ConfirmarCargaArchivoEntrada(Schema):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

class PaginasOCREntrada(Schema):
    pages: list[StrictInt] | None = Field(default=None, max_length=1000)


class ExtraccionFuenteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    pdf_text_mode: str | None = None
    pdf_layout_pages: list[StrictInt] | str | None = None


class RevisionReferenciaBibliograficaEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reference_id: str | None = Field(default=None, min_length=1, max_length=80)
    excerpt_id: StrictInt | None = Field(default=None, gt=0)
    excerpt_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    start_char: StrictInt | None = Field(default=None, ge=0)
    end_char: StrictInt | None = Field(default=None, gt=0)
    reviewed_text: str = Field(min_length=1, max_length=20_000)
    idempotency_key: UUID


class ConsultarCrossrefReferenciaEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: UUID


class DecisionCotejoBibliograficoEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["ACCEPT_CANDIDATE", "REJECT_CANDIDATES", "CORRECT_METADATA"]
    candidate_id: str | None = Field(default=None, max_length=64)
    corrected_metadata: dict = Field(default_factory=dict)
    note: str = Field(default="", max_length=1000)
    idempotency_key: UUID


class AsistenciaIAReferenciaBibliograficaEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reference_id: str | None = Field(default=None, min_length=1, max_length=80)
    raw_text: str = Field(min_length=10, max_length=6000)
    physical_page: StrictInt = Field(ge=1, le=2000)


class AsistenciaIAPaginasBibliografiaEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pages: list[StrictInt] = Field(min_length=1, max_length=3)


class EstrategiaBusquedaEntrada(Schema):
    provider: str
    title: str
    topic: str
    query_text: str
    search_equation: str = ""
    concepts: list[str] = []
    filters: dict = {}
    search_url: str = ""
    idempotency_key: UUID

class RevisionEstrategiaBusquedaEntrada(EstrategiaBusquedaEntrada):
    expected_version: int

class EjecucionBusquedaManualEntrada(Schema):
    execution_date: date
    reported_result_count: int | None = None
    notes: str = ""
    idempotency_key: UUID

class SeleccionarCandidatoDescubrimientoEntrada(Schema):
    provider: str
    provider_record_id: str
    title: str
    authors: list[str] = []
    publication_year: int | None = None
    doi: str | None = None
    abstract: str = ""
    publication_venue: str = ""
    record_url: str = ""
    pdf_url: str = ""
    search_execution_id: UUID | None = None

class RecetaTablaEntrada(Schema):
    name: str
    spec: dict
    idempotency_key: UUID
    expected_version: int | None = None

class FiguraInvestigacionEntrada(Schema):
    name: str
    spec: dict
    idempotency_key: UUID
    expected_version: int | None = None
    accept_truncated_input: bool = False

class DecisionDuplicadoFuenteEntrada(Schema):
    source_id: UUID
    other_source_id: UUID
    decision: str
    primary_source_id: UUID | None = None
    note: str = ""
    idempotency_key: UUID

class BuscarPasajesEntrada(Schema):
    query: str
    limit: int = 5
    source_ids: list[UUID] | None = None

class GuardarPasoEntrada(Schema):
    content_md: str
    output_data: dict
    expected_version: int
    idempotency_key: UUID

class FuenteCitaEntrada(Schema):
    source_id: UUID
    locator: str = ""

class MarcaCitaEntrada(Schema):
    group_id: UUID
    block_id: UUID
    position: int
    sources: list[FuenteCitaEntrada]

class CandidatoEvidenciaCitaEntrada(Schema):
    excerpt_id: int
    claim_start: int
    claim_end: int
    excerpt_start: int
    excerpt_end: int
    idempotency_key: UUID

class DecisionEvidenciaCitaEntrada(Schema):
    status: str
    expected_version: int
    idempotency_key: UUID
    note: str = ""

class PropuestaReemplazoCitaEntrada(Schema):
    replacement_source_id: UUID
    rationale: str
    idempotency_key: UUID

class DecisionReemplazoCitaEntrada(Schema):
    action: str
    expected_document_version: int
    idempotency_key: UUID
    reason: str = ""

class ImportarZoteroEntrada(Schema):
    item_key: str

class GuardarDocumentoCapituloEntrada(Schema):
    content_tree: dict
    citations: list[MarcaCitaEntrada] = []
    expected_version: int
    idempotency_key: UUID


class SintetizarCapituloProsaEntrada(Schema):
    focus: str = ""


class MejorarParrafoEntrada(Schema):
    block_id: str
    text: str
    mode: str = "expand"
    instruction: str = ""

class AsignarAsesorEntrada(Schema):
    email: str

class ComentarioEntrada(Schema):
    snapshot_id: UUID | None = None
    start_cp: int
    end_cp: int
    anchor_block_id: UUID | None = None
    anchor_segment_index: int | None = None
    anchor_start_cp: int | None = None
    anchor_end_cp: int | None = None
    selected_text: str
    body: str

class DecisionEntrada(Schema):
    action: str
    reason: str = ""

class CitaTextualEntrada(Schema):
    quote: str
    limit: int = 5

class VinculoEvidenciaEntrada(Schema):
    excerpt_id: int
    claim_text: str
    start_char: int
    end_char: int
    matched_text: str
    revision_id: int | None = None


class VincularPasajeEvidenciaEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    passage_id: StrictInt = Field(gt=0)
    claim_text: str = Field(min_length=10, max_length=1000)
    idempotency_key: UUID

class DecisionEvidenciaEntrada(Schema):
    decision: str
    note: str = ""

class ActualizarTareaRecorridoEntrada(Schema):
    task_id: str
    title: str | None = None
    description: str = ""
    chapter_no: int | None = None
    order_index: int | None = None
    is_active: bool | None = None
    is_optional: bool | None = None
    prompt_text: str | None = None
    output_schema: dict | None = None

class DependenciaRecorridoEntrada(Schema):
    source: str
    target: str
    type: str = "DATA_REQUIRED"
    field: str = ""
    blocking: bool = True
    reason: str = ""

class BorradorRecorridoEntrada(Schema):
    tasks: list[ActualizarTareaRecorridoEntrada] = []
    dependencies: list[DependenciaRecorridoEntrada] | None = None
    expected_version: int = 0

class PublicarRecorridoEntrada(Schema):
    change_summary: str = ""
    expected_version: int

class RestaurarRecorridoEntrada(Schema):
    target_version_no: int
    change_summary: str = ""

class EjecutarTareaRecorridoEntrada(Schema):
    input_data: dict = {}
    output_data: dict
    idempotency_key: UUID

class GenerarPropuestaTareaEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    execution_mode: Literal["SERVER", "BYOA"] = "SERVER"
    agent_connection_id: UUID | None = None
    expected_state_version: int | None = None
    workflow_version_no: int | None = None
    input_data: dict = {}
    context_refs: list[dict] = []
    prompt_override: str | None = None
    idempotency_key: UUID


class MejorarInstruccionEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    raw_instruction: str = Field(min_length=2, max_length=2000)
    chapter_no: int | None = None
    task_id: str = ""
    tone: Literal["ACADEMICO_FORMAL", "ANALITICO_CRITICO", "TECNICO_APLICADO"] = "ACADEMICO_FORMAL"
    depth: Literal["STANDARD", "EXTENDED"] = "STANDARD"
    focus: str = Field(default="", max_length=400)


class ActualizarPromptTareaEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    prompt_text: str | None = Field(default=None, max_length=8000)
    reset_to_default: bool = False


class ProponerArtefactoFuentesEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    source_ids: list[str]
    prompt_text: str
    artifact_kind: Literal["TABLE", "FIGURE", "MERMAID"] = "TABLE"


class MaterializarTablaFuentesEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    name: str
    columns: list[str]
    rows: list[dict]
    idempotency_key: UUID
    description: str = ""
    chart_spec: dict | None = None
    accept_truncated_input: bool = False

class TareaLoteIAEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    input_data: dict = {}
    context_refs: list[dict] = []

class CrearLoteIAEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    tasks: list[TareaLoteIAEntrada]
    expected_state_version: int
    workflow_version_no: int
    idempotency_key: UUID

class CrearSintesisLoteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    job_ids: list[UUID]
    idempotency_key: UUID

class DecidirSintesisLoteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    decision: str
    decision_key: UUID
    reason: str = ""

class CrearInvitacionApoyoEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    invited_email: str
    task_id: str
    task_instructions: str
    source_ids: list[UUID] = []
    ttl_hours: int = 168

class AceptarInvitacionApoyoEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    invite_token: str

class ContribucionApoyoEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    response_text: str
    source_excerpt_ids: list[int] = []
    idempotency_key: UUID

class AceptarPropuestaIAEntrada(Schema):
    expected_state_version: int
    decision_key: UUID
    expected_document_version: int | None = None
    proposal_sha256: str | None = None

class RechazarPropuestaIAEntrada(Schema):
    decision_key: UUID
    reason: str = ""

class CrearConexionAgenteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    name: str
    runtime: Literal["ANTIGRAVITY_CLI", "CODEX_CLI", "OPENCODE_CLI"] = "ANTIGRAVITY_CLI"


class ConectarZoteroApiKeyEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    api_key: str
    zotero_user_id: str | None = None


class EventoAgenteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    type: Literal["progress", "tool_activity"]
    payload: dict


class CompletarAgenteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    output_data: dict
    provenance: dict = {}
    usage_data: dict = {}


class FallarAgenteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    error_code: str
    message: str


class ConfirmarFichaBibliograficaFuenteEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    title: str
    authors: list[str] = []
    publication_year: int | str | None = None
    doi: str = ""
    publication_venue: str = ""
    landing_page_url: str = ""
    abstract: str | None = None
    confirmation_origin: str = "MANUAL"
    lookup_id: int | None = None
    note: str = ""


class RubricaAsesorEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    rigor: bool = False
    citas: bool = False
    redaccion: bool = False
    sin_placeholders: bool = False


class NotaAsesorCapituloEntrada(Schema):
    model_config = ConfigDict(extra="forbid")

    rubric: RubricaAsesorEntrada = Field(default_factory=RubricaAsesorEntrada)
    private_note: str = Field(default="", max_length=10000)
