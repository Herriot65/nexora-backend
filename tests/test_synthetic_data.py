from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from core.models import Asset, Trade
from tests.factories import AssetFactory, JournalFactory, TradeFactory, UserFactory


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def journal(user):
    return JournalFactory(user=user)


@pytest.fixture
def client(user):
    api_client = APIClient()
    api_client.force_authenticate(user=user)
    return api_client


@pytest.mark.django_db
def test_enable_generates_synthetic_trades(client, journal):
    response = client.post(f"/api/journals/{journal.id}/synthetic-data/")

    assert response.status_code == 201
    assert response.data["enabled"] is True
    assert response.data["trades_created"] > 0

    journal.refresh_from_db()
    assert journal.synthetic_data_enabled is True
    assert journal.trades.filter(is_synthetic=True).exists()
    assert journal.trades.filter(is_synthetic=False).count() == 0


@pytest.mark.django_db
def test_enable_is_blocked_when_journal_has_trades(client, journal):
    TradeFactory(journal=journal, pnl_r=Decimal("1.00"))

    response = client.post(f"/api/journals/{journal.id}/synthetic-data/")

    assert response.status_code == 400
    assert "no existing trades" in response.data["error"]
    assert not journal.trades.filter(is_synthetic=True).exists()


@pytest.mark.django_db
def test_disable_removes_synthetic_trades_and_catalog(client, journal):
    client.post(f"/api/journals/{journal.id}/synthetic-data/")
    assert Trade.objects.filter(journal=journal, is_synthetic=True).exists()
    assert Asset.objects.filter(journal=journal).exists()

    response = client.delete(f"/api/journals/{journal.id}/synthetic-data/")

    assert response.status_code == 200
    assert response.data["enabled"] is False
    assert not Trade.objects.filter(journal=journal).exists()
    assert not Asset.objects.filter(journal=journal).exists()

    journal.refresh_from_db()
    assert journal.synthetic_data_enabled is False
    assert journal.synthetic_catalog_ids == {}

    status_response = client.get(f"/api/journals/{journal.id}/synthetic-data/")
    assert status_response.data == {
        "enabled": False,
        "trade_count": 0,
        "can_enable": True,
    }


@pytest.mark.django_db
def test_disable_keeps_real_trades_added_while_enabled(client, journal):
    client.post(f"/api/journals/{journal.id}/synthetic-data/")

    real_asset = AssetFactory(journal=journal, symbol="REALPAIR")
    real_trade = TradeFactory(journal=journal, asset=real_asset, pnl_r=Decimal("2.00"))

    client.delete(f"/api/journals/{journal.id}/synthetic-data/")

    assert Trade.objects.filter(journal=journal).count() == 1
    assert Trade.objects.filter(pk=real_trade.pk).exists()


# Sample data looks like a real journal (review of 2026-12-26): it fills only the fields the form
# shows and the trader kept, earns a modest edge with losing runs, and is measured like real trades.
from core.models import EmotionTag, MistakeTag, SetupTag  # noqa: E402


def show(user, journal, *fields):
    user.entry_configuration = {"journals": {str(journal.id): {field: {"visible": True, "shown": True} for field in fields}}}
    user.save(update_fields=["entry_configuration"])


@pytest.mark.django_db
def test_a_core_only_journal_gets_core_fields_only(client, journal):
    client.post(f"/api/journals/{journal.id}/synthetic-data/")
    trades = Trade.objects.filter(journal=journal)
    assert trades.count() > 200
    assert not trades.exclude(setup=None).exists() and not trades.exclude(session=None).exists()
    assert not trades.exclude(notes=None).exists() and not trades.exclude(commission=None).exists()
    assert not SetupTag.objects.filter(journal=journal).exists() and not EmotionTag.objects.filter(journal=journal).exists()
    assert trades.filter(exit_datetime=None).count() == 3


@pytest.mark.django_db
def test_shown_fields_are_filled_and_deleted_ones_stay_empty(client, user, journal):
    show(user, journal, "setup", "session", "emotions", "mistakes", "trade_score", "reference_timeframe", "notes")
    journal.deleted_fields = ["notes", "mistakes"]
    journal.save(update_fields=["deleted_fields"])
    client.post(f"/api/journals/{journal.id}/synthetic-data/")
    trades = Trade.objects.filter(journal=journal)
    closed = trades.exclude(exit_datetime=None)
    assert not closed.filter(setup=None).exists() and not closed.filter(trade_score=None).exists()
    assert set(trades.values_list("session", flat=True)) == {"London", "New York", "Asian"}
    assert set(trades.values_list("reference_timeframe", flat=True)) <= {"H4", "D1"}
    assert EmotionTag.objects.filter(journal=journal).exists()
    # Deleted fields are neither filled nor given their lists back.
    assert not trades.exclude(notes=None).exists() and not MistakeTag.objects.filter(journal=journal).exists()
    assert not trades.exclude(commission=None).exists()  # Not shown on the form.


def _stats(journal):
    results = [float(r) for r in Trade.objects.filter(journal=journal).exclude(pnl_r=None).order_by("entry_datetime").values_list("pnl_r", flat=True)]
    streak = longest = 0
    equity = peak = drawdown = 0.0
    for r in results:
        streak = streak + 1 if r < -0.15 else 0
        longest = max(longest, streak)
        equity += r
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return results, longest, drawdown


@pytest.mark.django_db
def test_results_show_a_modest_edge_with_losing_runs_and_near_flat_trades(client, journal):
    client.post(f"/api/journals/{journal.id}/synthetic-data/")
    results, longest, drawdown = _stats(journal)
    expectancy = sum(results) / len(results)
    wins = sum(r > 0.15 for r in results) / len(results)
    assert 0.0 < expectancy < 0.35, expectancy
    assert 0.33 < wins < 0.55, wins
    assert longest >= 4 and drawdown >= 5, (longest, drawdown)
    flat = [r for r in results if -0.15 <= r <= 0.15]
    assert len(flat) > len(results) * 0.05 and any(r != 0 for r in flat)


@pytest.mark.django_db
def test_balance_mode_measures_sample_trades_against_the_running_balance(client, journal):
    journal.starting_capital = Decimal("10000")
    journal.risk_capital = "balance"
    journal.save(update_fields=["starting_capital", "risk_capital"])
    client.post(f"/api/journals/{journal.id}/synthetic-data/")
    trades = list(Trade.objects.filter(journal=journal).order_by("entry_datetime"))
    assert trades[0].capital_basis == Decimal("10000")
    assert len({trade.capital_basis for trade in trades}) > 50
    last = trades[-1]
    realized = sum(t.pnl_amount for t in trades if t.pnl_amount is not None and t.exit_datetime < last.entry_datetime)
    assert last.capital_basis == Decimal("10000") + realized
    assert last.risk_amount == (last.capital_basis * last.risk_percent / 100).quantize(Decimal("0.000001"))
