"""Siembra corpus DOCX sintéticos y mide la exportación del borrador."""

from __future__ import annotations

import hashlib
import json
import os
import random
import resource
import sys
import time
from pathlib import Path
from uuid import uuid4


RAIZ_REPOSITORIO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPOSITORIO / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
INICIO_PROCESO = time.perf_counter()

import django

django.setup()
SEGUNDOS_SETUP_DJANGO = time.perf_counter() - INICIO_PROCESO


def sembrar() -> None:
    from django.contrib.auth import get_user_model
    from thesis.models import Chapter, ChapterRevision
    from thesis.servicios.proyectos import crear_proyecto
    from thesis.servicios.consultas_capitulo import CHAPTER_STEPS

    tamanos = [("small", 128 * 1024), ("medium", 1024 * 1024), ("large", 6_000_000)]
    codigos = [(capitulo, codigo) for capitulo, pasos in CHAPTER_STEPS.items() for codigo in pasos]
    usuario = get_user_model().objects.create_user(
        email=f"docx-bench-{uuid4()}@example.invalid",
        password="Synthetic-Only-20261115!",
        display_name="Ensayo sintético DOCX",
    )
    vocabulario = [f"token{i:05d}" for i in range(12_000)]
    proyectos = []

    for nombre, objetivo_caracteres in tamanos:
        proyecto = crear_proyecto(usuario, f"Ensayo DOCX {nombre}", f"Contenido sintético {nombre}")
        asignacion = objetivo_caracteres // len(codigos)
        resto = objetivo_caracteres % len(codigos)
        capitulos: dict[int, Chapter] = {}
        revisiones_por_capitulo: dict[int, int] = {}
        rng = random.Random(4100 + objetivo_caracteres)
        total_caracteres = 0
        total_lineas = 0

        for indice, (numero_capitulo, codigo) in enumerate(codigos):
            capitulo = capitulos.get(numero_capitulo)
            if capitulo is None:
                capitulo = Chapter.objects.create(project=proyecto, number=numero_capitulo)
                capitulos[numero_capitulo] = capitulo

            caracteres_revision = asignacion + (1 if indice < resto else 0)
            prefijo = f"ENSAYO_SINTETICO_STEP_{codigo}"
            lineas = [prefijo]
            restantes = max(0, caracteres_revision - len(prefijo))
            while restantes > 0:
                limite = min(1800, restantes)
                partes = []
                longitud_linea = 0
                while longitud_linea < limite:
                    token = rng.choice(vocabulario)
                    longitud_token = len(token) + (1 if partes else 0)
                    if longitud_linea + longitud_token > limite:
                        break
                    partes.append(token)
                    longitud_linea += longitud_token
                linea = " ".join(partes) if partes else "x" * limite
                lineas.append(linea)
                restantes -= len(linea)

            contenido = "\n".join(lineas)
            if len(contenido) > 200_000:
                raise RuntimeError(f"La revisión sintética {codigo} excede el límite de servicio")
            revisiones_por_capitulo[numero_capitulo] = revisiones_por_capitulo.get(numero_capitulo, 0) + 1
            ChapterRevision.objects.create(
                chapter=capitulo,
                revision_no=revisiones_por_capitulo[numero_capitulo],
                step_code=codigo,
                idempotency_key=uuid4(),
                content_md=contenido,
                content_sha256=hashlib.sha256(contenido.encode()).hexdigest(),
                created_by=usuario,
            )
            total_caracteres += len(contenido)
            total_lineas += len(lineas)

        proyectos.append({
            "scenario": nombre,
            "project_id": str(proyecto.id),
            "target_chars": objetivo_caracteres,
            "actual_chars": total_caracteres,
            "revision_count": len(codigos),
            "source_lines": total_lineas,
        })

    print(json.dumps({
        "django_setup_seconds": round(SEGUNDOS_SETUP_DJANGO, 6),
        "step_count": len(codigos),
        "projects": proyectos,
    }, ensure_ascii=False))


def medir(project_id: str, mode: str) -> None:
    from django.db import connection
    from thesis.catalogo_pasos import CATALOGO_PASOS
    from thesis.models import ChapterRevision, Project, ProjectParticipant
    from thesis.servicios.consultas_capitulo import CHAPTER_STEPS
    from thesis.servicios.exportaciones import exportar_borrador_docx
    from docx import Document

    proyecto = Project.objects.get(pk=project_id)
    usuario = ProjectParticipant.objects.get(project=proyecto, role="OWNER").user
    if mode == "select1_preflight":
        # Añade una consulta explícita antes de exportar; no representa cache frío/caliente.
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    elif mode != "baseline":
        raise ValueError("mode debe ser baseline o select1_preflight")

    cantidad_consultas = 0

    def contar_sql(execute, sql, params, many, contexto):
        nonlocal cantidad_consultas
        cantidad_consultas += 1
        return execute(sql, params, many, contexto)

    cpu_antes = resource.getrusage(resource.RUSAGE_SELF)
    inicio_exportacion = time.perf_counter()
    with connection.execute_wrapper(contar_sql):
        flujo = exportar_borrador_docx(usuario, proyecto.id)
    segundos_exportacion = time.perf_counter() - inicio_exportacion
    cpu_despues = resource.getrusage(resource.RUSAGE_SELF)
    cpu_exportacion = (
        cpu_despues.ru_utime + cpu_despues.ru_stime
        - cpu_antes.ru_utime - cpu_antes.ru_stime
    )
    vista = flujo.getbuffer()
    tamano_docx = vista.nbytes
    sha256_docx = hashlib.sha256(vista).hexdigest()
    del vista
    rss_pico_generacion_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    # La lectura usada para validar ocurre después de capturar latencia/RSS/CPU.
    revisiones = list(
        ChapterRevision.objects.filter(chapter__project=proyecto)
        .select_related("chapter")
        .order_by("chapter__number", "step_code", "-revision_no")
    )
    ultima_por_paso = {}
    for revision in revisiones:
        ultima_por_paso.setdefault(revision.step_code, revision)
    caracteres_entrada = sum(len(revision.content_md) for revision in ultima_por_paso.values())

    # La comparación de secuencia completa ocurre después de capturar métricas.
    parrafos_esperados = [
        proyecto.title or proyecto.name,
        "Borrador de trabajo generado a partir de las revisiones guardadas.",
        "Revise las fuentes, citas, contenido y formato exigido por su institución antes de presentar este documento.",
    ]
    for numero_capitulo, codigos in CHAPTER_STEPS.items():
        presentes = [codigo for codigo in codigos if codigo in ultima_por_paso]
        if not presentes:
            continue
        parrafos_esperados.append(f"Capítulo {numero_capitulo}")
        for codigo in presentes:
            parrafos_esperados.append(f"{codigo}. {CATALOGO_PASOS[codigo]['nombre']}")
            lineas = [linea.strip() for linea in ultima_por_paso[codigo].content_md.splitlines() if linea.strip()]
            if any(linea.startswith(("# ", "## ", "- ", "* ")) for linea in lineas):
                raise RuntimeError("El corpus sintético no debe introducir sintaxis Markdown especial")
            parrafos_esperados.extend(lineas)

    documento = Document(flujo)
    parrafos_obtenidos = [parrafo.text for parrafo in documento.paragraphs]
    if parrafos_obtenidos != parrafos_esperados:
        indice = next(
            (i for i, (obtenido, esperado) in enumerate(zip(parrafos_obtenidos, parrafos_esperados))
             if obtenido != esperado),
            min(len(parrafos_obtenidos), len(parrafos_esperados)),
        )
        raise RuntimeError(
            f"El DOCX no conservó secuencia completa: índice divergente {indice}; "
            f"obtenidos={len(parrafos_obtenidos)}, esperados={len(parrafos_esperados)}"
        )

    print(json.dumps({
        "mode": mode,
        "project_id": project_id,
        "django_setup_seconds": round(SEGUNDOS_SETUP_DJANGO, 6),
        "input_chars": caracteres_entrada,
        "revision_count": len(ultima_por_paso),
        "source_lines": sum(len(item.content_md.splitlines()) for item in ultima_por_paso.values()),
        "export_seconds": round(segundos_exportacion, 6),
        "export_cpu_seconds": round(cpu_exportacion, 6),
        "query_count": cantidad_consultas,
        "docx_bytes": tamano_docx,
        "docx_sha256": sha256_docx,
        "process_peak_rss_kib_at_generation": rss_pico_generacion_kib,
        "reopened_paragraphs": len(parrafos_obtenidos),
        "content_sequence_sha256": hashlib.sha256("\n".join(parrafos_obtenidos).encode()).hexdigest(),
        "content_sequence_integrity": "ok",
    }, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "seed":
        sembrar()
    elif len(sys.argv) == 4 and sys.argv[1] == "measure":
        medir(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit("Uso: ensayo_exportacion_docx.py seed | measure PROJECT_UUID baseline|select1_preflight")
