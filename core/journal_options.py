"""Per-journal trend, session and timeframe lists.

Each journal starts from the defaults the app used to keep in the browser, plus every value its
trades already use. Values found on trades later (imports, sample data, older clients) are added
when the list is read, so no trade ever holds a value its journal doesn't know.
"""

from django.db import IntegrityError, transaction
from django.db.models import Max

from .models import JournalOption, Trade

DEFAULTS = {
    "timeframe": [(value, value) for value in ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN"]],
    "trend": [("BULLISH", "Bullish"), ("BEARISH", "Bearish"), ("RANGE", "Range")],
    "session": [(value, value) for value in ["Asian", "London", "New York", "London/NY Overlap", "Pre-Market"]],
}


def trade_values(journal, kind):
    values = set()
    for field in JournalOption.TRADE_FIELDS[kind]:
        values.update(
            Trade.objects.filter(journal=journal).exclude(**{f"{field}__isnull": True}).exclude(**{field: ""})
            .values_list(field, flat=True).distinct()
        )
    return sorted(value for value in values if value and value.strip())


def sync(journal):
    """Seed the defaults once, then add any trade value the list doesn't have yet."""
    existing = list(JournalOption.objects.filter(journal=journal).values_list("kind", "value", "position"))
    known = {(kind, value.casefold()) for kind, value, _ in existing}
    next_position = {}
    for kind, _, position in existing:
        next_position[kind] = max(next_position.get(kind, 0), position + 1)
    new = []
    for kind in DEFAULTS:
        candidates = list(DEFAULTS[kind]) if not existing else []
        candidates += [(value, value) for value in trade_values(journal, kind)]
        for value, label in candidates:
            value = value.strip()[: JournalOption.MAX_LENGTH[kind]]
            if not value or (kind, value.casefold()) in known:
                continue
            known.add((kind, value.casefold()))
            position = next_position.get(kind, 0)
            next_position[kind] = position + 1
            new.append(JournalOption(journal=journal, kind=kind, value=value, label=label[: JournalOption.MAX_LENGTH[kind]], position=position))
    if new:
        try:
            with transaction.atomic():
                JournalOption.objects.bulk_create(new)
        except IntegrityError:
            # Another request seeded the same journal at the same moment.
            pass


def next_position(journal, kind):
    current = JournalOption.objects.filter(journal=journal, kind=kind).aggregate(top=Max("position"))["top"]
    return 0 if current is None else current + 1
