"""Dropdown options with stable IDs.

A dropdown field stores its choices as ``[{"id": "o_k3x9a2", "label": "Target hit", "archived": False}]``
and each trade stores the chosen ``id``. Renaming a choice therefore renames it on every past trade.
A removed choice that trades still use is archived: it leaves the entry form, and old trades keep it.

Legacy data (options as plain strings, trades holding the text) is read as items whose ``id`` is the
text itself, so it keeps working until migration 0021 has given it real IDs.
"""

import secrets
import string

MAX_ACTIVE = 100
MAX_TOTAL = 200
MAX_LABEL = 100
_ALPHABET = string.ascii_lowercase + string.digits


class OptionError(ValueError):
    pass


def new_option_id(taken):
    while True:
        candidate = "o_" + "".join(secrets.choice(_ALPHABET) for _ in range(6))
        if candidate not in taken:
            taken.add(candidate)
            return candidate


def normalize(options):
    """Return options as a list of ``{"id", "label", "archived"}`` items, whatever was stored."""
    items = []
    for option in options or []:
        if isinstance(option, str):
            items.append({"id": option, "label": option, "archived": False})
        elif isinstance(option, dict) and isinstance(option.get("id"), str) and isinstance(option.get("label"), str):
            items.append({"id": option["id"], "label": option["label"], "archived": bool(option.get("archived"))})
    return items


def active(options):
    return [item for item in normalize(options) if not item["archived"]]


def _clean_label(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > MAX_LABEL:
        raise OptionError("Use up to 100 non-empty options, each at most 100 characters.")
    return value.strip()


def build_new(raw):
    """Options for a new field: a list of labels (or ``{"label"}`` objects), each given a fresh ID."""
    if not isinstance(raw, list) or len(raw) > MAX_ACTIVE:
        raise OptionError("Use up to 100 non-empty options, each at most 100 characters.")
    labels = [_clean_label(item.get("label") if isinstance(item, dict) else item) for item in raw]
    if len({label.casefold() for label in labels}) != len(labels):
        raise OptionError("Each option must be unique.")
    taken = set()
    return [{"id": new_option_id(taken), "label": label, "archived": False} for label in labels]


def merge(current, raw, used_ids):
    """Apply an edited option list to the stored one.

    ``raw`` is the full list the trader now sees. An item with a known ``id`` is kept (and renamed if
    its label changed); a label alone matches an existing choice by name, or becomes a new choice.
    A stored choice that is missing is archived when a trade in ``used_ids`` still holds it, and
    dropped otherwise.
    """
    if not isinstance(raw, list) or len(raw) > MAX_ACTIVE:
        raise OptionError("Use up to 100 non-empty options, each at most 100 characters.")
    existing = normalize(current)
    by_id = {item["id"]: item for item in existing}
    by_label = {}
    for item in existing:
        by_label.setdefault(item["label"].casefold(), item)
    taken = set(by_id)
    claimed = set()
    result = []
    for entry in raw:
        if isinstance(entry, dict):
            label = _clean_label(entry.get("label"))
            option_id = entry.get("id")
            if option_id is not None and not isinstance(option_id, str):
                raise OptionError("Option IDs must be text.")
        else:
            label, option_id = _clean_label(entry), None
        if option_id is not None and option_id not in by_id:
            raise OptionError("This option no longer exists. Reload and try again.")
        if option_id is None:
            match = by_label.get(label.casefold())
            option_id = match["id"] if match and match["id"] not in claimed else new_option_id(taken)
        if option_id in claimed:
            raise OptionError("Each option must be unique.")
        claimed.add(option_id)
        result.append({"id": option_id, "label": label, "archived": False})
    if len({item["label"].casefold() for item in result}) != len(result):
        raise OptionError("Each option must be unique.")
    for item in existing:
        if item["id"] not in claimed and item["id"] in used_ids:
            result.append({**item, "archived": True})
    if len(result) > MAX_TOTAL:
        raise OptionError("This dropdown has too many removed choices still used by trades.")
    return result


def resolve(options, value, current=None):
    """Return the option ID that ``value`` (an ID or, for older clients, a label) stands for.

    An archived choice is accepted only when the trade already holds it (``current``).
    Returns ``None`` when the value is not a valid choice.
    """
    if not isinstance(value, str):
        return None
    items = normalize(options)
    allowed = [item for item in items if not item["archived"] or item["id"] == current or item["label"] == current]
    for item in allowed:
        if item["id"] == value:
            return item["id"]
    for item in allowed:
        if item["label"] == value:
            return item["id"]
    folded = value.casefold()
    for item in allowed:
        if item["label"].casefold() == folded:
            return item["id"]
    if current is not None and value == current:
        # A value saved before its choice was removed stays valid on that trade.
        return value
    return None
