from __future__ import annotations

import heapq
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from .models import Asset, Trade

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

# Entry hours of the London, New York and Asian sessions, with how often each is traded.
_SESSION_HOURS = [((7, 11), 45), ((12, 16), 40), ((0, 5), 15)]

# Market regimes last a few weeks: they give the sample its streaks, drawdowns and good runs.
_REGIMES = {"good": 0.58, "normal": 0.47, "bad": 0.36}
_REGIME_WEIGHTS = {"good": 25, "normal": 50, "bad": 25}


def _dec(value: float) -> Decimal:
    return Decimal(str(round(value, 2)))


def _assets(journal):
    objects, created_ids = [], []
    for symbol, name in _ASSETS:
        asset, created = Asset.objects.get_or_create(journal=journal, symbol=symbol, defaults={"name": name})
        if not created and asset.is_archived:
            asset.is_archived = False
            asset.save(update_fields=["is_archived"])
        objects.append(asset)
        if created:
            created_ids.append(asset.pk)
    return objects, created_ids


def _entry_datetime(day, rng):
    (start, end), = rng.choices([hours for hours, _ in _SESSION_HOURS], weights=[w for _, w in _SESSION_HOURS], k=1)
    return timezone.make_aware(datetime.combine(day, time(rng.randint(start, end), rng.choice(range(0, 60, 5)))))


def _result(rng, regime):
    """A trade's R. About one trade in ten closes near entry, inside a typical break-even zone;
    the rest win or lose with the regime's odds. Losses are mostly the full 1R stop, wins are
    spread out: overall the sample earns a modest edge with real losing runs."""
    if rng.random() < 0.10:
        return _dec(rng.uniform(-0.15, 0.15))
    if rng.random() < _REGIMES[regime]:
        return _dec(rng.triangular(0.30, 3.00, 1.10))
    if rng.random() < 0.75:
        return -_dec(rng.uniform(0.95, 1.05))
    return -_dec(rng.uniform(0.30, 0.90))


def generate_synthetic_trades(journal, *, months=18, seed=None):
    """Sample trades with the core fields only: asset, side, dates, risk and PnL."""
    rng = random.Random(seed if seed is not None else f"tradetrack:{journal.pk}")
    assets, asset_ids = _assets(journal)

    today = timezone.localdate()
    start_day = today - timedelta(days=months * 30)
    end_day = today - timedelta(days=1)
    trades = []

    def add_trade(**values):
        trades.append(Trade(journal=journal, is_synthetic=True, asset=rng.choice(assets),
                            side=rng.choice([Trade.Side.BUY, Trade.Side.SELL]), **values))

    regime = "normal"
    day = start_day
    while day <= end_day:
        if day.weekday() == 0 and rng.random() < 0.30:
            regime = rng.choices(list(_REGIME_WEIGHTS), weights=list(_REGIME_WEIGHTS.values()), k=1)[0]
        if day.weekday() < 5:
            for _ in range(rng.choices([0, 1, 2, 3], weights=[50, 32, 14, 4], k=1)[0]):
                entry_datetime = _entry_datetime(day, rng)
                add_trade(
                    entry_datetime=entry_datetime,
                    exit_datetime=entry_datetime + timedelta(minutes=rng.choice([15, 30, 45, 60, 90, 120, 180, 240, 360])),
                    risk_percent=rng.choices(
                        [Decimal("0.50"), Decimal("0.75"), Decimal("1.00"), Decimal("1.50"), Decimal("2.00")],
                        weights=[10, 15, 55, 15, 5], k=1)[0],
                    pnl_r=_result(rng, regime),
                )
        day += timedelta(days=1)

    open_days = [end_day - timedelta(days=offset) for offset in range(1, 8)]
    for day in [d for d in open_days if d.weekday() < 5][:3]:
        add_trade(entry_datetime=_entry_datetime(day, rng), exit_datetime=None, risk_percent=Decimal("1.00"), pnl_r=None)

    _measure(journal, trades)
    Trade.objects.bulk_create(trades, batch_size=500)
    return {"trades_created": len(trades), "catalog_ids": {"assets": asset_ids}}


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
    in_use = set(Trade.objects.filter(journal=journal).values_list("asset_id", flat=True))
    Asset.objects.filter(journal=journal, pk__in=catalog_ids.get("assets", [])).exclude(pk__in=in_use).delete()
    journal.synthetic_catalog_ids = {}
    journal.save(update_fields=["synthetic_catalog_ids"])
    return deleted
