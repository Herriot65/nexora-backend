"""A built-in field's type changes by copying its values into a new custom field; its columns stay."""
from decimal import Decimal

import pytest

from core.models import JournalOption, Trade, TradeCustomField
from tests.factories import EmotionTagFactory, SetupTagFactory, TradeFactory
from tests.test_custom_field_types import client, journal  # noqa: F401


def convert(client, journal, **data):
    return client.post(f"/api/journals/{journal.pk}/custom-fields/from-built-in/", data, format="json")


def values(journal, field_id):
    return [trade.custom_fields.get(str(field_id)) for trade in Trade.objects.filter(journal=journal).order_by("id")]


@pytest.mark.django_db
def test_session_becomes_text_and_keeps_its_column(client, journal):
    JournalOption.objects.create(journal=journal, kind="session", value="LDN", label="London")
    first = TradeFactory(journal=journal, session="LDN")
    TradeFactory(journal=journal, session=None)
    response = convert(client, journal, field="session", field_type="text", label="Session", trade=first.pk)
    assert response.status_code == 201, response.data
    assert response.data["section"] == "setup" and response.data["value"] == "London"
    assert values(journal, response.data["id"]) == ["London", None]
    assert Trade.objects.get(pk=first.pk).session == "LDN"


@pytest.mark.django_db
def test_emotions_become_a_dropdown_only_with_a_yes(client, journal):
    calm, rushed = EmotionTagFactory(journal=journal, label="Calm"), EmotionTagFactory(journal=journal, label="Rushed")
    one, two = TradeFactory(journal=journal), TradeFactory(journal=journal)
    one.emotions.set([calm])
    two.emotions.set([calm, rushed])
    response = convert(client, journal, field="emotions", field_type="select", label="Mood")
    assert response.status_code == 409 and response.data["lost"] == 1
    assert not TradeCustomField.objects.filter(journal=journal, label="Mood").exists()
    response = convert(client, journal, field="emotions", field_type="select", label="Mood", clear_values=True)
    assert response.status_code == 201
    field = TradeCustomField.objects.get(pk=response.data["id"])
    labels = {item["id"]: item["label"] for item in field.options}
    assert {"Calm", "Rushed"} <= set(labels.values())
    stored = values(journal, field.pk)
    assert labels[stored[0]] == "Calm" and stored[1] is None
    assert list(Trade.objects.get(pk=two.pk).emotions.values_list("label", flat=True).order_by("label")) == ["Calm", "Rushed"]


@pytest.mark.django_db
def test_setup_to_multiselect_and_commission_to_text(client, journal):
    TradeFactory(journal=journal, setup=SetupTagFactory(journal=journal, label="Breakout"), commission=Decimal("3.50"))
    response = convert(client, journal, field="setup", field_type="multiselect", label="Setups")
    assert response.status_code == 201
    field = TradeCustomField.objects.get(pk=response.data["id"])
    assert [field.options[0]["id"]] == values(journal, field.pk)[0]
    response = convert(client, journal, field="commission", field_type="text", label="Fees")
    assert response.status_code == 201 and values(journal, response.data["id"]) == ["3.5"]


@pytest.mark.django_db
def test_notes_become_text(client, journal):
    TradeFactory(journal=journal, notes="Calm\nday")
    response = convert(client, journal, field="notes", field_type="text", label="Notes")
    assert response.status_code == 201 and values(journal, response.data["id"]) == ["Calm\nday"]


@pytest.mark.django_db
@pytest.mark.parametrize("data", [
    {"field": "pnl_r", "field_type": "text", "label": "PnL"},
    {"field": "screenshots", "field_type": "text", "label": "Shots"},
    {"field": "session", "field_type": "select", "label": "Session"},
    {"field": "session", "field_type": "formula", "label": "Session"},
])
def test_core_fields_and_same_type_are_refused(client, journal, data):
    assert convert(client, journal, **data).status_code == 400
