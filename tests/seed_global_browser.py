"""Synthetic fixtures for the real global-workflow browser test; never production."""
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from django.db import connection
from core.models import Asset, Journal, Trade, TradeCustomField
from users.models import User

assert os.environ.get('NEXORA_GLOBAL_BROWSER_TEST') == 'isolated'
assert connection.settings_dict['NAME'] == 'nexora_checkpoint'
assert str(connection.settings_dict['PORT']) == '55433'
assert connection.settings_dict['HOST'] == '127.0.0.1'
user,_=User.objects.get_or_create(email='global-browser@example.test',defaults={'first_name':'Global','timezone':'UTC'})
user.set_password('Synthetic-global-123!');user.save()
Trade.objects.filter(journal__user=user).delete()
Journal.objects.filter(user=user).delete()
a=Journal.objects.create(user=user,name='Live USD',currency='USD',starting_capital=Decimal(10000))
b=Journal.objects.create(user=user,name='Live EUR',currency='EUR',starting_capital=Decimal(20000),break_even_value=Decimal('.5'))
c=Journal.objects.create(user=user,name='Backtesting',journal_type='backtest',starting_capital=Decimal(10000))
d=Journal.objects.create(user=user,name='Archived',is_archived=True,starting_capital=Decimal(10000))
for journal,count,wins in [(a,10,8),(b,90,45),(c,1,1),(d,1,1)]:
    asset=Asset.objects.create(journal=journal,symbol='EURUSD')
    for index in range(count):
        Trade.objects.create(journal=journal,asset=asset,side='BUY',entry_datetime=datetime(2026,11,1,10,tzinfo=timezone.utc),exit_datetime=datetime(2026,11,2,10,tzinfo=timezone.utc),risk_percent=Decimal(1),pnl_r=Decimal(1 if index<wins else -1),notes=f'{journal.name} note {index}')
asset=a.assets.first()
Trade.objects.create(journal=a,asset=asset,side='BUY',entry_datetime=datetime(2026,11,1,10,tzinfo=timezone.utc),exit_datetime=datetime(2026,11,2,10,tzinfo=timezone.utc),pnl_r=Decimal(999),is_synthetic=True)
TradeCustomField.objects.create(journal=b,label='EUR methodology',section='execution',field_type='text')
other,_=User.objects.get_or_create(email='global-other@example.test',defaults={'first_name':'Other','timezone':'UTC'})
other.set_password('Synthetic-global-123!');other.save()
Trade.objects.filter(journal__user=other).delete()
Journal.objects.filter(user=other).delete()
private=Journal.objects.create(user=other,name='Private other journal',starting_capital=Decimal(10000))
private_asset=Asset.objects.create(journal=private,symbol='OTHER')
Trade.objects.create(journal=private,asset=private_asset,side='BUY',entry_datetime=datetime(2026,11,1,10,tzinfo=timezone.utc),exit_datetime=datetime(2026,11,2,10,tzinfo=timezone.utc),pnl_r=Decimal(777))
from tests.test_mt5_import import DEALS_HTML
print(json.dumps({'mt5_html':DEALS_HTML,'a':a.pk,'b':b.pk,'backtest':c.pk,'archived':d.pk}))
