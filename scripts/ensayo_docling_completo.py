"""Ensayo directo de Docling sobre PDF, sin ruta de extracción alternativa."""
import hashlib, importlib.metadata, json, os, pathlib, re, subprocess, sys, time, traceback
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import AcceleratorDevice, AcceleratorOptions, PdfPipelineOptions, TableFormerMode
from docling.document_converter import DocumentConverter, PdfFormatOption

pdf=pathlib.Path(sys.argv[1])
started=time.perf_counter()
info=subprocess.run(['pdfinfo',str(pdf)],capture_output=True,text=True,check=True).stdout
pages=int(re.search(r'^Pages:\s+(\d+)\s*$',info,re.M).group(1))
opts=PdfPipelineOptions(do_ocr=False,do_table_structure=True,generate_page_images=False,generate_picture_images=False)
opts.accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU,num_threads=2)
opts.table_structure_options.mode=TableFormerMode.ACCURATE
converter=DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=opts)})
converter_seconds=time.perf_counter()-started
events=[]
def progress(e):
 events.append({'kind':getattr(getattr(e,'kind',None),'value',str(getattr(e,'kind',None))),
                'phase':getattr(getattr(e,'phase',None),'value',None),
                'page_no':getattr(e,'page_no',None),'success':getattr(e,'success',None)})
convert_started=time.perf_counter()
try:
 result=converter.convert(pdf,page_range=(1,pages),max_num_pages=pages,progress_callback=progress)
 doc=result.document
 page_keys=sorted(int(k) for k in getattr(doc,'pages',{}).keys())
 markdown=doc.export_to_markdown()
 output=pathlib.Path(os.environ.get('TESISMCP_DOCLING_OUTPUT', '/tmp/docling-output.md'))
 output.write_text(markdown,encoding='utf-8')
 page_count=len(page_keys)
 items=sum(1 for _ in doc.iterate_items())
 tables=len(getattr(doc,'tables',[]))
 print(json.dumps({'status':str(getattr(result,'status',None)),
  'docling_version':importlib.metadata.version('docling'),'docling_slim_version':importlib.metadata.version('docling-slim'),
  'docling_parse_version':importlib.metadata.version('docling-parse'),'docling_core_version':importlib.metadata.version('docling-core'),
  'torch_version':importlib.metadata.version('torch'),'torchvision_version':importlib.metadata.version('torchvision'),
  'pdf_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),'pdf_bytes':pdf.stat().st_size,'physical_pages_pdfinfo':pages,
  'docling_page_keys':page_keys,'pages_processed':page_count,'item_count':items,'table_count':tables,
  'markdown_bytes':len(markdown.encode()),'markdown_sha256':hashlib.sha256(markdown.encode()).hexdigest(),
  'converter_init_seconds':converter_seconds,'convert_seconds':time.perf_counter()-convert_started,
  'process_elapsed_seconds':time.perf_counter()-started,'events':events},ensure_ascii=False))
except BaseException:
 print(json.dumps({'error_type':type(sys.exc_info()[1]).__name__,'error':str(sys.exc_info()[1]),'traceback':traceback.format_exc(),'converter_init_seconds':converter_seconds,'events':events},ensure_ascii=False))
 raise
