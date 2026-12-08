"""Fuentes científicas, extractos y vínculos de evidencia."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from pgvector.django import VectorField

from .capitulos import ChapterRevision
from .proyectos import Project


class SourceDocument(models.Model):
    class Kind(models.TextChoices):
        EXTERNAL = "EXTERNAL", "Fuente externa"
        UPLOAD = "UPLOAD", "Archivo aportado"

    class Status(models.TextChoices):
        PENDING_EXTRACTION = "PENDING_EXTRACTION", "Archivo pendiente de extracción"
        METADATA_CHECKED = "METADATA_CHECKED", "Registro consultado"
        UNVERIFIED_METADATA = "UNVERIFIED_METADATA", "Metadatos no cotejados"
        TEXT_CHECKED = "TEXT_CHECKED", "Texto extraído; no implica verificación científica"
        OCR_REQUIRED = "OCR_REQUIRED", "PDF sin texto extraíble"
        REJECTED = "REJECTED", "Excluido por filtro documental"

    class ExtractionMethod(models.TextChoices):
        POPPLER = "POPPLER", "Texto del PDF original"
        OCR = "OCR", "Texto de copia procesada por OCR"
        PYTHON_DOCX = "PYTHON_DOCX", "Extracción estructural DOCX"
        PYTHON_PPTX = "PYTHON_PPTX", "Extracción estructural PPTX"
        OPENPYXL = "OPENPYXL", "Extracción estructural XLSX"

    class ExtractionState(models.TextChoices):
        NOT_STARTED = "NOT_STARTED", "Sin iniciar"
        QUEUED = "QUEUED", "En cola"
        EXTRACTED = "EXTRACTED", "Extracción con texto disponible"
        OCR_REQUIRED = "OCR_REQUIRED", "OCR pendiente para páginas sin texto"
        PARTIAL = "PARTIAL", "Extracción parcial"
        NO_TEXT = "NO_TEXT", "Sin texto extraíble"
        FAILED = "FAILED", "Extracción fallida"

    class RecordProvider(models.TextChoices):
        OPENALEX = "OPENALEX", "OpenAlex"
        SEMANTIC_SCHOLAR = "SEMANTIC_SCHOLAR", "Semantic Scholar"
        ALICIA = "ALICIA", "ALICIA / CONCYTEC"
        CROSSREF = "CROSSREF", "Crossref"
        OPEN_LIBRARY = "OPEN_LIBRARY", "Open Library (Internet Archive)"
        ARXIV = "ARXIV", "arXiv"
        DOAJ = "DOAJ", "DOAJ (Acceso Abierto)"
        OPENAIRE = "OPENAIRE", "OpenAIRE"
        EUROPE_PMC = "EUROPE_PMC", "Europe PMC"
        SCOPUS = "SCOPUS", "Scopus (archivo importado por el usuario)"
        WEB_OF_SCIENCE = "WEB_OF_SCIENCE", "Web of Science (archivo importado por el usuario)"
        ZOTERO = "ZOTERO", "Zotero (biblioteca vinculada por el usuario)"
        OTHER = "OTHER", "Otro registro bibliográfico"

    class MetadataOrigin(models.TextChoices):
        PROVIDER_API = "PROVIDER_API", "Consulta de API del proveedor"
        USER_FILE_IMPORT = "USER_FILE_IMPORT", "Archivo bibliográfico del usuario"
        USER_SELECTED_CANDIDATE = "USER_SELECTED_CANDIDATE", "Resultado seleccionado por el usuario"
        USER_UPLOADED_FILE = "USER_UPLOADED_FILE", "Archivo cargado por el usuario"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="sources")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.EXTERNAL)
    openalex_id = models.URLField(max_length=255, null=True, blank=True)
    record_provider = models.CharField(max_length=24, choices=RecordProvider.choices, blank=True, default=RecordProvider.OPENALEX)
    metadata_origin = models.CharField(max_length=32, choices=MetadataOrigin.choices, default=MetadataOrigin.PROVIDER_API)
    provider_record_id = models.CharField(max_length=512, null=True, blank=True)
    imported_file_sha256 = models.CharField(max_length=64, null=True, blank=True)
    imported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="imported_bibliographic_sources")
    title = models.TextField()
    authors_json = models.JSONField(default=list)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    doi = models.CharField(max_length=255, null=True, blank=True)
    abstract = models.TextField(blank=True)
    publication_venue = models.TextField(blank=True)
    url = models.URLField(max_length=2048, null=True, blank=True)
    pdf_url = models.URLField(max_length=2048, null=True, blank=True)
    openalex_retracted = models.BooleanField(null=True, blank=True)
    storage_key = models.CharField(max_length=500, null=True, blank=True)
    original_filename = models.CharField(max_length=255, blank=True, default="")
    sha256 = models.CharField(max_length=64, null=True, blank=True)
    derived_storage_key = models.CharField(max_length=500, null=True, blank=True)
    derived_sha256 = models.CharField(max_length=64, null=True, blank=True)
    extraction_method = models.CharField(max_length=16, choices=ExtractionMethod.choices, null=True, blank=True)
    extraction_state = models.CharField(max_length=20, choices=ExtractionState.choices,
                                        default=ExtractionState.NOT_STARTED)
    extraction_details_json = models.JSONField(default=dict)
    mime_type = models.CharField(max_length=100, null=True, blank=True)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    verification_status = models.CharField(max_length=20, choices=Status.choices, default=Status.METADATA_CHECKED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_document"
        constraints = [
            models.UniqueConstraint(fields=["project", "openalex_id"], condition=Q(openalex_id__isnull=False), name="source_project_openalex_unique"),
            models.UniqueConstraint(fields=["project", "record_provider", "provider_record_id"],
                                    condition=Q(provider_record_id__isnull=False), name="source_project_provider_record_unique"),
            models.UniqueConstraint(fields=["project", "sha256"], condition=Q(sha256__isnull=False), name="source_project_sha_unique"),
            models.CheckConstraint(condition=Q(page_count__isnull=True) | Q(page_count__gt=0), name="source_positive_pages"),
            models.CheckConstraint(
                condition=Q(kind="EXTERNAL", record_provider__gt="")
                | Q(kind="UPLOAD", storage_key__isnull=False, sha256__isnull=False),
                name="source_kind_payload",
            ),
        ]
        indexes = [models.Index(fields=["project", "verification_status"], name="source_project_status_idx")]


class SourceExcerpt(models.Model):
    source = models.ForeignKey(SourceDocument, on_delete=models.CASCADE, related_name="excerpts")
    chunk_no = models.PositiveIntegerField()
    page_no = models.PositiveIntegerField()
    text = models.TextField()
    text_sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_excerpt"
        constraints = [
            models.UniqueConstraint(fields=["source", "chunk_no"], name="excerpt_source_chunk_unique"),
            models.CheckConstraint(condition=Q(chunk_no__gt=0, page_no__gt=0), name="excerpt_positive_location"),
            models.CheckConstraint(condition=~Q(text=""), name="excerpt_nonempty_text"),
        ]
        indexes = [models.Index(fields=["source", "page_no", "chunk_no"], name="excerpt_source_page_idx")]


class SourceSegment(models.Model):
    """Unidad de texto extraído con localizador propio del formato original."""

    class Kind(models.TextChoices):
        PARAGRAPH = "PARAGRAPH", "Párrafo"
        TABLE = "TABLE", "Tabla"
        SLIDE_TEXT = "SLIDE_TEXT", "Texto de diapositiva"
        SPREADSHEET_ROW = "SPREADSHEET_ROW", "Fila de hoja"
        IMAGE_REFERENCE = "IMAGE_REFERENCE", "Referencia a imagen no OCR"

    source = models.ForeignKey(SourceDocument, on_delete=models.CASCADE, related_name="segments")
    sequence_no = models.PositiveIntegerField()
    kind = models.CharField(max_length=24, choices=Kind.choices)
    locator_json = models.JSONField(default=dict)
    text = models.TextField(blank=True)
    text_sha256 = models.CharField(max_length=64)
    extraction_method = models.CharField(max_length=24)
    extraction_version = models.CharField(max_length=80)
    metadata_json = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_segment"
        constraints = [
            models.UniqueConstraint(fields=["source", "sequence_no"], name="segment_source_seq_unique"),
            models.CheckConstraint(condition=Q(sequence_no__gt=0), name="segment_positive_sequence"),
            models.CheckConstraint(condition=~Q(text="") | Q(kind="IMAGE_REFERENCE"), name="segment_text_or_image_ref"),
        ]
        indexes = [models.Index(fields=["source", "kind", "sequence_no"], name="segment_source_kind_seq_idx")]


class SourcePassage(models.Model):
    """Pasaje indexado que conserva su excerpt PDF o segmento multiformato."""

    excerpt = models.ForeignKey(SourceExcerpt, on_delete=models.CASCADE, null=True, blank=True, related_name="passages")
    segment = models.ForeignKey(SourceSegment, on_delete=models.CASCADE, null=True, blank=True, related_name="passages")
    start_char = models.PositiveIntegerField()
    text = models.TextField()
    text_sha256 = models.CharField(max_length=64)
    embedding = VectorField(dimensions=384)
    embedding_model = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_passage"
        constraints = [
            models.UniqueConstraint(fields=["excerpt", "start_char"], name="passage_excerpt_start_unique"),
            models.UniqueConstraint(fields=["segment", "start_char"], name="passage_segment_start_unique"),
            models.CheckConstraint(
                condition=(Q(excerpt__isnull=False, segment__isnull=True) | Q(excerpt__isnull=True, segment__isnull=False)),
                name="passage_exactly_one_locator",
            ),
        ]


class SourceGrobidAnalysis(models.Model):
    """Extracción automática GROBID, separada de la verificación de portada."""

    source = models.OneToOneField(SourceDocument, on_delete=models.CASCADE, related_name="grobid_analysis")
    input_sha256 = models.CharField(max_length=64)
    tei_sha256 = models.CharField(max_length=64)
    tei_xml = models.TextField()
    extracted_title = models.TextField(blank=True)
    extracted_authors_json = models.JSONField(default=list)
    references_json = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_grobid_analysis"


class SourceBibliographyAnalysis(models.Model):
    """Extracción bibliográfica genérica; nunca representa XML/TEI de GROBID."""

    source = models.ForeignKey(SourceDocument, on_delete=models.CASCADE, related_name="bibliography_analyses")
    input_sha256 = models.CharField(max_length=64)
    engine = models.CharField(max_length=40)
    engine_version = models.CharField(max_length=64)
    output_sha256 = models.CharField(max_length=64)
    extracted_title = models.TextField(blank=True)
    extracted_authors_json = models.JSONField(default=list)
    metadata_origin = models.CharField(max_length=24, blank=True)
    analysis_details_json = models.JSONField(default=dict)
    references_json = models.JSONField(default=list)
    api_requests_json = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_bibliography_analysis"
        constraints = [models.UniqueConstraint(
            fields=["source", "input_sha256", "engine", "engine_version"],
            name="source_bibliography_cache_unique",
        )]
        indexes = [models.Index(fields=["source", "input_sha256"], name="source_bibliography_hash_idx")]


class SourceBibliographyReview(models.Model):
    """Evento append-only de selección/corrección humana, separado del resultado automático."""

    class Decision(models.TextChoices):
        SELECTED = "SELECTED", "Texto seleccionado por el tesista"
        CORRECTED = "CORRECTED", "Texto corregido por el tesista"

    source = models.ForeignKey(SourceDocument, on_delete=models.CASCADE, related_name="bibliography_reviews")
    analysis = models.ForeignKey(
        SourceBibliographyAnalysis, on_delete=models.PROTECT, related_name="human_reviews",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bibliography_reviews",
    )
    input_sha256 = models.CharField(max_length=64)
    output_sha256 = models.CharField(max_length=64)
    reference_id = models.CharField(max_length=80, blank=True, default="")
    excerpt_id = models.PositiveBigIntegerField(null=True, blank=True)
    excerpt_sha256 = models.CharField(max_length=64, blank=True, default="")
    physical_page = models.PositiveIntegerField()
    physical_pages_json = models.JSONField(default=list)
    start_char = models.PositiveIntegerField(null=True, blank=True)
    end_char = models.PositiveIntegerField(null=True, blank=True)
    original_text = models.TextField()
    reviewed_text = models.TextField()
    decision = models.CharField(max_length=10, choices=Decision.choices)
    idempotency_key = models.UUIDField()
    request_sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_bibliography_review"
        constraints = [
            models.UniqueConstraint(
                fields=["source", "actor", "idempotency_key"],
                name="bibliography_review_idempotency_unique",
            ),
            models.CheckConstraint(condition=Q(physical_page__gt=0), name="bibliography_review_positive_page"),
            models.CheckConstraint(
                condition=(
                    Q(excerpt_id__isnull=True, start_char__isnull=True, end_char__isnull=True)
                    | Q(excerpt_id__isnull=False, start_char__isnull=False,
                        end_char__isnull=False, end_char__gt=F("start_char"))
                ),
                name="bibliography_review_excerpt_range_pair",
            ),
        ]
        indexes = [models.Index(fields=["analysis", "created_at"], name="bib_review_analysis_idx")]


class SourceBibliographyLookup(models.Model):
    """Consulta explícita y por revisión humana a un registro bibliográfico externo."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "En curso"
        COMPLETED = "COMPLETED", "Candidatos obtenidos"
        NO_MATCH = "NO_MATCH", "Sin candidatos"
        NOT_FOUND = "NOT_FOUND", "DOI no encontrado"
        UNAVAILABLE = "UNAVAILABLE", "Registro no disponible"
        FAILED = "FAILED", "Error interno"
        SUPERSEDED = "SUPERSEDED", "Intento vencido"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.ForeignKey(
        SourceBibliographyReview, on_delete=models.PROTECT, related_name="external_lookups",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bibliography_lookups",
    )
    idempotency_key = models.UUIDField()
    request_sha256 = models.CharField(max_length=64)
    query_sha256 = models.CharField(max_length=64)
    query_characters = models.PositiveIntegerField()
    query_kind = models.CharField(max_length=32)
    provider = models.CharField(max_length=16, default="CROSSREF")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    candidates_json = models.JSONField(default=list)
    error_code = models.CharField(max_length=40, blank=True, default="")
    lease_token = models.UUIDField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    requested_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "source_bibliography_lookup"
        constraints = [
            models.UniqueConstraint(
                fields=["review", "actor", "idempotency_key"],
                name="bib_lookup_idempotency_unique",
            ),
            models.UniqueConstraint(
                fields=["review"], condition=Q(status="PENDING"),
                name="bib_lookup_one_pending_per_review",
            ),
            models.CheckConstraint(
                condition=Q(query_sha256__regex=r"^[0-9a-f]{64}$"),
                name="bib_lookup_query_sha256_format",
            ),
            models.CheckConstraint(
                condition=Q(request_sha256__regex=r"^[0-9a-f]{64}$"),
                name="bib_lookup_request_sha256_format",
            ),
        ]
        indexes = [models.Index(fields=["review", "created_at"], name="bib_lookup_review_created_idx")]


class SourceBibliographyDecision(models.Model):
    """Decisión humana append-only sobre candidatos; nunca modifica la fuente canónica."""

    class Decision(models.TextChoices):
        ACCEPT_CANDIDATE = "ACCEPT_CANDIDATE", "Candidato elegido por el tesista"
        REJECT_CANDIDATES = "REJECT_CANDIDATES", "Candidatos rechazados por el tesista"
        CORRECT_METADATA = "CORRECT_METADATA", "Metadatos corregidos por el tesista"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lookup = models.ForeignKey(
        SourceBibliographyLookup, on_delete=models.PROTECT, related_name="decisions",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bibliography_decisions",
    )
    decision = models.CharField(max_length=24, choices=Decision.choices)
    candidate_id = models.CharField(max_length=64, blank=True, default="")
    corrected_metadata_json = models.JSONField(default=dict)
    note = models.CharField(max_length=1000, blank=True, default="")
    idempotency_key = models.UUIDField()
    request_sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "source_bibliography_decision"
        constraints = [
            models.UniqueConstraint(
                fields=["lookup", "actor", "idempotency_key"],
                name="bib_decision_idempotency_unique",
            ),
            models.CheckConstraint(
                condition=Q(request_sha256__regex=r"^[0-9a-f]{64}$"),
                name="bib_decision_request_sha256_format",
            ),
        ]
        indexes = [models.Index(fields=["lookup", "created_at"], name="bib_dec_lookup_created_idx")]


class SourceMetadataCheck(models.Model):
    """Respuesta conservada de Crossref; acredita un registro, no el contenido del PDF."""

    source = models.OneToOneField(SourceDocument, on_delete=models.PROTECT, related_name="metadata_check")
    doi = models.CharField(max_length=255)
    registry = models.CharField(max_length=20, default="CROSSREF")
    registered_title = models.TextField()
    registered_authors_json = models.JSONField(default=list)
    title_similarity = models.FloatField(null=True, blank=True)
    registry_record_json = models.JSONField(default=dict)
    checked_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "source_metadata_check"


class EvidenceLink(models.Model):
    """Vínculo candidato entre una afirmación y texto físicamente localizado."""

    class Status(models.TextChoices):
        CANDIDATE = "CANDIDATE", "Pendiente de revisión"
        CONFIRMED = "CONFIRMED", "Confirmado por asesor"
        REJECTED = "REJECTED", "Rechazado por asesor"

    class CreationChannel(models.TextChoices):
        WEB = "WEB", "Interfaz web"
        MCP = "MCP", "Herramienta MCP"

    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="evidence_links")
    revision = models.ForeignKey(ChapterRevision, on_delete=models.PROTECT, null=True, blank=True, related_name="evidence_links")
    excerpt = models.ForeignKey(SourceExcerpt, on_delete=models.PROTECT, related_name="evidence_links")
    passage = models.ForeignKey(
        SourcePassage, on_delete=models.PROTECT, null=True, blank=True, related_name="evidence_links",
    )
    claim_text = models.TextField()
    start_char = models.PositiveIntegerField()
    end_char = models.PositiveIntegerField()
    matched_text = models.TextField()
    excerpt_sha256 = models.CharField(max_length=64)
    source_sha256 = models.CharField(max_length=64, null=True, blank=True)
    extraction_sha256 = models.CharField(max_length=64, null=True, blank=True)
    passage_sha256 = models.CharField(max_length=64, null=True, blank=True)
    creation_channel = models.CharField(max_length=3, choices=CreationChannel.choices, default=CreationChannel.WEB)
    agent_connection = models.ForeignKey(
        "thesis.AgentConnection", null=True, blank=True, on_delete=models.PROTECT,
        related_name="evidence_links",
    )
    idempotency_key = models.UUIDField(null=True, blank=True)
    request_sha256 = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CANDIDATE)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_evidence_links")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="reviewed_evidence_links")
    review_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "evidence_link"
        constraints = [
            models.CheckConstraint(condition=Q(end_char__gt=models.F("start_char")), name="evidence_positive_range"),
            models.UniqueConstraint(
                fields=["project", "created_by", "idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="evidence_link_idempotency_unique",
            ),
            models.CheckConstraint(
                condition=(
                    Q(idempotency_key__isnull=True, request_sha256__isnull=True)
                    | Q(idempotency_key__isnull=False, request_sha256__regex=r"^[0-9a-f]{64}$")
                ),
                name="evidence_link_request_hash_pair",
            ),
            models.CheckConstraint(
                condition=(
                    Q(passage_id__isnull=True, passage_sha256__isnull=True)
                    | Q(passage_id__isnull=False, passage_sha256__regex=r"^[0-9a-f]{64}$")
                ),
                name="evidence_link_passage_hash_pair",
            ),
            models.CheckConstraint(
                condition=(
                    Q(creation_channel="WEB", agent_connection_id__isnull=True)
                    | Q(creation_channel="MCP", agent_connection_id__isnull=False)
                ),
                name="evidence_link_channel_agent_pair",
            ),
        ]
        indexes = [models.Index(fields=["project", "status"], name="evidence_project_status_idx")]


# Alias españoles para el código de la copia; se conserva la identidad Django
# usada por las migraciones y las tablas existentes.
DocumentoFuente = SourceDocument
ExtractoFuente = SourceExcerpt
SegmentoFuente = SourceSegment
