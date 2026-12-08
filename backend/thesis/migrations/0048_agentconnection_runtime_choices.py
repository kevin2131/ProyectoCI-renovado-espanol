from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("thesis", "0047_alter_aigenerationjob_agent_connection")]

    operations = [
        migrations.AlterField(
            model_name="agentconnection",
            name="runtime",
            field=models.CharField(
                choices=[
                    ("ANTIGRAVITY_CLI", "Antigravity CLI"),
                    ("CODEX_CLI", "OpenAI Codex CLI"),
                    ("OPENCODE_CLI", "OpenCode CLI"),
                ],
                max_length=32,
            ),
        ),
    ]
