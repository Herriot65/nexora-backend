"""Trend, session and timeframe lists move from the browser to the server, one list per journal.

Each journal is seeded with the defaults the app showed before, plus every distinct value its
trades already hold. Trade columns are not touched, so the reverse simply drops the table.
"""

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


DEFAULTS = {
    "timeframe": [(value, value) for value in ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN"]],
    "trend": [("BULLISH", "Bullish"), ("BEARISH", "Bearish"), ("RANGE", "Range")],
    "session": [(value, value) for value in ["Asian", "London", "New York", "London/NY Overlap", "Pre-Market"]],
}
FIELDS = {
    "timeframe": ("reference_timeframe", "opportunity_timeframe", "entry_timeframe"),
    "trend": ("trend_direction",),
    "session": ("session",),
}
LIMITS = {"timeframe": 10, "trend": 20, "session": 50}


def seed(apps, schema_editor):
    Journal = apps.get_model("core", "Journal")
    Trade = apps.get_model("core", "Trade")
    JournalOption = apps.get_model("core", "JournalOption")
    for journal_id in Journal.objects.values_list("id", flat=True):
        rows = []
        for kind, defaults in DEFAULTS.items():
            seen = set()
            used = set()
            for field in FIELDS[kind]:
                used.update(Trade.objects.filter(journal_id=journal_id).values_list(field, flat=True).distinct())
            for value, label in defaults + [(value, value) for value in sorted(v.strip() for v in used if v and v.strip())]:
                value = value[: LIMITS[kind]]
                if value.casefold() in seen:
                    continue
                seen.add(value.casefold())
                rows.append(JournalOption(journal_id=journal_id, kind=kind, value=value, label=label[: LIMITS[kind]], position=len(seen) - 1))
        JournalOption.objects.bulk_create(rows)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0021_dropdown_option_ids"),
    ]

    operations = [
        migrations.CreateModel(
            name="JournalOption",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("timeframe", "Timeframe"),
                            ("trend", "Trend"),
                            ("session", "Session"),
                        ],
                        max_length=10,
                    ),
                ),
                ("value", models.CharField(max_length=50)),
                ("label", models.CharField(max_length=50)),
                ("position", models.PositiveIntegerField(default=0)),
                ("is_archived", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "journal",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="list_options",
                        to="core.journal",
                    ),
                ),
            ],
            options={
                "ordering": ["kind", "position", "id"],
                "constraints": [
                    models.UniqueConstraint(
                        django.db.models.functions.text.Lower("value"),
                        models.F("journal"),
                        models.F("kind"),
                        name="unique_journal_option_value",
                    )
                ],
            },
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
