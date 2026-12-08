"""Conector local polling entre TesisMCP y runtimes BYOA registrados."""

import asyncio
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import requests
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from django.core.management.base import BaseCommand, CommandError

from thesis.entornos_agente import obtener_adaptador_entorno


READ_ONLY_MCP_TOOLS = [
    "estado_servidor", "listar_pasos_mvp", "consultar_detalle_paso", "obtener_estado",
    "explorar_idea", "buscar_semantic_scholar", "buscar_antecedentes_peru", "listar_fuentes",
    "consultar_extractos", "listar_borradores", "consultar_borrador", "consultar_citas_borrador",
    "consultar_analisis_grobid", "consultar_trabajo", "buscar_pasajes", "consultar_capitulo",
    "consultar_observaciones", "localizar_frase", "listar_vinculos_evidencia",
]


def _diagnosticar_configuracion_runtime(runtime_code: str, executable: str, model: str) -> str | None:
    """Comprueba señales locales seguras antes de tomar un job; nunca imprime credenciales."""
    if runtime_code == "CODEX_CLI" and not (os.getenv("OPENAI_API_KEY") or os.getenv("CODEX_API_KEY")):
        try:
            estado = subprocess.run([executable, "login", "status"], capture_output=True, timeout=12)
        except (OSError, subprocess.TimeoutExpired):
            return "No se pudo comprobar la sesión de Codex CLI; ejecuta 'codex login status' localmente."
        if estado.returncode != 0:
            return "Codex CLI no tiene una sesión activa; ejecuta 'codex login' o configura su API key localmente."
    if runtime_code == "OPENCODE_CLI" and not model and not any(os.getenv(nombre) for nombre in (
        "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENCODE_API_KEY"
    )):
        try:
            estado = subprocess.run([executable, "auth", "list", "--format", "json"],
                                    capture_output=True, timeout=12)
            proveedores = json.loads(estado.stdout.decode("utf-8")) if estado.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired, ValueError, UnicodeError):
            proveedores = None
        if proveedores == [] or proveedores == {}:
            return "OpenCode no tiene proveedores autenticados; ejecuta 'opencode auth login' o configura una clave de proveedor."
    if runtime_code == "ANTIGRAVITY_CLI":
        try:
            estado = subprocess.run([executable, "models"], capture_output=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            return "No se pudo consultar los modelos de Antigravity CLI; ejecuta 'agy models' localmente."
        if estado.returncode != 0 or not estado.stdout.strip():
            return "Antigravity CLI no devolvió modelos disponibles; inicia sesión o configura GEMINI_API_KEY con modelProvider=gemini."
    return None


def _clasificar_fallo_runtime(stderr: str) -> tuple[str, str] | None:
    texto = stderr.lower()
    if re.search(r"(?:no api key|api key (?:is )?(?:missing|not set)|not logged in|unauthorized|authentication required|no credentials)", texto):
        return "RUNTIME_AUTH_MISSING", "El runtime no tiene autenticación o API key utilizable; inicia sesión localmente."
    if re.search(r"(?:model not found|unknown model|invalid model|model .* not available|no model configured)", texto):
        return "RUNTIME_MODEL_UNAVAILABLE", "El modelo seleccionado no está disponible; configura uno admitido por el runtime."
    return None


def _es_lectura_mcp_codex_confirmada(evento, project_id):
    """Solo un resultado exitoso del servidor acotado acredita la lectura del agente."""
    payload = evento.payload or {}
    return (evento.kind == "tool_activity" and payload.get("tool_name") == "obtener_estado"
            and payload.get("server") == "tesismcp-byoa" and payload.get("success") is True
            and payload.get("project_id") == str(project_id))


def _instruccion_lectura_mcp(project_id):
    return (
        f"PASO OBLIGATORIO ANTES DE REDACTAR: utiliza la herramienta MCP obtener_estado "
        f"del servidor tesismcp-byoa con project_id={project_id}. Espera su resultado exitoso. "
        "No sustituyas la llamada por el contexto recibido ni declares éxito sin haberla realizado. "
        "Si la herramienta no está disponible o devuelve un error, detente sin producir una propuesta.\n"
    )


def _workspace_mcp_overrides(runtime_code="ANTIGRAVITY_CLI"):
    """Desactiva copias TesisMCP globales para que el job use su token acotado."""
    ruta_configuracion_global = Path.home() / ".gemini" / "config" / "mcp_config.json"
    if not ruta_configuracion_global.exists():
        return {}
    try:
        configuracion = json.loads(ruta_configuracion_global.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CommandError("No se pudo leer la configuración MCP global; no se inicia el agente para evitar usar credenciales amplias") from exc
    servers = configuracion.get("mcpServers", {}) if isinstance(configuracion, dict) else {}
    if not isinstance(servers, dict):
        raise CommandError("La configuración MCP global no tiene un mapa mcpServers válido")
    disabled = {}
    for nombre, entrada in servers.items():
        if not isinstance(nombre, str) or not isinstance(entrada, dict):
            continue
        identity = "".join(ch for ch in nombre.lower() if ch.isalnum())
        linea_comando = " ".join(str(valor) for valor in [entrada.get("command", ""), *(entrada.get("args", []) or [])]).lower()
        if "tesismcp" in identity or "mcp_server.server" in linea_comando:
            disabled[nombre] = {"disabled": True, "enabled": False}
    return disabled


async def _verificar_lectura_proyecto_mcp(project_id: str, runtime_env: dict[str, str], repository_root: Path) -> None:
    """Exercise stdio MCP with the scoped job token before invoking the agent."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        cwd=str(repository_root),
        env=runtime_env,
    )
    async with stdio_client(params) as (lector, escritor):
        async with ClientSession(lector, escritor) as client:
            await client.initialize()
            resultado = await client.call_tool("obtener_estado", {"project_id": project_id})
            if resultado.is_error:
                raise RuntimeError("No se pudo leer el proyecto mediante MCP")


class Command(BaseCommand):
    help = "Conecta un runtime BYOA local con TesisMCP mediante jobs autenticados"
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--base-url", default=os.getenv("TESISMCP_API_BASE_URL", "http://127.0.0.1:8001"))
        parser.add_argument("--poll-interval", type=float, default=3.0)
        parser.add_argument("--runtime-path", default=os.getenv("TESISMCP_RUNTIME_EXECUTABLE", os.getenv("TESISMCP_AGY_PATH", "")))
        parser.add_argument("--model", default=os.getenv("TESISMCP_RUNTIME_MODEL", os.getenv("TESISMCP_AGY_MODEL", "")))
        parser.add_argument("--effort", choices=["low", "medium", "high"], default=os.getenv("TESISMCP_RUNTIME_EFFORT", os.getenv("TESISMCP_AGY_EFFORT", "medium")))
        parser.add_argument("--runtime", default=os.getenv("TESISMCP_RUNTIME", "ANTIGRAVITY_CLI"))
        parser.add_argument("--once", action="store_true", help="Consulta y procesa como máximo un job")

    def handle(self, *args, **options):
        base_url = options["base_url"].rstrip("/")
        if not base_url.startswith("https://") and not base_url.startswith("http://127.0.0.1") and not base_url.startswith("http://localhost"):
            raise CommandError("El conector requiere HTTPS fuera de localhost")
        if options["poll_interval"] < 1 or options["poll_interval"] > 60:
            raise CommandError("--poll-interval debe estar entre 1 y 60 segundos")
        token_conector = os.getenv("TESISMCP_CONNECTOR_TOKEN", "")
        mcp_token = os.getenv("TESISMCP_MCP_TOKEN", "")
        if not token_conector or not mcp_token:
            raise CommandError("Configura TESISMCP_CONNECTOR_TOKEN y TESISMCP_MCP_TOKEN en el entorno")
        try:
            adapter = obtener_adaptador_entorno(options["runtime"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        executable = adapter.resolve_executable(options["runtime_path"])
        if not executable:
            raise CommandError(f"No se encontró el ejecutable del runtime {options['runtime']}; instálalo y autentícalo")
        diagnostico = _diagnosticar_configuracion_runtime(adapter.runtime_code, executable, options["model"])
        if diagnostico:
            raise CommandError(diagnostico)
        api = f"{base_url}/api/v1/integrations/agents/connector"
        session = requests.Session()
        session.headers.update({"Authorization": f"Bearer {token_conector}"})
        self.stdout.write(f"Conector BYOA activo para {adapter.runtime_code}; esperando tareas asignadas")
        while True:
            try:
                respuesta = session.post(f"{api}/claim", timeout=20)
                if respuesta.status_code == 401:
                    raise CommandError("La credencial del conector venció o fue revocada")
                respuesta.raise_for_status()
                trabajo = respuesta.json().get("job")
                if trabajo:
                    self._ejecutar_trabajo(trabajo, api, session, executable, adapter, mcp_token, options)
                    if options["once"]:
                        return
                elif options["once"]:
                    return
                else:
                    time.sleep(options["poll_interval"])
            except requests.RequestException as exc:
                if options["once"]:
                    raise CommandError("No se pudo conectar con TesisMCP") from exc
                self.stderr.write("TesisMCP no está disponible; reintento en 5 segundos")
                time.sleep(5)

    def _ejecutar_trabajo(self, envelope, api, session, executable, adapter, mcp_token, options):
        tarea = envelope["task"]
        job_id = envelope["job_id"]
        if envelope.get("runtime") != adapter.runtime_code:
            self._informar_fallo(session, api, job_id, "RUNTIME_UNAVAILABLE", "El job está asignado a otro runtime; configura el conector correspondiente")
            return
        prompt = (
            "Eres un agente metodológico que prepara una PROPUESTA para revisión humana en TesisMCP. "
            "No afirmes que la propuesta fue aprobada ni escribas contenido canónico. "
            "Usa solo el contexto recibido y las herramientas MCP de lectura permitidas; declara límites "
            "de evidencia y no inventes citas, páginas ni metadatos. Devuelve únicamente el objeto que "
            "cumpla el esquema JSON adjunto.\n\n"
            f"INSTRUCCIÓN METODOLÓGICA:\n{tarea.get('prompt_text') or 'Analiza la tarea y prepara la propuesta.'}\n\n"
            f"TAREA: {tarea['task_id']}\n"
            f"{_instruccion_lectura_mcp(tarea['project_id'])}"
            f"ENTRADAS:\n{json.dumps(tarea.get('input_data') or {}, ensure_ascii=False)}\n\n"
            f"CONTEXTO AUTORIZADO:\n{json.dumps(tarea.get('context_snapshot') or {}, ensure_ascii=False)}\n\n"
            "CONTRATO ORIGINAL DEL BACKEND: cumple también sus límites, patrones y relaciones; "
            "los campos opcionales nulos deben declararse como null cuando el formato de salida los exija.\n"
            f"{json.dumps(tarea['output_schema'], ensure_ascii=False, separators=(',', ':'))}"
        )
        repository_root = Path(__file__).resolve().parents[4]
        with tempfile.TemporaryDirectory(prefix="tesismcp-byoa-") as temp_dir:
            workspace = Path(temp_dir)
            ruta_esquema = workspace / "output-schema.json"
            esquema_modelo = (adapter.preparar_esquema_salida(tarea["output_schema"])
                            if hasattr(adapter, "preparar_esquema_salida") else tarea["output_schema"])
            ruta_esquema.write_text(json.dumps(esquema_modelo, ensure_ascii=False), encoding="utf-8")
            ruta_esquema.chmod(0o600)
            base_api = api.removesuffix("/api/v1/integrations/agents/connector")
            usar_http_mcp = os.getenv("TESISMCP_MCP_HTTP") or ("0" if os.getenv("DATABASE_URL") else "1")
            server_overrides = _workspace_mcp_overrides(adapter.runtime_code)
            mcp_env = {
                "DJANGO_SETTINGS_MODULE": "config.settings",
                "DJANGO_DEBUG": "1",
                "PYTHONPATH": f"{repository_root}:{repository_root / 'backend'}",
                "TESISMCP_API_BASE_URL": base_api,
                "TESISMCP_MCP_HTTP": usar_http_mcp,
                "TESISMCP_MCP_TOKEN": mcp_token,
            }
            if os.getenv("DATABASE_URL"):
                mcp_env["DATABASE_URL"] = os.environ["DATABASE_URL"]
            elif usar_http_mcp != "1":
                mcp_env["DATABASE_URL"] = "postgresql://tesismcp:tesismcp_local@127.0.0.1:5433/tesismcp_espanol"
            server_overrides["tesismcp-byoa"] = {
                "command": sys.executable,
                "args": ["-m", "mcp_server.server"],
                "cwd": str(repository_root),
                "env": mcp_env,
                "enabledTools": READ_ONLY_MCP_TOOLS,
                "timeoutSeconds": 600,
            }
            ruta_configuracion_mcp = adapter.configure_mcp(workspace, server_overrides)
            args = adapter.construir_comando(
                executable, ruta_esquema, model=options["model"], effort=options["effort"],
                mcp_config_path=ruta_configuracion_mcp,
            )
            runtime_env = os.environ.copy()
            # Las variables de la instancia MCP van al entorno del runtime;
            # Codex las reenvía solo por env_vars y OpenCode por sus referencias
            # {env:...}. No se colocan tokens en argv ni en la config temporal.
            runtime_env.update(server_overrides["tesismcp-byoa"]["env"])
            runtime_env.update(adapter.environment_overrides(ruta_configuracion_mcp))
            try:
                asyncio.run(_verificar_lectura_proyecto_mcp(tarea["project_id"], runtime_env, repository_root))
            except Exception as exc:
                self.stderr.write(f"Error verificando acceso MCP al proyecto: {exc}")
                self._informar_fallo(
                    session,
                    api,
                    job_id,
                    "TOOL_PERMISSION_DENIED",
                    f"No se pudo verificar el acceso MCP al proyecto ({type(exc).__name__}: {str(exc)[:180]})",
                )
                return
            entrada_prompt = adapter.construir_entrada(prompt)
            prompt_es_argumento = "__TESISMCP_PROMPT__" in args
            if "__TESISMCP_PROMPT__" in args:
                args[args.index("__TESISMCP_PROMPT__")] = entrada_prompt
            process = subprocess.Popen(
                args, cwd=workspace, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, bufsize=1, close_fds=True, env=runtime_env,
            )
            if entrada_prompt and not prompt_es_argumento:
                process.stdin.write(entrada_prompt)
                process.stdin.flush()
            process.stdin.close()
            stderr_lines = queue.Queue()
            stderr_thread = threading.Thread(
                target=self._vaciar_stderr, args=(process.stderr, stderr_lines), daemon=True,
            )
            stderr_thread.start()
            stop_heartbeat = threading.Event()
            cancelled = threading.Event()

            def bucle_latido():
                while not stop_heartbeat.wait(45):
                    try:
                        comprobar = session.post(f"{api}/jobs/{job_id}/heartbeat", timeout=15)
                        if comprobar.status_code == 401:
                            cancelled.set()
                            process.terminate()
                            return
                        comprobar.raise_for_status()
                        if comprobar.json().get("cancelled"):
                            cancelled.set()
                            process.terminate()
                            return
                    except requests.RequestException:
                        # El backend vence el lease si no vuelve la conexión.
                        continue

            heartbeat_thread = threading.Thread(target=bucle_latido, daemon=True)
            heartbeat_thread.start()
            resultado_final = None
            partes_salida = []
            conversation_id = None
            runtime_permission_denied = False
            estado_mcp_confirmado = False
            try:
                for linea in process.stdout:
                    evento = adapter.analizar_evento(linea)
                    if evento is None:
                        continue
                    if evento.kind == "metadata":
                        conversation_id = (evento.payload or {}).get("conversation_id") or conversation_id
                    elif evento.kind == "output_text":
                        carga_util = evento.payload or {}
                        partes_salida.append(carga_util.get("text", ""))
                        conversation_id = carga_util.get("conversation_id") or conversation_id
                    if evento.kind == "tool_activity":
                        nombre_herramienta = (evento.payload or {}).get("tool_name")
                        if adapter.runtime_code == "CODEX_CLI" and _es_lectura_mcp_codex_confirmada(evento, tarea["project_id"]):
                            estado_mcp_confirmado = True
                        herramienta_coincidente = next((nombre for nombre in READ_ONLY_MCP_TOOLS if isinstance(nombre_herramienta, str) and (nombre_herramienta == nombre or nombre_herramienta.endswith(nombre))), None)
                        if herramienta_coincidente:
                            self._publicar_evento(session, api, job_id, "tool_activity", {"tool_name": herramienta_coincidente})
                    elif evento.kind == "progress":
                        self._publicar_evento(session, api, job_id, "progress", evento.payload or {})
                    elif evento.kind == "result":
                        resultado_final = evento.payload or {}
                    elif evento.kind == "turn_completed":
                        resultado_final = {**(resultado_final or {}), **(evento.payload or {})}
                    elif evento.kind == "runtime_error":
                        resultado_final = {**(resultado_final or {}), "runtime_error": True}
                    elif evento.kind == "permission_denied":
                        runtime_permission_denied = True
                return_code = process.wait(timeout=20)
            except Exception:
                process.kill()
                process.wait()
                raise
            finally:
                stop_heartbeat.set()
                heartbeat_thread.join(timeout=2)
                stderr_thread.join(timeout=2)
            stderr_summary = " ".join(list(stderr_lines.queue))
            if cancelled.is_set():
                return
            if runtime_permission_denied or adapter.permission_denied(stderr_summary):
                self._informar_fallo(session, api, job_id, "TOOL_PERMISSION_DENIED", f"{adapter.runtime_code} bloqueó una herramienta MCP; revisa los permisos de ese runtime")
                return
            if return_code != 0 or (resultado_final or {}).get("runtime_error"):
                fallo_configuracion = _clasificar_fallo_runtime(stderr_summary)
                if fallo_configuracion:
                    self._informar_fallo(session, api, job_id, *fallo_configuracion)
                else:
                    self._informar_fallo(session, api, job_id, "RUNTIME_FAILED", f"{adapter.runtime_code} no completó la tarea; revisa su estado y permisos")
                return
            resultado_final = adapter.finalizar_resultado(workspace, resultado_final or {}, "".join(partes_salida))
            if not resultado_final or resultado_final.get("status") != "SUCCESS":
                self._informar_fallo(session, api, job_id, "RUNTIME_FAILED", f"{adapter.runtime_code} no completó la tarea")
                return
            estructurado = resultado_final.get("structured_output")
            if not isinstance(estructurado, dict):
                self._informar_fallo(session, api, job_id, "OUTPUT_INVALID", f"{adapter.runtime_code} no devolvió JSON válido con el esquema esperado")
                return
            try:
                self._realizar_solicitud(session, "post", f"{api}/jobs/{job_id}/complete", json={
                    "output_data": estructurado,
                    "provenance": {
                        "model": options["model"] or None,
                        "conversation_id": resultado_final.get("conversation_id") or conversation_id,
                    },
                    "usage_data": resultado_final.get("usage") or {},
                })
            except requests.HTTPError as exc:
                respuesta = exc.response
                if respuesta is not None and respuesta.status_code == 422:
                    try:
                        detail = str(respuesta.json().get("detail", ""))
                    except (ValueError, TypeError):
                        detail = ""
                    lineas_segurizadas = [
                        line.strip()[:200] for line in detail.splitlines()
                        if "input_value=" not in line and "input_type=" not in line
                    ][:4]
                    self.stderr.write("Salida rechazada por contrato: " + " | ".join(lineas_segurizadas))
                    self._informar_fallo(
                        session, api, job_id, "OUTPUT_INVALID",
                        "La propuesta no cumple el contrato del paso; revisa las reglas del prompt y vuelve a solicitarla",
                    )
                    return
                raise

    @staticmethod
    def _vaciar_stderr(stream, output_queue):
        for linea in stream:
            if output_queue.qsize() < 40:
                output_queue.put(linea.strip()[:500])

    def _publicar_evento(self, session, api, job_id, event_type, payload):
        try:
            self._realizar_solicitud(session, "post", f"{api}/jobs/{job_id}/events", json={"type": event_type, "payload": payload})
        except requests.RequestException:
            pass

    def _informar_fallo(self, session, api, job_id, error_code, message):
        try:
            self._realizar_solicitud(session, "post", f"{api}/jobs/{job_id}/fail", json={"error_code": error_code, "message": message})
        except requests.RequestException:
            self.stderr.write(f"No se pudo informar el fallo del job {job_id}; el lease vencerá en el backend")

    @staticmethod
    def _realizar_solicitud(session, method, url, **kwargs):
        respuesta = session.request(method, url, timeout=30, **kwargs)
        respuesta.raise_for_status()
        return respuesta.json()
