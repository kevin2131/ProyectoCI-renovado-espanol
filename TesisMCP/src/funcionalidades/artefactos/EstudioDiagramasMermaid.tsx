import { useEffect, useState } from "react"
import { guardarDocumentoCapitulo, obtenerDocumentoCapitulo } from "../../api/capitulos"
import { obtenerProyecto } from "../../api/proyectos"
import { obtenerEstadoRecorrido } from "../../api/recorridos"
import type { EstadoProyecto, EstadoRecorrido } from "../../api/tipos"
import { VisorDiagramaMermaid, type TemaMermaid } from "../../aplicacion/editor/VisorDiagramaMermaid"

export type TipoDiagramaMermaid =
  | "VARIABLES"
  | "CONSISTENCIA"
  | "METODOLOGIA"
  | "ARQUITECTURA"
  | "ER"
  | "CLASES"
  | "ESTADOS"
  | "MINDMAP"
  | "SEM"
  | "SECUENCIA"
  | "PRISMA"
  | "GANTT"

export type OrientacionMermaid = "LR" | "TD"

type VariableProyecto = {
  ordinal?: number
  role?: string
  name?: string
  dimensions?: Array<{
    ordinal?: number
    name?: string
    indicators?: Array<{ ordinal?: number; name?: string }>
  }>
}

type FilaConsistencia = {
  ordinal?: number
  objective_text?: string
  question_text?: string
  hypothesis_text?: string
}

export type EstadoProyectoDiagramas = EstadoProyecto & {
  variables?: VariableProyecto[]
  consistency_matrix?: FilaConsistencia[]
}

function generarUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID()
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === "x" ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

function limpiarEtiqueta(texto: string, maxLen = 54): string {
  const limpio = (texto || "")
    .replace(/[\r\n\t]+/g, " ")
    .replace(/["`[\](){}<>]/g, "")
    .replace(/\s+/g, " ")
    .trim()
  if (!limpio) return "Sin definir"
  return limpio.length > maxLen ? `${limpio.slice(0, maxLen - 1)}…` : limpio
}

export function generarMermaidDesdeProyecto(
  tipo: TipoDiagramaMermaid,
  orientacion: OrientacionMermaid,
  nombreProyecto: string,
  proyecto: EstadoProyectoDiagramas | null,
  recorrido: EstadoRecorrido | null,
): string {
  const titulo = limpiarEtiqueta(proyecto?.title || nombreProyecto || "Proyecto de Tesis", 48)

  if (tipo === "VARIABLES") {
    const vars = Array.isArray(proyecto?.variables) ? proyecto.variables : []
    if (vars.length === 0) {
      return [
        `flowchart ${orientacion}`,
        `  P["${titulo}"] --> V1["Variable Independiente"]`,
        `  P --> V2["Variable Dependiente"]`,
        `  V1 --> D1["Dimensión 1.1"]`,
        `  D1 --> I1["Indicador 1.1.1"]`,
        `  V2 --> D2["Dimensión 2.1"]`,
        `  D2 --> I2["Indicador 2.1.1"]`,
      ].join("\n")
    }
    const lineas = [`flowchart ${orientacion}`, `  P["${titulo}"]`]
    vars.slice(0, 6).forEach((v, idxV) => {
      const idV = `V${idxV + 1}`
      const rol = v.role ? `${v.role}: ` : ""
      lineas.push(`  P --> ${idV}["${limpiarEtiqueta(`${rol}${v.name || `Variable ${idxV + 1}`}`)}"]`)
      ;(v.dimensions ?? []).slice(0, 4).forEach((d, idxD) => {
        const idD = `${idV}_D${idxD + 1}`
        lineas.push(`  ${idV} --> ${idD}["${limpiarEtiqueta(d.name || `Dimensión ${idxD + 1}`)}"]`)
        ;(d.indicators ?? []).slice(0, 3).forEach((ind, idxI) => {
          const idI = `${idD}_I${idxI + 1}`
          lineas.push(`  ${idD} --> ${idI}["${limpiarEtiqueta(ind.name || `Indicador ${idxI + 1}`)}"]`)
        })
      })
    })
    return lineas.join("\n")
  }

  if (tipo === "CONSISTENCIA") {
    const filas = Array.isArray(proyecto?.consistency_matrix) ? proyecto.consistency_matrix : []
    if (filas.length === 0) {
      return [
        `flowchart ${orientacion}`,
        `  PROB["Problema General"] --> OBJ["Objetivo General"]`,
        `  OBJ --> HIP["Hipótesis General"]`,
        `  HIP --> MET["Metodología e Instrumentos"]`,
      ].join("\n")
    }
    const lineas = [`flowchart ${orientacion}`]
    filas.slice(0, 5).forEach((f, idx) => {
      const n = idx + 1
      lineas.push(
        `  Q${n}["P${n}: ${limpiarEtiqueta(f.question_text || "Problema")}"] --> O${n}["O${n}: ${limpiarEtiqueta(f.objective_text || "Objetivo")}"]`,
      )
      if (f.hypothesis_text) {
        lineas.push(`  O${n} --> H${n}["H${n}: ${limpiarEtiqueta(f.hypothesis_text)}"]`)
      }
    })
    return lineas.join("\n")
  }

  if (tipo === "METODOLOGIA") {
    const tareas = (recorrido?.published?.tasks ?? [])
      .filter((t) => t.is_active)
      .sort((a, b) => a.order_index - b.order_index)
    if (tareas.length === 0) {
      return [
        `flowchart ${orientacion}`,
        `  E1["1. Planteamiento del problema"] --> E2["2. Marco teórico y antecedentes"]`,
        `  E2 --> E3["3. Diseño metodológico"]`,
        `  E3 --> E4["4. Resultados y discusión"]`,
      ].join("\n")
    }
    const porCapitulo = new Map<number, number>()
    for (const t of tareas) {
      const cap = typeof t.chapter_no === "number" ? t.chapter_no : 0
      porCapitulo.set(cap, (porCapitulo.get(cap) ?? 0) + 1)
    }
    const caps = Array.from(porCapitulo.entries()).sort((a, b) => a[0] - b[0])
    const lineas = [`flowchart ${orientacion}`]
    caps.forEach(([cap, count], idx) => {
      const label = cap === 0 ? `Planificación (${count} pasos)` : `Capítulo ${cap} (${count} pasos)`
      if (idx > 0) {
        lineas.push(`  C${idx} --> C${idx + 1}["${label}"]`)
      } else {
        lineas.push(`  C1["${label}"]`)
      }
    })
    return lineas.join("\n")
  }

  if (tipo === "ARQUITECTURA") {
    return [
      `flowchart ${orientacion}`,
      `  subgraph Cliente["Capa de Presentación"]`,
      `    UI["Interfaz Web / Móvil"]`,
      `  end`,
      `  subgraph Backend["Capa de Aplicación"]`,
      `    API["API REST / Controladores"] --> SVC["Servicios de Dominio"]`,
      `    SVC --> WRK["Worker Asíncrono / IA"]`,
      `  end`,
      `  subgraph Datos["Capa de Persistencia"]`,
      `    DB[("Base de Datos")]`,
      `    STG[("Almacenamiento PDF/PNG")]`,
      `  end`,
      `  UI --> API`,
      `  SVC --> DB`,
      `  WRK --> STG`,
    ].join("\n")
  }

  if (tipo === "ER") {
    return [
      `erDiagram`,
      `  PROYECTO ||--o{ CAPITULO : contiene`,
      `  PROYECTO ||--o{ FUENTE : indexa`,
      `  CAPITULO ||--o{ REVISION : registra`,
      `  CAPITULO ||--o{ INSTANTANEA : congela`,
      `  INSTANTANEA ||--o{ OBSERVACION : recibe`,
      `  REVISION }o--o{ FUENTE : cita`,
    ].join("\n")
  }

  if (tipo === "CLASES") {
    return [
      `classDiagram`,
      `  class Proyecto {`,
      `    +UUID id`,
      `    +String titulo`,
      `    +asignarAsesor()`,
      `  }`,
      `  class Capitulo {`,
      `    +int numero`,
      `    +Estado estado`,
      `    +enviarARevision()`,
      `  }`,
      `  class Instantanea {`,
      `    +int numero`,
      `    +String sha256`,
      `  }`,
      `  Proyecto "1" *-- "1..*" Capitulo`,
      `  Capitulo "1" --> "0..*" Instantanea`,
    ].join("\n")
  }

  if (tipo === "ESTADOS") {
    return [
      `stateDiagram-v2`,
      `  [*] --> Borrador`,
      `  Borrador --> EnRevision : Enviar al asesor`,
      `  EnRevision --> ConObservaciones : Solicitar cambios`,
      `  ConObservaciones --> Borrador : Subsanar`,
      `  EnRevision --> Aprobado : Aprobar capítulo`,
      `  Aprobado --> [*]`,
    ].join("\n")
  }

  if (tipo === "MINDMAP") {
    const vars = Array.isArray(proyecto?.variables) ? proyecto.variables : []
    if (vars.length > 0) {
      const lineas = [`mindmap`, `  root(("${titulo}"))`]
      vars.slice(0, 5).forEach((v, idxV) => {
        lineas.push(`    ${limpiarEtiqueta(v.name || `Variable ${idxV + 1}`, 36)}`)
        ;(v.dimensions ?? []).slice(0, 3).forEach((d, idxD) => {
          lineas.push(`      ${limpiarEtiqueta(d.name || `Dimensión ${idxD + 1}`, 32)}`)
        })
      })
      return lineas.join("\n")
    }
    return [
      `mindmap`,
      `  root(("${titulo}"))`,
      `    Antecedentes`,
      `      Nacionales`,
      `      Internacionales`,
      `    Marco Teórico`,
      `      Variable Independiente`,
      `      Variable Dependiente`,
      `    Metodología`,
      `      Instrumentos`,
      `      Muestra`,
    ].join("\n")
  }

  if (tipo === "SEM") {
    const vars = Array.isArray(proyecto?.variables) ? proyecto.variables : []
    if (vars.length >= 2) {
      const lineas = [`flowchart ${orientacion}`]
      const principales = vars.slice(0, 3)
      principales.forEach((v, idx) => {
        lineas.push(`  L${idx + 1}(("${limpiarEtiqueta(v.name || `Constructo ${idx + 1}`, 32)}"))`)
      })
      for (let i = 0; i < principales.length - 1; i += 1) {
        lineas.push(`  L${i + 1} -->|"β${i + 1} (p < .05)"| L${principales.length}`)
      }
      return lineas.join("\n")
    }
    return [
      `flowchart ${orientacion}`,
      `  X1(("Constructo Exógeno 1")) -->|"β1 = 0.42*"| Y(("Constructo Endógeno"))`,
      `  X2(("Constructo Exógeno 2")) -->|"β2 = 0.35*"| Y`,
      `  X1 ---|"r = 0.28"| X2`,
      `  Y --> I1["Indicador Y1"]`,
      `  Y --> I2["Indicador Y2"]`,
    ].join("\n")
  }

  if (tipo === "SECUENCIA") {
    return [
      `sequenceDiagram`,
      `  participant T as Tesista`,
      `  participant S as TesisMCP`,
      `  participant F as Fuentes PDF`,
      `  participant A as Asesor`,
      `  T->>S: Registra proyecto y fuentes`,
      `  S->>F: Extrae texto, OCR y tablas`,
      `  T->>S: Redacta capítulo con citas`,
      `  T->>S: Congela instantánea SHA-256`,
      `  S->>A: Notifica revisión`,
      `  A-->>S: Observaciones o aprobación`,
    ].join("\n")
  }

  if (tipo === "PRISMA") {
    return [
      `flowchart TD`,
      `  ID["Identificación en bases de datos (n = )"] --> DUP["Eliminación de duplicados (n = )"]`,
      `  DUP --> CRIB["Cribado por título y resumen (n = )"]`,
      `  CRIB --> ELEG["Evaluación a texto completo (n = )"]`,
      `  ELEG --> INC["Estudios incluidos en síntesis (n = )"]`,
    ].join("\n")
  }

  return [
    `gantt`,
    `  title Cronograma — ${titulo}`,
    `  dateFormat  YYYY-MM-DD`,
    `  section Planificación`,
    `  Planteamiento y objetivos :a1, 2026-03-01, 21d`,
    `  Marco teórico y antecedentes :a2, after a1, 28d`,
    `  section Ejecución`,
    `  Metodología e instrumentos :b1, after a2, 21d`,
    `  Resultados y discusión :b2, after b1, 28d`,
  ].join("\n")
}

export function EstudioDiagramasMermaid({
  idProyecto,
  nombreProyecto,
  puedeEscribir,
  tokenCsrf,
}: {
  idProyecto: string
  nombreProyecto: string
  puedeEscribir: boolean
  tokenCsrf?: string
}) {
  const [tipoDiagrama, establecerTipoDiagrama] = useState<TipoDiagramaMermaid>("VARIABLES")
  const [orientacion, establecerOrientacion] = useState<OrientacionMermaid>("LR")
  const [tema, establecerTema] = useState<TemaMermaid>("neutral")
  const [tituloDiagrama, establecerTituloDiagrama] = useState("Mapa de variables del proyecto")
  const [codigoMermaid, establecerCodigoMermaid] = useState("")
  const [proyectoData, establecerProyectoData] = useState<EstadoProyectoDiagramas | null>(null)
  const [recorridoData, establecerRecorridoData] = useState<EstadoRecorrido | null>(null)
  const [capituloDestino, establecerCapituloDestino] = useState(1)
  const [copiado, establecerCopiado] = useState(false)
  const [insertando, establecerInsertando] = useState(false)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [errorLocal, establecerErrorLocal] = useState<string | null>(null)

  useEffect(() => {
    let activo = true
    Promise.allSettled([obtenerProyecto(idProyecto), obtenerEstadoRecorrido(idProyecto)]).then(
      ([resProj, resRec]) => {
        if (!activo) return
        const proj = resProj.status === "fulfilled" ? (resProj.value as EstadoProyectoDiagramas) : null
        const rec = resRec.status === "fulfilled" ? resRec.value : null
        establecerProyectoData(proj)
        establecerRecorridoData(rec)
        establecerCodigoMermaid(generarMermaidDesdeProyecto("VARIABLES", "LR", nombreProyecto, proj, rec))
      },
    )
    return () => {
      activo = false
    }
  }, [idProyecto, nombreProyecto])

  function regenerar(
    nuevoTipo = tipoDiagrama,
    nuevaOrientacion = orientacion,
  ) {
    const titulosPorTipo: Record<TipoDiagramaMermaid, string> = {
      VARIABLES: "Mapa de variables, dimensiones e indicadores",
      CONSISTENCIA: "Matriz de consistencia metodológica",
      METODOLOGIA: "Flujo metodológico por capítulos",
      ARQUITECTURA: "Arquitectura del sistema por capas",
      ER: "Modelo Entidad-Relación (Base de Datos)",
      CLASES: "Diagrama de Clases UML",
      ESTADOS: "Diagrama de Estados del Flujo",
      MINDMAP: "Mapa conceptual del marco de investigación",
      SEM: "Modelo de rutas / ecuaciones estructurales (SEM)",
      SECUENCIA: "Diagrama de secuencia del sistema",
      PRISMA: "Diagrama de flujo PRISMA",
      GANTT: "Cronograma de investigación",
    }
    establecerTituloDiagrama(titulosPorTipo[nuevoTipo])
    establecerCodigoMermaid(
      generarMermaidDesdeProyecto(nuevoTipo, nuevaOrientacion, nombreProyecto, proyectoData, recorridoData),
    )
    establecerAviso(null)
    establecerErrorLocal(null)
  }

  async function manejarInsertarEnCapitulo() {
    if (!puedeEscribir || !tokenCsrf || !codigoMermaid.trim()) return
    establecerInsertando(true)
    establecerAviso(null)
    establecerErrorLocal(null)
    try {
      const doc = await obtenerDocumentoCapitulo(idProyecto, capituloDestino)
      const bloquesActuales = Array.isArray(doc.content_tree?.blocks) ? doc.content_tree.blocks : []
      const citasParaGuardar = (doc.citations ?? []).map((c) => ({
        group_id: c.group_id,
        block_id: c.block_id,
        position: c.position,
        sources: (c.sources ?? []).map((s) => ({
          source_id: s.source_id,
          locator: s.locator ?? "",
        })),
      }))
      const nuevoBloque = {
        type: "code_block" as const,
        id: generarUuid(),
        text: codigoMermaid.trim(),
      }
      await guardarDocumentoCapitulo(
        idProyecto,
        capituloDestino,
        {
          content_tree: {
            schema_version: doc.content_tree?.schema_version ?? 2,
            blocks: [...bloquesActuales, nuevoBloque],
          },
          citations: citasParaGuardar,
          expected_version: doc.document_version,
          idempotency_key: generarUuid(),
        },
        tokenCsrf,
      )
      establecerAviso(`Diagrama insertado en el Capítulo ${capituloDestino}. Ábrelo en el Editor para verlo y exportarlo.`)
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo insertar el diagrama en el capítulo.")
    } finally {
      establecerInsertando(false)
    }
  }

  const soportaOrientacion =
    tipoDiagrama === "VARIABLES" ||
    tipoDiagrama === "CONSISTENCIA" ||
    tipoDiagrama === "METODOLOGIA" ||
    tipoDiagrama === "ARQUITECTURA" ||
    tipoDiagrama === "SEM"

  return (
    <div className="pestana-contenido">
      <div className="figura-creacion-tarjeta">
        <h3>Generador Configurable de Diagramas (Mermaid)</h3>
        <p className="campo-indicacion">
          Genera diagramas automáticamente desde los datos reales de tu proyecto (variables, matriz de consistencia, recorrido) o usa plantillas académicas configurables.
        </p>
        <div className="formulario-cuadricula">
          <div className="formulario-grupo">
            <label htmlFor="diag-tipo">Tipo de diagrama:</label>
            <select
              id="diag-tipo"
              value={tipoDiagrama}
              onChange={(e) => {
                const next = e.target.value as TipoDiagramaMermaid
                establecerTipoDiagrama(next)
                regenerar(next, orientacion)
              }}
            >
              <option value="VARIABLES">Variables, dimensiones e indicadores</option>
              <option value="CONSISTENCIA">Matriz de consistencia (Problema → Objetivo → Hipótesis)</option>
              <option value="METODOLOGIA">Flujo metodológico del recorrido</option>
              <option value="ARQUITECTURA">Arquitectura del sistema por capas</option>
              <option value="ER">Modelo Entidad-Relación (erDiagram)</option>
              <option value="CLASES">Diagrama de Clases UML (classDiagram)</option>
              <option value="ESTADOS">Diagrama de Estados (stateDiagram-v2)</option>
              <option value="MINDMAP">Mapa conceptual / mental (mindmap)</option>
              <option value="SEM">Modelo de rutas / SEM</option>
              <option value="SECUENCIA">Diagrama de secuencia (sequenceDiagram)</option>
              <option value="PRISMA">Embudo PRISMA</option>
              <option value="GANTT">Cronograma (Gantt)</option>
            </select>
          </div>
          <div className="formulario-grupo">
            <label htmlFor="diag-orientacion">Orientación:</label>
            <select
              id="diag-orientacion"
              value={orientacion}
              disabled={!soportaOrientacion}
              onChange={(e) => {
                const next = e.target.value as OrientacionMermaid
                establecerOrientacion(next)
                regenerar(tipoDiagrama, next)
              }}
            >
              <option value="LR">Horizontal (Izquierda → Derecha)</option>
              <option value="TD">Vertical (Arriba → Abajo)</option>
            </select>
          </div>
          <div className="formulario-grupo">
            <label htmlFor="diag-tema">Tema visual:</label>
            <select id="diag-tema" value={tema} onChange={(e) => establecerTema(e.target.value as TemaMermaid)}>
              <option value="neutral">Neutral académico</option>
              <option value="default">Clásico</option>
              <option value="forest">Bosque</option>
              <option value="base">Minimalista</option>
            </select>
          </div>
          <div className="formulario-grupo">
            <label htmlFor="diag-titulo">Título del diagrama:</label>
            <input
              id="diag-titulo"
              type="text"
              value={tituloDiagrama}
              onChange={(e) => establecerTituloDiagrama(e.target.value)}
            />
          </div>
        </div>
        <div className="formulario-acciones" style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center", marginTop: "10px" }}>
          <button type="button" className="boton-auxiliar-secundario" onClick={() => regenerar()}>
            Regenerar desde datos del proyecto
          </button>
          <button
            type="button"
            className="boton-auxiliar-secundario"
            disabled={!codigoMermaid.trim()}
            onClick={() => {
              void navigator.clipboard?.writeText(`\`\`\`mermaid\n${codigoMermaid.trim()}\n\`\`\``)
              establecerCopiado(true)
              window.setTimeout(() => establecerCopiado(false), 2000)
            }}
          >
            {copiado ? "Copiado ✓" : "Copiar Markdown"}
          </button>
          {puedeEscribir && tokenCsrf && (
            <>
              <select
                aria-label="Capítulo destino"
                value={capituloDestino}
                onChange={(e) => establecerCapituloDestino(Number(e.target.value))}
              >
                {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                  <option key={n} value={n}>Capítulo {n}</option>
                ))}
              </select>
              <button
                type="button"
                className="boton-auxiliar-principal"
                disabled={insertando || !codigoMermaid.trim()}
                onClick={() => void manejarInsertarEnCapitulo()}
              >
                {insertando ? "Insertando…" : `Insertar en Capítulo ${capituloDestino}`}
              </button>
            </>
          )}
        </div>
        {aviso && <p className="asesor-asignacion-exito" role="status" style={{ marginTop: "8px" }}>{aviso}</p>}
        {errorLocal && <p className="aviso aviso-error" role="alert" style={{ marginTop: "8px" }}>{errorLocal}</p>}
      </div>

      {codigoMermaid && (
        <div style={{ marginTop: "16px" }}>
          <VisorDiagramaMermaid
            codigo={codigoMermaid}
            titulo={tituloDiagrama}
            tema={tema}
            editable={puedeEscribir}
            editorCodigoPersistente
            alCambiarCodigo={establecerCodigoMermaid}
          />
        </div>
      )}
    </div>
  )
}
