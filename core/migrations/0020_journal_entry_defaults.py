from django.db import migrations, models


def copy_rating_style(apps, schema_editor):
    # Each journal starts with the score-or-stars choice its owner already made.
    Journal = apps.get_model("core", "Journal")
    for journal in Journal.objects.select_related("user").only("id", "user__rating_style"):
        style = getattr(journal.user, "rating_style", "score") or "score"
        if style != "score":
            Journal.objects.filter(pk=journal.pk).update(rating_style=style)


class Migration(migrations.Migration):
    dependencies = [("core", "0019_trade_custom_field_role"), ("users", "0002_user_preferences")]
    operations = [
        migrations.AddField(
            model_name="journal", name="entry_risk_unit",
            field=models.CharField(choices=[("PCT", "%"), ("USD", "$")], default="PCT", max_length=3),
        ),
        migrations.AddField(
            model_name="journal", name="entry_pnl_unit",
            field=models.CharField(choices=[("R", "R"), ("USD", "$"), ("PCT", "%")], default="R", max_length=3),
        ),
        migrations.AddField(
            model_name="journal", name="rating_style",
            field=models.CharField(choices=[("score", "Score"), ("stars", "Stars")], default="score", max_length=10),
        ),
        migrations.RunPython(copy_rating_style, migrations.RunPython.noop),
    ]
