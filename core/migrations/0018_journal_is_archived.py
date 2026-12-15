from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0017_cloud_drafts_and_upload_ids")]
    operations = [migrations.AddField(
        model_name="journal", name="is_archived",
        field=models.BooleanField(default=False, db_index=True),
    )]
