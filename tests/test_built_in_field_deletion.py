"""The trader can delete optional built-in trade fields with every value saved in them
(user decision, 2026-12-26). It runs only when asked, per journal, and cannot be undone."""
from decimal import Decimal
from unittest import mock

import pytest
from rest_framework.test import APIClient

from core.models import (EmotionTag, JournalOption, MistakeTag, SetupTag, Trade, TradeCustomField,
                         TradeScreenshot)
from tests.factories import AssetFactory, JournalFactory, UserFactory

ALL = ["trade-exit-reason", "commission", "swap", "notes", "screenshots", "reference_timeframe", "trade_score",
       "opportunity_timeframe", "entry_timeframe", "trend_direction", "session", "setup", "emotions", "mistakes"]


@pytest.fixture
def filled():
    user = UserFactory()
    journal, other = JournalFactory(user=user), JournalFactory(user=user, name="Other")
    client = APIClient()
    client.force_authenticate(user=user)
    exit_reason = TradeCustomField.objects.create(journal=journal, section="performance", label="Exit reason", field_type="select", options=["TP"], role="exit_reason")
    trades = []
    for target in (journal, other):
        asset = AssetFactory(journal=target, symbol="EURUSD")
        setup = SetupTag.objects.create(journal=target, label="Breakout")
        emotion, mistake = EmotionTag.objects.create(journal=target, label="Calm"), MistakeTag.objects.create(journal=target, label="Late")
        trade = Trade.objects.create(journal=target, asset=asset, side="BUY", entry_datetime="2026-06-01T10:00:00Z", pnl_r=Decimal("1"),
                                     commission=Decimal("-2"), swap=Decimal("-1"), reference_timeframe="H4", trade_score=Decimal("7"),
                                     opportunity_timeframe="H1", entry_timeframe="M15", trend_direction="UP", session="London",
                                     setup=setup, notes="Clean entry", notes_document={"version": 1},
                                     custom_fields={str(exit_reason.pk): "TP"} if target == journal else {})
        trade.emotions.set([emotion]); trade.mistakes.set([mistake])
        TradeScreenshot.objects.create(trade=trade, image_url="https://example.test/a.png")
        TradeScreenshot.objects.create(trade=trade, image_url="https://example.test/field.png", section="field:99")
        JournalOption.objects.create(journal=target, kind="session", value="London", label="London")
        trades.append(trade)
    Trade.objects.create(journal=journal, asset=trades[0].asset, side="SELL", entry_datetime="2026-06-02T10:00:00Z")
    return client, journal, trades


def url(journal):
    return f"/api/journals/{journal.id}/built-in-fields/delete/"


@pytest.mark.django_db
def test_dry_run_counts_what_would_go_and_changes_nothing(filled):
    client, journal, (trade, _) = filled
    response = client.post(url(journal), {"fields": ALL, "dry_run": True}, format="json")
    assert response.status_code == 200, response.data
    assert response.data == {"trades": 1, "screenshots": 1}
    trade.refresh_from_db()
    assert trade.notes == "Clean entry" and trade.emotions.count() == 1 and journal.deleted_fields == []


@pytest.mark.django_db
def test_deleting_every_hidden_field_erases_its_values_in_this_journal_only(filled):
    client, journal, (trade, kept) = filled
    with mock.patch("core.supabase_client.delete_screenshot") as remove:
        response = client.post(url(journal), {"fields": ALL}, format="json")
    assert response.status_code == 200, response.data
    assert response.data["trades"] == 1 and sorted(response.data["deleted_fields"]) == sorted(ALL)
    remove.assert_called_once_with("https://example.test/a.png")
    trade.refresh_from_db()
    for column in ("commission", "swap", "reference_timeframe", "trade_score", "opportunity_timeframe",
                   "entry_timeframe", "trend_direction", "session", "setup", "notes"):
        assert getattr(trade, column) is None, column
    assert trade.notes_document == {} and trade.custom_fields == {}
    assert trade.emotions.count() == 0 and trade.mistakes.count() == 0
    # Pictures of an Images custom field are that field's, not the screenshots field's.
    assert list(trade.screenshots.values_list("section", flat=True)) == ["field:99"]
    assert not TradeCustomField.objects.filter(journal=journal, role="exit_reason").exists()
    assert not SetupTag.objects.filter(journal=journal).exists() and not EmotionTag.objects.filter(journal=journal).exists()
    assert not JournalOption.objects.filter(journal=journal, kind="session").exists()
    assert trade.pnl_r == Decimal("1")  # Core fields are untouched.
    kept.refresh_from_db()
    assert kept.notes == "Clean entry" and kept.emotions.count() == 1 and kept.screenshots.count() == 2
    assert client.get(f"/api/journals/{journal.id}/").data["deleted_fields"] == sorted(ALL)


@pytest.mark.django_db
def test_a_deleted_field_takes_no_new_values(filled):
    client, journal, (trade, _) = filled
    client.post(url(journal), {"fields": ["notes", "emotions", "commission"]}, format="json")
    # A stale draft still sends them; the trade saves without them, and emotions are no longer required.
    payload = {"asset_id": trade.asset_id, "side": "BUY", "entry_datetime": "2026-06-03T10:00:00Z",
               "notes": "Back again", "commission": "-3", "emotion_ids": [999]}
    created = client.post(f"/api/journals/{journal.id}/trades/", payload, format="json")
    assert created.status_code == 201, created.data
    assert created.data["notes"] is None and created.data["commission"] is None
    bare = {"asset_id": trade.asset_id, "side": "SELL", "entry_datetime": "2026-06-04T10:00:00Z"}
    assert client.post(f"/api/journals/{journal.id}/trades/", bare, format="json").status_code == 201
    edited = client.patch(f"/api/journals/{journal.id}/trades/{trade.id}/", {"notes": "Again"}, format="json")
    assert edited.status_code == 200 and edited.data["notes"] is None


@pytest.mark.django_db
def test_only_optional_built_in_fields_can_be_deleted(filled):
    client, journal, _ = filled
    for fields in (["pnl_r"], ["asset", "notes"], [], "notes", [1]):
        response = client.post(url(journal), {"fields": fields}, format="json")
        assert response.status_code == 400, fields
    assert journal.deleted_fields == []


@pytest.mark.django_db
def test_another_users_journal_is_out_of_reach(filled):
    _, journal, _ = filled
    stranger = APIClient()
    stranger.force_authenticate(user=UserFactory())
    assert stranger.post(url(journal), {"fields": ["notes"]}, format="json").status_code == 404
