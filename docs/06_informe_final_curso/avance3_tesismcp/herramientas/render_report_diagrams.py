#!/usr/bin/env python3
"""Render monochrome report diagrams from current docs and Django ORM models."""
from __future__ import annotations
import os, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / 'docs/06_informe_final_curso/avance3_tesismcp/figuras_renovado'
OUT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
os.environ.setdefault('DJANGO_SECRET_KEY', 'diagram-render-local-only')
import sys
sys.path.insert(0, str(ROOT / 'backend'))
import django
django.setup()
from django.apps import apps

STYLE='''graph [bgcolor="white", color="black", fontname="Arial", fontsize=11, labelloc="t", splines=ortho, nodesep=.35, ranksep=.55]; node [shape=box, style="rounded", color="black", fillcolor="white", fontname="Arial", fontsize=10, margin=".12,.08"]; edge [color="black", fontname="Arial", fontsize=8, arrowsize=.7];'''

def render(name, body, engine='dot'):
    dot=f'digraph G {{ {STYLE} {body} }}'
    (OUT/f'{name}.dot').write_text(dot, encoding='utf-8')
    for ext in ('svg','png'):
        subprocess.run(['dot', f'-T{ext}', str(OUT/f'{name}.dot'), '-o', str(OUT/f'{name}.{ext}')], check=True)

render('figura_01_arquitectura', '''label="Arquitectura de TesisMCP — corte local"; rankdir=LR;
subgraph cluster_people {label="Participantes"; Tesista; Asesor; Invitado [label="Apoyo invitado (alcance limitado)"];}
subgraph cluster_ui {label="Aplicación"; Web [label="Frontend web\\nReact + TypeScript"]; API [label="Backend\\nDjango + API REST"]; Domain [label="Servicios de dominio\\npermisos · validación · versionado"]; DB [shape=cylinder,label="PostgreSQL\\n+ pgvector"]; Files [shape=cylinder,label="Almacenamiento de documentos"] ;}
subgraph cluster_ai {label="Agente del usuario"; Agent [label="Runtime / CLI conectado"]; Adapter [label="Adaptadores BYOA locales"]; MCP [label="Servidor MCP\\nherramientas autorizadas"];}
Tesista->Web; Asesor->Web; Invitado->Web; Web->API [label="HTTPS / sesión + CSRF"]; API->Domain; Domain->DB; Domain->Files; Adapter->Agent [dir=both]; Adapter->MCP [dir=both]; MCP->Domain [label="identidad y permisos"];
API->Adapter [label="trabajo / resultado"];''')

render('figura_02_proceso_academico', '''label="Proceso propuesto: elaboración y revisión del capítulo"; rankdir=TB;
start [shape=oval,label="Inicio: tesista autenticado"]; project [label="Selecciona proyecto y recorrido activo"]; sources [label="Agrega documentos y fuentes; consulta pasajes"]; draft [label="Prepara y guarda una versión del capítulo"]; submit [label="Envía snapshot identificable a revisión"]; advisor [shape=diamond,label="Asesor revisa"]; comments [label="Registra observaciones vinculadas al snapshot"]; revise [label="Tesista corrige y guarda nueva versión"]; decision [shape=diamond,label="Decisión formal"]; approved [label="Snapshot aprobado"]; export [label="Exporta la versión permitida"]; end [shape=oval,label="Fin del ciclo"];
start->project->sources->draft->submit->advisor; advisor->comments [label="solicita cambios"]; comments->revise->submit; advisor->decision [label="sin cambios pendientes"]; decision->revise [label="reabrir / cambios"]; decision->approved [label="aprobar"]; approved->export->end;''')

render('figura_03_secuencia_byoa', '''label="Secuencia: propuesta de IA con revisión humana"; rankdir=LR;
node [shape=box,style="rounded",width=1.5]; U [label="Tesista"]; UI [label="Frontend"]; API [label="API Django"]; DB [label="PostgreSQL"]; AD [label="Adaptador BYOA"]; AG [label="Agente / CLI"];
U->UI [label="Solicita propuesta"]; UI->API [label="Petición autenticada"]; API->DB [label="Valida permiso y crea job"]; DB->API [label="job_id / estado"]; API->UI [label="estado inicial"]; UI->API [label="consulta de estado"]; API->AD [label="despacho del job"]; AD->AG [label="instrucción y contexto permitido"]; AG->AD [label="salida estructurada"]; AD->API [label="resultado y procedencia"]; API->DB [label="guarda como propuesta"]; UI->API [label="consulta resultado"]; API->UI [label="propuesta / advertencias"]; U->UI [label="acepta o rechaza"]; UI->API [label="decisión humana"]; API->DB [label="registra decisión / nueva revisión si acepta"];''')

render('figura_04_modelo_logico', '''label="Modelo lógico resumido por dominios"; rankdir=LR;
User [label="USUARIO\\ncuenta / sesión"]; Project [label="PROYECTO\\nmetadatos / estado"]; Member [label="PARTICIPACIÓN\\nrol / permisos"]; Workflow [label="RECORRIDO\\nversiones / tareas / prompts"]; Step [label="EJECUCIÓN DE TAREA\\nentrada / salida / procedencia"]; Source [label="FUENTE\\nmetadatos / archivo"]; Passage [label="PASAJES\\ntexto / localizador"]; Chapter [label="CAPÍTULO\\nestado / revisión"]; Doc [label="DOCUMENTO CANÓNICO\\nbloques / revisiones"]; Snapshot [label="SNAPSHOT\\ncontenido congelado"]; Review [label="OBSERVACIÓN Y EVENTO\\ncomentario / decisión"]; AI [label="JOB IA\\npropuesta / decisión humana"]; Data [label="DATOS Y FIGURAS\\nversiones / recetas"]; Support [label="INVITACIÓN DE APOYO\\ntarea / contribuciones"];
User->Member [label="1:N"]; Project->Member [label="1:N"]; Project->Workflow [label="1:N historial"]; Workflow->Step [label="1:N"]; Project->Source [label="1:N"]; Source->Passage [label="1:N"]; Project->Chapter [label="1:N"]; Chapter->Doc [label="0..1"]; Doc->Snapshot [label="versiones enviadas"]; Snapshot->Review [label="1:N"]; Project->AI [label="1:N"]; Project->Data [label="1:N"]; Project->Support [label="1:N"];''')

# Group current ORM entities into bounded physical views; include exact table and field names/types/FKs.
models={m.__name__:m for m in apps.get_models() if m._meta.app_label=='thesis'}
groups={
 'fisico_01_identidad_proyectos':['User','McpAccessToken','AgentConnection','Project','ProjectParticipant'],
 'fisico_02_metodologia':['ResearchProfile','ConsistencyRow','ResearchVariable','ConsistencyRowVariable','VariableDimension','Indicator','Instrument','InstrumentItem','InstrumentItemIndicator','StepProgress','ProjectWorkflow','WorkflowTask','WorkflowDependency','WorkflowPrompt','WorkflowTaskExecution'],
 'fisico_03_capitulos_revision':['Chapter','ChapterRevision','ChapterDocument','ChapterDocumentRevision','ChapterSnapshot','ReviewComment','ReviewEvent'],
 'fisico_04_fuentes_citas_documentos':['SourceDocument','SourceExcerpt','SourceSegment','SourcePassage','SourceGrobidAnalysis','SourceMetadataCheck','EvidenceLink','DocumentJob','ManuscriptDocument','ManuscriptCitation','SearchStrategy','SearchExecution','SearchExecutionSource','SourceDuplicateDecision','ChapterCitationOccurrence','CitationEvidenceReview','CitationReplacementProposal','CitationReplacementDecision','ZoteroConnection'],
 'fisico_05_ia_datos_apoyos':['AIGenerationJob','AIGenerationBatch','AIGenerationBatchItem','AIGenerationBatchSynthesis','ProjectSupportInvitation','SupportInvitationSource','SupportContribution','ResearchDataset','ResearchDatasetVersion','ResearchTableRecipe','ResearchTableRecipeVersion','ResearchFigure','ResearchFigureVersion'],
}
def q(s): return s.replace('\\','\\\\').replace('"','\\"').replace('<','\\<').replace('>','\\>')
for name, cls_names in groups.items():
    included=[models[n] for n in cls_names if n in models]
    lines=['label="Esquema físico Django — '+name.replace('_',' ')+'"; rankdir=LR; node [shape=plain];']
    included_names={m.__name__ for m in included}
    for m in included:
        rows=[f'<TR><TD ALIGN="LEFT"><B>{q(m._meta.db_table)}</B></TD></TR>']
        for f in m._meta.local_fields:
            kind='PK ' if f.primary_key else 'FK ' if f.is_relation else ''
            null=' NULL' if f.null else ''
            rows.append(f'<TR><TD ALIGN="LEFT">{kind}{q(f.name)} : {q(f.get_internal_type())}{null}</TD></TR>')
        lines.append(f'"{m.__name__}" [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" COLOR="black">'+''.join(rows)+'</TABLE>>];')
    for m in included:
        for f in m._meta.local_fields:
            if f.is_relation and f.remote_field and f.remote_field.model.__name__ in included_names:
                lines.append(f'"{f.remote_field.model.__name__}" -> "{m.__name__}" [label="{q(f.name)}", arrowhead=vee];')
    render(name,' '.join(lines))

print(f'Rendered {4+len(groups)} diagram sets in {OUT}')
print(f'ORM entities discovered: {len(models)}')
