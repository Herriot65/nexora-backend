"""Owner-validated read scopes shared by global trades and analytics."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db.models import Case, CharField, Q, Value, When
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from .models import Journal, Trade
from .services import _status_filters, be_threshold_amount, be_threshold_r


def resolve_scope(request, *, performance=False):
    params = request.query_params
    scope = params.get("journal", "all")
    kind = params.get("journal_type", "trading")
    if kind not in ("trading", "backtest", "all") or (performance and scope == "all" and kind == "all"):
        raise ValidationError({"journal_type": "Select trading or backtest for performance; all is supported for trade browsing."})
    include = params.get("include_synthetic", "false")
    if include not in ("true", "false"):
        raise ValidationError({"include_synthetic": "Use true or false."})
    try:
        zone = ZoneInfo(params.get("tz", request.user.timezone or "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        raise ValidationError({"tz": "Use a valid IANA timezone."})
    owned = Journal.objects.filter(user=request.user)
    if scope == "all":
        owned = owned.filter(is_archived=False)
        if kind != "all":
            owned = owned.filter(journal_type=kind)
        journals = list(owned)
    else:
        if not scope.isdecimal() or int(scope) <= 0:
            raise ValidationError({"journal": "Use all or a positive journal ID."})
        journals = [get_object_or_404(owned, pk=scope)]
        kind = journals[0].journal_type  # Explicit journal identity overrides the global type preference.
    qs = Trade.objects.filter(journal_id__in=[j.pk for j in journals])
    if include != "true":
        qs = qs.filter(is_synthetic=False)
    # Reuse the exact journal threshold conversion and manual-override predicates.
    groups = {name: Q(pk__in=[]) for name in ("wins", "losses", "break_even")}
    for journal in journals:
        for name, condition in _status_filters(be_threshold_r(journal), be_threshold_amount(journal)).items():
            groups[name] |= Q(journal_id=journal.pk) & condition
    qs = qs.annotate(scope_status=Case(
        When(exit_datetime__isnull=True, pnl_r__isnull=True, pnl_amount__isnull=True, then=Value("OPEN")),
        When(pnl_r__isnull=True, pnl_amount__isnull=True, then=Value("UNKNOWN")),
        When(groups["wins"], then=Value("WIN")),
        When(groups["losses"], then=Value("LOSS")),
        default=Value("BE"), output_field=CharField(),
    ))
    for key in ("asset", "setup"):
        if params.get(key):
            if not params[key].isdecimal():
                raise ValidationError({key: "Use a catalog ID, not a shared name."})
            qs = qs.filter(**{f"{key}_id": params[key]})
    status = params.get("status", "")
    if status:
        if status not in ("OPEN", "WIN", "LOSS", "BE", "UNKNOWN"):
            raise ValidationError({"status": "Invalid outcome filter."})
        qs = qs.filter(scope_status=status)
    if params.get("search"):
        qs = qs.filter(Q(asset__symbol__icontains=params["search"]) | Q(notes__icontains=params["search"]) | Q(journal__name__icontains=params["search"]))
    for key in ("side", "session", "trend_direction"):
        if params.get(key):
            qs = qs.filter(**{key: params[key]})
    dates = {}
    for key, lookup in (("start", "gte"), ("end", "lt")):
        if not params.get(key):
            continue
        try:
            parsed = date.fromisoformat(params[key])
            dates[key] = parsed
            boundary = parsed + timedelta(days=1) if key == "end" else parsed
            qs = qs.filter(**{f"entry_datetime__{lookup}": datetime.combine(boundary, time.min, tzinfo=zone)})
        except (ValueError, OverflowError):
            raise ValidationError({key: "Use an ISO date."})
    if dates.get("start", date.min) > dates.get("end", date.max):
        raise ValidationError({"end": "End must not precede start."})
    return qs, journals, {"journal": scope, "journal_type": kind, "include_synthetic": include == "true", "tz": str(zone), "archived": any(j.is_archived for j in journals), "filters": dict(params)}, zone
