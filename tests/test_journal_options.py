"""Step 3 of the field model plan: trend, session and timeframe lists live on the server, per journal."""
import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from rest_framework.test import APIClient

from core.models import JournalOption
from tests.factories import JournalFactory, TradeFactory


@pytest.fixture
def journal():
    return JournalFactory()


@pytest.fixture
def client(journal):
    api = APIClient()
    api.force_authenticate(journal.user)
    return api


def url(journal, pk=None):
    return f"/api/journals/{journal.pk}/options/" + (f"{pk}/" if pk else "")


def by_kind(data, kind):
    return [(row["value"], row["label"], row["is_archived"]) for row in data if row["kind"] == kind]


@pytest.mark.django_db
def test_a_journal_starts_with_the_defaults_and_its_trade_values(client, journal):
    TradeFactory(journal=journal, session="Asia", entry_timeframe="M3", trend_direction="BULLISH")
    data = client.get(url(journal)).data
    assert by_kind(data, "trend") == [("BULLISH", "Bullish", False), ("BEARISH", "Bearish", False), ("RANGE", "Range", False)]
    assert [value for value, _, _ in by_kind(data, "session")] == ["Asian", "London", "New York", "London/NY Overlap", "Pre-Market", "Asia"]
    assert "M3" in [value for value, _, _ in by_kind(data, "timeframe")]
    assert by_kind(client.get(url(journal), {"kind": "trend"}).data, "trend") == by_kind(data, "trend")
    assert client.get(url(journal), {"kind": "colour"}).status_code == 400
    # Reading again adds nothing, and a value saved later is picked up.
    assert len(client.get(url(journal)).data) == len(data)
    TradeFactory(journal=journal, session="Sydney")
    assert "Sydney" in [value for value, _, _ in by_kind(client.get(url(journal)).data, "session")]


@pytest.mark.django_db
def test_renaming_keeps_the_value_so_old_trades_follow(client, journal):
    trade = TradeFactory(journal=journal, session="London")
    london = next(row for row in client.get(url(journal)).data if row["value"] == "London")
    renamed = client.patch(url(journal, london["id"]), {"label": "LDN open"}, format="json")
    assert renamed.status_code == 200 and renamed.data["value"] == "London" and renamed.data["label"] == "LDN open"
    trade.refresh_from_db()
    assert trade.session == "London"
    assert client.patch(url(journal, london["id"]), {"label": "New York"}, format="json").status_code == 400
    assert client.patch(url(journal, london["id"]), {"value": "X"}, format="json").status_code == 400
    assert client.patch(url(journal, london["id"]), {"label": "x" * 51}, format="json").status_code == 400


@pytest.mark.django_db
def test_removing_archives_and_adding_back_restores(client, journal):
    rows = client.get(url(journal), {"kind": "trend"}).data
    rng = next(row for row in rows if row["value"] == "RANGE")
    assert client.patch(url(journal, rng["id"]), {"is_archived": True}, format="json").data["is_archived"] is True
    assert client.delete(url(journal, rng["id"])).status_code == 405
    restored = client.post(url(journal), {"kind": "trend", "label": "Sideways", "value": "range"}, format="json")
    assert restored.status_code == 200 and restored.data["id"] == rng["id"] and restored.data["label"] == "Sideways" and not restored.data["is_archived"]


@pytest.mark.django_db
def test_adding_choices_is_validated(client, journal):
    created = client.post(url(journal), {"kind": "timeframe", "label": "H2"}, format="json")
    assert created.status_code == 201 and created.data["value"] == "H2"
    assert client.post(url(journal), {"kind": "timeframe", "label": "h2"}, format="json").status_code == 400
    assert client.post(url(journal), {"kind": "trend", "label": "bullish"}, format="json").status_code == 400
    assert client.post(url(journal), {"kind": "timeframe", "label": "TOO-LONG-NAME"}, format="json").status_code == 400
    assert client.post(url(journal), {"kind": "mood", "label": "Calm"}, format="json").status_code == 400
    assert client.post(url(journal), {"kind": "session", "label": " "}, format="json").status_code == 400


@pytest.mark.django_db
def test_lists_belong_to_one_journal(client, journal):
    other = JournalFactory()
    client.post(url(journal), {"kind": "session", "label": "Mine"}, format="json")
    assert client.get(url(other)).status_code == 404
    foreign = JournalOption.objects.create(journal=other, kind="session", value="Theirs", label="Theirs")
    assert client.patch(url(journal, foreign.pk), {"label": "Hijack"}, format="json").status_code == 404
    second = JournalFactory(user=journal.user)
    assert "Mine" not in [row["value"] for row in client.get(url(second)).data]


@pytest.mark.django_db(transaction=True)
def test_migration_seeds_defaults_and_trade_values():
    journal = JournalFactory()
    TradeFactory(journal=journal, session="Asia", reference_timeframe="M2", trend_direction="BULLISH")
    latest = [("core", "0027_journal_capital_and_break_even")]
    try:
        MigrationExecutor(connection).migrate([("core", "0021_dropdown_option_ids")])
        MigrationExecutor(connection).migrate(latest)
        rows = JournalOption.objects.filter(journal=journal)
        assert list(rows.filter(kind="trend").values_list("value", "label")) == [("BULLISH", "Bullish"), ("BEARISH", "Bearish"), ("RANGE", "Range")]
        assert rows.filter(kind="session", value="Asia").exists() and rows.filter(kind="timeframe", value="M2").exists()
        assert rows.filter(kind="session").count() == 6
    finally:
        MigrationExecutor(connection).migrate(latest)
