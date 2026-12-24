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
def test_date_with_end_date(client, journal):
    plain = make_field(client, journal, "date")
    assert save(client, journal, plain, "2026-06-01/2026-06-03").status_code == 400
    ranged = make_field(client, journal, "date", label="Window", config={"end": True})
    assert save(client, journal, ranged, "2026-06-01/2026-06-03").status_code == 201
    assert save(client, journal, ranged, "2026-06-01").status_code == 201
    assert save(client, journal, ranged, "2026-06-03/2026-06-01").status_code == 400
    assert save(client, journal, ranged, "2026-06-01/").status_code == 400
    timed = make_field(client, journal, "date", label="Event", config={"end": True, "time": True})
    assert save(client, journal, timed, "2026-06-01T10:30/2026-06-01T11:00").status_code == 201
    assert save(client, journal, timed, "2026-06-01T10:30/2026-06-01T09:00").status_code == 400
    # Saved end dates keep the switch on.
    response = client.patch(f"/api/journals/{journal.pk}/custom-fields/{ranged['id']}/", {"config": {"end": False}}, format="json")
    assert response.status_code == 400
    response = client.patch(f"/api/journals/{journal.pk}/custom-fields/{plain['id']}/", {"config": {"end": True}}, format="json")
    assert response.status_code == 200 and response.data["config"]["end"] is True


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


@pytest.mark.django_db
def test_link_long_text_and_image_fields(client, journal):
    link = make_field(client, journal, "url", label="Chart")
    assert save(client, journal, link, "https://www.tradingview.com/x/abc/").status_code == 201
    assert save(client, journal, link, "javascript:alert(1)").status_code == 400
    assert save(client, journal, link, "not a link").status_code == 400
    note = make_field(client, journal, "longtext", label="Review")
    doc = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Waited for the retest", "marks": [{"type": "bold"}]}]}]}
    assert save(client, journal, note, doc).status_code == 201
    assert save(client, journal, note, {"type": "doc", "content": [{"type": "script"}]}).status_code == 400
    assert save(client, journal, note, "plain").status_code == 400
    images = make_field(client, journal, "files", label="Setup images")
    response = save(client, journal, images, [3, 3, 5])
    assert response.status_code == 201 and response.data["custom_fields"][str(images["id"])] == [3, 5]
    assert save(client, journal, images, ["x"]).status_code == 400
    # Image links sit beside uploads; only https links are kept.
    chart = "https://www.tradingview.com/x/abc.png"
    response = save(client, journal, images, [3, chart, chart])
    assert response.status_code == 201 and response.data["custom_fields"][str(images["id"])] == [3, chart]
    assert save(client, journal, images, ["http://example.com/a.png"]).status_code == 400
    assert save(client, journal, images, ["javascript:alert(1)"]).status_code == 400
    # Long text and images stay out of history reads; links too, since Breakdown can't group by them.
    rows = client.get(f"/api/journals/{journal.pk}/trades/?compact=1").data["results"]
    assert all(set(row["custom_fields"]).isdisjoint({str(link["id"]), str(note["id"]), str(images["id"])}) for row in rows)


@pytest.mark.django_db
def test_deleting_an_image_field_removes_its_pictures(client, journal, monkeypatch):
    from core import supabase_client
    from core.models import TradeScreenshot
    monkeypatch.setattr(supabase_client, "delete_screenshot", lambda url: None)
    images = make_field(client, journal, "files", label="Setup images")
    trade = save(client, journal, images, []).data
    kept = TradeScreenshot.objects.create(trade_id=trade["id"], image_url="https://x.test/a.png", section="Before / Market Entry")
    TradeScreenshot.objects.create(trade_id=trade["id"], image_url="https://x.test/b.png", section=f"field:{images['id']}")
    assert client.delete(f"/api/journals/{journal.pk}/custom-fields/{images['id']}/").status_code == 204
    assert list(TradeScreenshot.objects.values_list("pk", flat=True)) == [kept.pk]


@pytest.mark.django_db
def test_formula_fields_keep_an_expression_and_store_no_value(client, journal):
    formula = make_field(client, journal, "formula", label="Hold time", config={"expression": "{Hold hours} * 60", "format": "plain", "decimals": 0})
    assert formula["config"] == {"expression": "{Hold hours} * 60", "format": "plain", "decimals": 0}
    make_field(client, journal, "formula", label="Empty", status=400)
    make_field(client, journal, "formula", label="Bad", status=400, config={"expression": "{PnL R"})
    make_field(client, journal, "formula", label="Bad2", status=400, config={"expression": "<script>"})
    assert save(client, journal, formula, 5).status_code == 400
    url = f"/api/journals/{journal.pk}/custom-fields/{formula['id']}/"
    response = client.patch(url, {"config": {"expression": "round({PnL R}, 1)"}}, format="json")
    assert response.status_code == 200 and response.data["config"]["expression"] == "round({PnL R}, 1)"
