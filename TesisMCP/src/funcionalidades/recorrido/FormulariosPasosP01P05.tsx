import { useMemo } from "react"

type RegistroPasoPrevio = { output_json?: unknown }

const ODS_CATALOGO: Array<{ numero: number; nombre: string }> = [
  { numero: 1, nombre: "Fin de la pobreza" },
  { numero: 2, nombre: "Hambre cero" },
  { numero: 3, nombre: "Salud y bienestar" },
  { numero: 4, nombre: "Educación de calidad" },
  { numero: 5, nombre: "Igualdad de género" },
  { numero: 6, nombre: "Agua limpia y saneamiento" },
  { numero: 7, nombre: "Energía asequible y no contaminante" },
  { numero: 8, nombre: "Trabajo decente y crecimiento económico" },
  { numero: 9, nombre: "Industria, innovación e infraestructura" },
  { numero: 10, nombre: "Reducción de las desigualdades" },
  { numero: 11, nombre: "Ciudades y comunidades sostenibles" },
  { numero: 12, nombre: "Producción y consumo responsables" },
  { numero: 13, nombre: "Acción por el clima" },
  { numero: 14, nombre: "Vida submarina" },
  { numero: 15, nombre: "Vida de ecosistemas terrestres" },
  { numero: 16, nombre: "Paz, justicia e instituciones sólidas" },
  { numero: 17, nombre: "Alianzas para lograr los objetivos" },
]

function parsearObjetoSeguro(raw: string): Record<string, unknown> {
  try {
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : {}
  } catch {
    return {}
  }
}

export function traducirErrorValidacionPaso(mensaje: string): string {
  if (!mensaje.includes("VALIDATION_SCHEMA_ERROR")) return mensaje
  const partes = mensaje
    .replace(/^VALIDATION_SCHEMA_ERROR:\s*\d+\s*validation errors? for \w+\s*/i, "")
    .replace(/For further information visit https:\/\/errors\.pydantic\.dev\/\S+/gi, "")
    .split(/\s*(?=[a-z0-9_.]+\s+(?:Field required|Input should|String should|List should|Value error))/i)
    .map((linea) => linea.trim())
    .filter(Boolean)
  if (!partes.length) return "Revisa los campos obligatorios del formulario antes de guardar."
  return `Faltan o requieren ajuste:\n• ${partes.slice(0, 6).join("\n• ")}`
}

function sugerenciaInicialPaso(
  codigo: string,
  tituloProyecto: string,
  pasosPrevios: Map<string, RegistroPasoPrevio>,
): { md: string; json: Record<string, unknown> } {
  const tituloLimpio = tituloProyecto.trim()
  const temaBase =
    tituloLimpio && tituloLimpio.toLowerCase() !== "título por definir"
      ? tituloLimpio
      : "Sistema inteligente con trazabilidad documental"
  if (codigo === "P01") {
    const temas = [
      {
        id: 1,
        titulo_tentativo: `${temaBase} aplicado a gestión académica`,
        pros: ["Alta disponibilidad de fuentes", "Impacto directo en calidad documental"],
        contras: ["Requiere validación rigurosa de citas"],
        viabilidad_preliminar: "ALTA",
      },
      {
        id: 2,
        titulo_tentativo: `Arquitectura multi-agente para revisión bibliográfica en ${temaBase}`,
        pros: ["Novedad tecnológica reciente", "Reduce errores de citación manual"],
        contras: ["Dependencia de APIs externas"],
        viabilidad_preliminar: "ALTA",
      },
      {
        id: 3,
        titulo_tentativo: `Evaluación de precisión en recuperación de pasajes para ${temaBase}`,
        pros: ["Métricas cuantificables", "Alcance acotado y reproducible"],
        contras: ["Necesita corpus PDF anotado"],
        viabilidad_preliminar: "MEDIA",
      },
      {
        id: 4,
        titulo_tentativo: `Flujo colaborativo tesista-asesor con control criptográfico en ${temaBase}`,
        pros: ["Resuelve trazabilidad real de revisiones"],
        contras: ["Mayor complejidad de integración"],
        viabilidad_preliminar: "ALTA",
      },
      {
        id: 5,
        titulo_tentativo: `Comparativa de modelos de embeddings para indexación científica`,
        pros: ["Experimento reproducible offline"],
        contras: ["Menor componente de flujo completo"],
        viabilidad_preliminar: "MEDIA",
      },
    ]
    return {
      md: `# Paso P01: Mapa de temas viables\n\nSe proponen 5 líneas candidatas alrededor de **${temaBase}**, evaluando ventajas, riesgos y viabilidad preliminar.`,
      json: { temas_propuestos: temas, tema_preseleccionado_id: 1 },
    }
  }

  if (codigo === "P02") {
    const p01 = pasosPrevios.get("P01")?.output_json as { temas_propuestos?: Array<{ id?: number; titulo_tentativo?: string }> } | undefined
    const candidatos = (p01?.temas_propuestos ?? []).slice(0, 3)
    const base = [1, 2, 3].map((idx) => ({
      tema_id: Number(candidatos[idx - 1]?.id ?? idx),
      titulo: String(candidatos[idx - 1]?.titulo_tentativo || `${temaBase} — Opción ${idx}`),
      puntajes: {
        acceso_a_datos: idx === 1 ? 5 : 4,
        relevancia_profesional: idx === 1 ? 5 : 4,
        brecha_conocimiento: 4,
        recursos_disponibles: idx === 1 ? 5 : 3,
      },
      puntaje_total: idx === 1 ? 19 : 15,
      justificacion_eleccion: "Presenta el mejor equilibrio entre acceso a fuentes verificables, viabilidad técnica y aporte metodológico.",
    }))
    return {
      md: `# Paso P02: Matriz de factibilidad\n\nSe comparan 3 temas candidatos ponderando acceso a datos, relevancia profesional, brecha y recursos.`,
      json: {
        matriz_comparativa: base,
        tema_ganador_id: base[0].tema_id,
        tema_ganador_titulo: base[0].titulo,
      },
    }
  }

  if (codigo === "P03") {
    return {
      md: `# Paso P03: Alineación ODS y relevancia\n\nEl proyecto se alinea con el ODS 9 (Industria, innovación e infraestructura), meta 9.5, fortaleciendo la investigación científica aplicada.`,
      json: {
        ods_principal_numero: 9,
        ods_principal_nombre: "Industria, innovación e infraestructura",
        meta_ods_especifica: "Meta 9.5",
        argumento_alineacion: "La investigación impulsa infraestructura tecnológica trazable y reproducible para elevar la calidad y rigor de la investigación científica universitaria.",
        linea_utp_vinculada: "Tecnologías de la Información y Sistemas Inteligentes",
      },
    }
  }

  if (codigo === "P04") {
    const v1 = temaBase.slice(0, 80).trim() || "Gestión de tesis"
    const v2 = "Trazabilidad y rigor metodológico"
    const unidad = "Proyectos de tesis y corpus documental PDF en educación superior"
    const lugar = "Lima, Perú"
    const periodo = 2026
    const titulo = `${v1} y ${v2} en ${unidad}, ${lugar}, ${periodo}`
    return {
      md: `# Paso P04: Delimitación final y título\n\nTítulo oficial delimitado: **${titulo}**.`,
      json: {
        titulo_oficial: titulo,
        conteo_palabras: titulo.trim().split(/\s+/).length,
        variables_confirmadas: [v1, v2],
        unidad_analisis_confirmada: unidad,
        lugar_confirmado: lugar,
        periodo_confirmado: periodo,
      },
    }
  }

  const p04 = pasosPrevios.get("P04")?.output_json as { titulo_oficial?: string } | undefined
  const tituloRef = String(p04?.titulo_oficial || temaBase)
  const texto = [
    `La elaboración de trabajos de investigación universitarios enfrenta desafíos recurrentes vinculados con la dispersión de fuentes bibliográficas, la verificación manual de citas y la ausencia de trazabilidad entre los borradores redactados y los documentos primarios consultados. En el contexto de ${tituloRef}, el uso no controlado de herramientas generativas ha incrementado el riesgo de referencias inexistentes o afirmaciones sin sustento empírico verificable, afectando la confiabilidad académica de los entregables y dificultando la auditoría metodológica por parte de los asesores y jurados evaluadores.`,
    `Frente a esta problemática, resulta necesario articular flujos metodológicos estructurados que integren la recuperación controlada de pasajes científicos, la validación por contrato de cada etapa de avance y la supervisión activa del asesor mediante observaciones ancladas directamente sobre el manuscrito. De este modo, la asistencia automatizada opera únicamente sobre evidencia documental previamente indexada, verificada y contrastada contra los archivos físicos originales por el investigador humano responsable del estudio.`,
    `Por consiguiente, el presente estudio delimita su alcance documental y metodológico a la estructuración por capítulos, la verificación de fuentes primarias, el control de versiones y el seguimiento de revisiones académicas con respaldo criptográfico SHA-256. Con ello se sientan las bases técnicas y procedimentales para reducir las alucinaciones en la redacción científica, mejorar la coherencia entre planteamiento, marco teórico y resultados, y fortalecer la reproducibilidad integral del proceso investigativo universitario.`,
  ].join("\n\n")
  const numParrafos = texto.split("\n\n").filter((p) => p.trim()).length
  const palabrasTotales = texto.trim().split(/\s+/).length
  return {
    md: texto,
    json: {
      contenido_markdown: texto,
      num_parrafos: numParrafos,
      palabras_totales: palabrasTotales,
    },
  }
}

export function esPasoConFormularioVisual(codigo?: string | null): boolean {
  return codigo === "P01" || codigo === "P02" || codigo === "P03" || codigo === "P04" || codigo === "P05"
}

export function FormularioPasoP01P05({
  codigoPaso,
  tituloProyecto,
  pasosPrevios,
  contenidoMd,
  alCambiarMd,
  textoJson,
  alCambiarJson,
}: {
  codigoPaso: string
  tituloProyecto: string
  pasosPrevios: Map<string, RegistroPasoPrevio>
  contenidoMd: string
  alCambiarMd: (nuevo: string) => void
  textoJson: string
  alCambiarJson: (nuevo: string) => void
}) {
  const data = useMemo(() => parsearObjetoSeguro(textoJson), [textoJson])

  const actualizarJson = (nuevoObj: Record<string, unknown>) => {
    alCambiarJson(JSON.stringify(nuevoObj, null, 2))
  }

  const aplicarSugerencia = () => {
    const sug = sugerenciaInicialPaso(codigoPaso, tituloProyecto, pasosPrevios)
    if (!contenidoMd.trim() || codigoPaso === "P05") {
      alCambiarMd(sug.md)
    }
    actualizarJson(sug.json)
  }

  const estiloTarjeta: React.CSSProperties = {
    border: "1px solid var(--linea)",
    borderRadius: "8px",
    padding: "12px",
    marginBottom: "10px",
    background: "var(--ed-surface-subtle)",
  }

  const estiloLabel: React.CSSProperties = {
    fontSize: "11.5px",
    fontWeight: 600,
    display: "block",
    marginBottom: "4px",
    color: "var(--azul-marino)",
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", padding: "8px 10px", borderRadius: "8px", background: "var(--ed-accent-soft, #f8ece7)", border: "1px solid var(--ed-border)" }}>
        <span style={{ fontSize: "12px", color: "var(--ed-text)" }}>
          Formulario guiado sin JSON: completa los campos o genera una base editable con un clic.
        </span>
        <button className="boton boton-secundario" type="button" onClick={aplicarSugerencia}>
          Sugerir borrador guiado ✨
        </button>
      </div>

      {codigoPaso === "P01" && (() => {
        const temas = Array.isArray(data.temas_propuestos)
          ? (data.temas_propuestos as Array<Record<string, unknown>>)
          : []
        const presel = typeof data.tema_preseleccionado_id === "number" ? data.tema_preseleccionado_id : ""

        const actualizarTema = (idx: number, patch: Record<string, unknown>) => {
          const copia = [...temas]
          copia[idx] = { ...copia[idx], ...patch }
          actualizarJson({ ...data, temas_propuestos: copia })
        }

        const agregarTema = () => {
          const nextId = temas.length ? Math.max(...temas.map((t) => Number(t.id) || 0)) + 1 : 1
          actualizarJson({
            ...data,
            temas_propuestos: [
              ...temas,
              { id: Math.min(nextId, 10), titulo_tentativo: "", pros: ["Relevancia actual"], contras: ["Requiere validación"], viabilidad_preliminar: "ALTA" },
            ],
          })
        }

        return (
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
              <span style={{ fontSize: "12px", fontWeight: 600 }}>Temas propuestos ({temas.length}/5–10 requeridos)</span>
              {temas.length < 10 && (
                <button className="boton boton-secundario" type="button" onClick={agregarTema}>+ Añadir tema</button>
              )}
            </div>
            {temas.length === 0 && (
              <p style={{ fontSize: "12px", color: "var(--atenuado)" }}>
                Aún no hay temas cargados. Pulsa <strong>Sugerir borrador guiado ✨</strong> arriba para generar 5 opciones iniciales basadas en tu proyecto.
              </p>
            )}
            {temas.map((tema, idx) => (
              <div key={idx} style={estiloTarjeta}>
                <div style={{ display: "flex", gap: "8px", alignItems: "center", marginBottom: "6px" }}>
                  <strong style={{ fontSize: "12px" }}>#{Number(tema.id ?? idx + 1)}</strong>
                  <input
                    type="text"
                    value={String(tema.titulo_tentativo ?? "")}
                    onChange={(e) => actualizarTema(idx, { titulo_tentativo: e.target.value })}
                    placeholder="Título tentativo (mín. 10 caracteres)"
                    style={{ flex: 1 }}
                  />
                  <select
                    value={String(tema.viabilidad_preliminar ?? "ALTA")}
                    onChange={(e) => actualizarTema(idx, { viabilidad_preliminar: e.target.value })}
                  >
                    <option value="ALTA">ALTA</option>
                    <option value="MEDIA">MEDIA</option>
                    <option value="BAJA">BAJA</option>
                  </select>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" }}>
                  <div>
                    <label style={estiloLabel}>Pros (separados por coma)</label>
                    <input
                      type="text"
                      value={Array.isArray(tema.pros) ? tema.pros.join(", ") : ""}
                      onChange={(e) => actualizarTema(idx, { pros: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })}
                    />
                  </div>
                  <div>
                    <label style={estiloLabel}>Contras (separados por coma)</label>
                    <input
                      type="text"
                      value={Array.isArray(tema.contras) ? tema.contras.join(", ") : ""}
                      onChange={(e) => actualizarTema(idx, { contras: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })}
                    />
                  </div>
                </div>
              </div>
            ))}
            <label style={estiloLabel}>Tema preseleccionado (ID):</label>
            <select
              value={presel}
              onChange={(e) => actualizarJson({ ...data, tema_preseleccionado_id: e.target.value ? Number(e.target.value) : null })}
            >
              <option value="">Sin preselección</option>
              {temas.map((t, idx) => (
                <option key={idx} value={Number(t.id ?? idx + 1)}>
                  #{Number(t.id ?? idx + 1)} — {String(t.titulo_tentativo || "Sin título").slice(0, 60)}
                </option>
              ))}
            </select>
          </div>
        )
      })()}

      {codigoPaso === "P02" && (() => {
        const matriz = Array.isArray(data.matriz_comparativa)
          ? (data.matriz_comparativa as Array<Record<string, unknown>>)
          : []
        const ganadorId = Number(data.tema_ganador_id ?? matriz[0]?.tema_id ?? 1)

        const actualizarFila = (idx: number, puntajesPatch: Record<string, number>, justificacion?: string) => {
          const copia = [...matriz]
          const actual = copia[idx] || {}
          const puntajesActuales = (actual.puntajes as Record<string, number>) || { acceso_a_datos: 3, relevancia_profesional: 3, brecha_conocimiento: 3, recursos_disponibles: 3 }
          const nuevosPuntajes = { ...puntajesActuales, ...puntajesPatch }
          const total = Object.values(nuevosPuntajes).reduce((acc, v) => acc + Number(v || 0), 0)
          copia[idx] = {
            ...actual,
            puntajes: nuevosPuntajes,
            puntaje_total: total,
            ...(justificacion !== undefined ? { justificacion_eleccion: justificacion } : {}),
          }
          const mejor = [...copia].sort((a, b) => Number(b.puntaje_total || 0) - Number(a.puntaje_total || 0))[0]
          actualizarJson({
            ...data,
            matriz_comparativa: copia,
            tema_ganador_id: Number(mejor?.tema_id ?? ganadorId),
            tema_ganador_titulo: String(mejor?.titulo ?? ""),
          })
        }

        return (
          <div>
            {matriz.length !== 3 && (
              <p style={{ fontSize: "12px", color: "var(--atenuado)" }}>
                Se comparan exactamente 3 temas. Pulsa <strong>Sugerir borrador guiado ✨</strong> para precargar los 3 primeros temas desde P01.
              </p>
            )}
            {matriz.map((item, idx) => {
              const pts = (item.puntajes as Record<string, number>) || {}
              return (
                <div key={idx} style={estiloTarjeta}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "6px" }}>
                    <strong style={{ fontSize: "12.5px" }}>Tema #{Number(item.tema_id)}: {String(item.titulo ?? "")}</strong>
                    <span className="etiqueta-suave">Total: {Number(item.puntaje_total ?? 0)} / 20</span>
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "6px", marginBottom: "6px" }}>
                    {(["acceso_a_datos", "relevancia_profesional", "brecha_conocimiento", "recursos_disponibles"] as const).map((campo) => (
                      <label key={campo} style={{ fontSize: "10.5px" }}>
                        {campo.replace(/_/g, " ")}
                        <input
                          type="number"
                          min={1}
                          max={5}
                          value={Number(pts[campo] ?? 3)}
                          onChange={(e) => actualizarFila(idx, { [campo]: Math.min(5, Math.max(1, Number(e.target.value) || 1)) })}
                        />
                      </label>
                    ))}
                  </div>
                  <label style={estiloLabel}>Justificación (mín. 20 caracteres)</label>
                  <input
                    type="text"
                    value={String(item.justificacion_eleccion ?? "")}
                    onChange={(e) => actualizarFila(idx, {}, e.target.value)}
                  />
                </div>
              )
            })}
          </div>
        )
      })()}

      {codigoPaso === "P03" && (() => {
        const odsNum = Number(data.ods_principal_numero ?? 9)
        return (
          <div style={estiloTarjeta}>
            <label style={estiloLabel}>Objetivo de Desarrollo Sostenible (ODS)</label>
            <select
              value={odsNum}
              onChange={(e) => {
                const n = Number(e.target.value)
                const encontrado = ODS_CATALOGO.find((o) => o.numero === n)
                actualizarJson({
                  ...data,
                  ods_principal_numero: n,
                  ods_principal_nombre: encontrado?.nombre ?? "",
                })
              }}
              style={{ marginBottom: "8px" }}
            >
              {ODS_CATALOGO.map((o) => (
                <option key={o.numero} value={o.numero}>ODS {o.numero} — {o.nombre}</option>
              ))}
            </select>
            <label style={estiloLabel}>Meta ODS específica (ej. Meta 9.5)</label>
            <input
              type="text"
              value={String(data.meta_ods_especifica ?? "")}
              onChange={(e) => actualizarJson({ ...data, meta_ods_especifica: e.target.value })}
              style={{ marginBottom: "8px" }}
            />
            <label style={estiloLabel}>Línea de investigación institucional</label>
            <input
              type="text"
              value={String(data.linea_utp_vinculada ?? "")}
              onChange={(e) => actualizarJson({ ...data, linea_utp_vinculada: e.target.value })}
              style={{ marginBottom: "8px" }}
            />
            <label style={estiloLabel}>Argumento de alineación (50–600 caracteres)</label>
            <textarea
              value={String(data.argumento_alineacion ?? "")}
              onChange={(e) => actualizarJson({ ...data, argumento_alineacion: e.target.value })}
              style={{ minHeight: "75px" }}
            />
          </div>
        )
      })()}

      {codigoPaso === "P04" && (() => {
        const titulo = String(data.titulo_oficial ?? "")
        const palabras = titulo.trim() ? titulo.trim().split(/\s+/).length : 0
        const vars = Array.isArray(data.variables_confirmadas) ? data.variables_confirmadas.map(String) : []
        return (
          <div style={estiloTarjeta}>
            <label style={estiloLabel}>
              Título oficial ({palabras} / 20 palabras máx.)
            </label>
            <input
              type="text"
              value={titulo}
              onChange={(e) => {
                const val = e.target.value
                const cnt = val.trim() ? val.trim().split(/\s+/).length : 0
                actualizarJson({ ...data, titulo_oficial: val, conteo_palabras: cnt })
              }}
              style={{ marginBottom: "8px" }}
            />
            <label style={estiloLabel}>Variables confirmadas (1–2, separadas por coma)</label>
            <input
              type="text"
              value={vars.join(", ")}
              onChange={(e) => actualizarJson({ ...data, variables_confirmadas: e.target.value.split(",").map((s) => s.trim()).filter(Boolean).slice(0, 2) })}
              style={{ marginBottom: "8px" }}
            />
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 120px", gap: "8px" }}>
              <div>
                <label style={estiloLabel}>Unidad de análisis</label>
                <input type="text" value={String(data.unidad_analisis_confirmada ?? "")} onChange={(e) => actualizarJson({ ...data, unidad_analisis_confirmada: e.target.value })} />
              </div>
              <div>
                <label style={estiloLabel}>Lugar</label>
                <input type="text" value={String(data.lugar_confirmado ?? "")} onChange={(e) => actualizarJson({ ...data, lugar_confirmado: e.target.value })} />
              </div>
              <div>
                <label style={estiloLabel}>Periodo</label>
                <input type="number" min={2024} max={2030} value={Number(data.periodo_confirmado ?? 2026)} onChange={(e) => actualizarJson({ ...data, periodo_confirmado: Number(e.target.value) || 2026 })} />
              </div>
            </div>
          </div>
        )
      })()}

      {codigoPaso === "P05" && (() => {
        const md = String(data.contenido_markdown ?? contenidoMd ?? "")
        const parrafos = md.split("\n\n").filter((p) => p.trim()).length
        const palabras = md.trim() ? md.trim().split(/\s+/).length : 0
        return (
          <div style={estiloTarjeta}>
            <label style={estiloLabel}>
              Redacción de la Introducción ({parrafos} párrafos · {palabras} palabras — mínimo 3 párrafos y 250 palabras)
            </label>
            <textarea
              value={md}
              onChange={(e) => {
                const txt = e.target.value
                const pCount = txt.split("\n\n").filter((p) => p.trim()).length
                const wCount = txt.trim() ? txt.trim().split(/\s+/).length : 0
                alCambiarMd(txt)
                actualizarJson({ contenido_markdown: txt, num_parrafos: pCount, palabras_totales: wCount })
              }}
              style={{ minHeight: "170px" }}
            />
          </div>
        )
      })()}

      {codigoPaso !== "P05" && (
        <div>
          <label style={estiloLabel}>Resumen en Markdown del paso (para tu historial):</label>
          <textarea
            value={contenidoMd}
            onChange={(evento) => alCambiarMd(evento.target.value)}
            placeholder="# Avance metodológico&#10;&#10;Resume aquí las decisiones de este paso…"
            style={{ minHeight: "85px" }}
          />
        </div>
      )}

      <details style={{ fontSize: "11px", color: "var(--atenuado)" }}>
        <summary style={{ cursor: "pointer" }}>Ver JSON técnico (avanzado / solo si necesitas editarlo directo)</summary>
        <textarea
          value={textoJson}
          onChange={(evento) => alCambiarJson(evento.target.value)}
          style={{ minHeight: "100px", marginTop: "6px", fontFamily: "monospace", fontSize: "11px" }}
        />
      </details>
    </div>
  )
}
