# Global journal read API — Checkpoint 3

Implemented additive reads; journal-scoped routes and all writes keep their existing contracts. No database migration is required.

| Endpoint | Purpose | Response |
|---|---|---|
| GET /api/trades/ | Paginated owner-scoped records | count, next, previous, results; each result includes its originating journal configuration and is_synthetic |
| GET /api/dashboard/summary/ | Overview, currency groups and normalized series | scope, metrics, currencies, by_journal, series and availability/methodology metadata |
| GET /api/analytics/performance/ | Detailed global performance | Overview fields plus by_asset, monthly, yearly, by_day and by_hour |

POST/PATCH/DELETE are not supported on these endpoints. Create/update/delete and MT5 import use /api/journals/:id/... after an explicit destination/origin is established.

## Scope and filters

- journal=all (default): authenticated user's active journals, excluding archived records.
- journal=<positive ID>: ownership validated before querying trades; unknown/foreign IDs return 404. Explicit archived access is retained and scope.archived is true. The actual journal type overrides the global type preference.
- journal_type=trading (default) or backtest. Only /api/trades/ accepts journal_type=all for explicit mixed-type browsing. Performance rejects all-type blending.
- include_synthetic=false (default); true explicitly includes sample records, independently of journal sample-data flags.
- tz=<IANA timezone>; defaults to the personal timezone, then UTC.
- start/end inclusive ISO calendar dates filter ENTRY timestamps in that timezone. Reversed/invalid ranges and invalid timezones return 400. Realized series and temporal breakdowns group EXIT timestamps, or ENTRY timestamps for results without an exit.
- search matches asset symbol, plain notes or journal name. status=OPEN|WIN|LOSS|BE|UNKNOWN filters originating-journal outcomes. asset/setup are exact catalog IDs, not names. side, session and trend_direction are exact filters.
- Trades: page/page_size; default 20, at most 100 even if compact=1 is supplied. ordering accepts entry_datetime, exit_datetime, id, pnl_r, asset__symbol, journal__name and created_at, with optional minus prefixes. A stable ID tie-breaker is always applied; null numeric results sort last. Cross-currency monetary ordering is rejected.
- Performance: period=daily|monthly|yearly (default monthly) selects cumulative-series buckets. It does not change the underlying eligible sample.

All scope/source/type/search/status/date/catalog filters are applied before pagination or aggregation. Querysets resolve journals once, share the originating-journal threshold/status predicates and use select_related/prefetch_related. Global trade reads never accept implicit writes or destinations.

## Metrics and eligibility

metrics contains total_trades, open_count (no exit and no R), closed_count (exit or R recorded), r_eligible_count, missing_r_count (closed without R), wins, losses, break_even, win_rate, total_r, average_r, expectancy_r, gross_gain_r, gross_loss_r and profit_factor_r.

An exit date or a recorded pnl_r closes a trade (product decision, 2026-12-24). Eligible R outcomes require a non-null recorded pnl_r; an exit date is not needed. Zero is eligible; missing is not zero. Each eligible outcome uses its own journal's break_even_method/value through the existing be_threshold_r/_status_filters services, respecting valid manual status overrides. Closed records without R have the explicit UNKNOWN status. Journal-scoped reads follow the same rule.

Win rate = wins / (eligible wins + losses + break-even) × 100. It is never an average of journal rates. Total R sums valid realized recorded R. Average R and expectancy_r divide that sum by the eligible count. Normalized profit factor = sum of positive realized R / absolute sum of negative realized R, independent of manual outcome labels. It is null when there is no negative-R denominator. This explicitly named R ratio can differ from legacy scoped profit-factor classification in threshold/manual-override edge cases; scoped calculations were not changed.

R metrics are null for no eligible sample, not fabricated zeros. Count fields can legitimately be zero. metric_availability explains R eligibility and undefined profit factor. units identifies R, outcome percentages and currency grouping.

currencies groups closed, non-null recorded pnl_amount by the journal's currency, with eligible_count and missing_count per group. Monetary totals serialize as decimal strings to retain stored decimal precision; null means no eligible amount. Never sum currencies, invent exchange rates or label all groups USD. Missing capital is not inferred. A zero sum is distinct from missing amounts.

## Normalized series and drawdown

The canonical input is recorded pnl_r; no R is reconstructed from cash or capital. Starting from zero, eligible trades are ordered by exit_datetime (entry_datetime when no exit is recorded) then stable trade ID. The existing calculate_max_drawdown reducer computes exact trade-level peak-to-trough normalized drawdown on a streaming iterator, including movements within a bucket. It is not an average/sum of journal drawdowns.

series sums eligible realized R into the requested local closing-date buckets, then accumulates those bucket totals. Point dates identify buckets (daily/monthly/yearly); lines connect period observations and do not claim intraperiod financial equity. Empty buckets are not invented records. normalized_max_drawdown_r is exact at trade resolution even though the graph is bucketed. Neither series nor drawdown is actual account equity/financial drawdown.

## Breakdowns and bounds

Performance by journal includes stable journal identity. Asset groups retain both journal ID and asset ID/symbol; matching names are not collapsed into one catalog identity. Monthly/yearly and day/hour breakdowns use realized closing dates/times in tz. ISO weekday 1 is Monday. Each row reports trade_count, eligible_count, total_r and wins.

Series: at most 2,000 chronological buckets, with series_truncated. Generic/journal/asset groups: 250, with truncated flags; months: 1,200; years: 200; days: 7; hours: 24; currency groups: 250, with currencies_truncated. Narrow date filters when truncation is reported. Summary metrics still cover the entire filtered sample, so a truncated curve endpoint need not equal the full total. No historical trade list is downloaded to calculate aggregate metrics. Exact drawdown streams eligible R values on the server using bounded iterator chunks.

## Explicitly unsupported

Global percentage financial returns, combined financial equity/drawdown and cross-journal setup comparisons are unavailable with reasons in unavailable. Percentage returns need an approved capital/cash-flow methodology; currency conversion and capital history are not invented. Individual journals retain existing percentage, monetary and synthetic-data functionality. Multi-journal Coach remains unsupported and requires an individual journal.

The UI supports R, grouped monetary totals and an explicit unavailable percentage state. Other legacy metrics such as streaks/recovery/payoff are not exposed as invented zero-valued global results. Journal-specific analytics remains available through the existing individual scope.
