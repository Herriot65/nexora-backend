"""The command that erases the trade fields removed from Nexora on 2026-12-26."""
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from core.models import (EmotionTag, JournalOption, MistakeTag, SetupTag, Trade, TradeCustomField,
                         TradeScreenshot)
from tests.factories import EmotionTagFactory, JournalFactory, MistakeTagFactory, SetupTagFactory, TradeFactory


def _filled_trade():
    journal = JournalFactory()
    exit_field = TradeCustomField.objects.create(journal=journal, section="performance", label="Exit reason",
                                                 field_type="select", options=["Target"], role="exit_reason")
    own_field = TradeCustomField.objects.create(journal=journal, section="setup", label="Grade", field_type="text")
    trade = TradeFactory(
        journal=journal, pnl_r=Decimal("1.5"), commission=Decimal("2"), swap=Decimal("-1"), trade_score=Decimal("7"),
        reference_timeframe="H4", opportunity_timeframe="H1", entry_timeframe="M5", trend_direction="BULLISH",
        session="London", setup=SetupTagFactory(journal=journal), notes="Plan", notes_document={"version": 1},
        emotions=[EmotionTagFactory(journal=journal)], mistakes=[MistakeTagFactory(journal=journal)],
        custom_fields={str(exit_field.pk): "Target", str(own_field.pk): "A"},
    )
    JournalOption.objects.create(journal=journal, kind="session", value="London", label="London", position=0)
    TradeScreenshot.objects.create(trade=trade, image_url="https://x/object/public/b/a.png", section="Before")
    TradeScreenshot.objects.create(trade=trade, image_url="https://x/object/public/b/f.png", section=f"field:{own_field.pk}")
    return trade, own_field


@pytest.mark.django_db
def test_without_confirm_it_only_counts():
    trade, _ = _filled_trade()
    out = StringIO()
    call_command("erase_removed_trade_fields", stdout=out)
    assert "commission: 1" in out.getvalue() and "Nothing erased" in out.getvalue()
    trade.refresh_from_db()
    assert trade.commission == Decimal("2") and trade.emotions.exists() and TradeScreenshot.objects.count() == 2


@pytest.mark.django_db
def test_confirm_erases_removed_fields_and_keeps_the_core_and_own_fields():
    trade, own_field = _filled_trade()
    with patch("core.supabase_client.delete_screenshot") as delete_file:
        call_command("erase_removed_trade_fields", "--confirm", stdout=StringIO())
    trade = Trade.objects.get(pk=trade.pk)
    for column in ("commission", "swap", "trade_score", "reference_timeframe", "opportunity_timeframe",
                   "entry_timeframe", "trend_direction", "session", "setup", "notes"):
        assert getattr(trade, column) is None, column
    assert trade.notes_document == {} and not trade.emotions.exists() and not trade.mistakes.exists()
    for model in (EmotionTag, MistakeTag, SetupTag, JournalOption):
        assert not model.objects.exists()
    assert not TradeCustomField.objects.filter(role="exit_reason").exists()
    assert trade.custom_fields == {str(own_field.pk): "A"}
    # The core and the trader's own Images field stay.
    assert trade.pnl_r == Decimal("1.5") and trade.asset_id and trade.entry_datetime
    assert list(TradeScreenshot.objects.values_list("section", flat=True)) == [f"field:{own_field.pk}"]
    delete_file.assert_called_once_with("https://x/object/public/b/a.png")
