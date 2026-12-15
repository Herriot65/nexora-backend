# Phase A — Checkpoint 5: Regression and stabilization

Date: 5 December 2026. **Ready for Checkpoint 6 independent final review, with the limitations and approval conditions below.** No known application regression remains in the executed suites. This is not production approval or a claim that all environments/devices were tested. Product-owner visual acceptance remains separate; Phase A is not automatically released.

Both repositories retain `feat/phase-a-foundation`, targeting main through existing draft [frontend PR #6](https://github.com/Herriot65/tradetrack-frontend/pull/6) and [backend PR #3](https://github.com/Herriot65/tradetrack-backend/pull/3). No duplicate branch/PR, merge, deployment or production migration. [Approved checkpoint specification](CHECKPOINT_5_SPEC.md).

## 1. Resolved failures and root causes

| Finding | Verified cause | Resolution and preserved contract |
|---|---|---|
| 21 baseline Coach failures | Tests mocked client.post while generation uses client.stream; fake JSON replies did not exercise real delta/tool assembly | Real HTTPX SSE fixtures with fragmented content and tool arguments; original assertions for output/evidence, scope, provider/model/key, signatures, retries, errors, usage controls and task behavior preserved |
| Gemini failures revealed by repaired mocks | Application discarded message-level and tool-call-level extra_content signatures in streamed deltas | Retain opaque metadata when assembling tool messages; the original signature-preservation assertions now pass |
| Incomplete/malformed upstream replies | An EOF after partial text could look like successful completion; malformed tool shapes were insufficiently bounded | Require a terminal marker/finish event; reject malformed deltas/tool functions and excessive tool calls; preserve sanitized errors, never replay partial work automatically |
| Disconnected Coach streams | Closing the HTTP response did not signal the background worker | Response generator finally signals cancellation; worker checks before generation/on incoming chunks. Cooperative cancellation verified, without paid provider calls |
| Cloud baseline: Plan never received | Shared trade fixture omitted application/json response headers; real validator correctly rejected its synthetic API responses | Correct adapter headers; validator stays unchanged. Original two-device edit/conflict/offline/cleanup test passes |
| New trade failed to restore on device B | Local random draft-instance IDs differed across browsers; form rejected an otherwise revision-validated cloud record | Accept revisioned cloud recovery while preserving owner/journal/local identity boundaries, conflict decisions and tombstones; reproduced before fix and verified with real Django/PostgreSQL |
| Theme/login fixture | Stub authenticated /auth/me before sign-in; old Settings dialog assumptions; Home key now targets Design before Color mode | Model anonymous/signed-in state explicitly; use current /settings route and real keyboard focus transitions. Persistence/cross-tab/blocked-storage assertions retained |
| Other legacy fixtures | Obsolete text inputs, section buttons/labels, fixed table column indexes and old POST Coach replies/routes | Use current accessible controls, actual scoped sort key display_pnl_r, five current sections with all six typed test fields, actual continuation editor scope and SSE. Follow-up history, tasks, notes, zero values and persistence assertions retained |
| Assistant Copy answer placement | Action toolbar was positioned above the answer despite the tested below-answer contract | Minimal assistant-only CSS places controls below the answer; user-message long-press behavior retained. No chart redesign |
| Image drag placement assertion | Overlay activation/reflow invalidated the test's stored mouse coordinates; release hit the wrapper/grid gap | Re-read live target geometry and assert the exact hit target before release. All mouse/touch, row placement, section move, keyboard, scroll, upload retry and persistence assertions pass; no application drag logic changed |

Not every stale test was converted indiscriminately: provider connection checks still use non-streaming POST because that is their actual implementation. No failed test was deleted, skipped or weakened to manufacture a green result. Initial/intermediate failure logs are preserved alongside final results.

## 2. Before and after validation

[Published logs, screenshots and reproducible commands](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/review/checkpoint-5/README.md).

| Check | Baseline | Latest result |
|---|---|---|
| Full isolated PostgreSQL suite | 253 passed / 21 Coach failures | **284 passed / 0 failed**; 10 additional malformed/interrupted/cancellation cases; 174 non-failing staticfiles-directory warnings |
| Existing cloud edit-draft browser | Plan timeout | Pass: device A/B, revision conflict, explicit load/keep, offline/reload/retry, stale resurrection rejection and non-blocking cleanup |
| New cross-device draft | Newly reproduced failure before application fix | Pass with independent browsers and with real Django/PostgreSQL |
| Legacy theme suite | Login form timeout; later stale routes/keyboard assumptions | Pass in EN/FR, 320–1440px, anonymous/authenticated, storage blocked, keyboard, system mode and cross-tab |
| Frontend unit tests | Passing | **10 configured files pass**, including existing financial/scope/cache and eight equity geometry checks |
| ESLint / production build | Passing | Pass; changed .mjs scripts also pass Node syntax checks |
| Broad serial browser sweep | Seven stale-suite failures identified in the first sweep | **24 unique targets have passing latest results**; plus passing theme, cloud-draft and real-draft suites |
| Global financial/query fixtures | Previous manually established expected values | Nine PostgreSQL cases pass; 53% weighted win rate / 6R real browser fixture remains correct |
| Chart regression | Latest Checkpoint 4 soft-equity implementation | 32 views and all KPI/status/table values unchanged; geometry/edges/mixed/missing/empty/truncated/touch pass |
| Clean migrations | Existing additive archival migration | Fresh disposable DB applies all migrations; representative-data 0017→0018 rehearsal passes; no new migration needed |

The 24 serial targets cover configuration reconciliation, Phase A navigation/management, trade form/list, custom fields/actions, rich notes, images/placement/image text, entry preferences, new-entry actions, draft recovery, analytics controls, currency/scroll, Coach UI/settings, language, invalid-auth routing, real sessions, real global workflows and chart matrix/edges/scenarios. They ran serially to avoid shared Vite cache interference. Latest results per repaired target are combined explicitly; unaffected passing suites were not needlessly rerun. The report does not imply one uninterrupted all-green first run.

Frontend unit runner reports file-level units, not 10 individual assertions. Backend requests/provider replies are isolated from paid services. Mock browser suites are distinct from real-Django evidence.

## 3. Real authenticated draft evidence

The committed real-drafts-browser test uses the built frontend, actual Django authentication/CSRF and disposable PostgreSQL, with **no API response mocks**. Four independent contexts verify:

- All journals requires an explicit destination before the existing EUR journal form opens.
- New-draft notes, custom-field values and a privately stored image hydrate on another device.
- Edits conflict by revision; loading cloud data is explicit. Refresh restores unsaved work.
- A different journal does not inherit the EUR draft.
- An authenticated foreign user receives 404 for both draft JSON and its private image.
- Switching users in the same browser profile does not reveal the previous user's local/cloud recovery.
- Submission creates the trade through its originating journal, then clears that draft with a revision tombstone.
- A stale second device cannot resurrect the submitted draft silently.

The original fixture test separately verifies explicit Keep this draft, failed saves/offline reload/reconnect and cleanup that does not delay Save. Backend draft tests verify bounded payloads, ownership, private image cache headers, deduplication and tombstones. Image workflow tests preserve supported notes/layout and upload retry identities.

**External-storage limit:** private draft image bytes use real Django/PostgreSQL. The synthetic image is explicitly removed before final trade submission in this isolated real-API test; production Supabase storage is never contacted. Completed-trade image upload/retry contracts are covered with isolated storage/fixture responses, not a production storage exercise.

## 4. Financial and scope regression

GLOBAL_API.md remains authoritative. No financial reducer/definition or new methodology changed.

Coverage retains originating-journal break-even thresholds and manual overrides; weighted outcomes; missing versus zero; realized R totals/averages/expectancy/profit factor; exact trade-level normalized drawdown versus bucketed cumulative series; separate currencies; trading/backtesting; active/archive/sample eligibility; timezone-aware date filters; catalog identity, grouping, bounds, pagination/truncation and unsupported metric states. Existing individual-journal calculation semantics are unchanged.

Real global browser acceptance verifies 53% / 6R, currency labels, type/date/sample selection, history/refresh, origin-aware trade CRUD/custom fields and real MT5 import. Backend import tests retain duplicate prevention and journal ownership. Authentication/session tests exercise real registration/sign-in/refresh/logout/rotation/revocation and account isolation. Query counts are **6 for both 1-row and 30-row trade reads, 6 summary, 11 Analytics**: functional query evidence, not production load measurements.

## 5. Charts, browser and device coverage

The current Checkpoint 4 direction is preserved: soft green, 1.5px outline at 48% opacity; monotone X up to 60 plotted observations; linear above 60; actual point endpoints/date alignment; exact R summary; compact linear drawdown; original neighboring panels; existing monthly tables/heatmaps. No removed monthly bar is reintroduced. No chart paint/geometry source change was made in Checkpoint 5.

Chromium desktop/emulated touch checks cover 320, 390, 768 and 1440px in light/dark. Additional workflow tests cover other relevant widths. Rendered screenshots were inspected and numerical values remain independent of interpolation.

**Blocked:** WebKit was absent. Installation attempted the available Playwright CDNs and was denied with 403 Domain forbidden by environment policy. No WebKit/Safari-engine success or physical iPhone/Safari acceptance is claimed. Instructions and the failed install log are published for independent reproduction where access is available.

## 6. Security and data integrity

Verified in isolated suites: journal/trade/global ownership; unknown/foreign IDs never falling back to another journal; draft/image and same-browser user isolation; user/scope-aware query identities; mutation invalidation; cookie-backed session rotation/revocation; sanitized provider/auth errors; private draft image responses; safe archive/restore and explicit deletion; stable IDs/configuration/history across migration. Existing custom-field/data recovery behavior remains explicit and idempotent.

All review fixtures/screenshots are synthetic. No production account, trade data, provider credential or production migration was accessed. No sensitive production log was published. API validator/authentication assertions remain intact.

**Local deployment-check findings, not verified production settings:** manage.py check --deploy with DEBUG=False and secure auth cookies reports four unsilenced warnings: W004 (HSTS unset), W008 (HTTPS redirect/proxy policy), W009 (local development SECRET_KEY), W012 (Django session-cookie secure flag). The test environment uses development configuration, and production settings were not inspected or changed. Checkpoint 6 must verify a strong secret, secure session cookies and HTTPS/HSTS/proxy policy in the actual intended deployment configuration before any release decision. This report does not claim production security approval.

## 7. Database, API and compatibility

No model/API schema/new migration is introduced. Internal generate_reply adds an optional cancellation callback; existing callers remain compatible. Streamed metadata/error handling changes do not add public endpoints. The frontend recovery fix uses the already existing revisioned draft response, so it remains compatible with the previous draft API.

The existing additive core.0018_journal_is_archived defaults journals active and adds an indexed Boolean. The isolated representative-data rehearsal preserves journal configuration, trades, custom fields, screenshots, drafts and Coach tasks, then verifies archive/restore and old journal-scoped reads. Fresh normal migrations succeed and makemigrations --check --dry-run reports no changes.

Deployment/rollback considerations: stage a backup and apply 0018 only through the later approved deployment process if absent. Prefer application rollback retaining the additive database column. Reversing 0018 removes archive flags; preserve/export archive state before any separately approved schema rollback. No production migration or rollback was performed here.

## 8. Interactive preview and independent review alternative

Environment status lists HTTP port 3000; the existing process remains bound to 0.0.0.0:3000 and returns local HTTP 200. User-observed hosted portal 503 remains unresolved. Available diagnostics return no retained captures. An agent-side hosted probe is denied by the outbound proxy with CONNECT 403; that is not proof of the incoming portal's root cause or health. Repeated local-success claims are not substituted for external verification.

A committed read-only alternative, frontend scripts/sample-preview.mjs, runs the current app with clearly labelled synthetic data and rejects writes with 405. Locally verified at 390px with the correct R subtitle. Run `node scripts/sample-preview.mjs` and open localhost:3000 on that same computer; PREVIEW_PORT overrides the port. This is a development review tool, not production infrastructure, public publishing or a repair of the hosted gateway. Real functional acceptance uses the separate Django tests. GitHub evidence remains available without any running preview.

## 9. Performance and bundle

Final build: **1,916,252 minified JS bytes**, **580,615 summed per-file gzip bytes**; largest chunk **414,018 bytes**, GlobalJournalView **385,686 bytes**. Measurement is file size/summed compression, not actual transfer/load latency. The prior lazy-loading separation remains; no dependency change, warning-limit relaxation or major performance refactor. Do not describe chunk splitting as a reduction in total application bytes.

Global reads remain server-aggregated and bounded. No complete trade history download was introduced for simple global summaries. Query evidence is recorded above.

## 10. Delivery, reproducibility and review status

[Frontend implementation/test inventory](https://github.com/Herriot65/tradetrack-frontend/blob/feat/phase-a-foundation/docs/review/checkpoint-5/README.md) and full before/intermediate/after logs are published with the review gallery. Backend runtime changes are limited to core/coach.py and core/coach_api.py; tests cover SSE fixtures, existing Coach behaviors, malformed/interrupted streams, cancellation and migration preservation. Frontend runtime changes are limited to accepting revisioned cloud recovery in TradePanel and correcting assistant copy-action placement. Other edits repair tests, add serial/review tools and document evidence.

Focused implementation commits:

| Repository | Commit | Purpose |
|---|---|---|
| Backend | 09146c0 | Stream mocks/contracts, Gemini metadata, incomplete stream/disconnect handling |
| Backend | 3d03c38 | Related-data archival migration rehearsal |
| Backend | e74c1e2 | Malformed/bounded provider tool deltas |
| Frontend | 62ffb62 | New-draft recovery and real multi-device test |
| Frontend | 701b842 | Coach copy-action rendering and account/browser fixtures |
| Frontend | 4951a63 | Current trade/custom/image fixtures and cross-account recovery |
| Frontend | 8000103 | Stable image-drag regression and local/serial review tools |

Tested implementation heads before evidence-only delivery commits: frontend 800010388dd7e09d679ce566c92c68530fe8ae00 and backend e74c1e2bd636b139c5485b143fad0ffb49c14dda. Any subsequent evidence-only commits are identified in PR history/final handoff; exact current branch heads are visible in the existing PR metadata. The small final screenshot-only test addition does not change application behavior.

| Status | Meaning here |
|---|---|
| Implemented | Confirmed application defects and stale fixtures repaired |
| Tested / Verified | Published current PostgreSQL, unit, lint/build, browser, migration and query results |
| Independently reproducible | Scripts, commands and fixed fixtures committed; independent reviewer execution is still Checkpoint 6 work |
| Awaiting product-owner approval | Final visual acceptance, release scope and coordinated merge/deployment decision |
| Blocked/unresolved | Hosted portal access, policy-blocked WebKit/physical-device coverage, actual production configuration verification |

## 11. Remaining product limits and Checkpoint 6

The existing Coach explicitly says chats are not saved: active conversation history and download are supported, but persistent server conversation storage does not exist. Scheduled tasks/run history is persistent and tested. No new conversation-storage feature is added under stabilization restrictions; any requirement beyond current semantics needs an explicit product decision. Provider cancellation is cooperative at available chunks/checkpoints; a blocked read may continue until the existing read timeout, not an instantaneous TCP-close guarantee.

**Ready for independent final review with conditions, not automatic production readiness.** Checkpoint 6 should independently reproduce the clean results, review SSE/draft changes and migration/rollback guidance, verify intended production security configuration, obtain available Safari/physical-device and final product visual review, and resolve hosted preview access or explicitly accept the independent local/GitHub review path. Only then make a coordinated deployment decision with explicit approval.

No Notion, generic spreadsheet import, strategies, adaptive/conditional fields, templates, multi-journal/adaptive Coach, compliance automation or new financial methodology was implemented. Notion remains after Phase A acceptance.
