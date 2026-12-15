# Phase A — Checkpoint 2 delivery

Historical Checkpoint 2 snapshot. Current global functionality and validation are documented in CHECKPOINT_3_REPORT.md and GLOBAL_API.md.

Status: navigation, journal management, archival and settings separation implemented. Global aggregation is explicitly unavailable and remains Checkpoint 3. No Notion, strategies, adaptive field types/templates, compliance automation or chart redesign was added.

## Functionality

- Functional destinations: /dashboard (existing performance overview), /trades, /analytics, /coach. The sidebar still has exactly these four destinations, desktop collapse and the mobile drawer. Header language/theme controls remain.
- Existing journal cards reused at /journals. Create/open/rename/configure, active/archived tabs, archive/restore and explicitly confirmed deletion are available. Destructive actions are absent from the selector.
- Selector: All journals, individual journals, separator, New journal, Manage journals. Scope is explicit in ?journal=all|<id>; URL state drives refresh/back/forward, with a user-specific local preference for missing URLs. Selection stays on the functional page. Unknown IDs do not fall back to another journal.
- All scope sets activeJournal to null and renders an explicit unavailable state for performance/trades/analytics. Coach requires an individual journal and makes no hidden journal requests. The only current multi-journal numbers are labelled management counts, not trading statistics.
- /settings is independent of journal selection: profile information, language/appearance, timezone, existing security/session controls and AI provider/model configuration. Profile menu opens this page. No sidebar Settings item.
- /journals/:id/settings contains general/financial configuration, journal fields, MT5 import and archive/management access. Field customization remains in trade entry. Import is discoverable from Trades and journal settings; import refreshes the selected trade list. Selecting All from specific settings returns to management.
- Legacy /journal/:id?tab=... redirects preserve journal ID and breakdown/custom-field subviews. Older /workspace/:id and /workspace/:id/hub remain compatible. Invalid settings IDs show unavailable instead of another journal.
- Backend-authoritative configuration and explicit browser reconciliation/recovery copies are preserved. Journal creation accepts unknown capital as blank, omits it from the payload and retains established server defaults; negative capital is rejected. No invented history or financial calculation changes.

## API, migration and compatibility

Additive migration core.0018_journal_is_archived adds an indexed boolean on the existing Journal model, default false. Existing GET/POST/PATCH /api/journals/ CRUD exposes is_archived; PATCH true/false archives/restores. Ownership continues to use the existing owner-filtered queryset. IDs, financial configuration, trades and related records remain intact. List/detail include archived records for management; frontend active choices/counts exclude them, while explicitly opened archived journals are labelled.

No separate archival endpoint, global read/write endpoints or destructive data migration. Apply the backend migration before using frontend archive controls. Existing clients can ignore the additive response field. Prefer retaining the additive schema during code rollback: reversing the migration removes archive flags, though trade history/configuration remain preserved. Migration rehearsal uses disposable test data only.

## Validation

- Frontend npm test: 41 tests across 9 files pass. Full npm run lint and production build pass. The pre-existing CoachTradePicker synchronous-effect lint error is fixed by deferring its reset at the async boundary.
- phase-a-navigation-browser.mjs passes actual app/provider/router checks using synthetic API data: selector ordering/actions, scope persistence/history/refresh, functional page preservation, legacy routes, malformed settings IDs, create/rename/configure/archive/restore/confirmed deletion, setting separation, language/theme and mobile navigation.
- journal-configuration-browser.mjs passes explicit apply/keep, retained original recovery data, no automatic capital overwrite and idempotence after reload.
- Adapted coach-settings-browser.mjs passes provider/model/key saves, switching/removal, server fallback, safe errors, reload and 320/390/1280px layouts.
- Adapted session-browser.mjs passes real Django signup/login, CSRF, memory-only access tokens, HttpOnly refresh cookies, Remember me, multi-tab rotation/sign-out, immediate revocation, identity confirmation and failed-logout recovery using a temporary SQLite database.
- Full isolated PostgreSQL 16 suite: 244 passed, 21 failed. The failing test names exactly match the checkpoint-1 baseline (no new failing names). New persistence/ownership, archive/restore/history preservation, existing-data migration rehearsal and streamed Coach transport checks pass. Normal migrations apply cleanly; makemigrations --check --dry-run reports no changes. Targeted SQLite tests pass too.

## Existing failures and limits

The 21 Coach failures use legacy client.post mocks while generation calls client.stream. The new MockTransport test exercises real SSE response parsing and delta delivery without making provider calls, and passes. The legacy tests still fail; provider-specific behavior and real paid APIs were not validated or changed here. These failures are recorded rather than hidden by weakening assertions.

An additional cloud-drafts browser check fails with “Cloud did not receive Plan from device A.” The identical failure reproduces on unchanged checkpoint-1 commit c338956 in a detached temporary worktree. No draft implementation changed; complete cloud-draft browser acceptance remains unverified. An initial parallel-Vite reconciliation run also failed; it passes when run independently. Run Vite-based fixture suites serially because they share the optimizer cache.

Browser management acceptance uses an isolated mocked API. Backend archival/ownership and persistence have independent PostgreSQL coverage; authentication/security also has a real Django browser test. A full real-API management browser suite and every historical UI/visual fixture were not run. No production data, provider credentials, production migration, merge or deployment was used.

## Screenshots

Workspace artifacts under frontend artifacts/checkpoint-2 (excluded from Git):

- journals-1440.png, journals-768.png, journals-390.png
- journal-settings-desktop.png, journal-settings-mobile.png
- personal-settings-desktop.png, personal-settings-mobile.png
- trades-all-mobile.png

Desktop management, mobile management, personal settings and journal settings were visually inspected. Screenshots use synthetic journals and dark theme; these are workflow captures, not chart before/after comparisons. Capture helpers wait for finite entry animations to finish.

## Checkpoint 3 readiness

Ready to implement global aggregation against the shared scope boundary and documented proposal in GLOBAL_JOURNAL_SCOPE_CONTRACT.md. That document identifies frontend hooks/API modules, existing backend endpoints/services, proposed additive global read contracts, ownership/filtering/pagination rules and financial eligibility requirements. Per-journal break-even classification, live/backtesting separation, archived/synthetic exclusions, currency compatibility, missing-value handling and valid return/drawdown methodology are required. Do not average journal summaries or duplicate financial calculations. Existing Coach/cloud-draft test debt remains visible.

## Git delivery

Both repositories continue feat/phase-a-foundation; existing draft PRs remain frontend #6 and backend #3 targeting main. No duplicate branch/PR, merge or deployment. Focused implementation commits include frontend 2710ef6 (lint), 8dcb020 (unknown capital), be51535 (routes/management/settings); backend 7e97228 (archival), 52a593c (stream contract) and ac70896 (migration rehearsal). Later verification/documentation commits are listed in the PR history.

## Modified file inventory

### tradetrack-frontend

- `README.md`
- `docs/NAVIGATION_AND_SCOPE.md`
- `docs/PHASE_A_CHECKLIST.md`
- `package.json`
- `src/App.jsx`
- `src/api/journals.api.js`
- `src/components/coach/CoachTradePicker.jsx`
- `src/components/dashboard/JournalFormDialog.jsx`
- `src/components/dashboard/JournalSwitcher.jsx`
- `src/components/journal/JournalSettingsDialog.jsx`
- `src/components/journal/OverviewTab.jsx`
- `src/components/layout/AppShell.jsx`
- `src/components/layout/UserSettings.jsx`
- `src/i18n/fr.js`
- `src/journals/JournalContext.jsx`
- `src/journals/journalConfiguration.js`
- `src/journals/journalScope.js`
- `src/pages/Coach.jsx`
- `src/pages/Journal.jsx`
- `src/pages/Journals.jsx`
- `src/pages/LegacyJournalRoute.jsx`
- `src/pages/PersonalSettings.jsx`
- `src/schemas/journalSchema.js`
- `tests/coach-settings-browser.mjs`
- `tests/journal-configuration-browser.mjs`
- `tests/journalConfiguration.test.js`
- `tests/journalScope.test.js`
- `tests/phase-a-navigation-browser.mjs`
- `tests/session-browser.mjs`

### tradetrack-backend

- `core/migrations/0018_journal_is_archived.py`
- `core/models.py`
- `core/serializers.py`
- `docs/ARCHITECTURE_V2.md`
- `docs/CHECKPOINT_2_REPORT.md`
- `docs/GLOBAL_JOURNAL_SCOPE_CONTRACT.md`
- `docs/PHASE_A_CHECKLIST.md`
- `docs/PHASE_A_CHECKPOINT_REPORT.md`
- `readme.md`
- `tests/test_coach_stream_contract.py`
- `tests/test_journal_archival.py`
- `tests/test_journal_archive_migration.py`

