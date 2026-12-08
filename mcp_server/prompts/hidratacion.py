"""Servicio de hidratación contextual desde PostgreSQL para los prompts MCP."""

from uuid import UUID

from mcp_server.puente_django import actor_actual, configurar_django


def hidratar_contexto_proyecto(project_id: str | None = None) -> str:
    """
    Lee de PostgreSQL el estado actual del proyecto y lo formatea como Markdown
    para enriquecer el contexto del prompt antes de entregarlo al LLM.
    """
    if not project_id:
        return (
            "## 📋 Estado del Proyecto en Base de Datos\n"
            "*(No se especificó `project_id`. El asistente trabajará en modo preliminar. "
            "Para vincular el avance con PostgreSQL, proporciona el ID del proyecto).*\n"
        )

    try:
        id_proyecto = UUID(str(project_id).strip())
    except (ValueError, TypeError):
        return (
            f"## 📋 Estado del Proyecto en Base de Datos\n"
            f"⚠️ El `project_id` proporcionado ('{project_id}') no tiene un formato UUID válido.\n"
        )

    configurar_django()
    from thesis.models import StepProgress
    from thesis.servicios.proyectos import obtener_estado_proyecto

    actor = actor_actual()
    estado = obtener_estado_proyecto(actor, id_proyecto)

    # Buscar pasos completados en StepProgress
    pasos_completados = list(
        StepProgress.objects.filter(project_id=id_proyecto, status=StepProgress.Status.COMPLETED)
        .order_by("step_code")
        .values_list("step_code", flat=True)
    )

    texto_pasos = ", ".join(pasos_completados) if pasos_completados else "Ningún paso guardado aún"

    lineas = [
        "## 📋 Estado Consolidado del Proyecto en PostgreSQL (Fuente Canónica)",
        f"* **ID del Proyecto:** `{estado['project_id']}`",
        f"* **Nombre Clave:** {estado['name']}",
        f"* **Título Oficial Registrado:** {estado['title'] or 'Pendiente de formulación (P04)'}",
        f"* **Versión Actual de Estado (`lock_version`):** `{estado['state_version']}` *(usar como `expected_version` al guardar)*",
        f"* **Pasos Completados:** {texto_pasos}",
    ]

    if estado.get("ods_code"):
        lineas.append(f"* **Alineación ODS:** `{estado['ods_code']}`")
    if estado.get("idea_provisional"):
        lineas.append(f"* **Tema / Idea de Investigación:** {estado['idea_provisional']}")
    if estado.get("unit_of_analysis") or estado.get("place") or estado.get("period_text"):
        delimitacion = []
        if estado.get("unit_of_analysis"):
            delimitacion.append(f"Unidad: {estado['unit_of_analysis']}")
        if estado.get("place"):
            delimitacion.append(f"Lugar: {estado['place']}")
        if estado.get("period_text"):
            delimitacion.append(f"Periodo: {estado['period_text']}")
        lineas.append(f"* **Delimitación:** {', '.join(delimitacion)}")

    if estado.get("problem_statement"):
        lineas.append(f"* **Problema Central:** {estado['problem_statement']}")

    if estado.get("approach"):
        lineas.append(f"* **Enfoque Metodológico:** {estado['approach']}")

    matriz = estado.get("consistency_matrix", [])
    if matriz:
        lineas.append("\n### 📐 Matriz de Consistencia Actual:")
        for fila in matriz:
            etiqueta_orden = "General" if fila["ordinal"] == 0 else f"Específico {fila['ordinal']}"
            lineas.append(f"  * **[{etiqueta_orden}]**")
            if fila.get("question_text"):
                lineas.append(f"    - Pregunta: {fila['question_text']}")
            if fila.get("objective_text"):
                lineas.append(f"    - Objetivo: {fila['objective_text']}")
            if fila.get("hypothesis_text"):
                lineas.append(f"    - Hipótesis: {fila['hypothesis_text']}")

    variables = estado.get("variables", [])
    if variables:
        lineas.append("\n### 🧬 Variables y Operacionalización:")
        for variable in variables:
            lineas.append(f"  * **Variable ({variable['role']}):** {variable['name']}")
            for dimension in variable.get("dimensions", []):
                lineas.append(f"    - Dimensión: {dimension['name']}")
                for indicador in dimension.get("indicators", []):
                    lineas.append(f"      • Indicador: {indicador['name']} (Escala: {indicador.get('measurement_scale', 'N/A')})")

    instrumentos = estado.get("instruments", [])
    if instrumentos:
        lineas.append("\n### 🛠️ Instrumentos Registrados:")
        for instrumento in instrumentos:
            lineas.append(f"  * **{instrumento['name']}** ({instrumento['kind']}) - {instrumento['items_count']} ítems (Estado: {instrumento['status']})")

    return "\n".join(lineas) + "\n"
