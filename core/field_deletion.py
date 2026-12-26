"""Delete a journal's optional built-in trade fields together with every value saved in them.

The trader asks for this from the trade form, field by field or for all hidden fields at once.
Nothing here runs on its own: a deleted field is recorded on the journal, its values are erased
from every trade, and later writes to it are ignored so drafts and imports cannot bring it back.
"""
from django.db import transaction
from django.db.models import Q

from .models import (EmotionTag, JournalOption, MistakeTag, SetupTag, Trade, TradeCustomField,
                     TradeEmotion, TradeMistake, TradeScreenshot)

# Trade columns that are simply emptied.
COLUMNS = {
    "commission": ("commission",), "swap": ("swap",), "trade_score": ("trade_score",),
    "reference_timeframe": ("reference_timeframe",), "opportunity_timeframe": ("opportunity_timeframe",),
    "entry_timeframe": ("entry_timeframe",), "trend_direction": ("trend_direction",), "session": ("session",),
    "setup": ("setup",), "notes": ("notes",),
}
DELETABLE = frozenset({*COLUMNS, "trade-exit-reason", "screenshots", "emotions", "mistakes"})
# Serializer keys that write each field; dropped from requests once the field is deleted.
WRITE_KEYS = {**{field: columns for field, columns in COLUMNS.items()},
              "setup": ("setup_id",), "notes": ("notes", "notes_document"),
              "emotions": ("emotion_ids",), "mistakes": ("mistake_ids",)}
# Choice lists that belong to one field only; the timeframe list is shared by three fields.
OPTION_KINDS = {"trend_direction": "trend", "session": "session"}
TIMEFRAMES = {"reference_timeframe", "opportunity_timeframe", "entry_timeframe"}


def _photos(journal):
    # Pictures of an Images custom field are tagged "field:<id>"; the rest are the trade's screenshots.
    return TradeScreenshot.objects.filter(trade__journal=journal).exclude(section__startswith="field:")


def _has_value(journal, field):
    trades = Trade.objects.filter(journal=journal)
    if field in COLUMNS:
        column = COLUMNS[field][0]
        filled = ~Q(**{f"{column}__isnull": True})
        if column in {"notes", "session", "trend_direction"} or column.endswith("timeframe"):
            filled &= ~Q(**{column: ""})
        if field == "notes":
            filled |= ~Q(notes_document={})
        return trades.filter(filled)
    if field == "screenshots":
        return trades.filter(pk__in=_photos(journal).values("trade"))
    if field == "emotions":
        return trades.filter(pk__in=TradeEmotion.objects.values("trade"))
    if field == "mistakes":
        return trades.filter(pk__in=TradeMistake.objects.values("trade"))
    exit_reason = TradeCustomField.objects.filter(journal=journal, role="exit_reason").first()
    return trades.filter(custom_fields__has_key=str(exit_reason.pk)) if exit_reason else trades.none()


def preview(journal, fields):
    """How many trades hold a value in these fields, and how many screenshots would go."""
    affected = set()
    for field in fields:
        affected.update(_has_value(journal, field).values_list("pk", flat=True))
    return {"trades": len(affected), "screenshots": _photos(journal).count() if "screenshots" in fields else 0}


def delete_fields(journal, fields):
    counts = preview(journal, fields)
    photos = list(_photos(journal).values_list("image_url", flat=True)) if "screenshots" in fields else []
    with transaction.atomic():
        trades = Trade.objects.filter(journal=journal)
        empty = {COLUMNS[field][0]: None for field in fields if field in COLUMNS}
        if empty:
            trades.update(**empty)
        if "notes" in fields:
            trades.update(notes_document={})
        if "emotions" in fields:
            TradeEmotion.objects.filter(trade__journal=journal).delete()
            EmotionTag.objects.filter(journal=journal).delete()
        if "mistakes" in fields:
            TradeMistake.objects.filter(trade__journal=journal).delete()
            MistakeTag.objects.filter(journal=journal).delete()
        if "setup" in fields:
            SetupTag.objects.filter(journal=journal).delete()
        if "screenshots" in fields:
            _photos(journal).delete()
        if "trade-exit-reason" in fields:
            exit_reason = TradeCustomField.objects.filter(journal=journal, role="exit_reason").first()
            if exit_reason:
                key = str(exit_reason.pk)
                for trade in trades.select_for_update().filter(custom_fields__has_key=key):
                    trade.custom_fields = {k: v for k, v in trade.custom_fields.items() if k != key}
                    trade.save(update_fields=["custom_fields"])
                exit_reason.delete()
        deleted = sorted({*journal.deleted_fields, *fields})
        kinds = [kind for field, kind in OPTION_KINDS.items() if field in fields]
        if TIMEFRAMES <= set(deleted):
            kinds.append("timeframe")
        JournalOption.objects.filter(journal=journal, kind__in=kinds).delete()
        journal.deleted_fields = deleted
        journal.save(update_fields=["deleted_fields", "updated_at"])
    if photos:
        from .supabase_client import delete_screenshot
        for url in photos:
            try:
                delete_screenshot(url)
            except Exception:  # Storage cleanup is best effort; the rows are already gone.
                pass
    return counts


def drop_deleted(journal, data):
    """Leave out of a trade write anything aimed at a field the trader deleted."""
    for field in getattr(journal, "deleted_fields", None) or ():
        for key in WRITE_KEYS.get(field, ()):
            data.pop(key, None)
    return data
