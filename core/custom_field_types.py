"""Custom trade field types, their settings and value checks.

Each custom field has a ``field_type`` and a small ``config`` dict of settings for that type.
Trades keep values in ``Trade.custom_fields`` keyed by the field's ID.
"""

import math
import re

from . import field_options

# Types whose values the analytics and Breakdown views read; others (long text, files) stay out of
# history reads to keep them small.
ANALYTIC_TYPES = {"number", "select", "multiselect", "boolean", "rating", "date"}
OPTION_TYPES = {"select", "multiselect"}
NUMBER_FORMATS = {"plain", "percent", "currency", "r"}
RATING_STYLES = {"stars": 5, "score": 10}
MAX_TAGS = 50
MAX_FILES = 20
_URL = re.compile(r"^https?://[^\s<>\"]{1,2000}$")
_DATE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
_DATETIME = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])T([01]\d|2[0-3]):[0-5]\d$")


class ConfigError(ValueError):
    pass


MAX_EXPRESSION = 500
# A formula may use numbers, names in braces, arithmetic, comparisons, commas and function names.
FORMULA_FUNCTIONS = {"abs", "round", "min", "max", "if", "and", "or", "not", "floor", "ceil"}
_EXPRESSION = re.compile(r"^[\w\s{}()+\-*/.,<>=!%$&|'\u00C0-\u024F]*$")


def default_config(field_type):
    return {
        "formula": {"expression": "", "format": "plain", "decimals": 2},
        "number": {"format": "plain", "decimals": 2},
        "rating": {"style": "stars"},
        "date": {"time": False, "end": False},
    }.get(field_type, {})


def clean_config(field_type, raw):
    """Return the settings for ``field_type``, filled with defaults; unknown keys are refused."""
    config = default_config(field_type)
    if raw in (None, {}):
        return config
    if not isinstance(raw, dict) or set(raw) - set(config):
        raise ConfigError("These settings don't apply to this field type.")
    if field_type == "number":
        number_format = raw.get("format", config["format"])
        decimals = raw.get("decimals", config["decimals"])
        if number_format not in NUMBER_FORMATS:
            raise ConfigError("Pick plain, %, $ or R for the number format.")
        if type(decimals) is not int or not 0 <= decimals <= 4:
            raise ConfigError("Use 0 to 4 decimals.")
        return {"format": number_format, "decimals": decimals}
    if field_type == "formula":
        expression = raw.get("expression", config["expression"])
        if not isinstance(expression, str) or not expression.strip() or len(expression) > MAX_EXPRESSION or not _EXPRESSION.match(expression):
            raise ConfigError("Write a formula of up to 500 characters using field names in braces, numbers and + - * /.")
        if expression.count("{") != expression.count("}") or expression.count("(") != expression.count(")"):
            raise ConfigError("Check the formula: every { and ( needs its closing } and ).")
        words = set(re.findall(r"[A-Za-z_]+", re.sub(r"\{[^{}]*\}", " ", expression)))
        if words - FORMULA_FUNCTIONS:
            raise ConfigError(f"Put field names in braces, like {{{sorted(words - FORMULA_FUNCTIONS)[0]}}}.")
        number = clean_config("number", {key: raw[key] for key in ("format", "decimals") if key in raw})
        return {"expression": expression.strip(), **number}
    if field_type == "rating":
        style = raw.get("style", config["style"])
        if style not in RATING_STYLES:
            raise ConfigError("Pick stars or score for the rating.")
        return {"style": style}
    if field_type == "date":
        time = raw.get("time", config["time"])
        if not isinstance(time, bool):
            raise ConfigError("Say whether the date includes a time.")
        end = raw.get("end", config["end"])
        if not isinstance(end, bool):
            raise ConfigError("Say whether the date has an end date.")
        return {"time": time, "end": end}
    return config


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def clean_value(definition, value, current=None):
    """Return ``(ok, stored)`` for a trade value of this field. Empty values are handled by the caller."""
    kind, config = definition.field_type, {**default_config(definition.field_type), **(definition.config or {})}
    if kind == "formula":
        # Formulas are worked out from the trade's other values; nothing is stored for them.
        return False, None
    if kind == "text":
        return isinstance(value, str) and len(value) <= 2000, value
    if kind == "number":
        return _number(value), value
    if kind == "boolean":
        return isinstance(value, bool), value
    if kind == "select":
        # Trades store the option ID; older clients may still send the label.
        option_id = field_options.resolve(definition.options, value, current)
        return option_id is not None, option_id
    if kind == "multiselect":
        if not isinstance(value, list) or len(value) > MAX_TAGS:
            return False, None
        held = current if isinstance(current, list) else []
        stored = []
        for item in value:
            option_id = field_options.resolve(definition.options, item, item if item in held else None)
            if option_id is None:
                return False, None
            if option_id not in stored:
                stored.append(option_id)
        return True, stored
    if kind == "rating":
        top = RATING_STYLES.get(config.get("style"), 5)
        if config.get("style") == "stars":
            return type(value) is int and 1 <= value <= top, value
        return _number(value) and 0 <= value <= top and round(value * 2) == value * 2, value
    if kind == "url":
        return isinstance(value, str) and len(value) <= 2000 and bool(_URL.match(value)), value
    if kind == "longtext":
        # The same small document format as trade notes, so it keeps bold, lists and headings.
        from rest_framework import serializers
        from .note_documents import validate_notes_document
        if not isinstance(value, dict) or value.get("type") != "doc":
            return False, None
        try:
            validate_notes_document({"version": 1, "general": value, "sections": []})
        except serializers.ValidationError:
            return False, None
        return True, value
    if kind == "files":
        # Screenshot IDs of this trade's uploads for the field (the images live in TradeScreenshot),
        # or https links to images kept elsewhere, such as a chart snapshot.
        ok = isinstance(value, list) and len(value) <= MAX_FILES and all(
            (type(item) is int and item > 0) or (isinstance(item, str) and item.startswith("https://") and bool(_URL.match(item)))
            for item in value)
        return ok, list(dict.fromkeys(value)) if ok else None
    if kind == "date":
        # A field that gained a time still accepts the plain dates saved before.
        # With an end date the value is "start/end"; the end may not come before the start.
        if not isinstance(value, str):
            return False, None
        parts = value.split("/") if config.get("end") else [value]
        fits = lambda part: bool(_DATE.match(part) or (config.get("time") and _DATETIME.match(part)))
        ok = len(parts) <= 2 and all(fits(part) for part in parts) and (len(parts) == 1 or parts[1][:10] >= parts[0][:10] and (len(parts[0]) != len(parts[1]) or parts[1] >= parts[0]))
        return ok, value
    return False, None


def used_option_ids(field_type, values):
    """The option IDs that trades hold for one field, from each trade's stored value."""
    used = set()
    for value in values:
        if isinstance(value, list):
            used.update(item for item in value if isinstance(item, str))
        elif isinstance(value, str):
            used.add(value)
    return used
