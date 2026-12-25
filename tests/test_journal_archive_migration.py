"""Migration rehearsal uses only the disposable pytest database."""
from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from core.models import Journal, Trade, TradeCustomField, TradeScreenshot, TradeDraft, CoachTask
from rest_framework.test import APIClient
from tests.factories import JournalFactory, TradeFactory


@pytest.mark.django_db(transaction=True)
def test_existing_journal_history_survives_archive_field_migration():
    journal = JournalFactory(starting_capital=Decimal("6789.12"), currency="EUR")
    trade = TradeFactory(journal=journal)
    field=TradeCustomField.objects.create(journal=journal,label='Existing method',section='execution',field_type='text')
    shot=TradeScreenshot.objects.create(trade=trade,image_url='https://example.test/history.png')
    draft=TradeDraft.objects.create(journal=journal,scope='new',revision=3,data={'values':{'notes':'Unfinished history'}})
    task=CoachTask.objects.create(journal=journal,title='Existing task',instructions='Review',configuration={},frequency='once',start_date='2099-01-01',local_time='09:00',timezone='UTC')
    related=[(type(item),item.pk,type(item).objects.values().get(pk=item.pk)) for item in [field,shot,draft,task]]
    before_journal = Journal.objects.values().get(pk=journal.pk)
    before_trade = Trade.objects.values().get(pk=trade.pk)
    latest = [("core", "0027_journal_capital_and_break_even")]
    try:
        MigrationExecutor(connection).migrate([("core", "0017_cloud_drafts_and_upload_ids")])
        MigrationExecutor(connection).migrate(latest)
        assert Journal.objects.values().get(pk=journal.pk) == before_journal
        assert Trade.objects.values().get(pk=trade.pk) == before_trade
        assert Journal.objects.get(pk=journal.pk).is_archived is False
        for model,pk,values in related:
            assert model.objects.values().get(pk=pk)==values
        client=APIClient();client.force_authenticate(journal.user)
        scoped=f'/api/journals/{journal.pk}/'
        assert client.get(scoped).status_code==200
        assert client.get(scoped+'trades/').status_code==200
        for archived in [True,False]:
            assert client.patch(scoped,{'is_archived':archived},format='json').status_code==200
            assert Trade.objects.values().get(pk=trade.pk)==before_trade
            for model,pk,values in related:
                assert model.objects.values().get(pk=pk)==values
    finally:
        MigrationExecutor(connection).migrate(latest)
