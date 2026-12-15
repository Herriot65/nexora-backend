# Phase A implementation checklist

Statuses: Planned, In progress, Implemented, Verified, Blocked. Verified requires executed evidence. Checkpoints 2 and 3 are implemented and validated as described below; full Phase A remains incomplete.

| Checkpoint | Status | Evidence / remaining work |
|---|---|---|
| Repository status and latest-main branches | Verified | Both clean on arrival; fetched main; frontend 4891ace, backend 886fc85; dedicated feat/phase-a-foundation branches |
| Audit and regression baseline | In progress | Routes, providers, configuration API, ownership and docs inspected; further charts/data-flow audit and complete browser baseline remain |
| Existing configuration persistence contract | Verified | New test_journal_configuration.py: create/update/fresh client/foreign-user denial; no schema change |
| Frontend configuration persistence/reconciliation | Verified | Frontend unit and browser regression; backend values authoritative; explicit conflict review with recovery copy; type/currency persisted |
| Navigation and terminology | Verified | Functional routes, explicit URL scope, legacy redirects, EN/FR controls, browser refresh/history and mobile drawer acceptance pass |
| Journal management and archival | Verified | Existing cards reused at /journals; create/open/rename/configure/archive/restore/confirmed delete; PostgreSQL ownership/history and migration rehearsal pass |
| Global scope and backend aggregation | Verified | Owner-scoped global reads, per-journal outcomes, weighted R statistics, grouped currencies, bounded analytics and origin-aware writes/imports pass PostgreSQL and real Django browser checks; unsupported financial metrics remain explicit |
| Personal/journal settings and import discoverability | Verified | /settings is independent of journals; journal settings retains financial/fields/MT5; provider/settings/security/session browser tests pass |
| Chart refinement | Implemented | Equity-only correction: added monthly bars removed; Dashboard Trade status and Analytics outcome neighbors restored; subdued shaded equity tested in 32 scope/theme/viewport views; product visual acceptance remains open |
| Technical consolidation | In progress | Workspace provider/API compatibility re-exports replace duplicate implementations; active consumer migration remains |
| Durable shared documentation | Implemented | Product vision, decisions, target architecture, roadmap, flows, chart guide and Notion design; backend authoritative |
| Full acceptance/regression validation | In progress | PostgreSQL and real global workflows verified; baseline Coach/cloud-draft debt and final visual/stabilization acceptance remain |
| Notion integration readiness | Blocked | Complete remaining Phase A acceptance before implementation; no importer added |

## Baseline, before implementation

Frontend at 4891ace: npm test passed (7 test files), production build passed. npm run lint failed in src/components/coach/CoachTradePicker.jsx:20 (react-hooks/set-state-in-effect). This same pre-existing failure remains; changed configuration files pass targeted ESLint.

Backend at 886fc85, existing /workspace/.tradetrack/venv, isolated SQLite DATABASE_URL: 239 passed, 21 failed. Failures are in test_coach.py, test_coach_scope.py and test_coach_settings.py. Tests mock client.post while current generation uses client.stream; failures include CoachUnavailable/provider error code mismatches. This identifies a likely mock/implementation mismatch, not verified production provider behavior. No paid provider calls or production database access performed. Full logs retained in /tmp/phase-a-backend-test.log for this workspace session.

## Checkpoint validation

Frontend: npm test passes 8 test files including journalConfiguration.test.js; production build passes. Targeted changed-file ESLint passes. journal-configuration-browser.mjs passes with isolated synthetic API responses: no automatic migration writes, explicit application, preserved recovery values, reload idempotence and keeping server settings. Backend new persistence/ownership test passes against isolated SQLite. PostgreSQL and real multi-device authentication are not verified; fresh API clients verify server persistence independently of browser storage.

No database/API schema changes, destructive migrations, merge or production deployment. Full Phase A acceptance is incomplete. The referenced screenshot attachments were not present in the conversation; no reference comparison is claimed.

## Draft review links

[Frontend #6](https://github.com/Herriot65/tradetrack-frontend/pull/6) · [Backend #3](https://github.com/Herriot65/tradetrack-backend/pull/3). Both target main from feat/phase-a-foundation. See backend docs/PHASE_A_CHECKPOINT_REPORT.md for the coordinated file inventory and limitations. Final browser check additionally verifies sidebar labels, sidebar Settings removal and mobile drawer controls at representative widths. Full navigation acceptance is still incomplete.

## Checkpoint 2 validation (supersedes initial-checkpoint status above)

Frontend unit suite: 41 tests across 9 files pass. Full ESLint and production build pass; the previous CoachTradePicker effect lint error is fixed. The checkpoint browser suite passes selector actions, scope persistence/history/refresh, legacy redirects, management CRUD/archive/restore, invalid settings IDs, EN/FR preference persistence, header controls and mobile navigation. The previous reconciliation browser suite passes. Adapted AI provider settings and real Django authentication/session/security browser suites pass.

Backend full isolated PostgreSQL 16 suite: 244 passed, the same 21 baseline Coach failures, with no new failing names. New archival/ownership, persistence, streamed transport and existing-data migration rehearsal tests pass. Normal migrations apply cleanly and makemigrations --check reports no changes. Targeted SQLite tests also pass. The temporary PostgreSQL container holds only synthetic test data.

An extra cloud-drafts browser check fails with “Cloud did not receive Plan from device A”; the same failure was reproduced on unchanged checkpoint-1 commit c338956 in a detached temporary worktree. It is not a new checkpoint regression; complete cloud draft browser acceptance is unverified. No draft implementation changed.

Snapshots: frontend artifacts/checkpoint-2 includes desktop/tablet/mobile management and desktop/mobile personal/journal settings. Shared details, file inventory and limitations: backend docs/CHECKPOINT_2_REPORT.md. Checkpoint 3 is ready for implementation of the proposed contracts; global aggregation remains unavailable, and existing Coach/cloud-draft regression debt remains recorded.

## Checkpoint 3 validation (supersedes the historical All-unavailable state)

Implemented global Dashboard/Trades/Analytics with explicit Trading/Backtesting, sample exclusions/inclusion, shared URL scope and persistent presentation units. Unknown/foreign IDs never select another journal. Existing settings, archival, legacy routing and metadata reconciliation remain. Coach still requires an individual journal.

PostgreSQL full suite: 253 passed and the same 21 legacy Coach failures, with no new failing names. Nine targeted global tests pass, including the 53% weighted-outcome example, heterogeneous thresholds/statuses/currencies/types/archive/synthetic states, missing versus zero, timezone boundaries, ownership, pagination and response bounds. Query evidence: 6 queries for 1-row and 30-row trade pages, 6 for Dashboard, 11 for Analytics, without N+1 growth. No new migration; makemigrations --check is clean.

Frontend: 41 tests across 9 files pass, full lint/build pass (non-failing bundle-size warning). Real frontend → Django → isolated PostgreSQL acceptance passes global totals/filtering/history, explicit destinations, origin-aware create/edit/delete with custom fields and EUR configuration, actual MT5 import/completion, UTC+14 calendar labels, EN/FR refresh, second-user isolation and mobile overflow. Earlier navigation/settings/management and reconciliation browser suites pass with valid empty global fixtures replacing obsolete unavailable-state expectations.

The 21 Coach failures and prior cloud-draft synchronization failure remain visible dedicated stabilization debt. No assertions were weakened. Real origin-aware trade/draft-cleanup operations pass, but multi-device draft synchronization is not claimed fixed. These did not block the tested global workflows. No Notion/adaptive-field/strategy/template/AI extension or professional chart redesign was added.

Authoritative implementation contract: backend docs/GLOBAL_API.md. Delivery, file inventory, screenshots, supported/unsupported definitions and limitations: backend docs/CHECKPOINT_3_REPORT.md. Ready for Checkpoint 4 chart refinement while preserving financial/null/eligibility semantics. No merge or deployment.

## Checkpoint 4 validation

Professional visualization refinement is implemented and visually inspected. The supplied ProTradingData/Nexora references were available in this checkpoint, superseding the initial missing-reference limitation. Shared chart guide is updated in backend docs; the complete implementation report, 52 published screenshots and review results are in [frontend CHECKPOINT_4_REPORT.md](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/CHECKPOINT_4_REPORT.md).

Before/after: 32 comparable Dashboard/Analytics scope/theme/width views per phase plus setup and distribution variants; every KPI/status/table value matches. Positive, negative, mixed, empty, missing and truncated states, actual emulated touch/keyboard inspection, light/dark and no page overflow pass. Frontend tests (9 configured files / 41 declared checks), lint and build pass. Analytics controls, current navigation/settings/management/header controls/mobile drawer and final built frontend → real Django → isolated PostgreSQL workflows pass. Backend full rerun: 253 pass and the same 21 Coach failures; targeted global 9 pass. Queries remain 6/6 for 1/30 trades, 6 summary, 11 Analytics. No financial/API/model/migration changes.

Largest JS chunk reduced from 624KB to 414KB through a global-view lazy boundary; total JS grows about 0.5%, summed gzip about 0.9%. No dependencies changed. Existing Coach/cloud-draft debt remains for Checkpoint 5. An older theme browser fixture also fails its login expectation on both current and unchanged checkpoint-3 builds; current theme matrix and navigation acceptance pass. No assertion weakening, merge or deployment. Ready for Checkpoint 5 stabilization; Phase A is not complete.

## Checkpoint 4 visual feedback — current status

The product owner rejected the first chart presentation as insufficiently close to the supplied reference. Technical test results did not constitute visual approval. A reference-alignment revision now pairs visible gradient equity with positive/negative monthly bars on desktop and stacks them on mobile. It preserves the existing monthly aggregates, financial definitions, drawdown, tables and multi-year heatmap. Current implementation, validation and focused screenshots: [CHECKPOINT_4_VISUAL_REVISION.md](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/CHECKPOINT_4_VISUAL_REVISION.md). Product visual acceptance is open; do not treat the previous “ready for Checkpoint 5” statement as approval of the initial charts.

## Latest clarification — equity only

The supplied image is an equity-rendering reference, not authorization for a new monthly bar chart. The added monthly component and its page wiring are removed. Original Dashboard Trade status, Analytics Win/loss and Profit/loss neighbors, and the global full-width layout are restored. The equity representation now uses a dark emerald fade, a subdued 1px boundary and zero baseline without dotted interior grids. Drawdown and existing financial values are unchanged. Current evidence and validation: [CHECKPOINT_4_EQUITY_CORRECTION.md](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/CHECKPOINT_4_EQUITY_CORRECTION.md). Earlier monthly-bar guidance and captures are superseded; visual acceptance is still open.

## Supplied equity component — current rendering

The user's midpoint-cubic connector and fixed user-space gradient are adopted for equity only. Individual SVG and Recharts global charts use equivalent endpoint-preserving horizontal-tangent curves. Five geometry tests verify bounded interpolation/no overshoot, endpoint fidelity, missing gaps and reference gradient anchoring. Numerical financial definitions and drawdown remain unchanged; original neighbors stay restored and no monthly bar is added. Current report/evidence: [CHECKPOINT_4_ROUNDED_EQUITY.md](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/CHECKPOINT_4_ROUNDED_EQUITY.md). This supersedes earlier linear-only connector guidance; visual acceptance remains open.

## Equity detail follow-up — current verified behavior

Verified: visible 1.5px equity outline; linear segments above 60 finite plotted observations; total R/exact maximum R drawdown subtitle; unique date labels at actual point positions. Individual monetary/percentage presentation does not change the R subtitle. Global drawdown remains the backend exact trade-level scalar. Empty, negative, zero and single-trade cases pass, including single global marker without a fabricated second observation. Original neighboring panels and financial contracts remain intact.

Verified: ten configured frontend test files, lint/build, 32 scope/page/theme/viewport browser views with unchanged KPI/status/table values, 28 edge-case combinations plus 320/768/1440px sweeps, and real built frontend → Django → isolated PostgreSQL integration without API mocks. Full backend suite was not rerun for this frontend follow-up. No runtime backend/model/API/migration/dependency changes. Existing 21 Coach failures, cloud-draft sync failure and legacy theme-fixture debt remain visible for Checkpoint 5. Product visual acceptance remains open; no merge/deployment.

Current report: [frontend equity rendering](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/CHECKPOINT_4_ROUNDED_EQUITY.md). [Current screenshots and executed results](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/review/equity-detail/README.md).

## Softer equity follow-up — current status

Implemented and visually verified: monotone X for up to 60 finite plotted observations, preserving segment bounds and a continuous intermediate slope instead of forced flat tangents; above 60 remains linear as requested. The 1.5px boundary is retained at 48% opacity with muted equity-only green/loss colors and softer theme-aware fills. No smoothing of data values, resampling, blur, loss of endpoints, new financial calculation or drawdown change.

Verified: ten configured frontend test files (eight geometry checks), lint/build, 32 scope/page/theme/viewport views with identical KPI/status/table values, 28 edge-case combinations plus width sweeps, and mixed/missing/empty/truncated touch scenarios. Current report/evidence: [softer equity screenshots and executed checks](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/review/equity-soft/README.md). Existing 21 Coach failures, cloud-draft and legacy-theme fixture debt remain for Checkpoint 5. Physical Safari/iOS untested; product visual acceptance remains open. No merge/deployment or backend runtime/API/model/migration/dependency changes.

The softer-equity follow-up also passes the real built frontend → Django → isolated PostgreSQL browser acceptance without API mocks. Full backend suite not rerun; historical Coach failures remain visible.

## Consolidated Checkpoint 4 handoff

Implementation and recorded technical checks are ready for Checkpoint 5 regression/stabilization; visual acceptance and final Phase A approval remain open. [Authoritative consolidated report](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/CHECKPOINT_4_REPORT.md) supersedes earlier conflicting visual descriptions. Latest verification remains the softer-equity evidence; this report consolidation does not claim another test run. Coach/cloud-draft/legacy-theme debt, hosted preview 503 and physical Safari/iOS coverage remain explicit limitations. No merge/deployment.

## Checkpoint 5 — regression and stabilization

Current work; do not infer product approval or deployment readiness.

| Work | Status | Evidence / next action |
|---|---|---|
| Baselines | Verified | 253 PostgreSQL passes / 21 Coach failures; cloud-draft Plan timeout; theme login timeout reproduced |
| Coach streaming contracts | In progress | Convert stale POST mocks to realistic SSE; preserve every behavioral assertion and investigate application failures |
| Cloud drafts | In progress | Missing JSON response headers in fixture verified; existing multi-device conflict/offline/cleanup test passes after fixture correction; real authenticated workflows still to validate |
| Browser fixtures | In progress | Repair explicit authenticated/anonymous session state and current settings routes |
| Complete financial/security/workflow regression | Planned | Full PostgreSQL and applicable serial browser runs |
| Migration rehearsal | Planned | Isolated 0017 → 0018 with representative related data and old scoped clients |
| Chart stability/WebKit | Planned | Preserve current paint/geometry; rerun matrix/edges and attempt available WebKit |
| Hosted preview | In progress | No retained platform diagnostics available; external availability remains unverified |
| Final report/Checkpoint 6 readiness | Planned | Publish logs, screenshots, reproducible commands and limitations |

## Checkpoint 5 final technical handoff — supersedes the in-progress table

| Work | Status | Current evidence / limitation |
|---|---|---|
| Coach regression and streaming defects | Verified | 284/0 full PostgreSQL suite; original 21 failures resolved, realistic fragmented SSE and 10 additional malformed/interrupted/cancellation cases |
| Multi-device drafts | Verified | Fixture JSON header repair; genuine new-draft identity fix; edit/new conflict/offline/reload/cleanup and real authenticated notes/custom/image/user/journal/All-scope origin/tombstone checks pass |
| Stale browser fixtures | Verified | 24 unique serial targets plus passing theme/cloud/real-drafts; initial and intermediate failures retained |
| Financial/security/workflow regression | Verified | 53%/6R, 9 global fixtures, 6/6/11 queries; ownership/session/cache/import and existing workflow coverage pass; production configuration is not inferred from local tests |
| Migrations/compatibility | Verified | Clean PostgreSQL migration run; representative related-data 0017→0018 rehearsal, old scoped reads and archive/restore; no unexpected migration |
| Chart stability | Verified | 32 paired views unchanged; geometry/edge/missing/truncated/touch and both themes at 320/390/768/1440; no chart redesign |
| WebKit/physical Safari | Blocked | Browser download policy denies CDNs; no physical-device claim |
| Hosted preview | Blocked | Local binding/HTTP success verified, user-observed hosted 503 unresolved; no retained platform captures; committed local sample alternative verified |
| Production deployment configuration | Planned | Four local check --deploy warnings retained; verify actual secret/session-cookie/HTTPS/HSTS/proxy configuration in Checkpoint 6 |
| Product visual/release approval | Planned | Separate product-owner and independent final review; no merge/deployment |
| Consolidated report and independent commands | Implemented | Backend docs/CHECKPOINT_5_REPORT.md and frontend docs/review/checkpoint-5; ready for Checkpoint 6 review with documented conditions |

Existing Coach/cloud-draft/theme *known regression debt is resolved in tested scope*; historical records remain, not current failing claims. Persistent server chat history remains unsupported by the existing product (active-session/download only); scheduled task history is tested. This is not new functionality added during stabilization. Full Phase A approval remains open.
