from tests.coach_sse import stream_reply
import json
from datetime import datetime, timezone as dt_timezone
from unittest.mock import patch

import pytest

from core.coach import CoachUnavailable, generate_reply, tools_for
from core.coach_scope import resolve_scope
from tests.factories import JournalFactory, TradeFactory


def now(value="2026-11-27T12:00:00+00:00"):
    return datetime.fromisoformat(value)


@pytest.mark.parametrize("period,start,end", [
    ("today", "2026-11-27", "2026-11-27"),
    ("yesterday", "2026-11-26", "2026-11-26"),
    ("last_week", "2026-11-16", "2026-11-22"),
    ("this_week", "2026-11-23", "2026-11-27"),
    ("last_month", "2026-10-01", "2026-10-31"),
    ("this_month", "2026-11-01", "2026-11-27"),
    ("last_7_days", "2026-11-21", "2026-11-27"),
    ("last_30_days", "2026-10-29", "2026-11-27"),
])
def test_calendar_and_rolling_periods(period, start, end):
    scope = resolve_scope({"period": period}, {"timezone": "Africa/Tunis"}, now())
    assert (scope["start_date"], scope["end_date"]) == (start, end)


@pytest.mark.parametrize("moment,zone,expected", [
    ("2026-11-27T23:30:00+00:00", "Africa/Tunis", "2026-11-28"),
    ("2026-11-27T00:30:00+00:00", "America/New_York", "2026-11-26"),
])
def test_local_date_not_utc_date(moment, zone, expected):
    assert resolve_scope({"period": "today"}, {"timezone": zone}, now(moment))["start_date"] == expected


@pytest.mark.parametrize("moment,expected", [
    ("2027-01-03T12:00:00+00:00", ("2026-12-01", "2026-12-31")),
    ("2028-03-01T12:00:00+00:00", ("2028-02-01", "2028-02-29")),
])
def test_previous_month_year_and_leap_boundaries(moment, expected):
    scope = resolve_scope({"period": "last_month"}, {}, now(moment))
    assert (scope["start_date"], scope["end_date"]) == expected


def test_recent_ignores_old_filters_and_followup_reuses_explicit_scope():
    stale = {"period": "custom", "start_date": "2020-01-01", "end_date": "2020-01-02", "trade_status": "WIN", "instrument": "EURUSD"}
    recent = resolve_scope({"period": "recent"}, stale, now())
    assert recent["trade_status"] == "all" and recent["instrument"] == ""
    assert "start_date" not in recent
    previous = resolve_scope({"period": "previous", "trade_status": "LOSS"}, stale, now(), recent)
    assert previous["period"] == "recent" and previous["trade_status"] == "LOSS"
    selected = resolve_scope({"period": "selected"}, stale, now())
    assert selected["start_date"] == "2020-01-01" and selected["trade_status"] == "WIN"
    with pytest.raises(ValueError):
        resolve_scope({"period": "previous"}, {}, now())


@pytest.mark.parametrize("arguments", [
    {"period": "all_time"}, {"period": "recent", "recent_count": 10000},
    {"period": "recent", "recent_count": True}, {"period": "trade", "trade_id": -1},
    {"period": "custom", "start_date": "2026-11-20", "end_date": "2026-11-01"},
    {"period": "custom", "start_date": "2020-01-01", "end_date": "2026-11-01"},
])
def test_invalid_scopes_are_rejected(arguments):
    with pytest.raises(ValueError):
        resolve_scope(arguments, {}, now())


@pytest.mark.django_db
def test_recent_statistics_and_records_share_same_subset_and_ownership():
    journal = JournalFactory()
    old = TradeFactory(journal=journal, entry_datetime=now("2020-01-01T12:00:00+00:00"))
    latest = TradeFactory(journal=journal, entry_datetime=now("2026-11-27T10:00:00+00:00"))
    foreign = TradeFactory(entry_datetime=now("2026-11-27T11:00:00+00:00"))
    scope = resolve_scope({"period": "recent", "recent_count": 1}, {}, now())
    execute, evidence, _ = tools_for(journal, scope, now())
    assert [row["id"] for row in execute("get_trades", {})["trades"]] == [latest.pk]
    assert execute("get_statistics", {})["statistics"]["total_trades"] == 1
    execute, _, _ = tools_for(journal, resolve_scope({"period": "trade", "trade_id": foreign.pk}, {}, now()), now())
    assert execute("get_trades", {})["trades"] == []
    execute, _, _ = tools_for(journal, resolve_scope({"period": "trade", "trade_id": old.pk}, {}, now()), now())
    assert execute("get_trades", {})["trades"][0]["id"] == old.pk


def tool(name, arguments, id="call"):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": id, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}]}


def response(message):
    return stream_reply(message)


@pytest.mark.django_db
def test_greeting_does_not_query_journal_or_apply_report_sections(settings):
    settings.COACH_API_KEY = "test"
    journal = JournalFactory()
    with patch("core.coach.httpx.Client") as provider, patch("core.coach.tools_for") as journal_tools:
        provider.return_value.__enter__.return_value.stream.return_value = response({"role": "assistant", "content": "Hi! How can I help?"})
        result = generate_reply(journal, "Hi", {"period": "week", "sections": ["mistakes", "actions"]})
    journal_tools.assert_not_called()
    assert result["scope"] is None and result["evidence"] == []


@pytest.mark.django_db
def test_scope_gate_calendar_context_and_invalid_citation_repair(settings):
    from copy import deepcopy
    settings.COACH_API_KEY = "test"
    journal = JournalFactory()
    trade = TradeFactory(journal=journal, entry_datetime=now("2026-11-18T12:00:00+00:00"))
    messages = [tool("get_trades", {}, "early"), tool("resolve_scope", {"period": "last_week"}, "scope"), tool("get_trades", {}, "trades"), {"role": "assistant", "content": "Review [Trade #999999]."}, {"role": "assistant", "content": f"Review [Trade #{trade.pk}]."}]
    requests = []
    def reply(*args, **kwargs):
        requests.append(deepcopy(kwargs["json"]))
        return response(messages[len(requests)-1])
    with patch("core.coach.httpx.Client") as provider, patch("core.coach.timezone.now", return_value=now()):
        provider.return_value.__enter__.return_value.stream.side_effect = reply
        result = generate_reply(journal, "Review last week", {"period": "day", "trade_status": "WIN", "timezone": "Africa/Tunis"}, history=[{"role": "assistant", "content": "Trade #999999 won last January."}])
    assert requests[0]["tools"][0]["function"]["name"] == "resolve_scope"
    early = requests[1]["messages"][-1]
    assert "resolve_scope before" in early["content"]
    assert "2026-11-27" in requests[0]["messages"][0]["content"]
    assert result["scope"]["start_date"] == "2026-11-16"
    assert result["scope"]["end_date"] == "2026-11-22"
    assert result["scope"]["trade_status"] == "all"
    assert [item["id"] for item in result["evidence"]] == [trade.pk]
    assert "999999" not in result["output"]


@pytest.mark.django_db
def test_repeated_unknown_trade_citation_fails_closed(settings):
    settings.COACH_API_KEY = "test"
    with patch("core.coach.httpx.Client") as provider:
        provider.return_value.__enter__.return_value.stream.return_value = response({"role": "assistant", "content": "Trade #999999 lost."})
        with pytest.raises(CoachUnavailable) as failure:
            generate_reply(JournalFactory(), "Review", {})
    assert failure.value.code == "coach_evidence_mismatch"
