from datetime import datetime, timezone
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from core.models import Trade
from tests.factories import JournalFactory, TradeFactory, UserFactory


def trade(journal, value, *, status=None, closed=True, synthetic=False):
    row = TradeFactory(journal=journal, pnl_r=Decimal(str(value)) if value is not None else None,
        exit_datetime=datetime(2026, 11, 20, 12, tzinfo=timezone.utc) if closed else None,
        entry_datetime=datetime(2026, 11, 19, 12, tzinfo=timezone.utc), status=status, is_synthetic=synthetic)
    return row


@pytest.fixture
def scope_data():
    user = UserFactory()
    a = JournalFactory(user=user, currency="USD", starting_capital=Decimal(10000), break_even_value=Decimal("0.5"))
    b = JournalFactory(user=user, currency="EUR", starting_capital=Decimal(0))
    for i in range(10):
        trade(a, 1 if i < 8 else -1)
    for i in range(90):
        trade(b, 1 if i < 45 else -1)
    client = APIClient(); client.force_authenticate(user)
    return client, a, b


@pytest.mark.django_db
def test_weighted_outcomes_and_missing_currency_values(scope_data):
    client, a, b = scope_data
    response = client.get("/api/dashboard/summary/")
    assert response.status_code == 200
    m = response.data["metrics"]
    assert (m["total_trades"], m["wins"], m["losses"], m["win_rate"]) == (100, 53, 47, 53)
    assert m["total_r"] == 6 and m["average_r"] == pytest.approx(.06)
    assert m["profit_factor_r"] == pytest.approx(53 / 47)
    amounts = {item["currency"]: item for item in response.data["currencies"]}
    assert amounts["EUR"]["pnl"] is None and amounts["EUR"]["missing_count"] == 90
    assert "percentage_return" in response.data["unavailable"]
    assert response.data["series"][-1]["cumulative_r"] == 6


@pytest.mark.django_db
def test_per_journal_thresholds_ignored_stored_status_type_source_archive_and_missing(scope_data):
    client, a, b = scope_data
    trade(a, .25); trade(b, .25)
    trade(a, 2, status="LOSS")  # A status saved by hand on an older trade no longer overrides the PnL
    trade(a, None); trade(a, None, closed=False)
    trade(a, 1000, synthetic=True)
    archived = JournalFactory(user=a.user, is_archived=True)
    backtest = JournalFactory(user=a.user, journal_type="backtest")
    trade(archived, 999); trade(backtest, 888)
    m = client.get("/api/dashboard/summary/").data["metrics"]
    assert m["total_trades"] == 105 and m["r_eligible_count"] == 103
    assert m["break_even"] == 1 and m["wins"] == 55 and m["losses"] == 47
    assert m["missing_r_count"] == 1 and m["open_count"] == 1 and m["closed_count"] == 104
    assert m["total_r"] == 8.5
    assert client.get("/api/dashboard/summary/?include_synthetic=true").data["metrics"]["total_r"] == 1008.5
    assert client.get("/api/dashboard/summary/?journal_type=backtest").data["metrics"]["total_r"] == 888
    assert client.get(f"/api/dashboard/summary/?journal={backtest.pk}&journal_type=trading").data["metrics"]["total_r"] == 888
    assert client.get(f"/api/dashboard/summary/?journal={archived.pk}").data["scope"]["archived"] is True
    assert client.get("/api/dashboard/summary/?journal_type=all").status_code == 400
    assert client.get("/api/trades/?journal_type=all").data["count"] == 106


@pytest.mark.django_db
def test_ownership_validation_filters_pagination_and_read_only(scope_data):
    client, a, b = scope_data
    foreign = JournalFactory(); trade(foreign, 99999)
    for path in ("/api/trades/", "/api/dashboard/summary/", "/api/analytics/performance/"):
        assert client.get(f"{path}?journal={foreign.pk}").status_code == 404
        assert client.get(f"{path}?journal=99999999").status_code == 404
        assert client.post(path, {}).status_code == 405
    result = client.get("/api/trades/?status=WIN&page_size=7&page=2&ordering=id").data
    assert result["count"] == 53 and len(result["results"]) == 7
    assert {row["journal"]["id"] for row in result["results"]} <= {a.pk,b.pk}
    assert client.get("/api/trades/?start=2027-01-01").data["count"] == 0
    assert client.get("/api/trades/?start=2027-01-01&end=2026-01-01").status_code == 400
    assert client.get("/api/trades/?tz=Invalid").status_code == 400
    assert client.get("/api/trades/?ordering=pnl_amount").status_code == 400
    # List query count does not grow with page size or journal count.
    counts=[]
    for size in (1,30):
        with CaptureQueriesContext(connection) as queries:
            assert client.get(f"/api/trades/?page_size={size}").status_code == 200
        counts.append(len(queries))
    print("Global trade queries for 1/30 rows:", counts)
    assert counts[0] == counts[1] and counts[1] <= 7
    with CaptureQueriesContext(connection) as queries:
        response=client.get("/api/analytics/performance/")
    print("Global performance queries:", len(queries))
    assert response.status_code == 200 and len(queries) <= 13
    with CaptureQueriesContext(connection) as summary_queries:
        summary_response=client.get('/api/dashboard/summary/')
    print('Dashboard summary queries:',len(summary_queries))
    assert len(summary_queries) <= 6 and 'by_asset' not in summary_response.data


@pytest.mark.django_db
def test_empty_and_catalog_identity():
    client=APIClient();user=UserFactory();client.force_authenticate(user)
    data=client.get("/api/dashboard/summary/").data
    assert data["metrics"]["total_r"] is None and data["metrics"]["win_rate"] is None
    assert data["normalized_max_drawdown_r"] is None and data["series"] == []
    a=JournalFactory(user=user);b=JournalFactory(user=user)
    first=trade(a,1);second=trade(b,2)
    for row in (first,second):
        row.asset.symbol="EURUSD";row.asset.save(update_fields=["symbol"])
    rows=client.get("/api/analytics/performance/").data["by_asset"]["rows"]
    assert len(rows)==2 and {row["journal_id"] for row in rows}=={a.pk,b.pk}
    assert {row["asset__symbol"] for row in rows}=={"EURUSD"}


@pytest.mark.django_db
def test_trade_level_realized_drawdown_is_not_bucket_drawdown():
    client=APIClient();journal=JournalFactory();client.force_authenticate(journal.user)
    rows=[trade(journal,value) for value in [-2,1,-3,5]]
    # Realized ordering is exit time then stable ID, independently of entry order.
    data=client.get('/api/analytics/performance/?period=monthly').data
    assert data['metrics']['total_r']==1
    assert data['normalized_max_drawdown_r']==-4
    assert len(data['series'])==1 and data['series'][0]['cumulative_r']==1
    # A PnL closes a trade without an exit; it is placed at its entry, before these exits.
    trade(journal,100,closed=False)
    data=client.get('/api/analytics/performance/?period=daily').data
    assert data['metrics']['total_r']==101 and data['metrics']['open_count']==0
    assert [row['total_r'] for row in data['series']]==[100,1]
    assert data['normalized_max_drawdown_r']==-4
    assert client.get('/api/trades/?status=OPEN').data['count']==0
    # Journal summaries follow the same rule.
    scoped=client.get(f'/api/journals/{journal.pk}/dashboard/summary/').data
    assert scoped['total_r']==101


@pytest.mark.django_db
def test_profit_threshold_conversion_manual_overrides_and_grouped_money(scope_data):
    client,a,b=scope_data
    baseline=client.get('/api/dashboard/summary/').data
    assert Decimal(next(row for row in baseline['currencies'] if row['currency']=='USD')['pnl'])==600
    a.break_even_method='profit';a.break_even_value=Decimal(100);a.save()
    trade(a,Decimal('.75'));trade(b,Decimal('.75'))
    # A threshold is 1R using the existing conversion service, B is zero.
    data=client.get('/api/dashboard/summary/').data['metrics']
    assert data['break_even']==11 and data['wins']==46 and data['losses']==45
    assert len(client.get('/api/trades/?page_size=1000&compact=1').data['results'])==100


@pytest.mark.django_db
def test_zero_is_eligible_missing_is_not_and_timezone_filters_are_local(scope_data):
    client,a,b=scope_data
    assert client.get('/api/trades/?start=2026-11-20&tz=UTC').data['count']==0
    assert client.get('/api/trades/?start=2026-11-20&tz=Pacific/Kiritimati').data['count']==100
    empty=JournalFactory(user=a.user)
    trade(empty,0);trade(empty,None)
    data=client.get(f'/api/dashboard/summary/?journal={empty.pk}').data
    assert data['metrics']['r_eligible_count']==1 and data['metrics']['missing_r_count']==1
    assert data['metrics']['total_r']==0 and data['metrics']['average_r']==0
    assert data['metrics']['break_even']==1 and data['metrics']['win_rate']==0
    assert data['normalized_max_drawdown_r']==0


def test_global_reads_require_authentication():
    client=APIClient()
    for path in ['/api/trades/','/api/dashboard/summary/','/api/analytics/performance/']:
        assert client.get(path).status_code==401


@pytest.mark.django_db
def test_series_payload_is_bounded_and_truncation_is_explicit():
    from datetime import timedelta
    client=APIClient();journal=JournalFactory();client.force_authenticate(journal.user)
    asset=journal.assets.create(symbol='BOUNDS')
    base=datetime(2020,1,1,12,tzinfo=timezone.utc)
    Trade.objects.bulk_create([Trade(journal=journal,asset=asset,side='BUY',entry_datetime=base+timedelta(days=i),exit_datetime=base+timedelta(days=i,hours=1),pnl_r=Decimal(1)) for i in range(2001)])
    response=client.get('/api/analytics/performance/?period=daily')
    assert response.status_code==200
    assert response.data['metrics']['r_eligible_count']==2001
    assert response.data['metrics']['total_r']==2001
    assert len(response.data['series'])==2000 and response.data['series_truncated'] is True
