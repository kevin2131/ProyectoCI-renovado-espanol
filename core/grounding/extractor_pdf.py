"""
Módulo de Extracción y Auditoría Grounded de Documentos Científicos.
Diseñado para el protocolo TesisMCP para erradicar alucinaciones bibliográficas.
Extrae metadatos reales, resúmenes, conclusiones y verifica números en PDFs locales.
"""

import os
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Any


class ExtractorPDFFundamentado:
    """Extrae texto verificado directamente desde archivos PDF usando herramientas del sistema."""

    def __init__(self, ruta_pdf: str):
        self.ruta_pdf = Path(ruta_pdf)
        if not self.ruta_pdf.exists():
            raise FileNotFoundError(f"No se encontró el archivo: {ruta_pdf}")
        self._texto_bruto: Optional[str] = None
        self._cantidad_paginas: Optional[int] = None

    def obtener_numero_paginas(self) -> int:
        if self._cantidad_paginas is not None:
            return self._cantidad_paginas
        try:
            resultado = subprocess.run(["pdfinfo", str(self.ruta_pdf)], capture_output=True, text=True, check=True)
            for linea in resultado.stdout.splitlines():
                if linea.startswith("Pages:"):
                    self._cantidad_paginas = int(linea.split(":")[1].strip())
                    return self._cantidad_paginas
        except Exception:
            pass
        # Usar pdftotext como alternativa.
        texto = self.obtener_texto_completo()
        self._cantidad_paginas = texto.count("\x0c") or 1
        return self._cantidad_paginas

    def extraer_paginas(self, pagina_inicial: int, pagina_final: int) -> str:
        """Extrae un rango específico de páginas (1-indexed)."""
        comando = ["pdftotext", "-f", str(pagina_inicial), "-l", str(pagina_final), str(self.ruta_pdf), "-"]
        resultado = subprocess.run(comando, capture_output=True, text=True, check=True)
        return resultado.stdout

    def obtener_texto_completo(self) -> str:
        if self._texto_bruto is None:
            comando = ["pdftotext", str(self.ruta_pdf), "-"]
            resultado = subprocess.run(comando, capture_output=True, text=True, check=True)
            self._texto_bruto = resultado.stdout
        return self._texto_bruto

    def extraer_datos_portada(self) -> Dict[str, Any]:
        """Extrae el texto de las primeras 3 páginas para detectar título real, autores e institución."""
        primeras_paginas = self.extraer_paginas(1, min(3, self.obtener_numero_paginas()))
        lineas = [linea.strip() for linea in primeras_paginas.splitlines() if linea.strip()]
        
        # Buscar Universidad / Institución
        institucion = "Desconocida"
        for linea in lineas[:15]:
            if any(k in linea.upper() for k in ["UNIVERSIDAD", "UNIVERSITY", "INSTITUTO", "FACULTAD"]):
                institucion = linea
                break

        return {
            "archivo": self.ruta_pdf.name,
            "primeras_lineas": lineas[:25],
            "institucion_probable": institucion
        }

    def buscar_seccion(self, nombres_secciones: List[str], max_caracteres: int = 3000) -> Optional[str]:
        """Busca una sección específica en el texto completo y extrae su contenido."""
        texto_completo = self.obtener_texto_completo()
        
        for nombre in nombres_secciones:
            # Buscar encabezado de sección aislado
            patron = rf"(?:\n|\r|\f)\s*(?:[0-9IVX\.\s]{{0,6}})?({nombre})\b[:\s]*\n"
            coincidencia = re.search(patron, texto_completo, re.IGNORECASE)
            if coincidencia:
                posicion_inicio = coincidencia.end()
                contenido = texto_completo[posicion_inicio : posicion_inicio + max_caracteres].strip()
                # Cortar en el siguiente salto de sección mayor o página
                salto_pagina = contenido.find("\x0c")
                if salto_pagina != -1 and salto_pagina > 200:
                    contenido = contenido[:salto_pagina].strip()
                return contenido
        return None

    def buscar_todos_los_porcentajes(self) -> List[Dict[str, str]]:
        """Extrae todas las oraciones que contienen porcentajes reales en el texto."""
        texto_completo = self.obtener_texto_completo()
        # Normalizar espacios
        texto_limpio = re.sub(r"\s+", " ", texto_completo)
        # Buscar oraciones con porcentajes
        patron = r"([^.?!]{10,120}\b\d+(?:\.\d+)?\s*(?:%|por ciento)\b[^.?!]{10,120}[.?!])"
        coincidencias = re.findall(patron, texto_limpio, re.IGNORECASE)
        
        resultados = []
        for m in coincidencias:
            oracion = m.strip()
            # Extraer el número específico
            coincidencia_numero = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|por ciento)", oracion)
            if coincidencia_numero:
                resultados.append({
                    "cifra": coincidencia_numero.group(1) + "%",
                    "oracion_contexto": oracion
                })
        return resultados

    def verificar_afirmacion(self, afirmacion: str) -> Dict[str, Any]:
        """Verifica si una afirmación o cifra específica existe textualmente en el PDF."""
        texto_completo = self.obtener_texto_completo().lower()
        afirmacion_limpia = afirmacion.lower().strip()
        
        # Buscar números específicos en la afirmación
        numeros = re.findall(r"\b\d+(?:\.\d+)?%?", afirmacion_limpia)
        numeros_ausentes = [n for n in numeros if n not in texto_completo]
        
        coincidencia_exacta = afirmacion_limpia in texto_completo
        
        # Búsqueda difusa de palabras clave principales
        palabras = [w for w in re.findall(r"\b\w{5,}\b", afirmacion_limpia) if w not in ["sobre", "para", "mediante", "donde", "entre"]]
        palabras_encontradas = [w for w in palabras if w in texto_completo]
        cobertura_palabras = len(palabras_encontradas) / len(palabras) if palabras else 0.0

        return {
            "afirmacion_evaluada": afirmacion,
            "coincidencia_exacta": coincidencia_exacta,
            "numeros_no_encontrados": numeros_ausentes,
            "cobertura_palabras_clave": f"{cobertura_palabras:.1%}",
            "es_veridica": coincidencia_exacta or (len(numeros_ausentes) == 0 and cobertura_palabras > 0.6)
        }
