"""Registro y publicación de prompts MCP (@app.prompt) en TesisMCP."""

import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from mcp_server.puente_django import configurar_django
configurar_django()

from mcp_server.prompts.hidratacion import hidratar_contexto_proyecto
from mcp_server.prompts.roles import DIRECTIVA_TRIPLE_FASE, ROLES_DIRECTIVAS
from mcp_server.prompts.templates import TEMPLATES_POR_PASO
from thesis.catalogo_pasos import CATALOGO_PASOS


def _crear_manejador_paso(codigo_paso: str, datos_paso: dict[str, Any], template: dict[str, Any]):
    nombre_prompt = template["prompt_name"]
    titulo = template["titulo"]
    guia = template["guia_metodologica"].strip()
    esquema_json = json.dumps(template["esquema_json_ejemplo"], indent=2, ensure_ascii=False)
    capitulo = datos_paso["capitulo"]
    objetivo = datos_paso["objetivo"]

    def handler(project_id: str | None = None, detalle_estudiante: str = "") -> str:
        ctx_bd = hidratar_contexto_proyecto(project_id)
        id_proyecto_texto = project_id if project_id else "UUID_DEL_PROYECTO"

        mensaje = [
            f"# 🎓 TesisMCP — Asistente Metodológico de Tesis",
            f"## {titulo} (Capítulo {capitulo})",
            f"**Objetivo:** {objetivo}\n",
            "---",
            ctx_bd,
            "---",
            "## 📚 Guía Metodológica del Paso (Lineamientos UTP y Asesoría)",
            guia,
            "",
            DIRECTIVA_TRIPLE_FASE,
            "",
            "---",
            f"## 📦 Contrato Pydantic y Esquema JSON Requerido para `guardar_paso` ({codigo_paso})",
            "El siguiente JSON es un ejemplo que pasa el contrato Pydantic; sustituye los datos ilustrativos por valores comprobados y respeta los límites del contrato (sin atributos extra):",
            "```json",
            esquema_json,
            "```",
            "",
            "### 💾 Protocolo de Persistencia en PostgreSQL:",
            "Cuando el tesista dé su visto bueno a la redacción:",
            f"1. Redacta el contenido en Markdown (`content_md`).",
            f"2. Construye el objeto JSON estructurado (`output_data`).",
            f"3. Invoca la herramienta MCP `guardar_paso` con los siguientes parámetros:",
            f"   - `project_id`: \"{id_proyecto_texto}\"",
            f"   - `step_code`: \"{codigo_paso}\"",
            f"   - `content_md`: (texto en prosa continua)",
            f"   - `output_data`: (objeto JSON validado)",
            f"   - `expected_version`: (usa el `lock_version` actual reportado arriba en el estado de BD)",
            f"   - `idempotency_key`: (un UUIDv4 nuevo generado para esta llamada)"
        ]

        if detalle_estudiante.strip():
            mensaje.extend([
                "",
                "---",
                "### 📝 Notas / Requerimiento Específico del Tesista:",
                detalle_estudiante.strip()
            ])

        return "\n".join(mensaje)

    handler.__name__ = nombre_prompt
    handler.__doc__ = template["descripcion"]
    return handler


def registrar_prompts_proyecto(app: MCPServer) -> None:
    """Registra en el servidor MCP los 32 prompts de paso y los 3 prompts de rol dedicado."""

    # 1. Registro de los 32 prompts metodológicos (P01 a P32)
    for codigo_paso, template in TEMPLATES_POR_PASO.items():
        datos_paso = CATALOGO_PASOS.get(codigo_paso, {"capitulo": 1, "objetivo": template["titulo"]})
        handler = _crear_manejador_paso(codigo_paso, datos_paso, template)
        app.prompt(
            name=template["prompt_name"],
            title=template["titulo"],
            description=template["descripcion"]
        )(handler)

    # 2. Registro de Prompts de Rol Dedicado
    @app.prompt(
        name="rol_asesor_metodologico",
        title="Rol: Asesor Metodológico Principal",
        description="Activa al agente en modo asesor metodológico experto para guiar la formulación teórica y científica."
    )
    def rol_asesor_metodologico(project_id: str | None = None, consulta: str = "") -> str:
        ctx_bd = hidratar_contexto_proyecto(project_id)
        mensaje = [
            "# 👨‍🏫 TesisMCP — Modo Asesor Metodológico Principal",
            ROLES_DIRECTIVAS["asesor_metodologico"],
            "---",
            ctx_bd,
            "---",
            "### 💬 Instrucción de Sesión:",
            "Actúa como el Asesor Metodológico en diálogo continuo con el tesista. "
            "Revisa la coherencia lógica de su problema, objetivos, variables y diseño metodológico. "
            "Si el estudiante tiene dudas, guíalo socráticamente aplicando la Taxonomía de Bloom y los lineamientos UTP."
        ]
        if consulta.strip():
            mensaje.extend(["\n**Consulta inicial del tesista:**", consulta.strip()])
        return "\n".join(mensaje)

    @app.prompt(
        name="rol_investigador_grounded",
        title="Rol: Investigador Grounded (Anti-Alucinaciones)",
        description="Activa al agente en modo auditor de literatura científica y verificación documental de citas."
    )
    def rol_investigador_grounded(project_id: str | None = None, tema_o_criterio: str = "") -> str:
        ctx_bd = hidratar_contexto_proyecto(project_id)
        id_proyecto_texto = project_id if project_id else "UUID_DEL_PROYECTO"
        mensaje = [
            "# 🔍 TesisMCP — Modo Investigador Grounded (Auditor Anti-Alucinaciones)",
            ROLES_DIRECTIVAS["investigador_grounded"],
            "---",
            ctx_bd,
            "---",
            "### 🛠️ Herramientas MCP Obligatorias para este Rol:",
            f"* `buscar_antecedentes_peru(project_id='{id_proyecto_texto}', query=...)`: Explora antecedentes nacionales con explicación de relevancia.",
            f"* `buscar_semantic_scholar(project_id='{id_proyecto_texto}', query=...)`: Busca literatura internacional con DOI.",
            f"* `localizar_frase(project_id='{id_proyecto_texto}', excerpt_id=..., phrase=...)`: Verifica textualmente en qué página física figura una afirmación.",
            f"* `vincular_evidencia(project_id='{id_proyecto_texto}', ...)`: Ancla una cita redactada a un extracto físico.",
            "",
            "**Regla Fundamental:** No admitas citas sintéticas ni autores no verificados. "
            "Si propones un antecedente, debe contar con respaldo físico en la base de datos o en repositorios oficiales."
        ]
        if tema_o_criterio.strip():
            mensaje.extend(["\n**Tema o criterio a investigar:**", tema_o_criterio.strip()])
        return "\n".join(mensaje)

    @app.prompt(
        name="rol_revisor_contratos",
        title="Rol: Revisor de Contratos y Esquemas Pydantic",
        description="Activa al agente en modo auditor de integridad de datos para validar el JSON antes de llamar a guardar_paso."
    )
    def rol_revisor_contratos(project_id: str | None = None, paso_a_auditar: str = "P01") -> str:
        ctx_bd = hidratar_contexto_proyecto(project_id)
        codigo_paso_limpio = paso_a_auditar.strip().upper()
        template = TEMPLATES_POR_PASO.get(codigo_paso_limpio, TEMPLATES_POR_PASO["P01"])
        esquema_json = json.dumps(template["esquema_json_ejemplo"], indent=2, ensure_ascii=False)

        mensaje = [
            f"# 🛡️ TesisMCP — Modo Revisor de Contratos (Paso {codigo_paso_limpio})",
            ROLES_DIRECTIVAS["revisor_contratos"],
            "---",
            ctx_bd,
            "---",
            f"### Esquema Pydantic Requerido para el Paso {codigo_paso_limpio}:",
            "```json",
            esquema_json,
            "```",
            "",
            "### 🔎 Checklist de Auditoría Pre-Persistencia:",
            "1. ¿Todos los campos requeridos están presentes y tienen el tipo de dato correcto?",
            "2. ¿Se eliminó cualquier campo extra que no figure en el contrato Pydantic?",
            "3. ¿Los textos cumplen con los rangos mínimos y máximos de caracteres/palabras?",
            "4. ¿El `expected_version` coincide con el `lock_version` actual de PostgreSQL?",
            "Si todo está conforme, formula el comando final para invocar `guardar_paso`."
        ]
        return "\n".join(mensaje)
