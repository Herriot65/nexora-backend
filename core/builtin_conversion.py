"""Changing the type of a built-in trade field.

Built-in fields live in the trade's own columns, which charts and the coach read, so their type
can't change in place. Instead their values are copied, converted, into a new custom field of the
chosen type; the built-in field is then hidden from the form. Nothing in the columns is touched,
so deleting the new field and showing the built-in one again undoes the change.

Core fields (asset, side, dates, risk, PnL, status, exit reason) and the screenshot section are
not offered.
"""

from django.db import IntegrityError, transaction
from rest_framework import serializers, status
from rest_framework.response import Response

from . import custom_field_types, field_conversion, field_options
from .models import EmotionTag, JournalOption, MistakeTag, SetupTag, Trade, TradeCustomField

# field: (section the new field goes in, the type its values have today)
FIELDS = {
    "commission": ("performance", "number"),
    "swap": ("performance", "number"),
    "trade_score": ("setup", "number"),
    "reference_timeframe": ("setup", "select"),
    "opportunity_timeframe": ("setup", "select"),
    "entry_timeframe": ("setup", "select"),
    "trend_direction": ("setup", "select"),
    "session": ("setup", "select"),
    "setup": ("setup", "select"),
    "emotions": ("psychology", "multiselect"),
    "mistakes": ("psychology", "multiselect"),
    "notes": ("notes", "longtext"),
}
_LIST_KIND = {"reference_timeframe": "timeframe", "opportunity_timeframe": "timeframe", "entry_timeframe": "timeframe",
              "trend_direction": "trend", "session": "session"}
_TAGS = {"setup": SetupTag, "emotions": EmotionTag, "mistakes": MistakeTag}


def _choices(journal, field):
    """The journal's current choices for a built-in list, as labels."""
    if field in _LIST_KIND:
        return list(JournalOption.objects.filter(journal=journal, kind=_LIST_KIND[field], is_archived=False).values_list("label", flat=True))
    if field in _TAGS:
        return list(_TAGS[field].objects.filter(journal=journal, is_archived=False).values_list("label", flat=True))
    return []


def _doc(text):
    return {"type": "doc", "content": [
        {"type": "paragraph", **({"content": [{"type": "text", "text": line}]} if line else {})} for line in text.split("\n")
    ]}


def _value(trade, field, labels):
    """The trade's value for the built-in field, in the form the converter reads."""
    if field in {"commission", "swap", "trade_score"}:
        value = getattr(trade, field)
        return None if value is None else float(value)
    if field in _LIST_KIND:
        value = getattr(trade, field)
        return labels.get(value, value) if value else None
    if field == "setup":
        return trade.setup.label if trade.setup_id else None
    if field in {"emotions", "mistakes"}:
        return [tag.label for tag in getattr(trade, field).all()] or None
    if field == "notes":
        document = (trade.notes_document or {}).get("general") if isinstance(trade.notes_document, dict) else None
        if isinstance(document, dict) and document.get("type") == "doc" and document.get("content"):
            return document
        return _doc(trade.notes) if (trade.notes or "").strip() else None
    return None


def convert(journal, data):
    if not isinstance(data, dict) or set(data) - {"field", "field_type", "label", "options", "config", "clear_values", "trade"}:
        raise serializers.ValidationError("Send the field, its new type, name and settings.")
    field, field_type, clear = data.get("field"), data.get("field_type"), data.get("clear_values", False)
    if field not in FIELDS:
        raise serializers.ValidationError({"field": "This field's type can't change."})
    if field in (journal.deleted_fields or ()):
        raise serializers.ValidationError({"field": "This field was deleted."})
    section, old_type = FIELDS[field]
    if field_type not in dict(TradeCustomField.TYPE_CHOICES) or field_type in {"files", "formula", old_type}:
        raise serializers.ValidationError({"field_type": "Pick another type."})
    if not isinstance(clear, bool):
        raise serializers.ValidationError({"clear_values": "Send true or false."})
    label = data.get("label")
    if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80:
        raise serializers.ValidationError({"label": "Enter a field name of 1–80 characters."})
    label = label.strip()
    try:
        config = custom_field_types.clean_config(field_type, data.get("config"))
    except custom_field_types.ConfigError as error:
        raise serializers.ValidationError({"config": str(error)})
    options = []
    if field_type in custom_field_types.OPTION_TYPES:
        extra = data.get("options") or []
        if not isinstance(extra, list):
            raise serializers.ValidationError({"options": "Send the options as a list."})
        # The built-in list's own choices come along, then any new ones typed in.
        seen, labels = set(), []
        for item in _choices(journal, field) + extra:
            text = item.strip() if isinstance(item, str) else ""
            if text and text.casefold() not in seen:
                seen.add(text.casefold())
                labels.append(text)
        try:
            options = field_options.build_new(labels[:field_options.MAX_ACTIVE])
        except field_options.OptionError as error:
            raise serializers.ValidationError({"options": str(error)})

    with transaction.atomic():
        if TradeCustomField.objects.filter(journal=journal, section=section, label__iexact=label).exists():
            raise serializers.ValidationError({"label": "A field with this name already exists in this section."})
        source = TradeCustomField(field_type=old_type, options=[])
        converter = field_conversion.Converter(source, field_type, config, options, keep_ids=False)
        target = TradeCustomField(field_type=field_type, config=config, options=options)
        labels = dict(JournalOption.objects.filter(journal=journal, kind=_LIST_KIND[field]).values_list("value", "label")) if field in _LIST_KIND else {}
        trades = Trade.objects.select_for_update(of=("self",)).filter(journal=journal).order_by("id")
        if field == "setup":
            trades = trades.select_related("setup")
        if field in {"emotions", "mistakes"}:
            trades = trades.prefetch_related(field)
        converted, lost = {}, 0
        for trade in trades:
            old = _value(trade, field, labels)
            if old in (None, "", []):
                continue
            if field == "notes" and field_type == "longtext":
                ok, new = custom_field_types.clean_value(target, old, old)
                new = new if ok else converter.convert(old)
            else:
                new = converter.convert(old)
            if new is None:
                lost += 1
            else:
                converted[trade.pk] = (trade, new)
        if lost and not clear:
            return Response({"detail": "Some saved values don't fit the new type.", "lost": lost}, status=status.HTTP_409_CONFLICT)
        if field_type == "select" and not field_options.active(converter.options):
            raise serializers.ValidationError({"options": "Add at least one dropdown option."})
        try:
            with transaction.atomic():
                definition = TradeCustomField.objects.create(journal=journal, section=section, label=label, field_type=field_type,
                                                             config=config, options=converter.options)
        except IntegrityError:
            raise serializers.ValidationError({"label": "A field with this name already exists in this section."})
        key, changed = str(definition.pk), []
        for trade, value in converted.values():
            trade.custom_fields = {**(trade.custom_fields or {}), key: value}
            changed.append(trade)
        Trade.objects.bulk_update(changed, ["custom_fields"], batch_size=200)
    open_trade = data.get("trade")
    value = converted.get(open_trade, (None, None))[1] if isinstance(open_trade, int) else None
    return definition, value, lost
