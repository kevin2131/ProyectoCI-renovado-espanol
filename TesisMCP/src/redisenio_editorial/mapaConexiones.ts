export type IdSeccionPreview =
  | "mi_tesis"
  | "proyectos"
  | "recorrido"
  | "biblioteca"
  | "editor"
  | "artefactos"
  | "supervision"

export type ReferenciaConexionAPI = {
  id: string
  seccion: IdSeccionPreview
  etiqueta: string
  metodoHttp: "GET" | "POST" | "PUT" | "DELETE"
  endpoint: string
  funcionApi: string
  archivoApi: string
  propuestaNueva?: boolean
}

export const MAPA_CONEXIONES_API: Record<string, ReferenciaConexionAPI> = {
  proyectos_listar: {
    id: "proyectos_listar",
    seccion: "proyectos",
    etiqueta: "Cargar proyectos del usuario",
    metodoHttp: "GET",
    endpoint: "/api/v1/projects",
    funcionApi: "listarProyectos()",
    archivoApi: "src/api/proyectos.ts",
  },
  proyectos_crear: {
    id: "proyectos_crear",
    seccion: "proyectos",
    etiqueta: "Crear nueva tesis",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects",
    funcionApi: "crearProyecto(titulo, tokenCsrf)",
    archivoApi: "src/api/proyectos.ts",
  },
  recorrido_estado: {
    id: "recorrido_estado",
    seccion: "recorrido",
    etiqueta: "Cargar pasos P01–P32",
    metodoHttp: "GET",
    endpoint: "/api/v1/projects/{id}/workflow",
    funcionApi: "obtenerEstadoRecorrido(idProyecto)",
    archivoApi: "src/api/recorridos.ts",
  },
  recorrido_guardar_paso: {
    id: "recorrido_guardar_paso",
    seccion: "recorrido",
    etiqueta: "Guardar formulario del paso",
    metodoHttp: "PUT",
    endpoint: "/api/v1/projects/{id}/workflow/steps/{code}",
    funcionApi: "guardarPasoRecorrido(idProyecto, codigo, payload, csrf)",
    archivoApi: "src/api/recorridos.ts",
  },
  biblioteca_fuentes: {
    id: "biblioteca_fuentes",
    seccion: "biblioteca",
    etiqueta: "Listar fuentes verificadas",
    metodoHttp: "GET",
    endpoint: "/api/v1/projects/{id}/sources",
    funcionApi: "listarFuentes(idProyecto)",
    archivoApi: "src/api/fuentes.ts",
  },
  biblioteca_unificada: {
    id: "biblioteca_unificada",
    seccion: "biblioteca",
    etiqueta: "Buscador unificado (9 APIs)",
    metodoHttp: "GET",
    endpoint: "/api/v1/projects/{id}/discovery/unified",
    funcionApi: "buscarFuentesUnificadas(idProyecto, params)",
    archivoApi: "src/api/fuentes.ts",
  },
  biblioteca_subir_pdf: {
    id: "biblioteca_subir_pdf",
    seccion: "biblioteca",
    etiqueta: "Subir PDF propio y extraer evidencia",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects/{id}/sources/upload",
    funcionApi: "subirFuentePdf(idProyecto, archivo, csrf)",
    archivoApi: "src/api/fuentes.ts",
  },
  biblioteca_zotero_key: {
    id: "biblioteca_zotero_key",
    seccion: "biblioteca",
    etiqueta: "Conectar Zotero con API Key",
    metodoHttp: "POST",
    endpoint: "/api/v1/integrations/zotero/connect-key",
    funcionApi: "conectarZoteroApiKey(apiKey, csrf)",
    archivoApi: "src/api/fuentes.ts",
  },
  editor_cargar: {
    id: "editor_cargar",
    seccion: "editor",
    etiqueta: "Cargar capítulo",
    metodoHttp: "GET",
    endpoint: "/api/v1/projects/{id}/chapters/{n}/document",
    funcionApi: "obtenerDocumentoCapitulo(idProyecto, n)",
    archivoApi: "src/api/capitulos.ts",
  },
  editor_guardar: {
    id: "editor_guardar",
    seccion: "editor",
    etiqueta: "Guardar borrador",
    metodoHttp: "PUT",
    endpoint: "/api/v1/projects/{id}/chapters/{n}/document",
    funcionApi: "guardarDocumentoCapitulo(...)",
    archivoApi: "src/api/capitulos.ts",
  },
  ia_generar: {
    id: "ia_generar",
    seccion: "editor",
    etiqueta: "Generar propuesta con prompt editable",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects/{id}/tasks/{taskId}/generate",
    funcionApi: "generarPropuesta(idProyecto, taskId, payload, csrf)",
    archivoApi: "src/api/generacion.ts",
  },
  ia_config_key: {
    id: "ia_config_key",
    seccion: "editor",
    etiqueta: "Configurar proveedor y API Key de IA",
    metodoHttp: "PUT",
    endpoint: "/api/v1/ai/settings",
    funcionApi: "guardarConfiguracionIA(payload, csrf)",
    archivoApi: "src/api/generacion.ts",
  },
  artefactos_fuentes: {
    id: "artefactos_fuentes",
    seccion: "artefactos",
    etiqueta: "Proponer tabla/gráfico desde PDFs",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects/{id}/artifacts/propose-from-sources",
    funcionApi: "proponerArtefactoDesdeFuentes(idProyecto, payload, csrf)",
    archivoApi: "src/api/investigacion.ts",
  },
  artefactos_csv: {
    id: "artefactos_csv",
    seccion: "artefactos",
    etiqueta: "Generar gráfico PNG desde CSV",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects/{id}/datasets/{datasetId}/charts",
    funcionApi: "generarGraficoDesdeDataset(idProyecto, datasetId, cfg, csrf)",
    archivoApi: "src/api/investigacion.ts",
  },
  artefactos_diagrama: {
    id: "artefactos_diagrama",
    seccion: "artefactos",
    etiqueta: "Guardar diagrama visual Mermaid",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects/{id}/diagrams",
    funcionApi: "guardarDiagramaMermaid(idProyecto, payload, csrf)",
    archivoApi: "src/api/investigacion.ts",
  },
  asesor_dashboard: {
    id: "asesor_dashboard",
    seccion: "supervision",
    etiqueta: "Panel multi-tesista del asesor",
    metodoHttp: "GET",
    endpoint: "/api/v1/projects/advisor/dashboard",
    funcionApi: "obtenerPanelAsesor()",
    archivoApi: "src/api/revisiones.ts",
  },
  asesor_apoyos: {
    id: "asesor_apoyos",
    seccion: "supervision",
    etiqueta: "Listar aportes e invitaciones de ayudantes",
    metodoHttp: "GET",
    endpoint: "/api/v1/projects/{id}/support-contributions",
    funcionApi: "listarTodasContribucionesProyecto(idProyecto)",
    archivoApi: "src/api/revisiones.ts",
  },
  asesor_enviar: {
    id: "asesor_enviar",
    seccion: "supervision",
    etiqueta: "Enviar capítulo con gate pre-envío",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects/{id}/chapters/{n}/submit",
    funcionApi: "enviarCapitulo(idProyecto, n, csrf)",
    archivoApi: "src/api/revisiones.ts",
  },
  asesor_decidir: {
    id: "asesor_decidir",
    seccion: "supervision",
    etiqueta: "Emitir decisión del asesor",
    metodoHttp: "POST",
    endpoint: "/api/v1/projects/{id}/chapters/{n}/decision",
    funcionApi: "decidirCapitulo(idProyecto, n, decision, csrf)",
    archivoApi: "src/api/revisiones.ts",
  },
  asesor_notas_privadas: {
    id: "asesor_notas_privadas",
    seccion: "supervision",
    etiqueta: "Notas privadas del asesor",
    metodoHttp: "PUT",
    endpoint: "/api/v1/projects/{id}/advisor/private-notes",
    funcionApi: "guardarNotaPrivadaAsesor(...) [PROPUESTA NUEVA]",
    archivoApi: "src/api/revisiones.ts",
    propuestaNueva: true,
  },
  asesor_rubrica: {
    id: "asesor_rubrica",
    seccion: "supervision",
    etiqueta: "Rúbrica rápida por capítulo",
    metodoHttp: "PUT",
    endpoint: "/api/v1/projects/{id}/chapters/{n}/rubric",
    funcionApi: "guardarRubricaCapitulo(...) [PROPUESTA NUEVA]",
    archivoApi: "src/api/revisiones.ts",
    propuestaNueva: true,
  },
}

export type FuenteMatrizDemo = {
  id: string
  titulo: string
  autores: string
  anio: number
  proveedor: string
  hallazgo: string
  pdfAbierto: boolean
  enBiblioteca: boolean
  paginas: number
  estadoOcr: "Verificado" | "Indexando"
  extracto: string
  sha256: string
  referenciasInternas: Array<{ cita: string; anio: number; doi?: string }>
}

export type PasoRecorridoDemo = {
  codigo: string
  titulo: string
  estado: "done" | "progress" | "todo"
  meta: string
  objetivo: string
  contenido: string
  evidenciaVinculada: string
}

export type CapituloEditorDemo = {
  id: string
  numero: string
  titulo: string
  estado: string
  palabras: number
  parrafos: Array<{
    id: string
    tipo: "p" | "h2" | "cita"
    texto: string
    cita?: string
  }>
}

export type ProyectoPreviewDemo = {
  id: string
  codigo: string
  titulo: string
  rol: "Tesista" | "Asesor"
  estilo: "APA 7" | "IEEE"
  estado: "progress" | "done"
  avance: string
  actualizado: string
}

export const DATOS_DEMO_EDITORIAL = {
  proyectos: [
    {
      id: "p-1",
      codigo: "TES-01",
      titulo: "Sistema de Verificación Documental para Tesis Universitarias",
      rol: "Tesista",
      estilo: "APA 7",
      estado: "progress",
      avance: "5 / 32 pasos",
      actualizado: "Hace 10 min",
    },
    {
      id: "p-2",
      codigo: "TES-02",
      titulo: "Arquitectura de Trazabilidad en Repositorios Académicos",
      rol: "Asesor",
      estilo: "IEEE",
      estado: "done",
      avance: "22 / 32 pasos",
      actualizado: "Ayer",
    },
  ] as ProyectoPreviewDemo[],
  colaAsesor: [
    {
      id: "rev-1",
      codigo: "TES-02",
      tesista: "Ana Morales",
      titulo: "Arquitectura de Trazabilidad en Repositorios Académicos",
      capitulo: "Capítulo II · v2",
      estado: "Corregido v2",
      urgencia: "progress" as const,
      hace: "Enviado hace 4 h",
      citasVerificadas: "4 / 4",
    },
    {
      id: "rev-2",
      codigo: "TES-05",
      tesista: "Diego Salazar",
      titulo: "Modelo de Detección Temprana de Deserción Estudiantil",
      capitulo: "Capítulo I · v1",
      estado: "Pendiente hace 2 d",
      urgencia: "warn" as const,
      hace: "Enviado hace 2 d",
      citasVerificadas: "3 / 3",
    },
    {
      id: "rev-3",
      codigo: "TES-08",
      tesista: "Valeria Quispe",
      titulo: "Evaluación de Motores RAG sobre Normativa Universitaria",
      capitulo: "Capítulo III · v3",
      estado: "Aprobado",
      urgencia: "done" as const,
      hace: "Aprobado ayer",
      citasVerificadas: "6 / 6",
    },
  ],
  capitulosEditor: [
    {
      id: "cap-1",
      numero: "Capítulo I",
      titulo: "Planteamiento del Problema",
      estado: "Aprobado",
      palabras: 640,
      parrafos: [
        {
          id: "c1-p1",
          tipo: "p",
          texto:
            "En las universidades peruanas, la elaboración de tesis de pregrado suele fragmentarse en documentos locales sin control de versiones ni trazabilidad entre afirmaciones y fuentes primarias.",
          cita: "[1]",
        },
        {
          id: "c1-p2",
          tipo: "p",
          texto:
            "Esta brecha metodológica retrasa la retroalimentación del asesor y eleva el riesgo de referencias inexactas o incompletas al emplear herramientas generativas sin verificación literal.",
        },
      ],
    },
    {
      id: "cap-2",
      numero: "Capítulo II",
      titulo: "Marco Teórico y Antecedentes",
      estado: "En borrador",
      palabras: 412,
      parrafos: [
        {
          id: "c2-p1",
          tipo: "p",
          texto:
            "La gestión trazable de proyectos de tesis constituye un factor determinante en la tasa de culminación oportuna en educación superior. Estudios empíricos recientes en universidades peruanas evidencian que el seguimiento estructurado eleva el cumplimiento de entregables en 19.00 puntos porcentuales respecto a flujos informales basados en archivos aislados.",
          cita: "[1]",
        },
        {
          id: "c2-p2",
          tipo: "p",
          texto:
            "Complementariamente, la centralización de fuentes primarias con verificación literal impide la propagación de citas fabricadas durante la redacción asistida por modelos de lenguaje, asegurando que cada afirmación cuantitativa descanse sobre pasajes auditables.",
          cita: "[2]",
        },
      ],
    },
    {
      id: "cap-3",
      numero: "Capítulo III",
      titulo: "Metodología y Diseño del Prototipo",
      estado: "Pendiente",
      palabras: 185,
      parrafos: [
        {
          id: "c3-p1",
          tipo: "p",
          texto:
            "La investigación adopta un enfoque aplicado con validación documental en 32 etapas desacopladas (P01–P32), separando la generación asistida por IA de la decisión humana del asesor.",
        },
      ],
    },
  ] as CapituloEditorDemo[],
  proveedoresAbiertos: [
    "OpenAlex",
    "Semantic Scholar",
    "Crossref",
    "ALICIA",
    "Open Library",
    "arXiv",
    "DOAJ",
    "OpenAIRE",
    "Europe PMC",
  ],
  fuentesMatriz: [
    {
      id: "f-1",
      titulo: "Efecto de un sistema web para el control y seguimiento de proyectos de tesis",
      autores: "Quispe-Chura, M. · UNJBG",
      anio: 2025,
      proveedor: "ALICIA",
      hallazgo: "El indicador de cumplimiento de hitos pasó de 44.80% a 63.80% (+19.00 pp) tras implementar seguimiento web.",
      pdfAbierto: true,
      enBiblioteca: true,
      paginas: 147,
      estadoOcr: "Verificado",
      extracto: "Los resultados muestran un incremento absoluto de 19.00 puntos porcentuales en la entrega oportuna de borradores revisados por el asesor.",
      sha256: "8f3c91a2e4b018c67d92e54f11a98c3d7e201b5a",
      referenciasInternas: [
        { cita: "Hernández-Sampieri, R. — Metodología de la Investigación", anio: 2018 },
        { cita: "CONCYTEC — Reglamento RENATI de Trabajos de Investigación", anio: 2023 },
      ],
    },
    {
      id: "f-2",
      titulo: "Diseño, desarrollo e implementación de un repositorio digital de lecciones aprendidas",
      autores: "Vásquez, L. · UDEP Piura",
      anio: 2025,
      proveedor: "UPLOAD",
      hallazgo: "Propone un repositorio institucional estructurado para preservar evidencias y reducir retrabajo en proyectos.",
      pdfAbierto: true,
      enBiblioteca: true,
      paginas: 54,
      estadoOcr: "Verificado",
      extracto: "La centralización de evidencias documentales facilita la auditoría académica y evita la pérdida de contexto entre revisiones.",
      sha256: "2f49c5fed0304f9bcf1ec8e44a456086bac5ff3b",
      referenciasInternas: [
        { cita: "PMI — Guía de los Fundamentos para la Dirección de Proyectos", anio: 2021 },
        { cita: "Nonaka, I. & Takeuchi, H. — The Knowledge-Creating Company", anio: 1995 },
      ],
    },
    {
      id: "f-3",
      titulo: "Research Methodology in Applied Economics",
      autores: "Ethridge, D. E. · Blackwell",
      anio: 2004,
      proveedor: "OPEN_LIBRARY",
      hallazgo: "Marco metodológico clásico sobre formulación de hipótesis, operacionalización de variables y diseño empírico.",
      pdfAbierto: true,
      enBiblioteca: false,
      paginas: 312,
      estadoOcr: "Verificado",
      extracto: "Chapter 4 establishes the criteria linking research questions, observable indicators, and verifiable primary data sources.",
      sha256: "a19d4402bc7811f039d72b10c55890e21f7b8a12",
      referenciasInternas: [
        { cita: "Popper, K. — The Logic of Scientific Discovery", anio: 1959 },
      ],
    },
    {
      id: "f-4",
      titulo: "Grounded Citation Verification in LLM-Assisted Scientific Writing",
      autores: "Chen, Y., Patel, R. · arXiv",
      anio: 2025,
      proveedor: "ARXIV",
      hallazgo: "Demuestra que validar citas contra pasajes indexados reduce drásticamente las referencias inventadas en borradores.",
      pdfAbierto: true,
      enBiblioteca: false,
      paginas: 18,
      estadoOcr: "Verificado",
      extracto: "By constraining generation to indexed source excerpts with deterministic post-checks, hallucinated citations drop sharply.",
      sha256: "d41e77c9012a4e889b21f0c41e82910a33f90b11",
      referenciasInternas: [
        { cita: "Lewis et al. — Retrieval-Augmented Generation for Knowledge-Intensive NLP", anio: 2020, doi: "10.48550/arXiv.2005.11401" },
      ],
    },
  ] as FuenteMatrizDemo[],
  recorridoGrupos: [
    {
      grupo: "Capítulo I · Planteamiento del Problema",
      items: [
        {
          codigo: "P01",
          titulo: "Mapa de temas viables y brecha empírica",
          estado: "done",
          meta: "Aprobado",
          objetivo: "Definir el problema observable y delimitar el alcance documental.",
          contenido: "Se delimitó el problema al seguimiento documental y verificación de citas en tesis universitarias.",
          evidenciaVinculada: "UNJBG (2025), p. 84",
        },
        {
          codigo: "P04",
          titulo: "Delimitación y título oficial de tesis",
          estado: "done",
          meta: "Aprobado",
          objetivo: "Consolidar título, variables y contexto institucional.",
          contenido: "Sistema de Verificación Documental para Tesis Universitarias con gobernanza humana.",
          evidenciaVinculada: "UDEP (2025), p. 39",
        },
        {
          codigo: "P05",
          titulo: "Redacción de la Introducción",
          estado: "progress",
          meta: "En borrador",
          objetivo: "Sintetizar realidad problemática, justificación y objetivos.",
          contenido: "Borrador actualizado con apoyo externo de Lucía Ayudante y cita verificada [1].",
          evidenciaVinculada: "UNJBG (2025) · UDEP (2025)",
        },
      ] as PasoRecorridoDemo[],
    },
    {
      grupo: "Capítulo II · Marco Teórico y Antecedentes",
      items: [
        {
          codigo: "P06",
          titulo: "Síntesis de antecedentes nacionales e internacionales",
          estado: "progress",
          meta: "2 fuentes vinculadas",
          objetivo: "Comparar metodologías y resultados empíricos verificados.",
          contenido: "Comparativa entre seguimiento web UNJBG (+19.00 pp) y repositorio institucional UDEP.",
          evidenciaVinculada: "2 PDFs con SHA-256",
        },
        {
          codigo: "P07",
          titulo: "Bases teóricas y matriz conceptual",
          estado: "todo",
          meta: "Pendiente",
          objetivo: "Estructurar definiciones operacionales y variables del estudio.",
          contenido: "",
          evidenciaVinculada: "Sin vincular aún",
        },
      ] as PasoRecorridoDemo[],
    },
  ],
  ayudantesExternos: [
    {
      id: "ay-1",
      nombre: "Lucía Ayudante",
      correo: "ayudante.audit2026@utp.edu.pe",
      alcance: "Capítulo I · P05 (Introducción)",
      estado: "Activo · 1 aporte entregado",
    },
    {
      id: "ay-2",
      nombre: "Marco Metodólogo",
      correo: "marco.metodologia@utp.edu.pe",
      alcance: "Capítulo II · Antecedentes",
      estado: "Invitación pendiente",
    },
  ],
}
