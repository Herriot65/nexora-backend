from decimal import Decimal

import pytest
from rest_framework.test import APIClient
from tests.factories import JournalFactory, TradeFactory, UserFactory


@pytest.mark.django_db
def test_archive_restore_preserves_history_and_configuration():
    journal = JournalFactory(currency="EUR", starting_capital=Decimal("12345.67"), journal_type="backtest")
    trade = TradeFactory(journal=journal)
    original_trade = type(trade).objects.values().get(pk=trade.pk)
    client = APIClient()
    client.force_authenticate(journal.user)
    url = f"/api/journals/{journal.pk}/"
    before = client.get(url).data
    assert before["is_archived"] is False
    for archived in (True, True, False):
        response = client.patch(url, {"is_archived": archived}, format="json")
        assert response.status_code == 200
        assert response.data["is_archived"] is archived
        journal.refresh_from_db()
        trade.refresh_from_db()
        assert journal.trades.count() == 1
        assert type(trade).objects.values().get(pk=trade.pk) == original_trade
        assert all(response.data[key] == before[key] for key in ("id", "currency", "starting_capital", "journal_type", "break_even_method", "break_even_value"))
    assert client.get(f"/api/journals/{journal.pk}/trades/").status_code == 200


@pytest.mark.django_db
def test_archival_and_restoration_enforce_ownership():
    journal = JournalFactory()
    client = APIClient()
    client.force_authenticate(UserFactory())
    url = f"/api/journals/{journal.pk}/"
    for archived in (True, False):
        assert client.patch(url, {"is_archived": archived}, format="json").status_code == 404
    journal.refresh_from_db()
    assert journal.is_archived is False
    response = client.get("/api/journals/")
    rows = response.data if isinstance(response.data, list) else response.data["results"]
    assert journal.pk not in [item["id"] for item in rows]
