"""Erase the values of the trade fields removed from Nexora on 2026-12-26.

Commission, swap, the reference/opportunity/entry timeframes, trade score, trend, session,
setup, emotions, mistakes, general notes, trade screenshots and the exit reason field left the
product; this erases what trades still hold in them, in every journal. Asset, side, dates, risk,
PnL, status and the trader's own custom fields (Images fields included) are kept.

Without --confirm it only counts what would be erased. Back up the database before confirming:
the erase cannot be undone.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (EmotionTag, JournalOption, MistakeTag, SetupTag, Trade, TradeCustomField,
                         TradeEmotion, TradeMistake, TradeScreenshot)

TRADE_COLUMNS = {
    "commission": None, "swap": None, "reference_timeframe": None, "trade_score": None,
    "opportunity_timeframe": None, "entry_timeframe": None, "trend_direction": None,
    "session": None, "setup": None, "notes": None,
}


class Command(BaseCommand):
    help = "Erase the values of the removed trade fields in every journal (counts only without --confirm)."

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true", help="Erase for good. Back up the database first.")

    def handle(self, *args, confirm=False, **options):
        trades = Trade.objects.all()
        screenshots = TradeScreenshot.objects.exclude(section__startswith="field:")
        exit_fields = list(TradeCustomField.objects.filter(role="exit_reason"))
        counts = {column: trades.exclude(**{f"{column}__isnull": True}).count() for column in TRADE_COLUMNS}
        counts["notes_document"] = trades.exclude(notes_document={}).count()
        counts.update({
            "emotion links": TradeEmotion.objects.count(), "mistake links": TradeMistake.objects.count(),
            "emotion tags": EmotionTag.objects.count(), "mistake tags": MistakeTag.objects.count(),
            "setup tags": SetupTag.objects.count(), "journal lists (timeframe/trend/session)": JournalOption.objects.count(),
            "trade screenshots": screenshots.count(), "exit reason fields": len(exit_fields),
            "exit reason values": sum(trades.filter(journal=field.journal, custom_fields__has_key=str(field.pk)).count() for field in exit_fields),
        })
        for name, count in counts.items():
            self.stdout.write(f"{name}: {count}")
        if not confirm:
            self.stdout.write("Nothing erased. Run again with --confirm, after a database backup, to erase.")
            return

        urls = list(screenshots.values_list("image_url", flat=True))
        with transaction.atomic():
            for field in exit_fields:
                key = str(field.pk)
                for trade in trades.filter(journal=field.journal, custom_fields__has_key=key).only("pk", "custom_fields"):
                    trade.custom_fields.pop(key, None)
                    trade.save(update_fields=["custom_fields"])
                field.delete()
            TradeEmotion.objects.all().delete()
            TradeMistake.objects.all().delete()
            trades.update(**TRADE_COLUMNS, notes_document={})
            for model in (EmotionTag, MistakeTag, SetupTag, JournalOption):
                model.objects.all().delete()
            screenshots.delete()
        # Stored image files go once the database no longer points at them.
        failed = 0
        if urls:
            from core.supabase_client import delete_screenshot
            for url in urls:
                try:
                    delete_screenshot(url)
                except Exception:  # noqa: BLE001 — a missing or unreachable file must not stop the rest.
                    failed += 1
        self.stdout.write(self.style.SUCCESS("Erased.") + (f" {failed} stored image files could not be deleted." if failed else ""))
