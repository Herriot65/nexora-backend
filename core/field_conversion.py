"""Changing a custom field's type while keeping the values trades already hold.

A value that has no honest equivalent in the new type converts to ``None``; the caller counts those
and asks the trader before clearing anything. Numbers are never guessed from ambiguous text.
"""

import re

from . import custom_field_types, field_options

_NUMBER = re.compile(r"^[+-]?\d+(\.\d+)?$")
_WORDS = {"yes": True, "true": True, "oui": True, "1": True, "no": False, "false": False, "non": False, "0": False}


def _document_text(node):
    parts = [_document_text(child) for child in node.get("content") or [] if isinstance(child, dict)]
    if node.get("type") == "text":
        return node.get("text") or ""
    if node.get("type") == "hardBreak":
        return "\n"
    return ("" if node.get("type") in {"paragraph", "heading"} else "\n").join(parts)


class Converter:
    """Converts one field's values from its stored definition to a new type.

    ``options`` starts as the new field's choices and gains one for each distinct text that needs it.
    """

    def __init__(self, definition, field_type, config, options, keep_ids=True):
        # ``keep_ids`` is for one field changing type: its choice IDs carry over between the two
        # choice types. A built-in field's values move to a new field, so they go by label instead.
        self.keep_ids = keep_ids
        self.old_type = definition.field_type
        self.old_labels = {item["id"]: item["label"] for item in field_options.normalize(definition.options)}
        self.new_type = field_type
        self.options = options
        # An unsaved copy of the field as it will be, so values pass the same checks as a saved trade.
        self.target = type(definition)(field_type=field_type, config=config, options=options)

    def _texts(self, value):
        """The value as a list of plain texts; more than one only for a multi-select."""
        if self.old_type == "multiselect":
            return [self.old_labels.get(item, item) for item in value] if isinstance(value, list) else []
        if self.old_type == "select":
            return [self.old_labels.get(value, value)] if isinstance(value, str) else []
        if self.old_type == "longtext":
            return [_document_text(value).strip()] if isinstance(value, dict) else []
        if isinstance(value, bool):
            return ["Yes" if value else "No"]
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return [str(value).strip()] if isinstance(value, (str, int, float)) else []

    def _choice(self, label):
        label = label.strip()
        if not label or len(label) > field_options.MAX_LABEL:
            return None
        for item in self.options:
            if item["label"].casefold() == label.casefold():
                return item["id"]
        if len(self.options) >= field_options.MAX_ACTIVE:
            return None
        option_id = field_options.new_option_id({item["id"] for item in self.options})
        self.options.append({"id": option_id, "label": label, "archived": False})
        return option_id

    def _candidate(self, value):
        kind = self.new_type
        if kind in {"files", "formula"} or self.old_type in {"files", "formula"}:
            return None
        if self.keep_ids and self.old_type == "select" and kind == "multiselect":
            return [value]
        if self.keep_ids and self.old_type == "multiselect" and kind == "select":
            return value[0] if isinstance(value, list) and len(value) == 1 else None
        if self.old_type == "multiselect" and kind == "select" and not (isinstance(value, list) and len(value) == 1):
            return None
        texts = [text for text in self._texts(value) if text]
        if not texts:
            return None
        if kind == "multiselect":
            labels = [part.strip() for part in re.split(r"[,\n]", texts[0]) if part.strip()] if self.old_type in {"text", "longtext"} else texts
            if len(labels) > custom_field_types.MAX_TAGS or any(len(label) > field_options.MAX_LABEL for label in labels):
                return None
            chosen = [self._choice(label) for label in labels]
            return chosen if chosen and None not in chosen else None
        text = ", ".join(texts)
        if kind == "select":
            return self._choice(text)
        if kind in {"text", "url", "date"}:
            return text
        if kind == "longtext":
            return {"type": "doc", "content": [
                {"type": "paragraph", **({"content": [{"type": "text", "text": line}]} if line else {})} for line in text.split("\n")
            ]}
        if kind == "boolean":
            return _WORDS.get(text.casefold())
        if kind in {"number", "rating"}:
            if isinstance(value, bool):
                return int(value) if kind == "number" else None
            if isinstance(value, (int, float)):
                return int(value) if isinstance(value, float) and value.is_integer() else value
            if not _NUMBER.match(text):
                return None
            number = float(text)
            return int(number) if number.is_integer() else number
        return None

    def convert(self, value):
        candidate = self._candidate(value)
        if candidate is None:
            return None
        valid, stored = custom_field_types.clean_value(self.target, candidate, candidate)
        return stored if valid else None
