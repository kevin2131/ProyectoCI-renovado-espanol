"""Preparación y comprobación de la demostración MCP local."""

from mcp_server.puente_django import configurar_django


def _preparar_usuarios_y_tokens():
    """Crea o recupera los usuarios del caso semilla UTP Sede Piura y emite sus tokens MCP."""
    configurar_django()
    from asgiref.sync import sync_to_async
    from django.contrib.auth import get_user_model
    from thesis.servicios.autenticacion_mcp import emitir_token

    def _sincronizar_preparacion():
        User = get_user_model()
        student, _ = User.objects.update_or_create(
            email="u202112345@utp.edu.pe",
            defaults={
                "display_name": "Josué Carrasco García (Tesista UTP Piura)",
                "is_active": True,
            },
        )
        advisor, _ = User.objects.update_or_create(
            email="asesor.sistemas@utp.edu.pe",
            defaults={
                "display_name": "Dr. Carlos Ramos Mendoza (Asesor UTP Piura)",
                "is_active": True,
            },
        )
        student_token = emitir_token(student)
        advisor_token = emitir_token(advisor)
        return student.email, advisor.email, student_token, advisor_token

    return sync_to_async(_sincronizar_preparacion)()


def _registrar_antecedentes_verificados(project_id: str, pdf_filename: str = "INT1_ARIA_Multi_LLM_Framework_2025.pdf"):
    """Registra un PDF real descargado con páginas físicas extraídas y extractos en PostgreSQL."""
    configurar_django()
    import hashlib
    import uuid
    from pathlib import Path
    from asgiref.sync import sync_to_async
    from django.conf import settings
    from thesis.integraciones.pdf import extraer_paginas
    from thesis.models import Project, SourceDocument, SourceExcerpt

    def _sincronizar_registro():
        proyecto = Project.objects.get(id=project_id)
        ruta_pdf = Path("docs/antecedentes_descargados") / pdf_filename
        if not ruta_pdf.is_file():
            raise FileNotFoundError(f"No se encontró el PDF real en {ruta_pdf}")

        pdf_bytes = ruta_pdf.read_bytes()
        resumen_hash = hashlib.sha256(pdf_bytes).hexdigest()
        cantidad, paginas = extraer_paginas(ruta_pdf)

        source_id = uuid.uuid4()
        media_root = Path(settings.MEDIA_ROOT).resolve()
        dest_dir = media_root / "sources" / str(proyecto.id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_file = dest_dir / f"{source_id}.pdf"
        dest_file.write_bytes(pdf_bytes)
        storage_key = str(dest_file.relative_to(media_root))

        fuente = SourceDocument.objects.create(
            id=source_id,
            project=proyecto,
            kind=SourceDocument.Kind.UPLOAD,
            title="Accelerating Scientific Research Through a Multi-LLM Framework",
            authors_json=["Joaquin Ramirez-Medina", "Mohammadmehdi Ataei", "Alidad Amirfazli"],
            publication_year=2025,
            doi="10.48550/arXiv.2502.07960",
            storage_key=storage_key,
            sha256=resumen_hash,
            mime_type="application/pdf",
            page_count=cantidad,
            verification_status=SourceDocument.Status.TEXT_CHECKED,
            extraction_method=SourceDocument.ExtractionMethod.POPPLER,
        )

        chunks = []
        for numero_pagina, texto_pagina in paginas:
            for desplazamiento in range(0, len(texto_pagina), 4000):
                contenido = texto_pagina[desplazamiento : desplazamiento + 4000].strip()
                if contenido:
                    chunks.append(
                        SourceExcerpt(
                            source=fuente,
                            chunk_no=len(chunks) + 1,
                            page_no=numero_pagina,
                            text=contenido,
                            text_sha256=hashlib.sha256(contenido.encode("utf-8")).hexdigest(),
                        )
                    )
        SourceExcerpt.objects.bulk_create(chunks)

        primer_fragmento = SourceExcerpt.objects.filter(source=fuente, page_no=1).first()
        return {
            "source_id": str(fuente.id),
            "source_sha256": fuente.sha256,
            "page_count": fuente.page_count,
            "title": fuente.title,
            "doi": fuente.doi,
            "first_excerpt_id": primer_fragmento.id if primer_fragmento else None,
            "total_excerpts": len(chunks),
        }

    return sync_to_async(_sincronizar_registro)()


def _inspeccionar_bd_relacional(project_id: str) -> dict:
    """Consulta en PostgreSQL el conteo exacto de entidades relacionales generadas por el flujo MCP."""
    configurar_django()
    from asgiref.sync import sync_to_async
    from thesis.models import (
        Chapter,
        ChapterRevision,
        ConsistencyRow,
        ConsistencyRowVariable,
        Indicator,
        Instrument,
        InstrumentItem,
        InstrumentItemIndicator,
        ResearchProfile,
        ResearchVariable,
        ReviewComment,
        ReviewEvent,
        SourceDocument,
        StepProgress,
        VariableDimension,
    )

    def _sincronizar_conteos():
        perfil = ResearchProfile.objects.get(project_id=project_id)
        return {
            "lock_version": perfil.lock_version,
            "ods_code": perfil.ods_code,
            "approach": perfil.approach,
            "steps_completed": StepProgress.objects.filter(project_id=project_id, status="COMPLETED").count(),
            "chapters_approved": Chapter.objects.filter(project_id=project_id, status=Chapter.Status.APPROVED).count(),
            "chapter_revisions": ChapterRevision.objects.filter(chapter__project_id=project_id).count(),
            "consistency_rows": ConsistencyRow.objects.filter(project_id=project_id).count(),
            "consistency_row_vars": ConsistencyRowVariable.objects.filter(consistency_row__project_id=project_id).count(),
            "research_variables": ResearchVariable.objects.filter(project_id=project_id).count(),
            "variable_dimensions": VariableDimension.objects.filter(variable__project_id=project_id).count(),
            "indicators": Indicator.objects.filter(dimension__variable__project_id=project_id).count(),
            "verified_sources": SourceDocument.objects.filter(project_id=project_id).count(),
            "instruments": Instrument.objects.filter(project_id=project_id).count(),
            "instrument_items": InstrumentItem.objects.filter(instrument__project_id=project_id).count(),
            "item_indicator_links": InstrumentItemIndicator.objects.filter(
                instrument_item__instrument__project_id=project_id
            ).count(),
            "review_comments_resolved": ReviewComment.objects.filter(
                revision__chapter__project_id=project_id, status=ReviewComment.Status.RESOLVED
            ).count(),
            "review_events": ReviewEvent.objects.filter(revision__chapter__project_id=project_id).count(),
        }

    return sync_to_async(_sincronizar_conteos)()
