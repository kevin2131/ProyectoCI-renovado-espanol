# Paquete de trabajo del informe TesisMCP hasta 6.3

Esta carpeta reúne los materiales de la edición del informe cuyo desarrollo termina en **6.3.2, requerimientos no funcionales**. Es un paquete de trabajo con propuestas y pendientes que requieren revisión del equipo y del docente. Por indicación del equipo, los antecedentes se excluyen de la presentación.

## Empieza aquí

1. [Guía de corrección del informe de un compañero](guia_correccion_informe_companero_hasta_6_3.md): cambios y propuestas basadas en el estado actual del proyecto.
2. [Guion de exposición de 15 diapositivas](guion_diapositivas_hasta_6_3.md): secuencia, mensajes, notas para exponer y límites de las afirmaciones.
3. [Guía para explicar la presentación al profesor](guia_exposicion_al_profesor_tesismcp.md): explicación diapositiva por diapositiva, transiciones, respuestas posibles y advertencias de alcance.
4. [Presentación editable](salidas/TesisMCP_Avance3_hasta_6_3.pptx): archivo PowerPoint basado en la plantilla Simple Light Mode.
5. [Informe de trabajo en Markdown](informe_avance3_tesismcp_IEEE.md): fuente editable de nuestra versión hasta 6.3.
6. [Pendientes de cierre](pendientes_informe_avance3.md): datos, decisiones y revisiones que faltan.
7. [Borrador más amplio](borrador_informe_proyecto_renovado_IEEE.md): conserva ideas y secciones futuras; no es el informe acotado para esta entrega.

## Materiales de referencia

- [Informe original del compañero](referencias/informe_companero_original.docx): copia sin correcciones; el archivo de Descargas permanece intacto.
- [Estructura del proyecto final del curso](referencias/estructura_proyecto_final_CI1.pdf).
- [Pauta de avances y exposición](referencias/pauta_avances_presentacion_CI1.pdf).

Estos PDF son copias locales de documentos suministrados por el usuario. Revisar permisos antes de compartir el repositorio públicamente. Los antecedentes y el código fuente siguen en sus ubicaciones canónicas; este paquete no los duplica.

## Figuras

El [inventario de figuras](figuras_renovado/README.md) distingue las siete imágenes propuestas para este corte de los diagramas conservados para fases posteriores. Revisar texto y legibilidad antes de insertar cualquier figura en otro documento; un diagrama no demuestra por sí mismo funcionamiento o medición.

## Herramientas del paquete

- [Compilador Markdown a Word](herramientas/build_avance3_ieee.py): usa por defecto el Markdown y DOCX de esta carpeta. Requiere las dependencias Python del proyecto.
- [Generador de diagramas técnicos](herramientas/render_report_diagrams.py): produce archivos en figuras_renovado/; puede sobrescribir diagramas existentes y requiere Django/Graphviz. Revisar su salida antes de ejecutarlo.

## Estado de revisión

El guion está alineado con la presentación de 15 diapositivas. Se inspeccionaron las 15 diapositivas en el render de Artifact Tool; el paquete PPTX pasó la verificación estructural, con las seis imágenes incrustadas. No se confirmó el render nativo en LibreOffice o PowerPoint en esta sesión. El Markdown sigue siendo la fuente de trabajo del informe. No se incluye el Word generado para evitar confundirlo con el documento original del compañero.
