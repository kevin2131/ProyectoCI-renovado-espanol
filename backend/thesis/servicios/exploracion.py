from thesis.integraciones.openalex import buscar_trabajos
from thesis.servicios.proyectos import obtener_estado_proyecto


GUIDANCE_QUESTIONS = [
    "¿Qué área o situación te interesa investigar?",
    "¿A qué población o institución podrías acceder?",
    "¿En qué lugar y periodo observarías el problema?",
]


def explorar_idea(actor, project_id, *, search_provider=buscar_trabajos) -> dict:
    estado = obtener_estado_proyecto(actor, project_id)
    idea = estado["idea_provisional"]
    if not idea:
        return {
            "project_id": estado["project_id"],
            "search_status": "NEEDS_IDEA",
            "guidance_questions": GUIDANCE_QUESTIONS,
            "works": [],
            "notice": "Todavía no hay una idea provisional. Las preguntas ayudan a iniciar la exploración.",
        }
    trabajos = search_provider(idea)
    return {
        "project_id": estado["project_id"],
        "search_status": "RESULTS" if trabajos else "NO_RESULTS",
        "guidance_questions": [],
        "works": trabajos,
        "notice": (
            "Estos registros proceden de metadatos de OpenAlex. No se ha leído su texto completo "
            "ni se ha demostrado que describan el problema local."
        ),
    }
