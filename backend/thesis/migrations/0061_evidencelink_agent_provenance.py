import django.db.models.deletion
from django.db import migrations, models


CREATE_IMMUTABLE_EVIDENCE_TRIGGER = """
CREATE OR REPLACE FUNCTION tesismcp_evidence_review_only() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Evidence links cannot be deleted';
  END IF;
  IF OLD.project_id IS DISTINCT FROM NEW.project_id
     OR OLD.revision_id IS DISTINCT FROM NEW.revision_id
     OR OLD.excerpt_id IS DISTINCT FROM NEW.excerpt_id
     OR (OLD.passage_id IS DISTINCT FROM NEW.passage_id
         AND NOT (OLD.passage_id IS NOT NULL AND NEW.passage_id IS NULL))
     OR OLD.claim_text IS DISTINCT FROM NEW.claim_text
     OR OLD.start_char IS DISTINCT FROM NEW.start_char
     OR OLD.end_char IS DISTINCT FROM NEW.end_char
     OR OLD.matched_text IS DISTINCT FROM NEW.matched_text
     OR OLD.excerpt_sha256 IS DISTINCT FROM NEW.excerpt_sha256
     OR OLD.source_sha256 IS DISTINCT FROM NEW.source_sha256
     OR OLD.extraction_sha256 IS DISTINCT FROM NEW.extraction_sha256
     OR OLD.passage_sha256 IS DISTINCT FROM NEW.passage_sha256
     OR OLD.idempotency_key IS DISTINCT FROM NEW.idempotency_key
     OR OLD.request_sha256 IS DISTINCT FROM NEW.request_sha256
     OR OLD.creation_channel IS DISTINCT FROM NEW.creation_channel
     OR OLD.agent_connection_id IS DISTINCT FROM NEW.agent_connection_id
     OR OLD.created_by_id IS DISTINCT FROM NEW.created_by_id
     OR OLD.created_at IS DISTINCT FROM NEW.created_at THEN
    RAISE EXCEPTION 'Evidence provenance is immutable';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


RESTORE_LEGACY_EVIDENCE_TRIGGER = """
CREATE OR REPLACE FUNCTION tesismcp_evidence_review_only() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Evidence links cannot be deleted';
  END IF;
  IF OLD.project_id IS DISTINCT FROM NEW.project_id
     OR OLD.revision_id IS DISTINCT FROM NEW.revision_id
     OR OLD.excerpt_id IS DISTINCT FROM NEW.excerpt_id
     OR OLD.claim_text IS DISTINCT FROM NEW.claim_text
     OR OLD.start_char IS DISTINCT FROM NEW.start_char
     OR OLD.end_char IS DISTINCT FROM NEW.end_char
     OR OLD.matched_text IS DISTINCT FROM NEW.matched_text
     OR OLD.excerpt_sha256 IS DISTINCT FROM NEW.excerpt_sha256
     OR OLD.created_by_id IS DISTINCT FROM NEW.created_by_id THEN
    RAISE EXCEPTION 'Evidence provenance is immutable';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("thesis", "0060_evidencelink_passage_sha256"),
    ]

    operations = [
        migrations.AddField(
            model_name="evidencelink",
            name="creation_channel",
            field=models.CharField(
                choices=[("WEB", "Interfaz web"), ("MCP", "Herramienta MCP")],
                default="WEB",
                max_length=3,
            ),
        ),
        migrations.AddField(
            model_name="evidencelink",
            name="agent_connection",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="evidence_links",
                to="thesis.agentconnection",
            ),
        ),
        migrations.AddConstraint(
            model_name="evidencelink",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(creation_channel="WEB", agent_connection_id__isnull=True)
                    | models.Q(creation_channel="MCP")
                ),
                name="evidence_link_channel_agent_pair",
            ),
        ),
        migrations.RunSQL(
            sql=CREATE_IMMUTABLE_EVIDENCE_TRIGGER,
            reverse_sql=RESTORE_LEGACY_EVIDENCE_TRIGGER,
        ),
    ]
