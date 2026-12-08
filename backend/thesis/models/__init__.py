"""Importaciones públicas de los modelos Django de TesisMCP."""

from .cuentas import UserManager, User, McpAccessToken
from .credencial_llm import CredencialLLMUsuario
from .invitaciones_cuenta import InvitacionCuenta
from .limites_recuperacion import LimiteSolicitudRecuperacion
from .correos_outbox import CorreoOutbox
from .cargas_archivos import SesionCargaArchivo
from .conexiones_agente import AgentConnection
from .proyectos import Project, ProjectParticipant
from .investigacion import ResearchProfile, ConsistencyRow, ResearchVariable, ConsistencyRowVariable, VariableDimension, Indicator
from .instrumentos import Instrument, InstrumentItem, InstrumentItemIndicator
from .capitulos import (
    StepProgress, Chapter, ChapterRevision, ChapterDocument, ChapterDocumentRevision,
    ChapterSnapshot, ReviewComment, ReviewEvent, AdvisorChapterNote,
)
from .recorridos import ProjectWorkflow, WorkflowTask, WorkflowDependency, WorkflowPrompt, WorkflowTaskExecution
from .trabajos_ia import AIGenerationJob
from .lotes_ia import AIGenerationBatch, AIGenerationBatchItem, AIGenerationBatchSynthesis
from .apoyos import ProjectSupportInvitation, SupportInvitationSource, SupportContribution
from .fuentes import (
    SourceDocument, SourceExcerpt, SourceSegment, DocumentoFuente, ExtractoFuente, SegmentoFuente,
    SourcePassage, SourceGrobidAnalysis, SourceBibliographyAnalysis, SourceBibliographyReview,
    SourceBibliographyLookup, SourceBibliographyDecision, SourceMetadataCheck, EvidenceLink,
)
from .documentos import DocumentJob, ManuscriptDocument, ManuscriptCitation
from .busquedas import SearchStrategy, SearchExecution, SearchExecutionSource
from .duplicados_fuentes import SourceDuplicateDecision
from .citas import (
    ChapterCitationOccurrence, CitationEvidenceReview, ChapterQualityAssessment,
    CitationReplacementProposal, CitationReplacementDecision,
)
from .integraciones import ZoteroConnection
from .datos_investigacion import (
    ResearchDataset, ResearchDatasetVersion, ResearchTableRecipe, ResearchTableRecipeVersion,
    ResearchFigure, ResearchFigureVersion,
)

__all__ = [
    "UserManager",
    "User",
    "CredencialLLMUsuario",
    "McpAccessToken",
    "InvitacionCuenta",
    "LimiteSolicitudRecuperacion",
    "CorreoOutbox",
    "SesionCargaArchivo",
    "AgentConnection",
    "Project",
    "ProjectParticipant",
    "ResearchProfile",
    "ConsistencyRow",
    "ResearchVariable",
    "ConsistencyRowVariable",
    "VariableDimension",
    "Indicator",
    "Instrument",
    "InstrumentItem",
    "InstrumentItemIndicator",
    "StepProgress",
    "Chapter",
    "ChapterRevision",
    "ChapterDocument",
    "ChapterDocumentRevision",
    "ChapterSnapshot",
    "ReviewComment",
    "ReviewEvent",
    "AdvisorChapterNote",
    "ProjectWorkflow",
    "WorkflowTask",
    "WorkflowDependency",
    "WorkflowPrompt",
    "WorkflowTaskExecution",
    "AIGenerationJob",
    "AIGenerationBatch",
    "AIGenerationBatchItem",
    "AIGenerationBatchSynthesis",
    "ProjectSupportInvitation",
    "SupportInvitationSource",
    "SupportContribution",
    "SourceDocument",
    "SourceExcerpt",
    "SourceSegment",
    "DocumentoFuente",
    "ExtractoFuente",
    "SegmentoFuente",
    "SourcePassage",
    "SourceGrobidAnalysis",
    "SourceBibliographyAnalysis",
    "SourceBibliographyReview",
    "SourceBibliographyLookup",
    "SourceBibliographyDecision",
    "SourceMetadataCheck",
    "EvidenceLink",
    "DocumentJob",
    "ManuscriptDocument",
    "ManuscriptCitation",
    "SearchStrategy",
    "SearchExecution",
    "SearchExecutionSource",
    "SourceDuplicateDecision",
    "ChapterCitationOccurrence",
    "CitationEvidenceReview",
    "ChapterQualityAssessment",
    "CitationReplacementProposal",
    "CitationReplacementDecision",
    "ZoteroConnection",
    "ResearchDataset",
    "ResearchDatasetVersion",
    "ResearchTableRecipe",
    "ResearchTableRecipeVersion",
    "ResearchFigure",
    "ResearchFigureVersion",
]
