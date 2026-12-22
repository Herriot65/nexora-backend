"""Notion-style custom field types: multi-select, number formats, date, rating and checkbox."""
import pytest
from rest_framework.test import APIClient

from tests.factories import AssetFactory, JournalFactory


@pytest.fixture
def journal():
    return JournalFactory()


@pytest.fixture
def client(journal):
    api = APIClient()
    api.force_authenticate(journal.user)
    return api


def make_field(client, journal, field_type, label="Field", status=201, **extra):
    response = client.post(f"/api/journals/{journal.pk}/custom-fields/", {"section": "setup", "label": label, "field_type": field_type, **extra}, format="json")
    assert response.status_code == status, response.data
    return response.data


def save(client, journal, field, value):
    payload = {"asset_id": AssetFactory(journal=journal).id, "side": "BUY", "entry_datetime": "2026-06-01T10:00:00Z", "exit_datetime": "2026-06-01T11:00:00Z",
               "risk_percent": "1.00", "pnl_r": "1.00", "emotion_ids": [], "mistake_ids": [], "custom_fields": {str(field["id"]): value}}
    return client.post(f"/api/journals/{journal.pk}/trades/", payload, format="json")


@pytest.mark.django_db
def test_multiselect_stores_option_ids_and_accepts_labels(client, journal):
    field = make_field(client, journal, "multiselect", options=["Breakout", "Retest", "News"])
    breakout, retest, _ = [option["id"] for option in field["options"]]
    response = save(client, journal, field, [breakout, "retest", breakout])
    assert response.status_code == 201, response.data
    assert response.data["custom_fields"][str(field["id"])] == [breakout, retest]
    assert save(client, journal, field, ["Unknown"]).status_code == 400
    assert save(client, journal, field, "Breakout").status_code == 400
    # A multi-select may start with no choices and gain them later.
    empty = make_field(client, journal, "multiselect", label="Tags")
    assert empty["options"] == []


@pytest.mark.django_db
def test_multiselect_choice_removed_while_used_is_archived(client, journal):
    field = make_field(client, journal, "multiselect", options=["Breakout", "Retest"])
    breakout, retest = field["options"]
    assert save(client, journal, field, [breakout["id"]]).status_code == 201
    response = client.patch(f"/api/journals/{journal.pk}/custom-fields/{field['id']}/", {"options": [retest]}, format="json")
    assert response.status_code == 200
    archived = {option["id"]: option["archived"] for option in response.data["options"]}
    assert archived == {retest["id"]: False, breakout["id"]: True}


@pytest.mark.django_db
def test_number_format_settings(client, journal):
    field = make_field(client, journal, "number", config={"format": "percent", "decimals": 1})
    assert field["config"] == {"format": "percent", "decimals": 1}
    plain = make_field(client, journal, "number", label="Plain")
    assert plain["config"] == {"format": "plain", "decimals": 2}
    make_field(client, journal, "number", label="Bad", status=400, config={"format": "pips"})
    make_field(client, journal, "number", label="Bad2", status=400, config={"decimals": 9})
    url = f"/api/journals/{journal.pk}/custom-fields/{field['id']}/"
    response = client.patch(url, {"config": {"format": "r"}}, format="json")
    assert response.status_code == 200 and response.data["config"] == {"format": "r", "decimals": 1}


@pytest.mark.django_db
def test_rating_styles(client, journal):
    stars = make_field(client, journal, "rating")
    assert stars["config"] == {"style": "stars"}
    assert save(client, journal, stars, 4).status_code == 201
    assert save(client, journal, stars, 6).status_code == 400
    assert save(client, journal, stars, 3.5).status_code == 400
    score = make_field(client, journal, "rating", label="Score", config={"style": "score"})
    assert save(client, journal, score, 7.5).status_code == 201
    assert save(client, journal, score, 7.3).status_code == 400
    # Changing a used rating's style would change what its saved values mean.
    response = client.patch(f"/api/journals/{journal.pk}/custom-fields/{stars['id']}/", {"config": {"style": "score"}}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_date_with_and_without_time(client, journal):
    day = make_field(client, journal, "date")
    assert save(client, journal, day, "2026-06-01").status_code == 201
    assert save(client, journal, day, "2026-06-01T10:30").status_code == 400
    assert save(client, journal, day, "2026-13-01").status_code == 400
    timed = make_field(client, journal, "date", label="News time", config={"time": True})
    assert save(client, journal, timed, "2026-06-01T10:30").status_code == 201
    assert save(client, journal, timed, "2026-06-01").status_code == 201


@pytest.mark.django_db
def test_checkbox_and_options_only_on_choice_fields(client, journal):
    checkbox = make_field(client, journal, "boolean")
    assert save(client, journal, checkbox, True).status_code == 201
    assert save(client, journal, checkbox, "yes").status_code == 400
    make_field(client, journal, "rating", label="Bad", status=400, options=["A"])
    make_field(client, journal, "text", label="Bad2", status=400, config={"format": "percent"})


@pytest.mark.django_db
def test_history_reads_include_analytic_custom_fields_only(client, journal):
    rating = make_field(client, journal, "rating")
    note = make_field(client, journal, "text", label="Note")
    payload = {"asset_id": AssetFactory(journal=journal).id, "side": "BUY", "entry_datetime": "2026-06-01T10:00:00Z", "exit_datetime": "2026-06-01T11:00:00Z",
               "risk_percent": "1.00", "pnl_r": "1.00", "emotion_ids": [], "mistake_ids": [], "custom_fields": {str(rating["id"]): 5, str(note["id"]): "long note"}}
    assert client.post(f"/api/journals/{journal.pk}/trades/", payload, format="json").status_code == 201
    listed = client.get(f"/api/journals/{journal.pk}/trades/?compact=1").data
    rows = listed["results"] if isinstance(listed, dict) else listed
    assert rows[0]["custom_fields"] == {str(rating["id"]): 5}
