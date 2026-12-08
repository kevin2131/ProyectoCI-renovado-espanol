# Workers bajo demanda en Azure Container Apps Job (Preview)

Arquitectura híbrida para mantener el consumo de créditos al mínimo:
- **Frontend + Proxy `/api/*`:** Cloudflare Pages (`$0`)
- **API síncrona:** Vercel (`$0`)
- **Base de datos + PDFs S3:** Neon PostgreSQL + Neon Object Storage (`$0`)
- **Workers pesados (`run_document_worker --once`, `run_ai_worker --once`):** Azure Container Apps Job con `triggerType: Manual` (`0` réplicas en reposo) y entorno `--logs-destination none`.
- **Almacén de imagen:** ACR Basic (`~$0.17 USD/día` de créditos mientras exista el recurso; se elimina junto con el Resource Group si deseas volver a `$0.00`).

## Variables requeridas en Vercel (entorno Preview)

Cuando `TESISMCP_AZURE_JOB_TRIGGER_ENABLED=1`, Django dispara el Job correspondiente tras `transaction.on_commit` al encolar un `DocumentJob` o `AIGenerationJob`:

- `TESISMCP_AZURE_JOB_TRIGGER_ENABLED=1`
- `TESISMCP_AZURE_TENANT_ID`
- `TESISMCP_AZURE_CLIENT_ID`
- `TESISMCP_AZURE_CLIENT_SECRET`
- `TESISMCP_AZURE_SUBSCRIPTION_ID`
- `TESISMCP_AZURE_RESOURCE_GROUP=rg-tesismcp-preview`
- `TESISMCP_AZURE_DOC_JOB_NAME=job-tesismcp-doc-worker`
- `TESISMCP_AZURE_AI_JOB_NAME=job-tesismcp-ai-worker`

## Limpieza total (volver a $0.00 en Azure)

```bash
az group delete --name rg-tesismcp-preview --yes --no-wait
```
