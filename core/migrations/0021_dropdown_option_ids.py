"""Give every dropdown choice a stable ID and store that ID on trades.

Forward, per journal: each select field's string options become ``{"id", "label", "archived"}``
items (order kept), and each trade's stored text becomes the matching ID. Text that is no longer
among the options becomes an archived choice, so nothing is lost.

Reverse: trades get their labels back, then options go back to plain strings. Archived choices
are dropped from the option list, and their trades keep the text, as before this migration.
"""

import secrets
import string

from django.db import migrations, transaction

ALPHABET = string.ascii_lowercase + string.digits
BATCH = 500


def _new_id(taken):
    while True:
        candidate = "o_" + "".join(secrets.choice(ALPHABET) for _ in range(6))
        if candidate not in taken:
            taken.add(candidate)
            return candidate


def _is_item(option):
    return isinstance(option, dict) and "id" in option and "label" in option


def forward(apps, schema_editor):
    TradeCustomField = apps.get_model("core", "TradeCustomField")
    Trade = apps.get_model("core", "Trade")
    journal_ids = TradeCustomField.objects.filter(field_type="select").values_list("journal_id", flat=True).distinct()
    for journal_id in journal_ids:
        with transaction.atomic():
            fields = list(TradeCustomField.objects.select_for_update().filter(journal_id=journal_id, field_type="select"))
            maps = {}
            for field in fields:
                if all(_is_item(option) for option in field.options or []) and field.options:
                    maps[str(field.pk)] = None  # already converted
                    continue
                taken, items, by_label = set(), [], {}
                for option in field.options or []:
                    label = option if isinstance(option, str) else str(option)
                    if label in by_label:
                        continue
                    item = {"id": _new_id(taken), "label": label, "archived": False}
                    items.append(item)
                    by_label[label] = item["id"]
                maps[str(field.pk)] = (field, items, by_label, taken)
            keys = [key for key, value in maps.items() if value is not None]
            if keys:
                trades = Trade.objects.filter(journal_id=journal_id).only("id", "custom_fields").order_by("id")
                changed = []
                for trade in trades.iterator(chunk_size=BATCH):
                    values = dict(trade.custom_fields or {})
                    dirty = False
                    for key in keys:
                        text = values.get(key)
                        if not isinstance(text, str) or text == "":
                            continue
                        field, items, by_label, taken = maps[key]
                        if text not in by_label:
                            # A value kept after its choice was removed becomes an archived choice.
                            item = {"id": _new_id(taken), "label": text, "archived": True}
                            items.append(item)
                            by_label[text] = item["id"]
                        values[key] = by_label[text]
                        dirty = True
                    if dirty:
                        trade.custom_fields = values
                        changed.append(trade)
                    if len(changed) >= BATCH:
                        Trade.objects.bulk_update(changed, ["custom_fields"])
                        changed = []
                if changed:
                    Trade.objects.bulk_update(changed, ["custom_fields"])
            for key in keys:
                field, items, _, _ = maps[key]
                field.options = items
                field.save(update_fields=["options"])


def reverse(apps, schema_editor):
    TradeCustomField = apps.get_model("core", "TradeCustomField")
    Trade = apps.get_model("core", "Trade")
    journal_ids = TradeCustomField.objects.filter(field_type="select").values_list("journal_id", flat=True).distinct()
    for journal_id in journal_ids:
        with transaction.atomic():
            fields = list(TradeCustomField.objects.select_for_update().filter(journal_id=journal_id, field_type="select"))
            labels = {}
            for field in fields:
                if any(_is_item(option) for option in field.options or []):
                    labels[str(field.pk)] = {option["id"]: option["label"] for option in field.options if _is_item(option)}
            if labels:
                changed = []
                for trade in Trade.objects.filter(journal_id=journal_id).only("id", "custom_fields").order_by("id").iterator(chunk_size=BATCH):
                    values = dict(trade.custom_fields or {})
                    dirty = False
                    for key, mapping in labels.items():
                        if values.get(key) in mapping:
                            values[key] = mapping[values[key]]
                            dirty = True
                    if dirty:
                        trade.custom_fields = values
                        changed.append(trade)
                    if len(changed) >= BATCH:
                        Trade.objects.bulk_update(changed, ["custom_fields"])
                        changed = []
                if changed:
                    Trade.objects.bulk_update(changed, ["custom_fields"])
            for field in fields:
                if str(field.pk) in labels:
                    field.options = [option["label"] for option in field.options if _is_item(option) and not option.get("archived")]
                    field.save(update_fields=["options"])


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("core", "0020_journal_entry_defaults")]
    operations = [migrations.RunPython(forward, reverse)]
