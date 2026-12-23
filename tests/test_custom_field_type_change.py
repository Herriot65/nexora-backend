"""Changing a custom field's type converts saved values and never clears one without a yes."""
import pytest

from core.models import Trade, TradeCustomField, TradeScreenshot
from tests.factories import JournalFactory
from tests.test_custom_field_types import client, journal, make_field, save  # noqa: F401


def change(client, journal, field, field_type, **extra):
    return client.patch(f"/api/journals/{journal.pk}/custom-fields/{field['id']}/", {"field_type": field_type, **extra}, format="json")


def stored(journal, field):
    return [trade.custom_fields.get(str(field["id"])) for trade in Trade.objects.filter(journal=journal).order_by("id")]


DOC = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Calm"}]}, {"type": "paragraph", "content": [{"type": "text", "text": "day"}]}]}


@pytest.mark.django_db
@pytest.mark.parametrize("old,extra,value,new,config,expected", [
    ("text", {}, "12.5", "number", {}, 12.5),
    ("text", {}, "4", "rating", {}, 4),
    ("text", {}, "oui", "boolean", {}, True),
    ("text", {}, "2026-06-01", "date", {}, "2026-06-01"),
    ("text", {}, "https://example.com/a", "url", {}, "https://example.com/a"),
    ("number", {}, 7.0, "text", {}, "7"),
    ("number", {}, 7.5, "rating", {"style": "score"}, 7.5),
    ("boolean", {}, False, "text", {}, "No"),
    ("boolean", {}, True, "number", {}, 1),
    ("select", {"options": ["Trend"]}, "Trend", "text", {}, "Trend"),
    ("multiselect", {"options": ["A", "B"]}, ["A", "B"], "text", {}, "A, B"),
    ("longtext", {}, DOC, "text", {}, "Calm\nday"),
    ("date", {}, "2026-06-01", "text", {}, "2026-06-01"),
])
def test_values_are_converted(client, journal, old, extra, value, new, config, expected):
    field = make_field(client, journal, old, **extra)
    assert save(client, journal, field, value).status_code == 201
    response = change(client, journal, field, new, config=config)
    assert response.status_code == 200, response.data
    assert response.data["field_type"] == new
    result = stored(journal, field)[0]
    assert result == expected and type(result) is type(expected)
    # The converted value is one the trade form can save again.
    assert save(client, journal, field, result).status_code == 201


@pytest.mark.django_db
def test_text_becomes_choices(client, journal):
    field = make_field(client, journal, "text")
    for value in ("Trend", "trend", "Range"):
        save(client, journal, field, value)
    response = change(client, journal, field, "select", options=["News"], label="Market")
    assert response.status_code == 200 and response.data["label"] == "Market"
    ids = {option["label"]: option["id"] for option in response.data["options"]}
    assert list(ids) == ["News", "Trend", "Range"]
    assert stored(journal, field) == [ids["Trend"], ids["Trend"], ids["Range"]]
    # Dropdown to multi-select and back keeps the choices and their IDs.
    response = change(client, journal, field, "multiselect")
    assert {option["label"]: option["id"] for option in response.data["options"]} == ids
    assert stored(journal, field)[0] == [ids["Trend"]]
    assert change(client, journal, field, "select").status_code == 200
    assert stored(journal, field)[2] == ids["Range"]


@pytest.mark.django_db
def test_text_to_multiselect_and_long_text(client, journal):
    field = make_field(client, journal, "text")
    save(client, journal, field, "A, B")
    labels = {option["id"]: option["label"] for option in change(client, journal, field, "multiselect").data["options"]}
    assert [labels[item] for item in stored(journal, field)[0]] == ["A", "B"]
    assert change(client, journal, field, "longtext").status_code == 200
    assert save(client, journal, field, stored(journal, field)[0]).status_code == 201


@pytest.mark.django_db
def test_values_that_do_not_fit_need_a_yes(client, journal):
    field = make_field(client, journal, "text")
    for value in ("5", "about five", "1,500"):
        save(client, journal, field, value)
    response = change(client, journal, field, "number", label="Renamed")
    assert response.status_code == 409 and response.data["lost"] == 2
    row = TradeCustomField.objects.get(pk=field["id"])
    assert (row.field_type, row.label) == ("text", "Field")
    assert stored(journal, field) == ["5", "about five", "1,500"]
    assert change(client, journal, field, "number", clear_values=True).status_code == 200
    assert stored(journal, field) == [5, None, None]


@pytest.mark.django_db
def test_the_open_forms_value_is_converted_too(client, journal):
    field = make_field(client, journal, "text")
    assert change(client, journal, field, "number", value="nope").status_code == 409
    response = change(client, journal, field, "number", value="8")
    assert response.status_code == 200 and response.data["value"] == 8


@pytest.mark.django_db
def test_type_change_limits(client, journal, monkeypatch):
    field = make_field(client, journal, "text")
    assert change(client, journal, field, "text").status_code == 400
    assert change(client, journal, field, "nope").status_code == 400
    assert change(client, journal, field, "select").status_code == 400
    assert change(client, journal, field, "formula").status_code == 400
    assert change(client, journal, field, "number", options=["A"]).status_code == 400
    assert change(client, journal, field, "number", config={"decimals": 9}).status_code == 400
    make_field(client, journal, "text", label="Taken")
    assert change(client, journal, field, "number", label="taken").status_code == 400
    side = make_field(client, journal, "select", label="Buys", options=["Long"], role="side_buy")
    assert change(client, journal, side, "text").status_code == 400
    images = make_field(client, journal, "files", label="Charts")
    trade = save(client, journal, field, "x").data
    picture = TradeScreenshot.objects.create(trade_id=trade["id"], image_url="https://example.com/a.png", section=f"field:{images['id']}")
    assert change(client, journal, images, "text").status_code == 400
    picture.delete()
    assert change(client, journal, images, "text").status_code == 200


@pytest.mark.django_db
def test_only_the_owners_journal_changes(client, journal):
    field = make_field(client, journal, "text")
    other = JournalFactory()
    assert client.patch(f"/api/journals/{other.pk}/custom-fields/{field['id']}/", {"field_type": "number"}, format="json").status_code == 404
