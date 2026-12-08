"""Ensayo de la integración Docling del servicio Django sobre el PDF real."""
import hashlib, importlib.metadata, json, pathlib, sys, time
ROOT=pathlib.Path(sys.argv[1])
sys.path.insert(0,str(ROOT/'backend'))
import django
django.setup()
from thesis.integraciones.disposicion_pdf import extraer_paginas_pdf_estructuradas
pdf=ROOT/'docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf'
events=[]
started=time.perf_counter()
result=extraer_paginas_pdf_estructuradas(pdf,list(range(1,35)),max_document_pages=34,on_progress=events.append)
page_map=result['pages']
page_hashes={str(k):hashlib.sha256(v.encode('utf-8')).hexdigest() for k,v in sorted(page_map.items())}
expected=list(range(1,35))
if result['progress']['stage']!='COMPLETED' or result['failed_pages'] or sorted(page_map)!=expected:
 raise RuntimeError(json.dumps({'progress':result['progress'],'failed_pages':result['failed_pages'],'pages':sorted(page_map)}))
print(json.dumps({'docling_version':importlib.metadata.version('docling'),'docling_slim_version':importlib.metadata.version('docling-slim'),'docling_parse_version':importlib.metadata.version('docling-parse'),'docling_core_version':importlib.metadata.version('docling-core'),'pdf_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),'pdf_bytes':pdf.stat().st_size,'requested_physical_pages':expected,'processed_physical_pages':sorted(page_map),'completed_count':result['progress']['completed_count'],'failed_pages':result['failed_pages'],'page_character_counts':{str(k):len(v) for k,v in sorted(page_map.items())},'page_text_sha256':page_hashes,'table_segment_count':len(result['table_segments']),'wall_seconds':time.perf_counter()-started,'progress_events':len(events),'progress_stage_counts':{stage:sum(1 for e in events if e.get('stage')==stage) for stage in sorted({e.get('stage') for e in events})}},ensure_ascii=False))
