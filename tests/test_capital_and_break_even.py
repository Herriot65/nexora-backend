"""The journal chooses the capital trades are measured against and the unit of its break-even
threshold (product decision, 2026-12-25)."""
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from core.models import Trade
from core.services import BreakEven
from tests.factories import AssetFactory, JournalFactory, UserFactory


@pytest.fixture
def setup():
    user = UserFactory()
    journal = JournalFactory(user=user, starting_capital=Decimal("10000"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client, journal, AssetFactory(journal=journal, symbol="EURUSD")


def post(client, journal, asset, entry, exit=None, **money):
    payload = {"asset_id": asset.id, "side": "BUY", "entry_datetime": entry, "exit_datetime": exit, "emotion_ids": [], **money}
    response = client.post(f"/api/journals/{journal.id}/trades/", payload, format="json")
    assert response.status_code == 201, response.data
    return response.data


def capital(trade_id):
    return Trade.objects.get(pk=trade_id).capital_basis


@pytest.mark.django_db
def test_balance_mode_measures_each_trade_against_the_balance_at_its_entry(setup):
    client, journal, asset = setup
    assert client.patch(f"/api/journals/{journal.id}/", {"risk_capital": "balance"}, format="json").status_code == 200
    first = post(client, journal, asset, "2026-06-01T10:00:00Z", "2026-06-01T12:00:00Z", risk_percent="1", pnl_amount="500")
    # Entered while the first trade was still open: the balance is still the starting capital.
    overlap = post(client, journal, asset, "2026-06-01T11:00:00Z", "2026-06-02T10:00:00Z", risk_percent="1", pnl_r="1")
    later = post(client, journal, asset, "2026-06-03T10:00:00Z", risk_percent="1", pnl_r="2")
    assert capital(first["id"]) == Decimal("10000") and capital(overlap["id"]) == Decimal("10000")
    # 10,000 + 500 + 1R of 100 = 10,600; 1% of it is 106 and 2R is 212.
    assert capital(later["id"]) == Decimal("10600")
    assert Decimal(later["risk_amount"]) == Decimal("106") and Decimal(later["pnl_amount"]) == Decimal("212")
    assert Decimal(client.get(f"/api/journals/{journal.id}/").data["current_balance"]) == Decimal("10812")
    # Changing an earlier result moves the balance of the trades after it.
    client.patch(f"/api/journals/{journal.id}/trades/{first['id']}/", {"pnl_amount": "-100"}, format="json")
    assert capital(later["id"]) == Decimal("10000")
    client.delete(f"/api/journals/{journal.id}/trades/{overlap['id']}/")
    assert capital(later["id"]) == Decimal("9900")


@pytest.mark.django_db
def test_switching_back_to_starting_capital_measures_trades_against_it_again(setup):
    client, journal, asset = setup
    client.patch(f"/api/journals/{journal.id}/", {"risk_capital": "balance"}, format="json")
    post(client, journal, asset, "2026-06-01T10:00:00Z", pnl_amount="1000")
    later = post(client, journal, asset, "2026-06-02T10:00:00Z", risk_percent="1", pnl_r="1")
    assert capital(later["id"]) == Decimal("11000")
    client.patch(f"/api/journals/{journal.id}/", {"risk_capital": "starting"}, format="json")
    assert capital(later["id"]) == Decimal("10000")
    assert Trade.objects.get(pk=later["id"]).pnl_amount == Decimal("100")


@pytest.mark.django_db
def test_money_risk_keeps_its_amount_when_the_balance_moves(setup):
    client, journal, asset = setup
    client.patch(f"/api/journals/{journal.id}/", {"risk_capital": "balance"}, format="json")
    post(client, journal, asset, "2026-06-01T10:00:00Z", pnl_amount="10000")
    later = post(client, journal, asset, "2026-06-02T10:00:00Z", risk_amount="200", pnl_amount="400")
    trade = Trade.objects.get(pk=later["id"])
    assert (trade.risk_amount, trade.pnl_amount, trade.pnl_r) == (Decimal("200"), Decimal("400"), Decimal("2"))
    assert trade.risk_percent == Decimal("1")  # 200 of a 20,000 balance


@pytest.mark.parametrize("method,value,cases", [
    # (pnl_r, pnl_amount, capital) -> status
    ("ratio", "0.2", [(("0.1", "10", "10000"), "BE"), (("0.5", "50", "10000"), "WIN"), ((None, "5", "10000"), "WIN")]),
    ("profit", "20", [(("0.1", "10", "10000"), "BE"), (("0.5", "50", "10000"), "WIN"), (("-3", None, None), "LOSS")]),
    ("percent", "0.3", [(("1", "25", "10000"), "BE"), (("1", "40", "10000"), "WIN"), (("-1", "-25", None), "LOSS")]),
])
@pytest.mark.django_db
def test_break_even_threshold_in_r_money_or_percent(method, value, cases):
    journal = JournalFactory(starting_capital=Decimal("10000"), break_even_method=method, break_even_value=Decimal(value))
    asset = AssetFactory(journal=journal)
    rule = BreakEven.of(journal)
    for (pnl_r, amount, basis), expected in cases:
        dec = lambda x: None if x is None else Decimal(x)
        assert rule.status(dec(pnl_r), dec(amount), dec(basis)) == expected, (method, pnl_r, amount, basis)
        trade = Trade.objects.create(journal=journal, asset=asset, side="BUY", entry_datetime="2026-06-01T10:00:00Z")
        Trade.objects.filter(pk=trade.pk).update(pnl_r=dec(pnl_r), pnl_amount=dec(amount), capital_basis=dec(basis))
        key = {"WIN": "wins", "LOSS": "losses", "BE": "break_even"}[expected]
        others = [k for k in ("wins", "losses", "break_even") if k != key]
        qs = Trade.objects.filter(pk=trade.pk)
        assert qs.filter(rule.filters()[key]).exists(), (method, pnl_r, amount, basis)
        assert not any(qs.filter(rule.filters()[k]).exists() for k in others)
