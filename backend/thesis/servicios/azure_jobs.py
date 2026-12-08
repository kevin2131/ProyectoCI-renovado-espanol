"""Disparo ligero de Azure Container Apps Jobs bajo demanda desde la API."""

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

_ARM_API_VERSION = "2024-03-01"
_TIMEOUT_SEGUNDOS = 5.0


def _obtener_configuracion_azure() -> dict[str, str] | None:
    if os.getenv("TESISMCP_AZURE_JOB_TRIGGER_ENABLED", "").strip() != "1":
        return None
    claves = {
        "tenant_id": "TESISMCP_AZURE_TENANT_ID",
        "client_id": "TESISMCP_AZURE_CLIENT_ID",
        "client_secret": "TESISMCP_AZURE_CLIENT_SECRET",
        "subscription_id": "TESISMCP_AZURE_SUBSCRIPTION_ID",
        "resource_group": "TESISMCP_AZURE_RESOURCE_GROUP",
    }
    config = {k: os.getenv(env, "").strip() for k, env in claves.items()}
    if not all(config.values()):
        logger.warning("Disparo Azure habilitado pero faltan credenciales o parámetros TESISMCP_AZURE_*.")
        return None
    return config


def _obtener_token_arm(config: dict[str, str]) -> str:
    url = f"https://login.microsoftonline.com/{urllib.parse.quote(config['tenant_id'])}/oauth2/v2.0/token"
    cuerpo = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "scope": "https://management.azure.com/.default",
        }
    ).encode("utf-8")
    peticion = urllib.request.Request(
        url,
        data=cuerpo,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(peticion, timeout=_TIMEOUT_SEGUNDOS) as respuesta:
        datos = json.loads(respuesta.read().decode("utf-8"))
    return str(datos["access_token"])


def _disparar_job_azure(job_name: str, *, reference_id: str | None = None) -> bool:
    """Inicia una ejecución manual de un Azure Container Apps Job; nunca propaga errores de red."""
    config = _obtener_configuracion_azure()
    if config is None or not job_name.strip():
        return False
    try:
        token = _obtener_token_arm(config)
        sub = urllib.parse.quote(config["subscription_id"])
        rg = urllib.parse.quote(config["resource_group"])
        job = urllib.parse.quote(job_name.strip())
        url = (
            f"https://management.azure.com/subscriptions/{sub}/resourceGroups/{rg}"
            f"/providers/Microsoft.App/jobs/{job}/start?api-version={_ARM_API_VERSION}"
        )
        peticion = urllib.request.Request(
            url,
            data=b"{}",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(peticion, timeout=_TIMEOUT_SEGUNDOS) as respuesta:
            return 200 <= respuesta.status < 300
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as exc:
        logger.warning("No se pudo iniciar Azure Container Apps Job %s (ref=%s): %s", job_name, reference_id, exc)
        return False


def disparar_worker_documental_azure(job_id) -> bool:
    """Dispara el job documental en Azure si la integración está habilitada."""
    job_name = os.getenv("TESISMCP_AZURE_DOC_JOB_NAME", "job-tesismcp-doc-worker").strip()
    return _disparar_job_azure(job_name, reference_id=str(job_id))


def disparar_worker_ia_azure(job_id) -> bool:
    """Dispara el job de IA en Azure si la integración está habilitada."""
    job_name = os.getenv("TESISMCP_AZURE_AI_JOB_NAME", "job-tesismcp-ai-worker").strip()
    return _disparar_job_azure(job_name, reference_id=str(job_id))
