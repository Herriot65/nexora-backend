from django.db import migrations, models

# Fields the app used to recognise only by these exact labels.
LEGACY_LABELS = {"exit reason": "exit_reason", "buy side labels": "side_buy", "sell side labels": "side_sell"}


def assign_roles(apps, schema_editor):
    TradeCustomField = apps.get_model("core", "TradeCustomField")
    taken = set()
    for field in TradeCustomField.objects.filter(field_type="select").order_by("journal_id", "id"):
        role = LEGACY_LABELS.get(field.label.strip().lower())
        if role and (field.journal_id, role) not in taken:
            # The oldest matching field keeps the role; any later duplicate stays an ordinary field.
            taken.add((field.journal_id, role))
            field.role = role
            field.save(update_fields=["role"])


def clear_roles(apps, schema_editor):
    # Labels are never changed, so the previous app still finds these fields by name.
    apps.get_model("core", "TradeCustomField").objects.exclude(role=None).update(role=None)


class Migration(migrations.Migration):
    dependencies = [("core", "0018_journal_is_archived")]
    operations = [
        migrations.AddField(
            model_name="tradecustomfield", name="role",
            field=models.CharField(blank=True, choices=[("exit_reason", "Exit reason"), ("side_buy", "Buy side labels"), ("side_sell", "Sell side labels")], max_length=20, null=True),
        ),
        migrations.AddConstraint(
            model_name="tradecustomfield",
            constraint=models.UniqueConstraint(condition=models.Q(role__isnull=False), fields=("journal", "role"), name="unique_trade_field_role_per_journal"),
        ),
        migrations.RunPython(assign_roles, clear_roles),
    ]
