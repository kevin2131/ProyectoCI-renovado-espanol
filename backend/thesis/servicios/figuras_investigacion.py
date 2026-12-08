"""Figuras PNG versionadas desde resultados tabulares congelados; nunca ejecuta código."""

import hashlib
import json
import math
import textwrap
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction

from thesis.models import ResearchFigure, ResearchFigureVersion, ResearchTableRecipeVersion
from thesis.servicios.acceso import requerir_proyecto
from thesis.servicios.errores import ErrorDominio
from thesis.servicios.almacenamiento_archivos import (
    abrir_archivo,
    eliminar_archivo,
    guardar_bytes,
    hash_archivo,
)

VERSION_RENDERIZADOR_FIGURAS = "b8.3.1-pillow"
WIDTH, HEIGHT = 1200, 800
MAX_BAR_POINTS, MAX_CONTINUOUS_POINTS = 30, 500
_CHART_TYPES = {"BAR", "HORIZONTAL_BAR", "LINE", "SCATTER", "PIE", "HISTOGRAM", "BOXPLOT"}
_PIE_PALETTE = (
    "#2563eb", "#0f766e", "#d97706", "#7c3aed", "#dc2626",
    "#0284c7", "#4f46e5", "#65a30d", "#db2777", "#475569",
)


def _canonico(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _numero(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        resultado = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not resultado.is_finite():
        return None
    convertido = float(resultado)
    return convertido if math.isfinite(convertido) else None


def _fuente_tipografica(size):
    from PIL import ImageFont
    candidato = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not candidato.is_file():
        raise ErrorDominio("FIGURE_RENDERER_UNAVAILABLE", "Falta DejaVu Sans para el renderer determinista")
    return ImageFont.truetype(str(candidato), size=size)


def _huella_fuente_tipografica():
    ruta_fuente = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not ruta_fuente.is_file():
        raise ErrorDominio("FIGURE_RENDERER_UNAVAILABLE", "Falta DejaVu Sans para el renderer determinista")
    return _sha(ruta_fuente.read_bytes())


def _dibujar_titulo(dibujo, titulo, fuente_titulo, izquierda=115):
    for numero_linea, linea in enumerate(textwrap.wrap(titulo, width=58)[:3]):
        dibujo.text((izquierda, 20 + 34 * numero_linea), linea, fill="#172554", font=fuente_titulo)


def _dibujar_barras_horizontales(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena):
    izquierda, derecha, arriba, abajo = 230, 1120, 130, 670
    _dibujar_titulo(dibujo, spec["title"], fuente_titulo, izquierda=90)
    dibujo.line((izquierda, arriba, izquierda, abajo), fill="#475569", width=3)
    dibujo.line((izquierda, abajo, derecha, abajo), fill="#475569", width=3)
    dibujo.text((izquierda, 710), spec["y_label"], fill="#1f2937", font=fuente_etiqueta)
    dibujo.text((40, 95), spec["x_label"], fill="#1f2937", font=fuente_etiqueta)
    valores = [point[1] for point in values]
    min_x, max_x = min(0.0, min(valores)), max(0.0, max(valores))
    if min_x == max_x:
        max_x = min_x + 1.0
    rango = max_x - min_x
    def px(v):
        return int(izquierda + ((v - min_x) / rango) * (derecha - izquierda))
    for marca in range(5):
        val = min_x + rango * marca / 4
        x = px(val)
        dibujo.line((x, arriba, x, abajo), fill="#e2e8f0", width=1)
        dibujo.text((x - 18, abajo + 12), f"{val:.3g}", fill="#475569", font=fuente_pequena)
    x0 = px(0.0)
    dibujo.line((x0, arriba, x0, abajo), fill="#64748b", width=2)
    n = len(values)
    alto_banda = (abajo - arriba) / max(n, 1)
    alto_barra = max(4, int(alto_banda * 0.62))
    for indice, (_, val_y, etiqueta) in enumerate(values):
        cy = int(arriba + (indice + 0.5) * alto_banda)
        x_val = px(val_y)
        dibujo.rectangle((min(x0, x_val), cy - alto_barra // 2, max(x0, x_val), cy + alto_barra // 2), fill="#2563eb")
        if n <= 20:
            dibujo.text((24, cy - 9), str(etiqueta)[:22], fill="#334155", font=fuente_pequena)
            dibujo.text((min(derecha - 45, max(x0, x_val) + 6), cy - 9), f"{val_y:.3g}", fill="#1e293b", font=fuente_pequena)


def _dibujar_pastel(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena):
    _dibujar_titulo(dibujo, spec["title"], fuente_titulo, izquierda=90)
    total = sum(point[1] for point in values)
    bbox = (100, 165, 580, 645)
    angulo_actual = -90.0
    for idx, (_, val_y, etiqueta) in enumerate(values):
        frac = val_y / total if total > 0 else 0.0
        sweep = frac * 360.0
        color = _PIE_PALETTE[idx % len(_PIE_PALETTE)]
        if sweep > 0.05:
            dibujo.pieslice(bbox, start=angulo_actual, end=angulo_actual + sweep, fill=color, outline="white", width=2)
        angulo_actual += sweep
        if idx < 14:
            ly = 175 + idx * 34
            dibujo.rectangle((640, ly, 662, ly + 22), fill=color)
            dibujo.text((674, ly + 1), f"{str(etiqueta)[:24]} ({frac * 100:.1f}%)", fill="#1e293b", font=fuente_pequena)
    dibujo.text((100, 700), f"{spec['x_label']} · {spec['y_label']}", fill="#475569", font=fuente_etiqueta)


def _dibujar_histograma(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena):
    izquierda, derecha, arriba, abajo = 115, 1120, 130, 670
    _dibujar_titulo(dibujo, spec["title"], fuente_titulo, izquierda=izquierda)
    dibujo.line((izquierda, arriba, izquierda, abajo), fill="#475569", width=3)
    dibujo.line((izquierda, abajo, derecha, abajo), fill="#475569", width=3)
    dibujo.text((izquierda, 710), spec["y_label"], fill="#1f2937", font=fuente_etiqueta)
    dibujo.text((izquierda, 95), "Frecuencia", fill="#1f2937", font=fuente_etiqueta)
    vals = [point[1] for point in values]
    min_v, max_v = min(vals), max(vals)
    if min_v == max_v:
        max_v = min_v + 1.0
    k = max(3, min(12, int(round(math.sqrt(len(vals))))))
    ancho_bin = (max_v - min_v) / k
    conteos = [0] * k
    for v in vals:
        idx = min(k - 1, max(0, int((v - min_v) / ancho_bin)))
        conteos[idx] += 1
    max_c = max(1, max(conteos))
    def py(c):
        return int(abajo - (c / max_c) * (abajo - arriba))
    for marca in range(5):
        c_val = max_c * marca / 4
        y = py(c_val)
        dibujo.line((izquierda, y, derecha, y), fill="#e2e8f0", width=1)
        dibujo.text((18, y - 10), f"{c_val:.0f}", fill="#475569", font=fuente_pequena)
    paso_px = (derecha - izquierda) / k
    for idx, conteo in enumerate(conteos):
        x1 = int(izquierda + idx * paso_px + 2)
        x2 = int(izquierda + (idx + 1) * paso_px - 2)
        y_top = py(conteo)
        dibujo.rectangle((x1, y_top, max(x1 + 2, x2), abajo), fill="#2563eb", outline="#1e40af")
        borde_izq = min_v + idx * ancho_bin
        dibujo.text((x1, abajo + 12), f"{borde_izq:.2g}", fill="#475569", font=fuente_pequena)
    dibujo.text((derecha - 30, abajo + 12), f"{max_v:.2g}", fill="#475569", font=fuente_pequena)


def _percentil(ordenados, p):
    if len(ordenados) == 1:
        return ordenados[0]
    pos = (len(ordenados) - 1) * p
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    if lo == hi:
        return ordenados[lo]
    return ordenados[lo] + (ordenados[hi] - ordenados[lo]) * (pos - lo)


def _dibujar_boxplot(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena):
    izquierda, derecha, arriba, abajo = 115, 1120, 130, 670
    _dibujar_titulo(dibujo, spec["title"], fuente_titulo, izquierda=izquierda)
    dibujo.line((izquierda, arriba, izquierda, abajo), fill="#475569", width=3)
    dibujo.line((izquierda, abajo, derecha, abajo), fill="#475569", width=3)
    dibujo.text((izquierda, 710), spec["x_label"], fill="#1f2937", font=fuente_etiqueta)
    dibujo.text((izquierda, 95), spec["y_label"], fill="#1f2937", font=fuente_etiqueta)
    grupos = {}
    for _, val_y, etiqueta in values:
        clave = str(etiqueta)[:18]
        if clave not in grupos and len(grupos) >= 12:
            continue
        grupos.setdefault(clave, []).append(val_y)
    todos = [v for lista in grupos.values() for v in lista]
    min_y, max_y = min(todos), max(todos)
    if min_y == max_y:
        min_y -= 0.5
        max_y += 0.5
    rango = max_y - min_y
    def py(v):
        return int(abajo - ((v - min_y) / rango) * (abajo - arriba))
    for marca in range(5):
        val = min_y + rango * marca / 4
        y = py(val)
        dibujo.line((izquierda, y, derecha, y), fill="#e2e8f0", width=1)
        dibujo.text((8, y - 10), f"{val:.3g}", fill="#475569", font=fuente_pequena)
    n_grupos = len(grupos)
    ancho_caja = max(20, min(90, int((derecha - izquierda) / max(n_grupos, 1) * 0.48)))
    for idx, (nombre, lista) in enumerate(grupos.items()):
        ordenados = sorted(lista)
        q1, q2, q3 = _percentil(ordenados, 0.25), _percentil(ordenados, 0.5), _percentil(ordenados, 0.75)
        iqr = q3 - q1
        dentro = [v for v in ordenados if q1 - 1.5 * iqr <= v <= q3 + 1.5 * iqr]
        low_w = min(dentro) if dentro else ordenados[0]
        high_w = max(dentro) if dentro else ordenados[-1]
        outliers = [v for v in ordenados if v < low_w or v > high_w]
        cx = int(izquierda + (idx + 0.5) * (derecha - izquierda) / max(n_grupos, 1))
        dibujo.line((cx, py(high_w), cx, py(q3)), fill="#1e3a8a", width=2)
        dibujo.line((cx, py(q1), cx, py(low_w)), fill="#1e3a8a", width=2)
        dibujo.line((cx - ancho_caja // 4, py(high_w), cx + ancho_caja // 4, py(high_w)), fill="#1e3a8a", width=2)
        dibujo.line((cx - ancho_caja // 4, py(low_w), cx + ancho_caja // 4, py(low_w)), fill="#1e3a8a", width=2)
        dibujo.rectangle((cx - ancho_caja // 2, py(q3), cx + ancho_caja // 2, py(q1)), fill="#dbeafe", outline="#1d4ed8", width=2)
        dibujo.line((cx - ancho_caja // 2, py(q2), cx + ancho_caja // 2, py(q2)), fill="#1e3a8a", width=3)
        for ov in outliers:
            oy = py(ov)
            dibujo.ellipse((cx - 4, oy - 4, cx + 4, oy + 4), fill="#dc2626", outline="#991b1b")
        dibujo.text((cx - 35, abajo + 12), nombre, fill="#475569", font=fuente_pequena)


def _representar_png(spec, values, columns):
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise ErrorDominio("FIGURE_RENDERER_UNAVAILABLE", "Pillow no está disponible en el servidor") from exc
    imagen = Image.new("RGB", (WIDTH, HEIGHT), "white")
    dibujo = ImageDraw.Draw(imagen)
    fuente_titulo, fuente_etiqueta, fuente_pequena = _fuente_tipografica(30), _fuente_tipografica(21), _fuente_tipografica(16)
    tipo = spec["chart_type"]
    if tipo in {"HORIZONTAL_BAR", "PIE", "HISTOGRAM", "BOXPLOT"}:
        if tipo == "HORIZONTAL_BAR":
            _dibujar_barras_horizontales(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena)
        elif tipo == "PIE":
            _dibujar_pastel(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena)
        elif tipo == "HISTOGRAM":
            _dibujar_histograma(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena)
        else:
            _dibujar_boxplot(dibujo, spec, values, fuente_titulo, fuente_etiqueta, fuente_pequena)
        salida = tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024)
        imagen.save(salida, format="PNG", optimize=False, compress_level=9)
        salida.seek(0)
        return salida.read()
    izquierda, derecha, arriba, abajo = 115, 1120, 130, 670
    for numero_linea, linea in enumerate(textwrap.wrap(spec["title"], width=58)[:3]):
        dibujo.text((izquierda, 20 + 34 * numero_linea), linea, fill="#172554", font=fuente_titulo)
    dibujo.line((izquierda, arriba, izquierda, abajo), fill="#475569", width=3)
    dibujo.line((izquierda, abajo, derecha, abajo), fill="#475569", width=3)
    dibujo.text((izquierda, 710), spec["x_label"], fill="#1f2937", font=fuente_etiqueta)
    dibujo.text((izquierda, 95), spec["y_label"], fill="#1f2937", font=fuente_etiqueta)
    valores_y = [point[1] for point in values]
    minimo_y, maximo_y = min(0.0, min(valores_y)), max(0.0, max(valores_y))
    if minimo_y == maximo_y:
        maximo_y = minimo_y + 1.0
    rango_y = maximo_y - minimo_y
    def py(y):
        return int(abajo - ((y - minimo_y) / rango_y) * (abajo - arriba))
    for marca in range(5):
        val = minimo_y + rango_y * marca / 4
        y = py(val)
        dibujo.line((izquierda, y, derecha, y), fill="#e2e8f0", width=1)
        dibujo.text((8, y - 10), f"{val:.3g}", fill="#475569", font=fuente_pequena)
    n = len(values)
    linea_base = py(0.0)
    dibujo.line((izquierda, linea_base, derecha, linea_base), fill="#64748b", width=2)
    numeros_x = [point[0] for point in values] if spec["chart_type"] in {"LINE", "SCATTER"} else []
    minimo_x, maximo_x = (min(numeros_x), max(numeros_x)) if numeros_x else (0, max(n - 1, 1))
    if minimo_x == maximo_x:
        maximo_x = minimo_x + 1
    if numeros_x:
        for marca in range(5):
            valor = minimo_x + (maximo_x - minimo_x) * marca / 4
            px = int(izquierda + marca * (derecha - izquierda) / 4)
            dibujo.line((px, arriba, px, abajo), fill="#f1f5f9", width=1)
            dibujo.text((px - 24, abajo + 12), f"{valor:.3g}", fill="#475569", font=fuente_pequena)
    coordenadas = []
    for indice, (valor_x, valor_y, etiqueta) in enumerate(values):
        if numeros_x:
            px = int(izquierda + ((valor_x - minimo_x) / (maximo_x - minimo_x)) * (derecha - izquierda))
        else:
            px = int(izquierda + (indice + 0.5) * (derecha - izquierda) / max(n, 1))
        coordenadas.append((px, py(valor_y)))
        if spec["chart_type"] == "BAR":
            ancho_barra = max(2, int((derecha-izquierda) / max(n, 1) * 0.64))
            dibujo.rectangle((px-ancho_barra//2, min(py(valor_y), linea_base), px+ancho_barra//2,
                            max(py(valor_y), linea_base)), fill="#2563eb")
        elif spec["chart_type"] == "SCATTER":
            dibujo.ellipse((px-6, py(valor_y)-6, px+6, py(valor_y)+6), fill="#2563eb")
        if n <= 20 and not numeros_x:
            texto_etiqueta = str(etiqueta)[:18]
            dibujo.text((px-35, abajo+12), texto_etiqueta, fill="#475569", font=fuente_pequena)
    if spec["chart_type"] == "LINE" and len(coordenadas) > 1:
        dibujo.line(coordenadas, fill="#2563eb", width=4)
        for px, py_ in coordenadas:
            dibujo.ellipse((px-5, py_-5, px+5, py_+5), fill="#1d4ed8")
    salida = tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024)
    imagen.save(salida, format="PNG", optimize=False, compress_level=9)
    salida.seek(0)
    return salida.read()


def _comprobar_resultado(version):
    encoded = _canonico(version.result_json)
    if _sha(encoded) != version.result_sha256:
        raise ErrorDominio("OUTPUT_INVALID", "El hash del resultado tabular no coincide")
    resultado = version.result_json
    columnas, filas = resultado.get("columns"), resultado.get("rows")
    if (not isinstance(columnas, list) or not columnas or not isinstance(filas, list) or not filas
            or any(not isinstance(fila, dict) or set(fila) != set(columnas) for fila in filas)):
        raise ErrorDominio("OUTPUT_INVALID", "La tabla versionada tiene una estructura inválida")
    if resultado.get("input", {}).get("sha256") != version.expected_input_sha256:
        raise ErrorDominio("OUTPUT_INVALID", "La procedencia de la tabla no coincide con su versión")
    return columnas, filas


def _normalizar_spec(spec, version, *, accept_truncated_input):
    columnas, filas = _comprobar_resultado(version)
    requerido = {"chart_type", "x_column", "y_column", "title", "x_label", "y_label", "alt_text"}
    if not isinstance(spec, dict) or set(spec) != requerido:
        raise ErrorDominio("VALIDATION_ERROR", "La figura requiere chart_type, x_column, y_column, title, x_label, y_label y alt_text")
    tipo = spec["chart_type"]
    if (not isinstance(tipo, str) or tipo not in _CHART_TYPES
            or not isinstance(spec["x_column"], str) or not isinstance(spec["y_column"], str)
            or spec["x_column"] not in columnas or spec["y_column"] not in columnas):
        raise ErrorDominio("VALIDATION_ERROR", "Tipo de gráfico o columnas no válidos")
    for clave, maximum in (("title", 180), ("x_label", 100), ("y_label", 100), ("alt_text", 500)):
        valor = spec[clave]
        if not isinstance(valor, str) or not valor.strip() or len(valor.strip()) > maximum:
            raise ErrorDominio("VALIDATION_ERROR", f"{clave} es obligatorio y tiene un límite de {maximum} caracteres")
    if type(accept_truncated_input) is not bool:
        raise ErrorDominio("VALIDATION_ERROR", "accept_truncated_input debe ser booleano")
    if version.result_json.get("truncated") and not accept_truncated_input:
        raise ErrorDominio("TRUNCATED_INPUT_CONFIRMATION_REQUIRED", "La tabla está truncada; confirma explícitamente que la figura use esas filas")
    max_points = MAX_BAR_POINTS if tipo in {"BAR", "HORIZONTAL_BAR", "PIE"} else MAX_CONTINUOUS_POINTS
    if len(filas) > max_points:
        raise ErrorDominio("FIGURE_TOO_MANY_POINTS", f"{tipo} admite como máximo {max_points} filas; reduce la tabla mediante su receta")
    points = []
    for indice, fila in enumerate(filas):
        coordenada_y = _numero(fila.get(spec["y_column"]))
        if coordenada_y is None:
            raise ErrorDominio("VALIDATION_ERROR", "La columna y debe contener solo números finitos y no vacíos")
        if tipo == "PIE" and coordenada_y < 0:
            raise ErrorDominio("VALIDATION_ERROR", "PIE requiere valores numéricos no negativos con suma mayor a cero")
        coordenada_x = fila.get(spec["x_column"])
        if coordenada_x is None or (isinstance(coordenada_x, str) and not coordenada_x.strip()):
            raise ErrorDominio("VALIDATION_ERROR", "La columna x no puede contener valores vacíos")
        if tipo in {"BAR", "HORIZONTAL_BAR", "PIE", "HISTOGRAM", "BOXPLOT"}:
            points.append((indice, coordenada_y, coordenada_x))
        else:
            x_number = _numero(coordenada_x)
            if x_number is None:
                raise ErrorDominio("VALIDATION_ERROR", "LINE y SCATTER requieren una columna x numérica en este renderer")
            points.append((x_number, coordenada_y, coordenada_x))
    if tipo == "PIE" and sum(point[1] for point in points) <= 0:
        raise ErrorDominio("VALIDATION_ERROR", "PIE requiere valores numéricos no negativos con suma mayor a cero")
    if tipo in {"LINE", "SCATTER"}:
        points.sort(key=lambda point: point[0])
    limpio = {key: spec[key].strip() if isinstance(spec[key], str) else spec[key] for key in sorted(spec)}
    return limpio, points, {"alt_text": limpio["alt_text"], "description": limpio["title"],
                           "x_label": limpio["x_label"], "y_label": limpio["y_label"],
                           "source_truncated": bool(version.result_json.get("truncated")),
                           "source_row_count": len(filas), "accessibility_reviewed": False}


def _datos_version(version):
    return {"id": str(version.id), "figure_id": str(version.figure_id), "version_no": version.version_no,
            "source_result_sha256": version.source_result_sha256, "spec": version.spec_json,
            "spec_sha256": version.spec_sha256, "output_sha256": version.output_sha256,
            "size_bytes": version.size_bytes, "mime_type": version.mime_type,
            "width": version.width, "height": version.height, "renderer_version": version.renderer_version,
            "accessibility": version.accessibility_json, "created_by_id": version.created_by_id,
            "created_at": version.created_at.isoformat()}


def crear_figura(actor, project_id, dataset_id, recipe_id, table_version_no, name, spec,
                  idempotency_key, expected_version=None, accept_truncated_input=False):
    proyecto = requerir_proyecto(actor, project_id, owner_only=True)
    try:
        clave = UUID(str(idempotency_key))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ErrorDominio("VALIDATION_ERROR", "idempotency_key debe ser UUID") from exc
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
        raise ErrorDominio("VALIDATION_ERROR", "name debe contener entre 1 y 160 caracteres")
    fuente = ResearchTableRecipeVersion.objects.filter(
        recipe_id=recipe_id, recipe__dataset_version__dataset__project=proyecto,
        recipe__dataset_version__dataset_id=dataset_id, version_no=table_version_no,
    ).select_related("recipe").first()
    if fuente is None:
        raise ErrorDominio("NOT_FOUND", "Versión de tabla no encontrada")
    especificacion_limpia, points, accessibility = _normalizar_spec(
        spec, fuente, accept_truncated_input=accept_truncated_input,
    )
    hash_especificacion = _sha(_canonico(especificacion_limpia))
    try:
        from PIL import __version__ as pillow_version
    except ImportError as exc:
        raise ErrorDominio("FIGURE_RENDERER_UNAVAILABLE", "Pillow no está disponible en el servidor") from exc
    version_renderizador = f"{VERSION_RENDERIZADOR_FIGURAS}-{pillow_version}-dejavu-{_huella_fuente_tipografica()[:16]}"
    salida = _representar_png(especificacion_limpia, points, fuente.result_json["columns"])
    hash_salida = _sha(salida)
    identity = ResearchFigure.objects.filter(table_version=fuente, name=name.strip()).first()
    if identity is None and expected_version is not None:
        raise ErrorDominio("VERSION_CONFLICT", "expected_version no aplica al crear una figura")
    if identity is not None and expected_version is None:
        raise ErrorDominio("VALIDATION_ERROR", "expected_version es obligatorio al versionar una figura existente")
    creado_storage = False
    clave_storage = None
    try:
        with transaction.atomic():
            figure = (ResearchFigure.objects.create(table_version=fuente, name=name.strip(), created_by=actor)
                      if identity is None else ResearchFigure.objects.select_for_update().get(pk=identity.pk))
            anterior = figure.versions.filter(idempotency_key=clave).first()
            if anterior:
                if anterior.spec_sha256 != hash_especificacion or anterior.source_result_sha256 != fuente.result_sha256:
                    raise ErrorDominio("VERSION_CONFLICT", "La clave idempotente ya se usó con otra figura")
                return {"figure": _figura_datos(figure), "version": _datos_version(anterior),
                        "created": False, "idempotent": True}
            ultimo = figure.versions.order_by("-version_no").first()
            numero_actual = ultimo.version_no if ultimo else 0
            if numero_actual != (expected_version or 0):
                raise ErrorDominio("VERSION_CONFLICT", "La figura cambió; vuelve a consultar su versión vigente")
            clave_storage = f"figures/{proyecto.id}/{figure.id}/v{numero_actual + 1}-{hash_salida}.png"
            if default_storage.exists(clave_storage):
                hash_guardado, tamano_guardado = hash_archivo(clave_storage)
                if hash_guardado != hash_salida or tamano_guardado != len(salida):
                    raise ErrorDominio("OUTPUT_INVALID", "Ya existe una salida distinta en la ruta versionada")
            else:
                clave_storage = guardar_bytes(clave_storage, salida)
                creado_storage = True
            version_local = ResearchFigureVersion.objects.create(
                figure=figure, version_no=numero_actual + 1, idempotency_key=clave,
                source_result_sha256=fuente.result_sha256, spec_json=especificacion_limpia, spec_sha256=hash_especificacion,
                storage_key=clave_storage, output_sha256=hash_salida, size_bytes=len(salida),
                width=WIDTH, height=HEIGHT, renderer_version=version_renderizador,
                accessibility_json=accessibility, created_by=actor,
            )
    except IntegrityError as exc:
        if clave_storage and creado_storage:
            eliminar_archivo(clave_storage)
        raise ErrorDominio("VERSION_CONFLICT", "La figura ya existe o tuvo un cambio concurrente") from exc
    except Exception:
        if clave_storage and creado_storage:
            eliminar_archivo(clave_storage)
        raise
    return {"figure": _figura_datos(figure), "version": _datos_version(version_local),
            "created": True, "idempotent": False}


def _figura_datos(figure):
    versiones_prefetched = getattr(figure, "_prefetched_objects_cache", {}).get("versions")
    if versiones_prefetched is None:
        ultimo = figure.versions.order_by("-version_no").first()
    else:
        ultimo = max(versiones_prefetched, key=lambda version: version.version_no, default=None)
    return {"id": str(figure.id), "table_version_id": str(figure.table_version_id), "name": figure.name,
            "latest_version": ultimo.version_no if ultimo else None, "created_by_id": figure.created_by_id,
            "created_at": figure.created_at.isoformat()}


def _alcance_figura(actor, project_id, dataset_id, figure_id):
    proyecto = requerir_proyecto(actor, project_id)
    figure = ResearchFigure.objects.filter(
        pk=figure_id, table_version__recipe__dataset_version__dataset__project=proyecto,
        table_version__recipe__dataset_version__dataset_id=dataset_id,
    ).select_related("table_version").first()
    if figure is None:
        raise ErrorDominio("NOT_FOUND", "Figura no encontrada")
    return figure


def listar_figuras(actor, project_id, dataset_id, recipe_id, table_version_no):
    proyecto = requerir_proyecto(actor, project_id)
    filas = ResearchFigure.objects.filter(
        table_version__recipe_id=recipe_id, table_version__recipe__dataset_version__dataset__project=proyecto,
        table_version__recipe__dataset_version__dataset_id=dataset_id,
        table_version__version_no=table_version_no,
    ).prefetch_related("versions")
    return {"figures": [_figura_datos(elemento) for elemento in filas]}


def listar_figura_versiones(actor, project_id, dataset_id, figure_id):
    figure = _alcance_figura(actor, project_id, dataset_id, figure_id)
    return {"figure": _figura_datos(figure),
            "versions": [_datos_version(v) for v in figure.versions.order_by("-version_no")]}


def obtener_version_figura(actor, project_id, dataset_id, figure_id, version_no):
    figure = _alcance_figura(actor, project_id, dataset_id, figure_id)
    version_local = figure.versions.filter(version_no=version_no).first()
    if version_local is None:
        raise ErrorDominio("NOT_FOUND", "Versión de figura no encontrada")
    if _sha(_canonico(version_local.spec_json)) != version_local.spec_sha256:
        raise ErrorDominio("OUTPUT_INVALID", "El hash de especificación de la figura no coincide")
    return {"figure": _figura_datos(figure), "version": _datos_version(version_local)}


def obtener_figura_vista_previa(actor, project_id, dataset_id, figure_id, version_no):
    datos_version = obtener_version_figura(actor, project_id, dataset_id, figure_id, version_no)["version"]
    version_local = ResearchFigureVersion.objects.select_related("figure").get(pk=datos_version["id"])
    try:
        hash_guardado, tamano_guardado = hash_archivo(version_local.storage_key)
    except (OSError, ValueError) as exc:
        raise ErrorDominio("OUTPUT_INVALID", "El archivo PNG versionado no está disponible") from exc
    if tamano_guardado != version_local.size_bytes or hash_guardado != version_local.output_sha256:
        raise ErrorDominio("OUTPUT_INVALID", "El hash del PNG almacenado no coincide")
    return abrir_archivo(version_local.storage_key)
