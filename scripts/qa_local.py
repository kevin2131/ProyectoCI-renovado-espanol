#!/usr/bin/env python3
"""QA local reproducible, aislada y reanudable para TesisMCP.

El contenedor y el volumen de QA son persistentes. Ninguna ruta de este programa
acepta la DATABASE_URL del usuario ni modifica la base local del producto.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "var" / "qa_runs"
PDF = ROOT / "docs/antecedentes_descargados/LOC2_UNP_Piura_Seguimiento_Control_2021.pdf"
DB_CONTAINER = "tesismcp-qa-pg"
DB_VOLUME = "tesismcp_qa_pgdata"
DB_PORT = 55437
DB_URL = f"postgresql://tesismcp:tesismcp_local@127.0.0.1:{DB_PORT}/tesismcp_qa"
OWNER = "qa.owner@local.test"
ADVISOR = "qa.advisor@local.test"


class QAError(RuntimeError):
    pass


def git_common_root() -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    return Path(result.stdout.strip()).parent


def find_python() -> Path:
    candidates = []
    if os.getenv("TESISMCP_PYTHON"):
        candidates.append(Path(os.environ["TESISMCP_PYTHON"]).expanduser())
    candidates += [ROOT / ".venv/bin/python", git_common_root() / ".venv/bin/python"]
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return path.absolute()
    raise QAError("Falta .venv: define TESISMCP_PYTHON o prepara el entorno virtual del repositorio principal.")


def find_model() -> Path:
    candidates = []
    if os.getenv("TESISMCP_FASTEMBED_MODEL_PATH"):
        candidates.append(Path(os.environ["TESISMCP_FASTEMBED_MODEL_PATH"]).expanduser())
    candidates += [ROOT / "var/models/fastembed/pinned", git_common_root() / "var/models/fastembed/pinned"]
    for path in candidates:
        if path.is_dir():
            return path.absolute()
    raise QAError("Falta el modelo FastEmbed local; prepara var/models/fastembed/pinned antes de la prueba.")


def find_container_runtime() -> str:
    configured = os.getenv("TESISMCP_QA_CONTAINER_RUNTIME", "").strip()
    candidates = [configured] if configured else ["podman", "docker"]
    for runtime in candidates:
        if not shutil.which(runtime):
            continue
        try:
            result = subprocess.run([runtime, "info", "--format", "{{.ServerVersion}}"],
                                    capture_output=True, timeout=12)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return runtime
    raise QAError("No hay un runtime de contenedores operativo; revisa Podman/Docker o TESISMCP_QA_CONTAINER_RUNTIME.")


def command(args: list[str], *, env=None, timeout=60, log: Path | None = None, quiet=False) -> subprocess.CompletedProcess:
    started = time.monotonic()
    try:
        result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise QAError(f"Tiempo agotado en {args[0]} ({timeout}s)") from exc
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-600:]
        raise QAError(f"Falló {Path(args[0]).name} (exit {result.returncode}): {detail}")
    if not quiet:
        print(f"OK {Path(args[0]).name} ({time.monotonic() - started:.1f}s)", flush=True)
    return result


def check_dependencies(python: Path, *, full: bool) -> None:
    command([str(python), "-c", "import django, pytest, psycopg, fastembed, requests, mcp"], timeout=35)
    command([str(python), "-m", "pytest", "--version"], timeout=15)
    binaries = ["git", "pdfinfo", "pdftotext", "tesseract", "ocrmypdf"]
    if full:
        binaries += ["node", "pnpm", "google-chrome"]
    missing = [name for name in binaries if not shutil.which(name)]
    if missing:
        raise QAError("Faltan ejecutables: " + ", ".join(missing))
    languages = command(["tesseract", "--list-langs"], timeout=15, quiet=True)
    if "eng" not in languages.stdout.splitlines():
        raise QAError("Tesseract necesita el idioma eng para la página escaneada de la muestra.")
    if full and not (ROOT / "TesisMCP/node_modules/@playwright/test").exists():
        raise QAError("Faltan paquetes frontend; instala las dependencias de TesisMCP antes de full.")


def check_model(python: Path, model: Path) -> None:
    command([
        str(python), "scripts/preparar_modelo_embeddings.py", "--verify-only",
        "--output-dir", str(model),
    ], timeout=60)


def runtime_env(python: Path, model: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "DJANGO_DEBUG": "1", "DATABASE_URL": DB_URL,
        "TESISMCP_FASTEMBED_MODEL_PATH": str(model), "TESISMCP_OCR_LANGUAGES": "eng",
        "TESISMCP_STORAGE_BACKEND": "django.core.files.storage.FileSystemStorage",
        "PYTHONPATH": f"{ROOT / 'backend'}:{ROOT}",
        "TESISMCP_PYTHON": str(python),
    })
    return env


def preflight(*, full=False) -> tuple[Path, Path, str]:
    if not PDF.is_file():
        raise QAError(f"No existe el PDF real de muestra: {PDF}")
    python = find_python()
    os.environ["PATH"] = f"{python.parent}{os.pathsep}{os.environ.get('PATH', '')}"
    print(f"Python: {python}", flush=True)
    check_dependencies(python, full=full)
    model = find_model()
    check_model(python, model)
    runtime = find_container_runtime()
    info = command(["pdfinfo", str(PDF)], quiet=True).stdout
    match = re.search(r"^Pages:\s*(\d+)$", info, re.M)
    if not match or int(match.group(1)) != 61:
        raise QAError("La muestra no tiene las 61 páginas físicas esperadas.")
    print(f"Preflight aprobado; contenedores={runtime}; PDF SHA-256 {hashlib.sha256(PDF.read_bytes()).hexdigest()}", flush=True)
    return python, model, runtime


def ensure_database(runtime: str, python: Path, env: dict[str, str], run_dir: Path) -> None:
    exists = subprocess.run([runtime, "inspect", DB_CONTAINER], capture_output=True).returncode == 0
    if exists:
        running = subprocess.run([runtime, "inspect", "-f", "{{.State.Running}}", DB_CONTAINER],
                                 capture_output=True, text=True, check=True).stdout.strip() == "true"
        if not running:
            command([runtime, "start", DB_CONTAINER], timeout=40)
    else:
        image = "pgvector/pgvector:pg16"
        if subprocess.run([runtime, "image", "inspect", image], capture_output=True).returncode:
            raise QAError(f"No está la imagen local {image}; descárgala explícitamente antes de continuar.")
        command([runtime, "run", "-d", "--name", DB_CONTAINER,
                 "-p", f"127.0.0.1:{DB_PORT}:5432",
                 "-v", f"{DB_VOLUME}:/var/lib/postgresql/data",
                 "-e", "POSTGRES_DB=tesismcp_qa", "-e", "POSTGRES_USER=tesismcp",
                 "-e", "POSTGRES_PASSWORD=tesismcp_local", image], timeout=40)
    for _ in range(40):
        ready = subprocess.run([runtime, "exec", DB_CONTAINER, "pg_isready", "-U", "tesismcp", "-d", "tesismcp_qa"],
                               capture_output=True)
        if ready.returncode == 0:
            break
        time.sleep(1)
    else:
        raise QAError("PostgreSQL QA no quedó listo; revisa el contenedor tesismcp-qa-pg.")
    check = subprocess.run([str(python), "backend/manage.py", "migrate", "--check", "--database", "default"],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    if check.returncode:
        command([str(python), "backend/manage.py", "migrate", "--noinput", "--database", "default"],
                env=env, timeout=300, log=run_dir / "migrations.log")
    command([str(python), "backend/manage.py", "migrate", "--check", "--database", "default"], env=env)


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def code_fingerprint() -> str:
    digest = hashlib.sha256()
    for args in (["git", "rev-parse", "HEAD"], ["git", "diff", "HEAD", "--binary"]):
        result = subprocess.run(args, cwd=ROOT, capture_output=True, check=True)
        digest.update(result.stdout)
    for name in ("scripts/qa_local.py", "scripts/qa_browser.mjs", "scripts/verificar_proyecto.py"):
        digest.update((ROOT / name).read_bytes())
    return digest.hexdigest()


def create_run(mode: str) -> tuple[Path, dict]:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    path = RUNS / run_id / "state.json"
    state = {"run_id": run_id, "mode": mode, "created_at": datetime.now(timezone.utc).isoformat(),
             "source_sha256": hashlib.sha256(PDF.read_bytes()).hexdigest(),
             "code_sha256": code_fingerprint(), "stages": {}, "data": {}}
    save_state(path, state)
    save_state(RUNS / "latest.json", {"state_path": str(path)})
    return path, state


def load_run(name: str | None) -> tuple[Path, dict]:
    pointer = RUNS / "latest.json"
    if name:
        path = RUNS / name / "state.json"
    elif pointer.is_file():
        path = Path(json.loads(pointer.read_text())["state_path"])
    else:
        raise QAError("No hay una ejecución guardada para reanudar.")
    if not path.is_file() or not path.resolve().is_relative_to(RUNS.resolve()):
        raise QAError("El identificador de ejecución no corresponde a var/qa_runs.")
    state = json.loads(path.read_text())
    if state["source_sha256"] != hashlib.sha256(PDF.read_bytes()).hexdigest():
        raise QAError("El PDF cambió desde el checkpoint; inicia una ejecución nueva.")
    if state["code_sha256"] != code_fingerprint():
        raise QAError("El código cambió desde el checkpoint; inicia una ejecución nueva.")
    return path, state


def stage(path: Path, state: dict, name: str, action, *, validate=None, always=False):
    if not always and state["stages"].get(name, {}).get("status") == "passed":
        if validate is not None:
            validate()
        print(f"REUSADO {name}", flush=True)
        return
    state["stages"][name] = {"status": "running", "started_at": datetime.now(timezone.utc).isoformat()}
    save_state(path, state)
    started = time.monotonic()
    try:
        action()
    except Exception as exc:
        state["stages"][name].update(status="failed", error=str(exc)[-500:], seconds=round(time.monotonic()-started, 2))
        save_state(path, state)
        raise
    state["stages"][name].update(status="passed", exit_code=0, seconds=round(time.monotonic()-started, 2))
    save_state(path, state)
    print(f"PASÓ {name} ({state['stages'][name]['seconds']}s)", flush=True)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_http(url: str, process: subprocess.Popen, timeout=45) -> None:
    import requests
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if process.poll() is not None:
            raise QAError(f"El servidor terminó con exit {process.returncode}; revisa su log.")
        try:
            response = requests.get(url, timeout=2)
            if response.status_code < 500:
                return
        except requests.RequestException:
            pass
        time.sleep(0.4)
    raise QAError(f"No respondió {url} dentro del tiempo permitido.")


def seed_accounts(python: Path, env: dict[str, str]) -> str:
    password = secrets.token_urlsafe(24)
    account_env = {**env, "TESISMCP_QA_PASSWORD": password}
    code = (
        "import os; from django.contrib.auth import get_user_model; "
        "U=get_user_model(); p=os.environ['TESISMCP_QA_PASSWORD']; "
        "[(lambda u: (u.set_password(p), u.save()))(U.objects.get_or_create(email=e, "
        "defaults={'display_name':e.split('@')[0]})[0]) "
        "for e in ('qa.owner@local.test','qa.advisor@local.test')]"
    )
    command([str(python), "backend/manage.py", "shell", "-c", code], env=account_env, timeout=30, quiet=True)
    return password


def api_request(session, csrf: str, base: str, method: str, path: str, *, expected=(200,), **kwargs):
    headers = kwargs.pop("headers", {})
    if method not in ("GET", "HEAD"):
        headers["X-CSRFToken"] = csrf
    response = session.request(method, base + path, headers=headers, timeout=90, **kwargs)
    if response.status_code not in expected:
        raise QAError(f"{method} {path}: HTTP {response.status_code}: {response.text[:300]}")
    return response.json()


def login(base: str, email: str, password: str):
    import requests
    session = requests.Session()
    session.trust_env = False
    response = session.get(base + "/auth/session/", timeout=15)
    response.raise_for_status()
    csrf = response.json()["csrf_token"]
    response = session.post(base + "/auth/login/", json={"email": email, "password": password},
                            headers={"X-CSRFToken": csrf}, timeout=15)
    response.raise_for_status()
    return session, response.json()["csrf_token"]


def run_job(python: Path, env: dict[str, str], session, csrf: str, base: str,
            state_path: Path, state: dict, key: str, queued: dict) -> dict:
    jid = state["data"].get(key)
    if not jid:
        jid = queued["job_id"] if "job_id" in queued else queued["job"]["job_id"]
        state["data"][key] = jid
        save_state(state_path, state)
    project = state["data"]["project_id"]
    path = f"/projects/{project}/jobs/{jid}"
    info = api_request(session, csrf, base, "GET", path)
    # Un apagado durante el worker puede dejar un lease RUNNING hasta que venza.
    if info["status"] == "RUNNING":
        limit = time.monotonic() + 140
        while info["status"] == "RUNNING" and time.monotonic() < limit:
            time.sleep(5)
            info = api_request(session, csrf, base, "GET", path)
    if info["status"] in ("QUEUED", "RUNNING"):
        command([str(python), "backend/manage.py", "run_document_worker", "--once", "--job-id", jid,
                 "--lease-seconds", "120"], env=env, timeout=650,
                log=state_path.parent / f"{key}.log")
        info = api_request(session, csrf, base, "GET", path)
    if info["status"] != "SUCCEEDED":
        raise QAError(f"Job {jid} quedó en {info['status']}: {info.get('error_code')}")
    return info


def real_pdf_flow(path: Path, state: dict, python: Path, env: dict[str, str], base: str, password: str) -> None:
    owner, csrf = login(base, OWNER, password)
    data = state["data"]
    if not data.get("project_id"):
        project = api_request(owner, csrf, base, "POST", "/projects", json={
            "name": f"QA PDF real {state['run_id']}", "title": "Prueba local de trazabilidad documental",
        })
        data["project_id"] = project["project_id"]
        save_state(path, state)
    project_id = data["project_id"]
    api_request(owner, csrf, base, "POST", f"/projects/{project_id}/advisor", json={"email": ADVISOR})
    if not data.get("source_id"):
        with PDF.open("rb") as stream:
            result = api_request(owner, csrf, base, "POST", f"/projects/{project_id}/sources/upload",
                                 expected=(200, 202), data={"label": "QA: tesis UNP Piura 2021",
                                                            "pdf_text_mode": "READING_ORDER"},
                                 files={"file": (PDF.name, stream, "application/pdf")})
        data["source_id"] = result["source_id"]
        data["extract_job_id"] = result.get("job", {}).get("job_id")
        save_state(path, state)
    source_id = data["source_id"]
    if data.get("extract_job_id"):
        run_job(python, env, owner, csrf, base, path, state, "extract_job_id",
                {"job_id": data["extract_job_id"]})
    sources = api_request(owner, csrf, base, "GET", f"/projects/{project_id}/sources")
    source = next((row for row in sources if row["source_id"] == source_id), None)
    if not source or source["physical_page_count"] != 61:
        raise QAError("La extracción no conservó las 61 páginas físicas del PDF.")
    original = owner.get(base + f"/projects/{project_id}/sources/{source_id}/file", timeout=30)
    original.raise_for_status()
    if hashlib.sha256(original.content).hexdigest() != state["source_sha256"]:
        raise QAError("El PDF descargado no coincide con el original SHA-256.")
    if source["verification_status"] == "OCR_REQUIRED":
        queued = {"job_id": data["ocr_job_id"]} if data.get("ocr_job_id") else api_request(
            owner, csrf, base, "POST", f"/projects/{project_id}/sources/{source_id}/ocr",
            expected=(202,), json={"pages": [7]},
        )
        run_job(python, env, owner, csrf, base, path, state, "ocr_job_id", queued)
        sources = api_request(owner, csrf, base, "GET", f"/projects/{project_id}/sources")
        source = next(row for row in sources if row["source_id"] == source_id)
    if source["verification_status"] != "TEXT_CHECKED":
        raise QAError(f"La fuente quedó en {source['verification_status']} tras OCR.")
    excerpts = api_request(owner, csrf, base, "GET",
                           f"/projects/{project_id}/sources/{source_id}/excerpts?page_no=1&limit=5")
    if not excerpts["excerpts"] or "UNIVERSIDAD NACIONAL DE PIURA" not in excerpts["excerpts"][0]["text"]:
        raise QAError("La portada física no aparece en los extractos.")
    if not data.get("index_job_id"):
        queued = api_request(owner, csrf, base, "POST", f"/projects/{project_id}/sources/{source_id}/index",
                             expected=(202,))
    else:
        queued = {"job_id": data["index_job_id"]}
    run_job(python, env, owner, csrf, base, path, state, "index_job_id", queued)
    search = api_request(owner, csrf, base, "POST", f"/projects/{project_id}/passages/search", json={
        "query": "seguimiento y control académico de estudiantes de Castilla Piura", "limit": 5,
        "source_ids": [source_id],
    })
    if not search.get("results"):
        raise QAError("La búsqueda semántica no recuperó candidatos del PDF real.")
    queued = {"job_id": data["bibliography_job_id"]} if data.get("bibliography_job_id") else api_request(
        owner, csrf, base, "POST", f"/projects/{project_id}/sources/{source_id}/bibliography", expected=(202,),
    )
    run_job(python, env, owner, csrf, base, path, state, "bibliography_job_id", queued)
    bibliography = api_request(owner, csrf, base, "GET", f"/projects/{project_id}/sources/{source_id}/bibliography")
    if bibliography.get("verification_level") != "MACHINE_EXTRACTED_UNVERIFIED":
        raise QAError("El análisis bibliográfico debe conservar la etiqueta no verificada.")
    data["bibliography_candidates"] = bibliography["reference_count"]
    data["source_status"] = source["verification_status"]
    save_state(path, state)


def validate_real_pdf(state: dict, base: str, password: str) -> None:
    data = state["data"]
    owner, csrf = login(base, OWNER, password)
    project_id, source_id = data["project_id"], data["source_id"]
    sources = api_request(owner, csrf, base, "GET", f"/projects/{project_id}/sources")
    source = next((row for row in sources if row["source_id"] == source_id), None)
    if not source or source["verification_status"] != "TEXT_CHECKED" or source["physical_page_count"] != 61:
        raise QAError("El checkpoint documental ya no coincide con la base QA.")
    original = owner.get(base + f"/projects/{project_id}/sources/{source_id}/file", timeout=30)
    original.raise_for_status()
    if hashlib.sha256(original.content).hexdigest() != state["source_sha256"]:
        raise QAError("El archivo de la base QA cambió desde el checkpoint.")
    bibliography = api_request(owner, csrf, base, "GET", f"/projects/{project_id}/sources/{source_id}/bibliography")
    if bibliography.get("verification_level") != "MACHINE_EXTRACTED_UNVERIFIED":
        raise QAError("El análisis bibliográfico del checkpoint ya no está disponible.")


def validate_saved_evidence(path: Path, kind: str) -> None:
    if kind == "browser":
        expected = ("owner-fuentes.png", "owner-editor.png", "owner-asesor.png",
                    "owner-artefactos.png", "advisor-asesor.png", "advisor-revision.png")
        if any(not (path.parent / "screenshots" / name).is_file() for name in expected):
            raise QAError("Faltan capturas del checkpoint de navegador.")
    elif kind == "gate":
        log = path.parent / "gate.log"
        if not log.is_file() or "[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]" not in log.read_text():
            raise QAError("Falta el veredicto aprobado del checkpoint de la puerta.")


def run_browser(path: Path, state: dict, env: dict[str, str], api_port: int, password: str) -> None:
    node_modules = ROOT / "TesisMCP/node_modules"
    vite = node_modules / ".bin/vite"
    if not vite.exists():
        raise QAError("Vite no está instalado en TesisMCP/node_modules.")
    port = free_port()
    log_path = path.parent / "vite.log"
    with log_path.open("w", encoding="utf-8") as log:
        vite_env = {**env, "PORT": str(port), "FIGMA_DEV_SERVER_HOST": "127.0.0.1",
                    "TESISMCP_API_TARGET": f"http://127.0.0.1:{api_port}"}
        proc = subprocess.Popen([str(vite), "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
                                cwd=ROOT / "TesisMCP", env=vite_env, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_http(f"http://127.0.0.1:{port}/", proc)
            browser_env = {**vite_env, "TESISMCP_QA_BROWSER_URL": f"http://127.0.0.1:{port}",
                           "TESISMCP_QA_PROJECT_ID": state["data"]["project_id"],
                           "TESISMCP_QA_PASSWORD": password,
                           "TESISMCP_QA_SCREENSHOTS": str(path.parent / "screenshots"),
                           "TESISMCP_QA_PACKAGE_JSON": str(ROOT / "TesisMCP/package.json")}
            command(["node", "scripts/qa_browser.mjs"], env=browser_env, timeout=150,
                    log=path.parent / "browser.log")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()


def run_gate(path: Path, python: Path, env: dict[str, str]) -> None:
    test_db = f"test_tesismcp_qa_{uuid.uuid4().hex}"
    gate_env = {**env, "TESISMCP_QA_PYTEST_DB": test_db, "PYTHONUNBUFFERED": "1"}
    (path.parent / "pytest_database.txt").write_text(test_db + "\n", encoding="utf-8")
    command([str(python), "scripts/verificar_proyecto.py"], env=gate_env, timeout=2100,
            log=path.parent / "gate.log")
    if "[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]" not in (path.parent / "gate.log").read_text():
        raise QAError("La puerta terminó sin el veredicto esperado; revisa gate.log.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "smoke", "full", "resume"))
    parser.add_argument("run_id", nargs="?", help="En full: smoke previo; en resume: ejecución a continuar")
    args = parser.parse_args()
    if args.mode not in ("resume", "full") and args.run_id:
        parser.error("run_id solo se admite con full o resume")
    if args.mode == "preflight":
        preflight(full=False)
        return 0
    if args.mode == "resume":
        path, state = load_run(args.run_id)
        mode = state["mode"]
    elif args.mode == "full" and args.run_id:
        path, state = load_run(args.run_id)
        if state["mode"] not in ("smoke", "full"):
            raise QAError("Solo se puede ampliar a full una ejecución smoke o full.")
        state["mode"] = "full"
        save_state(path, state)
        mode = "full"
    else:
        path, state = create_run(args.mode)
        mode = args.mode
    print(f"Ejecución {state['run_id']} · {mode} · {path}", flush=True)
    started = time.monotonic()
    python, model, runtime = preflight(full=(mode == "full"))
    state["stages"]["preflight"] = {"status": "passed", "exit_code": 0,
                                     "seconds": round(time.monotonic() - started, 2)}
    save_state(path, state)
    env = runtime_env(python, model)
    # También en resume: el contenedor puede haberse detenido durante el apagado.
    stage(path, state, "database", lambda: ensure_database(runtime, python, env, path.parent), always=True)
    password = seed_accounts(python, env)
    api_port = free_port()
    log_path = path.parent / "api.log"
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen([str(python), "backend/manage.py", "runserver",
                                 f"127.0.0.1:{api_port}", "--noreload"],
                                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_http(f"http://127.0.0.1:{api_port}/health/", proc)
            base = f"http://127.0.0.1:{api_port}/api/v1"
            stage(path, state, "real_pdf", lambda: real_pdf_flow(path, state, python, env, base, password),
                  validate=lambda: validate_real_pdf(state, base, password))
            if mode == "full":
                stage(path, state, "browser", lambda: run_browser(path, state, env, api_port, password),
                      validate=lambda: validate_saved_evidence(path, "browser"))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
    if mode == "full":
        stage(path, state, "gate", lambda: run_gate(path, python, env),
              validate=lambda: validate_saved_evidence(path, "gate"))
    print(f"QA {mode} completada; evidencia en {path.parent}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (QAError, OSError, ValueError) as error:
        print(f"QA FALLÓ: {error}", file=sys.stderr)
        raise SystemExit(1)
