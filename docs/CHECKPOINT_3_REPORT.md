# Phase A — Checkpoint 3 delivery

Actual All journals functionality is implemented for Dashboard, Trades and Analytics. Scope, navigation, settings, reconciliation, archival and legacy routes from previous checkpoints remain. Coach still requires an individual journal. No professional chart redesign or deferred product feature was implemented.

## Implemented functionality

Global scope resolves owned active journals and excludes archived/synthetic records by default. Trading/Backtesting is visible and defaults to Trading; explicit All types is available for trade browsing only. URL state and user-keyed type preferences preserve relevant navigation/refresh behavior. Individual backtesting journals use their own type regardless of a global Trading preference. Explicit archived access retains its warning and historical data.

Dashboard shows trade/open/closed/outcome counts, eligible/missing R counts, weighted win rate, realized total/mean R, R expectancy, normalized R profit factor, trade-level normalized R drawdown, a bounded cumulative series, monetary totals by currency and performance by journal. Analytics adds journal-qualified asset groups, monthly/yearly realized performance, outcome distribution and closing-day/hour groups. Unsupported percentage/equity/financial drawdown/setup comparison states are explicit. Existing metric cards, line chart, donut, tables and containers are reused without the Checkpoint 4 visual redesign.

Trades uses server-side filtered/ordered pagination. Origin name/type is always visible, with recorded R values rather than misleading USD totals. Create/import first asks for an explicit destination. Existing forms receive that journal's authoritative configuration/catalog/custom fields explicitly, without a second provider or independent scope store; edits/deletion use its scoped endpoints. Notes, screenshots and draft machinery remain the existing implementations. MT5 import retains its completion summary and refreshes the filtered global list. Monetary form labels identify the actual journal currency while preserving existing numerical conversion semantics.

Global queries include user, scope, type, dates, status/search, timezone, synthetic inclusion and applicable ordering/catalog/session parameters. Filter changes remount the keyed result boundary; cancelled reads cannot appear beneath another scope. Global data is not stored in the single-journal history cache. Existing write invalidation plus provider analytics versions refresh results after trade changes/imports/configuration/archive changes. Display-unit selection lives in the URL; it does not cause a redundant fetch because global responses already contain R and grouped-currency representations. Search/status controls remain visible on performance pages when carried from Trades.

## Contracts and financial definitions

See GLOBAL_API.md for the authoritative implemented query/response contract, eligibility rules, bounds and methodology. Additive reads:

- GET /api/trades/
- GET /api/dashboard/summary/
- GET /api/analytics/performance/

There are no global writes and no database/model/migration changes. Existing scoped endpoints and single-journal percentage/financial calculations remain intact. The prior archival migration 0018 remains required as part of the existing branch.

Each eligible closed trade is classified using its own journal threshold conversion and applicable manual override. Win rate uses combined eligible outcomes, not averaged journal rates. Missing R is excluded and counted; zero is eligible. Average R/expectancy use the eligible denominator. Global profit factor explicitly measures positive/negative realized recorded R; it is not a cross-currency monetary ratio and can differ from legacy scoped classification in threshold/manual-override edge cases.

Monetary P&L groups recorded amounts by currency, preserving decimal strings and exposing eligible/missing counts. Normalized cumulative R uses closing-time/ID order and period buckets. Exact trade-level drawdown reuses the existing reducer and preserves intra-bucket declines; neither metric claims to be actual account equity or financial drawdown. Date filters select entry dates in the requested timezone; series/time groups use closing dates. Global percentage financial returns remain unavailable without an approved capital/cash-flow methodology.

## Validation evidence

- Final frontend unit suite: 41 tests across 9 files passed. Full ESLint and production build passed. Build emits a non-failing chunk-size warning after enabling existing Recharts components in global views; no dependency or infrastructure changes.
- Full isolated PostgreSQL 16 backend suite: 253 passed, 21 failed. Failing names exactly match the previous baseline; no new failing names. Nine global tests cover manually established weighted outcomes, differing thresholds/manual statuses/currencies, trading/backtesting, archive/synthetic exclusions, missing/zero/open/closed data, local date boundaries, ownership/unknown IDs/authentication, filters/pagination/read-only behavior, stable query counts, normalized drawdown and response bounds.
- Weighted fixture: 10 trades with 8 wins plus 90 trades with 45 wins gives 53%, total 6R and mean 0.06R. Another fixture checks a +1R bucket with an exact -4R intra-bucket drawdown. A 2,001-day fixture verifies a 2,000-point response with an explicit truncation flag.
- PostgreSQL query capture with forced-authenticated APIClient: global trade pages of 1 and 30 records both use 6 queries; Dashboard summary uses 6, detailed Analytics uses 11. Query counts include view/database work but exclude network and cookie-authentication overhead. Aggregation stays server-side; drawdown streams bounded chunks. Trade pages cap at 100 records; all aggregate group/series bounds and truncation flags are documented in GLOBAL_API.md.
- global-journal-browser.mjs runs the built frontend against real Django and disposable PostgreSQL with no API response mocks. It verifies initial 53%/6R, separated currencies, sample inclusion, type and date filters, refresh/history, an individual backtesting journal under a conflicting global type preference, pagination/search, explicit creation/import destinations, EUR capital/custom fields, actual nested create/edit/delete, actual MT5 import and completion summary, English/French refresh persistence, UTC+14 personal-timezone bucket labels, mobile overflow checks, individual-journal Coach gating and sign-in to a second user (777R, no prior-user journal data). Runtime error list is empty.
- Earlier navigation/settings/management and configuration-reconciliation browser suites also pass. Their fixtures were updated from the intentionally obsolete All-unavailable state to an empty valid global response; financial proof remains the real-API test and manually checked PostgreSQL tests, not those mocks.
- makemigrations --check --dry-run reports no changes. No production data, credentials, migration, merge or deployment was used. The disposable database container is removed after validation.

## Supported and unsupported results

Supported: counts and outcome distribution, weighted win rate, recorded realized R total/mean/expectancy, sign-based R profit factor, normalized cumulative R and drawdown, separate currency P&L, journal/qualified-asset groups and realized closing-time calendar groups.

Explicitly unavailable: global financial percentage returns, combined account equity/financial drawdown and cross-journal setup semantics. Undefined ratios/empty R samples are null, not zero. Other legacy streak/payoff/recovery metrics are not invented as zero-valued global results. Setup-specific fields can still be analyzed through individual journals. Group/series limits are explicit; narrowing filters is required beyond the caps. Full summary totals can differ from the last plotted value if the series is flagged truncated.

## Screenshots and artifacts

Frontend artifacts/checkpoint-3 contains dashboard-desktop.png, analytics-desktop.png, trades-desktop.png and corresponding dashboard-mobile.png, analytics-mobile.png, trades-mobile.png, plus real-api-result.json recording synthetic write paths and runtime errors. Desktop is 1440px; mobile is 390px. Desktop Dashboard/Analytics captures precede the test import; mobile captures follow two imported EUR trades (102 eligible outcomes), so totals intentionally differ. These are workflow evidence, not Checkpoint 4 before/after comparisons. Desktop/mobile dashboard and trade views were visually inspected; the wide trade ledger scrolls within its container rather than overflowing the page.

## Existing debt and limitations

The same 21 legacy Coach tests still fail because they mock client.post while generation uses client.stream; no assertions were weakened or failures hidden. The prior cloud-draft synchronization browser failure was reproduced on checkpoint-1 during Checkpoint 2 and remains recorded, not claimed fixed here. Real origin-aware trade/draft cleanup operations work in this checkpoint's Django browser flow, but multi-device synchronization remains dedicated stabilization debt. Neither issue blocked the tested global flows. No paid provider calls or multi-journal coaching were added.

Individual journal analytics retain their existing client-history implementation; global views do not download all history. Global asset groups remain journal-qualified even if names match. No currency conversion or capital/flow assumptions are invented. Dark-theme screenshots and overflow checks are provided; exhaustive device/theme and professional chart inspection belong to Checkpoint 4. No generic spreadsheet importer, strategy/template/field-type feature or adaptive Coach was added. Query-count/bounds checks are not production latency or load benchmarks.

## Readiness and delivery

Ready for Checkpoint 4 professional chart refinement using the validated global response contract and existing shared visual components. Preserve all financial definitions and null/eligibility semantics while refining visuals. Baseline Coach/cloud-draft debt remains visible for stabilization.

Both repositories continue feat/phase-a-foundation and existing draft PRs frontend #6/backend #3 targeting main. No duplicate branches/PRs, merge or deployment. Focused commits and exact heads are recorded in the PR history and final delivery message.

## Modified file inventory

### tradetrack-frontend

- `AGENTS.md`
- `README.md`
- `docs/NAVIGATION_AND_SCOPE.md`
- `docs/PHASE_A_CHECKLIST.md`
- `docs/PRODUCT_DOCUMENTATION.md`
- `package.json`
- `src/api/global.api.js`
- `src/components/analytics/KpiRow.jsx`
- `src/components/dashboard/EquityCurveChart.jsx`
- `src/components/global/GlobalJournalView.jsx`
- `src/components/global/GlobalTradeEditor.jsx`
- `src/components/journal/TradePanel.jsx`
- `src/components/journal/TradePnlInput.jsx`
- `src/components/journal/TradeRiskInput.jsx`
- `src/components/journal/TradeTable.jsx`
- `src/components/layout/AppShell.jsx`
- `src/hooks/useGlobalJournalData.js`
- `src/i18n/fr.js`
- `src/journals/JournalContext.jsx`
- `src/pages/Journal.jsx`
- `tests/global-fixtures.mjs`
- `tests/global-journal-browser.mjs`
- `tests/journal-configuration-browser.mjs`
- `tests/phase-a-navigation-browser.mjs`

### tradetrack-backend

- `AGENTS.md`
- `core/global_analytics.py`
- `core/global_api.py`
- `core/global_scope.py`
- `core/urls.py`
- `docs/ARCHITECTURE_V2.md`
- `docs/CHECKPOINT_2_REPORT.md`
- `docs/CHECKPOINT_3_REPORT.md`
- `docs/GLOBAL_API.md`
- `docs/GLOBAL_JOURNAL_SCOPE_CONTRACT.md`
- `docs/PHASE_A_CHECKLIST.md`
- `docs/PRODUCT_DECISIONS.md`
- `readme.md`
- `tests/seed_global_browser.py`
- `tests/test_global_scope.py`

