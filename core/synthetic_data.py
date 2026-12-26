from __future__ import annotations

import heapq
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from .models import (
    Asset,
    EmotionTag,
    MistakeTag,
    SetupTag,
    Trade,
    TradeEmotion,
    TradeMistake,
)

_ASSETS = [
    ("EURUSD", "Euro / US Dollar"),
    ("GBPUSD", "British Pound / US Dollar"),
    ("USDJPY", "US Dollar / Japanese Yen"),
    ("AUDUSD", "Australian Dollar / US Dollar"),
    ("USDCAD", "US Dollar / Canadian Dollar"),
    ("XAUUSD", "Gold / US Dollar"),
    ("GBPJPY", "British Pound / Japanese Yen"),
    ("NAS100", "Nasdaq 100"),
    ("US30", "Dow Jones 30"),
    ("GER40", "DAX 40"),
]

_SETUPS = [
    "Break of Structure",
    "Order Block",
    "Fair Value Gap",
    "Liquidity Grab",
    "Supply & Demand Zone",
    "Trendline Bounce",
    "Support / Resistance",
    "Breaker Block",
]

_EMOTIONS = [
    "Calm",
    "Confident",
    "Anxious",
    "Fearful",
    "FOMO",
    "Disciplined",
    "Impatient",
    "Excited",
    "Frustrated",
    "Neutral",
]

_MISTAKES = [
    "Chased entry",
    "Moved SL",
    "FOMO trade",
    "Overtraded",
    "Ignored plan",
    "Poor risk sizing",
    "Exited too early",
]

_SESSIONS = {
    "London": (7, 11),
    "New York": (12, 16),
    # Same name as the journal's default session list, so sample data adds no near-duplicate.
    "Asian": (0, 5),
}

_TIMEFRAMES = {"reference": ["H4", "D1"], "opportunity": ["H1", "H4"], "entry": ["M5", "M15", "M30"]}

_NOTES = {
    "win": ["Clean setup, followed the plan.", "Waited for confirmation before entering.",
            "Let the trade run to the planned target.", "Took partials at the first target.", None],
    "loss": ["Market was choppy — should have stayed out.", "Entry was a little early.",
             "Stopped out at the planned level; the idea was wrong.", "Moved stop too soon.", None],
    "flat": ["Closed near entry when momentum faded.", "Moved the stop to entry and got taken out.", None],
}
_EMOTIONS_BY_RESULT = {
    "win": ["Calm", "Confident", "Disciplined", "Neutral", "Excited"],
    "loss": ["Anxious", "Fearful", "FOMO", "Impatient", "Frustrated", "Neutral"],
    "flat": ["Neutral", "Calm", "Impatient"],
}

# Market regimes last a few weeks: they give the sample its streaks, drawdowns and good runs.
_REGIMES = {"good": 0.58, "normal": 0.47, "bad": 0.36}
_REGIME_WEIGHTS = {"good": 25, "normal": 50, "bad": 25}
# Fields the generator can fill beside the core ones. A field is filled only when the journal's
# form shows it and the trader has not deleted it, so sample trades look like real ones.
OPTIONAL_FIELDS = ("commission", "swap", "reference_timeframe", "trade_score", "opportunity_timeframe",
                   "entry_timeframe", "trend_direction", "session", "setup", "emotions", "mistakes", "notes")


def _dec(value: float) -> Decimal:
    return Decimal(str(round(value, 2)))


def _catalog(model, journal, values, field, defaults_by_value=None):
    objects, created_ids = [], []
    for value in values:
        lookup = {field: value}
        defaults = (defaults_by_value or {}).get(value, {})
        obj, created = model.objects.get_or_create(
            journal=journal, defaults=defaults, **lookup
        )
        if not created and obj.is_archived:
            obj.is_archived = False
            obj.save(update_fields=["is_archived"])
        objects.append(obj)
        if created:
            created_ids.append(obj.pk)
    return objects, created_ids


def shown_fields(journal):
    """The optional fields the journal's trade form shows, less the ones the trader deleted."""
    config = journal.user.entry_configuration or {}
    layout = (config.get("journals") or {}).get(str(journal.pk))
    if layout is None:
        layout = config.get("defaults") or {}
    deleted = set(journal.deleted_fields or ())
    return {field for field in OPTIONAL_FIELDS
            if field not in deleted and (layout.get(field) or {}).get("shown") is True
            and (layout.get(field) or {}).get("visible") is not False}


def _entry_datetime(day, rng):
    session = rng.choices(list(_SESSIONS), weights=[45, 40, 15], k=1)[0]
    start, end = _SESSIONS[session]
    hour = rng.randint(start, end)
    minute = rng.choice(range(0, 60, 5))
    return timezone.make_aware(datetime.combine(day, time(hour, minute))), session


def _result(rng, regime):
    """A trade's R and its kind. About one trade in ten closes near entry, inside a typical
    break-even zone; the rest win or lose with the regime's odds. Losses are mostly the full 1R
    stop, wins are spread out: overall the sample earns a modest edge with real losing runs."""
    if rng.random() < 0.10:
        return _dec(rng.uniform(-0.15, 0.15)), "flat"
    if rng.random() < _REGIMES[regime]:
        return _dec(rng.triangular(0.30, 3.00, 1.10)), "win"
    if rng.random() < 0.75:
        return -_dec(rng.uniform(0.95, 1.05)), "loss"
    return -_dec(rng.uniform(0.30, 0.90)), "loss"


def _score(rng, kind):
    middle = {"win": 7.0, "flat": 5.5, "loss": 4.5}[kind]
    return Decimal(str(min(10.0, max(0.0, round(rng.gauss(middle, 1.3) * 2) / 2))))


def _trend(rng, side):
    if rng.random() < 0.15:
        return Trade.TrendDirection.RANGE
    with_trend = rng.random() < 0.8
    bullish = (side == Trade.Side.BUY) == with_trend
    return Trade.TrendDirection.BULLISH if bullish else Trade.TrendDirection.BEARISH


def generate_synthetic_trades(journal, *, months=18, seed=None):
    rng = random.Random(seed if seed is not None else f"tradetrack:{journal.pk}")
    fields = shown_fields(journal)

    assets, asset_ids = _catalog(
        Asset, journal, [symbol for symbol, _ in _ASSETS], "symbol",
        {symbol: {"name": name} for symbol, name in _ASSETS},
    )
    # Tag lists are created only for the fields the sample fills.
    setups, setup_ids = _catalog(SetupTag, journal, _SETUPS, "label") if "setup" in fields else ([], [])
    emotions, emotion_ids = _catalog(EmotionTag, journal, _EMOTIONS, "label") if "emotions" in fields else ([], [])
    mistakes, mistake_ids = _catalog(MistakeTag, journal, _MISTAKES, "label") if "mistakes" in fields else ([], [])
    emotion_by_label = {emotion.label: emotion for emotion in emotions}

    today = timezone.localdate()
    start_day = today - timedelta(days=months * 30)
    end_day = today - timedelta(days=1)
    trades, emotion_links, mistake_links = [], [], []

    def add_trade(kind, session, **values):
        side = values["side"]
        optional = {
            "commission": _dec(rng.uniform(0.50, 4.50)),
            "swap": _dec(rng.uniform(-1.50, 0.50)) if values.get("exit_datetime") else None,
            "reference_timeframe": rng.choice(_TIMEFRAMES["reference"]),
            "trade_score": _score(rng, kind) if kind else None,
            "opportunity_timeframe": rng.choice(_TIMEFRAMES["opportunity"]),
            "entry_timeframe": rng.choice(_TIMEFRAMES["entry"]),
            "trend_direction": _trend(rng, side),
            "session": session,
            "setup": rng.choice(setups) if setups else None,
            "notes": rng.choice(_NOTES[kind]) if kind else "Open position from sample data.",
        }
        for field, value in optional.items():
            if field in fields:
                values[field] = value
        trade = Trade(journal=journal, is_synthetic=True, **values)
        trades.append(trade)
        if emotions:
            pool = [emotion_by_label[label] for label in _EMOTIONS_BY_RESULT[kind or "flat"] if label in emotion_by_label]
            emotion_links.extend((trade, emotion) for emotion in rng.sample(pool, min(len(pool), rng.choice([0, 1, 1, 2]))))
        # Mistakes come with losing and flat trades far more often than with winners.
        if mistakes and rng.random() < {"loss": 0.45, "flat": 0.30, "win": 0.12}.get(kind, 0):
            mistake_links.extend((trade, mistake) for mistake in rng.sample(mistakes, rng.choice([1, 1, 2])))
        return trade

    regime = "normal"
    day = start_day
    while day <= end_day:
        if day.weekday() == 0 and rng.random() < 0.30:
            regime = rng.choices(list(_REGIME_WEIGHTS), weights=list(_REGIME_WEIGHTS.values()), k=1)[0]
        if day.weekday() < 5:
            trades_today = rng.choices([0, 1, 2, 3], weights=[50, 32, 14, 4], k=1)[0]
            for _ in range(trades_today):
                entry_datetime, session = _entry_datetime(day, rng)
                pnl_r, kind = _result(rng, regime)
                holding = rng.choice([15, 30, 45, 60, 90, 120, 180, 240, 360])
                add_trade(
                    kind, session,
                    asset=rng.choice(assets),
                    side=rng.choice([Trade.Side.BUY, Trade.Side.SELL]),
                    entry_datetime=entry_datetime,
                    exit_datetime=entry_datetime + timedelta(minutes=holding),
                    risk_percent=rng.choices(
                        [Decimal("0.50"), Decimal("0.75"), Decimal("1.00"), Decimal("1.50"), Decimal("2.00")],
                        weights=[10, 15, 55, 15, 5], k=1)[0],
                    pnl_r=pnl_r,
                )
        day += timedelta(days=1)

    open_days = [end_day - timedelta(days=offset) for offset in range(1, 8)]
    for day in [d for d in open_days if d.weekday() < 5][:3]:
        entry_datetime, session = _entry_datetime(day, rng)
        add_trade(
            None, session,
            asset=rng.choice(assets),
            side=rng.choice([Trade.Side.BUY, Trade.Side.SELL]),
            entry_datetime=entry_datetime,
            exit_datetime=None,
            risk_percent=Decimal("1.00"),
            pnl_r=None,
        )

    _measure(journal, trades)
    # Keep generation inside the existing transaction while reducing hundreds
    # of per-row writes to a handful of bulk inserts on hosted databases.
    Trade.objects.bulk_create(trades, batch_size=500)
    TradeEmotion.objects.bulk_create(
        [TradeEmotion(trade_id=trade.pk, emotion_id=emotion.pk) for trade, emotion in emotion_links],
        batch_size=1000,
    )
    TradeMistake.objects.bulk_create(
        [TradeMistake(trade_id=trade.pk, mistake_id=mistake.pk) for trade, mistake in mistake_links],
        batch_size=1000,
    )

    return {
        "trades_created": len(trades),
        "catalog_ids": {
            "assets": asset_ids,
            "setups": setup_ids,
            "emotions": emotion_ids,
            "mistakes": mistake_ids,
        },
    }


def _measure(journal, trades):
    """Give each sample trade its capital and money as the journal measures real ones: the starting
    capital, or in balance mode the starting capital plus the sample results realized before it."""
    starting = journal.starting_capital if journal.starting_capital and journal.starting_capital > 0 else None
    balance_mode = journal.risk_capital == "balance" and starting is not None
    pending, balance = [], starting
    for order, trade in enumerate(sorted(trades, key=lambda item: item.entry_datetime)):
        if balance_mode:
            while pending and pending[0][0] < trade.entry_datetime:
                balance += heapq.heappop(pending)[2]
            capital = balance if balance > 0 else None
        else:
            capital = starting
        trade.capital_basis = capital
        if capital is not None:
            trade.risk_amount = (capital * trade.risk_percent / Decimal("100")).quantize(Decimal("0.000001"))
            if trade.pnl_r is not None:
                trade.pnl_amount = (trade.risk_amount * trade.pnl_r).quantize(Decimal("0.000001"))
                heapq.heappush(pending, (trade.exit_datetime, order, trade.pnl_amount))


def remove_synthetic_trades(journal) -> int:
    catalog_ids = journal.synthetic_catalog_ids or {}

    synthetic_trades = Trade.objects.filter(journal=journal, is_synthetic=True)
    deleted = synthetic_trades.count()
    synthetic_trades.delete()

    remaining = Trade.objects.filter(journal=journal)
    asset_ids_in_use = set(remaining.values_list("asset_id", flat=True))
    setup_ids_in_use = set(
        remaining.exclude(setup__isnull=True).values_list("setup_id", flat=True)
    )
    emotion_ids_in_use = set(
        TradeEmotion.objects.filter(trade__journal=journal).values_list(
            "emotion_id", flat=True
        )
    )
    mistake_ids_in_use = set(
        TradeMistake.objects.filter(trade__journal=journal).values_list(
            "mistake_id", flat=True
        )
    )

    Asset.objects.filter(
        journal=journal, pk__in=catalog_ids.get("assets", [])
    ).exclude(pk__in=asset_ids_in_use).delete()
    SetupTag.objects.filter(
        journal=journal, pk__in=catalog_ids.get("setups", [])
    ).exclude(pk__in=setup_ids_in_use).delete()
    EmotionTag.objects.filter(
        journal=journal, pk__in=catalog_ids.get("emotions", [])
    ).exclude(pk__in=emotion_ids_in_use).delete()
    MistakeTag.objects.filter(
        journal=journal, pk__in=catalog_ids.get("mistakes", [])
    ).exclude(pk__in=mistake_ids_in_use).delete()

    journal.synthetic_catalog_ids = {}
    journal.save(update_fields=["synthetic_catalog_ids"])

    return deleted
