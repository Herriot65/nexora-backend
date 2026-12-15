# Checkpoint 3 proposal: global journal scope

Status: approved implementation foundation. Checkpoint 3 now implements global reads and replaces the Checkpoint 2 unavailable states. See GLOBAL_API.md for the implemented contract and CHECKPOINT_3_REPORT.md for validation and limitations. The proposal below remains design context; implemented details and documented refinements take precedence. Never select a first journal behind All journals.

## Implemented scope boundary

JournalProvider is the single source of scope. URLs use ?journal=all or a positive journal ID; /journals/:id/settings has that explicit ID. Shared journalScope.js builds functional links and translates legacy URLs. Back/forward uses URL state directly. Missing scope restores a user-keyed browser preference; an explicit URL wins. Invalid scope is all; unknown/foreign IDs show unavailable, never another journal. activeJournal is null for all; activeJournals excludes is_archived. Archived journals can be opened explicitly from management and are labelled archived. The selector hides unselected archived journals. Personal settings work under every scope. Coach requires an individual journal.

Scope changes preserve the functional page. Journal-specific settings are the exception: choosing another journal changes the settings ID; choosing All journals opens management because settings require one journal. Creation explicitly opens the created journal. Deleting the selected journal returns to management with all scope.

## Existing integration points

Frontend consumers to extend: useTrades, useDashboardSummary, useJournalAnalytics, useHubAnalytics, useCareerData, useEquityCurve, useWinLossDistribution, usePnlBySetup. Domain API modules: trades.api.js, dashboard.api.js, analytics.api.js, hub.api.js. Several active hooks still use Workspace compatibility exports; retain compatibility while switching their actual reads to journalScope. Single-journal query keys must not collide with all-scope keys. Include user, scope, filters, grouping, timezone and inclusion flags in cache identity; clear/invalidate on writes and journal configuration/archive changes.

Backend boundary: TradeListCreateView and TradeFilter/JournalTradeFilterBackend; _AnalyticsBase and DashboardSummaryView, EquityCurveView, WinLossDistributionView, PnlBySetupView, CareerView, PerformanceByDayView and PerformanceByHourView. Reuse core/services.py get_dashboard_summary, effective_trade_status, filter_trade_status, be_threshold_r, calculate_max_drawdown and other existing analytics reducers. Do not create independent frontend copies of aggregation calculations.

Important audit finding: current summary/status services accept ONE break-even threshold. Cross-journal aggregation must classify each record using its own journal (including manual status overrides), then reduce the combined eligible outcomes. Passing one journal's threshold to all journals is invalid. Refactor reusable classification/reducers while preserving existing scoped endpoint tests and definitions.

## Proposed additive read APIs

- GET /api/trades/?journal=all|<id>&journal_type=trading|backtest&search=...&status=...&ordering=...&page=... . Return existing pagination envelope. Each row must include stable journal ID/name/type/currency, preserving existing fields. Detail and all writes use the row's originating journal. No global write endpoint with an implicit destination.
- GET /api/dashboard/summary/?journal=all|<id>&journal_type=trading|backtest&... . Return acknowledged scope, applied filters, eligible counts and metrics with availability/reason metadata.
- GET /api/analytics/... with the same scope/filter parser. New grouped summaries/series should use bounded payloads, not all history transferred to the browser.

Default journal_type=trading; backtesting requires explicit selection or separately labelled groups. If a future view shows both groups, do not blend their performance. journal=all resolves owned active journals only. Explicit archived IDs may be read with an archived indicator; do not silently include them in an all-active scope. Unknown/foreign IDs return 404 and no partial private results. If multiple explicit IDs are added later, validate ownership of every ID before running any aggregation.

Filter dates, status, source, type, asset/setup/search and synthetic inclusion before aggregation/pagination. A setup/asset ID is journal-specific; do not assume identically named catalog entries share an identity. Use shared ownership/scope resolution. Bound page sizes and validate ordering. Use select_related/prefetch_related and query-count tests to prevent N+1 queries. Preserve existing journal-scoped endpoints.

## Financial integrity rules

- Count eligible records; distinguish open, closed and records with missing R. Calculate win rate from combined eligible closed outcomes, using each journal's classification. Do not average journal win rates.
- Average R uses closed records with valid R and its actual eligible denominator. Total R sums valid realized R only. Preserve manual statuses and break-even semantics.
- Profit factor must explicitly identify its unit and eligible compatible gross gains/losses. Do not mix currencies or borrow a journal-specific threshold. Keep unsupported/undefined ratios null with a reason.
- Monetary P&L is grouped by currency. No cross-currency sum without an implemented, dated conversion method. Do not label non-USD amounts as USD merely because the legacy display token is USD.
- Percentage returns are unavailable across journals until capital weighting, cash-flow treatment and missing-capital rules are documented and tested. Never sum percentages. Unknown capital stays unknown, not invented.
- Aggregate realized drawdown requires an explicitly defined compatible series; proposed realized ordering is exit_datetime then stable trade ID. Existing scoped services use their existing chronology and remain unchanged unless separately reviewed. Do not average/sum journal drawdowns. Return unavailable when compatibility is not established.
- Exclude synthetic records by default independently of a journal's sample-data setting. Explicit inclusion must be visibly labelled. Exclude archived journals from default all scope. Separate trading/backtesting.
- Missing values stay missing; zero is a real value. Empty datasets and unavailable metrics have distinct states. Response labels, units, denominators and eligibility counts must agree.

## Required next-checkpoint evidence

Owned/foreign-ID tests, active/archive/type/source exclusion, unequal journal sizes and thresholds, manual statuses, mixed currencies, missing R/capital, empty data, all-versus-individual filter parity, sorting/pagination before detail, origin-aware trade editing, explicit create/import destination, query bounds, cache isolation and browser back/forward/refresh. Verify aggregates against underlying eligible records, not averaged summaries.
