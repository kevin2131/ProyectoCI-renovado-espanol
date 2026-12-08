"""
Agente Auditor Grounded (Anti-Alucinaciones).
Contrasta cualquier afirmación del informe contra el contenido literal del PDF.
Si una afirmación contiene números o títulos que no están en el documento, la bloquea.
"""

import re
from pathlib import Path
from typing import Dict, List, Any
from .extractor_pdf import ExtractorPDFFundamentado


class AuditorAntecedentes:
    """Audita la fidelidad de una cita o antecedente contra su PDF fuente."""

    def __init__(self, directorio_pdf: str):
        self.directorio_pdf = Path(directorio_pdf)

    def auditar_documento(self, nombre_archivo: str, datos_afirmados: Dict[str, Any]) -> Dict[str, Any]:
        ruta_pdf = self.directorio_pdf / nombre_archivo
        if not ruta_pdf.exists():
            return {
                "archivo": nombre_archivo,
                "estado": "ERROR_ARCHIVO_NO_EXISTE",
                "detalles": f"No se encontró el archivo físico en {self.directorio_pdf}"
            }

        extractor = ExtractorPDFFundamentado(str(ruta_pdf))
        texto_completo = extractor.obtener_texto_completo()
        texto_completo_minusculas = texto_completo.lower()
        datos_portada = extractor.extraer_datos_portada()

        errores = []
        advertencias = []

        # 1. Auditoría del Número de Páginas
        total_paginas = extractor.obtener_numero_paginas()
        paginas_esperadas = datos_afirmados.get("paginas_esperadas")
        if paginas_esperadas is not None and total_paginas != paginas_esperadas:
            errores.append(
                f"DISCREPANCIA_PAGINAS: Se afirmaron {paginas_esperadas} páginas en la ficha, pero el PDF físico tiene exactamente {total_paginas} páginas."
            )

        # 2. Auditoría del Título
        titulo_afirmado = datos_afirmados.get("titulo", "")
        if titulo_afirmado:
            # Buscar fragmentos representativos del título
            palabras_clave_titulo = [p.lower() for p in titulo_afirmado.split() if len(p) > 4]
            coincidencias = [p for p in palabras_clave_titulo if p in texto_completo_minusculas[:5000]]
            proporcion = len(coincidencias) / len(palabras_clave_titulo) if palabras_clave_titulo else 0
            if proporcion < 0.5:
                errores.append(
                    f"DISCREPANCIA_TITULO: El título afirmado ('{titulo_afirmado}') no coincide con las primeras páginas del PDF. "
                    f"Texto real detectado en carátula: {' / '.join(datos_portada['primeras_lineas'][:5])}"
                )

        # 3. Auditoría de Cifras, Estadísticas y Términos Clave
        texto_completo_normalizado = re.sub(r'\s+', ' ', texto_completo_minusculas)
        cifras_afirmadas = datos_afirmados.get("cifras", [])
        for cifra in cifras_afirmadas:
            cifra_limpia = re.sub(r'\s+', ' ', str(cifra).strip().lower())
            if cifra_limpia not in texto_completo_minusculas and cifra_limpia not in texto_completo_normalizado:
                errores.append(
                    f"CIFRA_NO_VERIFICABLE: La cifra o término '{cifra}' fue afirmado en el informe pero NO existe en el texto del PDF."
                )

        # 4. Extraer evidencia real de Resumen y Conclusiones
        resumen_real = extractor.buscar_seccion(["RESUMEN", "ABSTRACT"], max_caracteres=1500)
        conclusiones_reales = extractor.buscar_seccion(["CONCLUSIONES", "CONCLUSIONS", "RESULTADOS"], max_caracteres=1500)

        # 4. Obtener porcentajes reales comprobados en el documento
        porcentajes_reales = extractor.buscar_todos_los_porcentajes()[:5]

        aprobado = len(errores) == 0

        return {
            "archivo": nombre_archivo,
            "estado": "VERIFICADO_CORRECTO" if aprobado else "RECHAZADO_CON_OBSERVACIONES",
            "errores_criticos": errores,
            "advertencias": advertencias,
            "paginas_totales": extractor.obtener_numero_paginas(),
            "caratula_detectada": datos_portada["primeras_lineas"][:8],
            "resumen_extraido": resumen_real[:500] + "..." if resumen_real else "No detectado con regex estándar",
            "conclusiones_extraidas": conclusiones_reales[:500] + "..." if conclusiones_reales else "No detectado con regex estándar",
            "porcentajes_reales_en_texto": [p["oracion_contexto"] for p in porcentajes_reales]
        }
