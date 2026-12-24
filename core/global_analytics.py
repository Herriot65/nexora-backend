"""Aggregate eligible records on the server; never average journal summaries."""
from decimal import Decimal
from types import SimpleNamespace

from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import Coalesce, TruncDay, TruncMonth, TruncYear, ExtractIsoWeekDay, ExtractHour
from rest_framework.exceptions import ValidationError

from .services import CLOSED, HAS_RESULT, calculate_max_drawdown

# A result without an exit date is placed at its entry.
REALIZED_AT = Coalesce("exit_datetime", "entry_datetime")


def number(value):
    return None if value is None else float(value)


def summary(qs):
    eligible = HAS_RESULT
    values = qs.aggregate(
        total_trades=Count("pk"), open_count=Count("pk", filter=~CLOSED),
        closed_count=Count("pk", filter=CLOSED),
        r_eligible_count=Count("pk", filter=eligible),
        wins=Count("pk", filter=eligible & Q(scope_status="WIN")),
        losses=Count("pk", filter=eligible & Q(scope_status="LOSS")),
        break_even=Count("pk", filter=eligible & Q(scope_status="BE")),
        total_r=Sum("pnl_r", filter=eligible), average_r=Avg("pnl_r", filter=eligible),
        gross_gain_r=Sum("pnl_r", filter=eligible & Q(pnl_r__gt=0)),
        gross_loss_r=Sum("pnl_r", filter=eligible & Q(pnl_r__lt=0)),
    )
    n = values["r_eligible_count"]
    values["missing_r_count"] = values["closed_count"] - n
    values["win_rate"] = values["wins"] / n * 100 if n else None
    values["expectancy_r"] = values["average_r"]
    loss = values["gross_loss_r"]
    values["profit_factor_r"] = abs((values["gross_gain_r"] or Decimal(0)) / loss) if loss else None
    for key, value in values.items():
        if isinstance(value, Decimal):
            values[key] = number(value)
    return values


def breakdown(qs, fields, limit=250):
    rows = list(qs.order_by().values(*fields).annotate(
        trade_count=Count("pk"), eligible_count=Count("pk", filter=HAS_RESULT),
        total_r=Sum("pnl_r", filter=HAS_RESULT),
        wins=Count("pk", filter=HAS_RESULT & Q(scope_status="WIN")),
    ).order_by(*fields)[:limit + 1])
    return {"rows": [{**row, "total_r": number(row["total_r"])} for row in rows[:limit]], "truncated": len(rows) > limit}


def performance(qs, journals, metadata, zone, params, *, details=True):
    result = summary(qs)
    money = qs.filter(CLOSED).order_by().values("journal__currency").annotate(
        amount=Sum("pnl_amount"), eligible_count=Count("pk", filter=Q(pnl_amount__isnull=False)), total_count=Count("pk"))
    currencies = [{"currency": row["journal__currency"], "pnl": str(row["amount"]) if row["amount"] is not None else None, "eligible_count": row["eligible_count"], "missing_count": row["total_count"] - row["eligible_count"]} for row in money.order_by("journal__currency")[:251]]
    period = params.get("period", "monthly")
    trunc = {"daily": TruncDay, "monthly": TruncMonth, "yearly": TruncYear}.get(period)
    if trunc is None:
        raise ValidationError({"period": "Use daily, monthly or yearly."})
    eligible = qs.filter(HAS_RESULT).annotate(realized_at=REALIZED_AT)
    # Exact trade-level drawdown, streaming in realized chronological order. The
    # existing reducer is reused; no historical records leave the server.
    normalized_dd = calculate_max_drawdown(SimpleNamespace(pnl_r=value) for value in eligible.order_by("realized_at", "id").values_list("pnl_r", flat=True).iterator(chunk_size=2000)) if result["r_eligible_count"] else None
    buckets = list(eligible.annotate(bucket=trunc("realized_at", tzinfo=zone)).order_by().values("bucket").annotate(total_r=Sum("pnl_r"), eligible_count=Count("pk")).order_by("bucket")[:2001])
    series = []
    cumulative = Decimal(0)
    for row in buckets[:2000]:
        cumulative += row["total_r"]
        series.append({"date": row["bucket"].isoformat(), "cumulative_r": number(cumulative), "total_r": number(row["total_r"]), "eligible_count": row["eligible_count"]})
    by_journal = breakdown(qs, ["journal_id", "journal__name", "journal__journal_type", "journal__currency"])
    extra = {}
    if details:
        by_asset = breakdown(qs, ["journal_id", "journal__name", "asset_id", "asset__symbol"])
        monthly = breakdown(eligible.annotate(month=TruncMonth("realized_at", tzinfo=zone)), ["month"], 1200)
        yearly = breakdown(eligible.annotate(year=TruncYear("realized_at", tzinfo=zone)), ["year"], 200)
        by_day = breakdown(eligible.annotate(day=ExtractIsoWeekDay("realized_at", tzinfo=zone)), ["day"], 7)
        by_hour = breakdown(eligible.annotate(hour=ExtractHour("realized_at", tzinfo=zone)), ["hour"], 24)
        extra = {"by_asset": by_asset, "monthly": monthly, "yearly": yearly, "by_day": by_day, "by_hour": by_hour}
    return {"scope": metadata, "metrics": result, "currencies": currencies[:250], "currencies_truncated": len(currencies) > 250,
        "normalized_max_drawdown_r": number(normalized_dd), "series": series,
        "series_truncated": len(buckets) > 2000, "period": period,
        "by_journal": by_journal, **extra,
        "units": {"performance": "R", "win_rate": "percent", "money": "by_currency"},
        "metric_availability": {
            "r_metrics": {"available": result["r_eligible_count"] > 0, "eligible_count": result["r_eligible_count"], "reason": None if result["r_eligible_count"] else "No closed trades with recorded R."},
            "profit_factor_r": {"available": result["profit_factor_r"] is not None, "reason": None if result["profit_factor_r"] is not None else "No negative realized R in the eligible sample."},
        },
        "unavailable": {"percentage_return": "No cross-journal capital/cash-flow methodology.", "financial_equity": "No combined account capital history or currency conversion.", "financial_drawdown": "Normalized R drawdown is not account financial drawdown.", "setup_comparison": "Setup identifiers and meanings are journal-specific."},
        "methodology": "Normalized realized R; trades with recorded R, by exit date (entry date when no exit is recorded) then trade ID; zero initial baseline. Win rate denominator includes eligible wins/losses/break-even, with each journal's threshold and manual overrides. Profit factor uses positive/negative recorded realized R, independently of manual outcome labels. Date filters select entry timestamps in the requested timezone; buckets use exit timestamps, or entry timestamps when no exit is recorded."}
