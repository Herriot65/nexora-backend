"""Step 2 of the field model plan: dropdown choices have stable IDs and trades store the ID."""
import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from rest_framework.test import APIClient

from core import field_options
from core.models import TradeCustomField, Trade
from tests.factories import AssetFactory, JournalFactory, TradeFactory


@pytest.fixture
def journal():
    return JournalFactory()


@pytest.fixture
def client(journal):
    api = APIClient()
    api.force_authenticate(journal.user)
    return api


def make_field(client, journal, options=("Target hit", "Stopped out")):
    response = client.post(f"/api/journals/{journal.pk}/custom-fields/", {"section": "performance", "label": "Outcome", "field_type": "select", "options": list(options)}, format="json")
    assert response.status_code == 201
    return response.data


def trade_with(client, journal, field, value):
    asset = AssetFactory(journal=journal)
    payload = {"asset_id": asset.id, "side": "BUY", "entry_datetime": "2026-06-01T10:00:00Z", "exit_datetime": "2026-06-01T11:00:00Z",
               "risk_percent": "1.00", "pnl_r": "1.00", "emotion_ids": [], "mistake_ids": [], "custom_fields": {str(field["id"]): value}}
    response = client.post(f"/api/journals/{journal.pk}/trades/", payload, format="json")
    assert response.status_code == 201, response.data
    return response.data


@pytest.mark.django_db
def test_new_options_get_ids_and_trades_store_the_id(client, journal):
    field = make_field(client, journal)
    ids = [option["id"] for option in field["options"]]
    assert all(option_id.startswith("o_") for option_id in ids) and len(set(ids)) == 2
    assert [option["label"] for option in field["options"]] == ["Target hit", "Stopped out"]
    by_id = trade_with(client, journal, field, ids[0])
    by_label = trade_with(client, journal, field, "stopped out")
    assert by_id["custom_fields"][str(field["id"])] == ids[0]
    assert by_label["custom_fields"][str(field["id"])] == ids[1]
    response = client.post(f"/api/journals/{journal.pk}/trades/", {**{"asset_id": AssetFactory(journal=journal).id, "side": "BUY", "entry_datetime": "2026-06-01T10:00:00Z", "risk_percent": "1.00", "emotion_ids": [], "mistake_ids": []}, "custom_fields": {str(field["id"]): "o_unknown"}}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_renaming_a_choice_renames_it_on_past_trades(client, journal):
    field = make_field(client, journal)
    target, stopped = field["options"]
    trade = trade_with(client, journal, field, target["id"])
    url = f"/api/journals/{journal.pk}/custom-fields/{field['id']}/"
    renamed = client.patch(url, {"options": [{"id": target["id"], "label": "Take profit"}, stopped]}, format="json")
    assert renamed.status_code == 200
    assert [(o["id"], o["label"]) for o in renamed.data["options"]] == [(target["id"], "Take profit"), (stopped["id"], "Stopped out")]
    assert Trade.objects.get(pk=trade["id"]).custom_fields[str(field["id"])] == target["id"]


@pytest.mark.django_db
def test_removing_a_used_choice_archives_it_and_old_trades_keep_it(client, journal):
    field = make_field(client, journal)
    target, stopped = field["options"]
    trade = trade_with(client, journal, field, target["id"])
    url = f"/api/journals/{journal.pk}/custom-fields/{field['id']}/"
    response = client.patch(url, {"options": [stopped]}, format="json")
    assert [(o["id"], o["archived"]) for o in response.data["options"]] == [(stopped["id"], False), (target["id"], True)]
    trade_url = f"/api/journals/{journal.pk}/trades/{trade['id']}/"
    # The trade that already holds it can keep it; a new trade cannot pick it.
    assert client.patch(trade_url, {"notes": "kept", "custom_fields": {str(field["id"]): target["id"]}}, format="json").status_code == 200
    second = TradeFactory(journal=journal)
    assert client.patch(f"/api/journals/{journal.pk}/trades/{second.pk}/", {"custom_fields": {str(field["id"]): target["id"]}}, format="json").status_code == 400
    # Unused choices are simply dropped, and adding the old name back restores the same ID.
    restored = client.patch(url, {"options": [stopped, "Target hit"]}, format="json")
    assert [(o["id"], o["archived"]) for o in restored.data["options"]] == [(stopped["id"], False), (target["id"], False)]
    unused = client.patch(url, {"options": ["Target hit"]}, format="json")
    assert [o["label"] for o in unused.data["options"]] == ["Target hit"]


@pytest.mark.django_db
def test_option_edits_are_validated(client, journal):
    field = make_field(client, journal)
    url = f"/api/journals/{journal.pk}/custom-fields/{field['id']}/"
    for options in [["A", "a"], [" "], ["A" * 101], ["A"] * 101, None, "A", [{"id": "o_missing", "label": "X"}], [{"id": 5, "label": "X"}],
                    [field["options"][0], {"id": field["options"][0]["id"], "label": "Again"}]]:
        assert client.patch(url, {"options": options}, format="json").status_code == 400, options


def test_merge_and_resolve_handle_legacy_string_options():
    legacy = ["Trending", "Ranging"]
    assert field_options.resolve(legacy, "Trending") == "Trending"
    merged = field_options.merge(legacy, ["Trending", "Volatile"], used_ids={"Ranging"})
    assert [(o["label"], o["archived"]) for o in merged] == [("Trending", False), ("Volatile", False), ("Ranging", True)]
    assert merged[0]["id"] == "Trending" and merged[1]["id"].startswith("o_")
    assert field_options.resolve(merged, "Ranging") is None
    assert field_options.resolve(merged, "Ranging", current="Ranging") == "Ranging"


@pytest.mark.django_db(transaction=True)
def test_migration_converts_options_and_trade_values_and_reverses_cleanly():
    journal = JournalFactory()
    field = TradeCustomField.objects.create(journal=journal, section="setup", label="Market", field_type="select", options=["Trending", "Ranging"])
    empty = TradeCustomField.objects.create(journal=journal, section="setup", label="Empty", field_type="select", options=[])
    text = TradeCustomField.objects.create(journal=journal, section="notes", label="Comment", field_type="text")
    key, empty_key, text_key = str(field.pk), str(empty.pk), str(text.pk)
    kept = TradeFactory(journal=journal, custom_fields={key: "Trending", text_key: "Trending", "999": "Other"})
    orphan = TradeFactory(journal=journal, custom_fields={key: "Old choice", empty_key: "Loose"})
    blank = TradeFactory(journal=journal, custom_fields={key: None})
    before = {trade.pk: dict(trade.custom_fields) for trade in [kept, orphan, blank]}
    latest = [("core", "0027_journal_capital_and_break_even")]
    try:
        MigrationExecutor(connection).migrate([("core", "0020_journal_entry_defaults")])
        TradeCustomField.objects.filter(pk=field.pk).update(options=["Trending", "Ranging"])
        TradeCustomField.objects.filter(pk=empty.pk).update(options=[])
        for trade in [kept, orphan, blank]:
            Trade.objects.filter(pk=trade.pk).update(custom_fields=before[trade.pk])
        MigrationExecutor(connection).migrate(latest)
        options = TradeCustomField.objects.get(pk=field.pk).options
        assert [(o["label"], o["archived"]) for o in options] == [("Trending", False), ("Ranging", False), ("Old choice", True)]
        ids = {o["label"]: o["id"] for o in options}
        assert all(option_id.startswith("o_") for option_id in ids.values())
        assert Trade.objects.get(pk=kept.pk).custom_fields == {key: ids["Trending"], text_key: "Trending", "999": "Other"}
        loose = TradeCustomField.objects.get(pk=empty.pk).options
        assert [(o["label"], o["archived"]) for o in loose] == [("Loose", True)]
        assert Trade.objects.get(pk=orphan.pk).custom_fields == {key: ids["Old choice"], empty_key: loose[0]["id"]}
        assert Trade.objects.get(pk=blank.pk).custom_fields == {key: None}
        # Reverse gives back the original data.
        MigrationExecutor(connection).migrate([("core", "0020_journal_entry_defaults")])
        assert TradeCustomField.objects.filter(pk=field.pk).values_list("options", flat=True).get() == ["Trending", "Ranging"]
        # Read only this column: trade columns added after 0020 do not exist at this migration.
        assert {trade.pk: Trade.objects.filter(pk=trade.pk).values_list("custom_fields", flat=True).get() for trade in [kept, orphan, blank]} == before
    finally:
        MigrationExecutor(connection).migrate(latest)
