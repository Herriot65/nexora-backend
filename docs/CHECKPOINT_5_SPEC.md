# Nexora — Phase A, Checkpoint 5: Regression and Stabilization

Continue Phase A using the existing development branches and draft pull requests:

- Frontend: `feat/phase-a-foundation`, PR #6.
- Backend: `feat/phase-a-foundation`, PR #3.

Do not create duplicate branches or pull requests. Do not merge or deploy.

Read the authoritative product documentation, consolidated Checkpoint 4 report, previous checkpoint reports, GLOBAL_API.md, CHART_DESIGN_GUIDELINES.md and Phase A implementation checklists.

## 1. Objective

Stabilize the complete Phase A implementation and establish reliable production-readiness evidence.

This checkpoint is dedicated to correctness, reliability, regression testing, security and resolving accumulated technical debt.

Do not introduce new product features or undertake another visual redesign.

Preserve the current chart implementation and visual direction unless a genuine rendering defect requires correction.

Product-owner visual approval remains separate from technical acceptance.

## 2. Resolve legacy AI Coach test failures

Investigate and resolve the 21 legacy backend Coach test failures.

Previous investigation identified a mismatch between tests mocking `client.post` and the current implementation using `client.stream`.

Do not assume that all failures are exclusively test defects. Inspect each failing test and its intended behavioral contract.

Requirements:

- Update stale mocks to match the actual streaming transport.
- Preserve the original behavioral expectations.
- Use realistic mocked SSE responses where appropriate.
- Do not weaken assertions merely to achieve a passing suite.
- Fix genuine application defects if discovered.
- Keep provider calls isolated from paid external APIs.

Validate existing functionality covering:

- Conversation creation and retrieval.
- Persistent conversation history.
- Streaming responses.
- Delta parsing and delivery.
- Conversation cancellation.
- Error handling.
- Provider authentication errors.
- Malformed or interrupted provider responses.
- Provider and model selection.
- Journal ownership and scope.
- Scheduled Coach tasks.
- Existing usage controls and configuration.
- Explicit individual-journal requirement.

Do not implement multi-journal coaching or adaptive coaching functionality.

The target is a fully passing backend regression suite with meaningful streaming coverage.

## 3. Investigate and resolve cloud-draft synchronization

The existing multi-device browser regression fails with:

`Cloud did not receive Plan from device A.`

This failure was reproduced on an unchanged earlier checkpoint and remains unresolved.

Investigate the underlying cause before making changes.

Determine whether the failure originates from:

- Application synchronization logic.
- Authentication or session behavior.
- Network request sequencing.
- Debounced saves.
- Incorrect draft identities or scopes.
- Revision handling.
- Stale browser state.
- Test fixture assumptions.
- Another verified cause.

Validate draft behavior using two independent authenticated browser contexts.

Required scenarios:

- Create a new trade draft on device A.
- Retrieve the corresponding cloud draft on device B.
- Update an existing draft.
- Reload and recover unsaved work.
- Switch journals without leaking draft content.
- Switch users without exposing previous-user drafts.
- Preserve custom fields.
- Preserve rich-text notes.
- Preserve supported screenshots and attachments.
- Handle temporary network failures.
- Retry failed saves without duplicating records.
- Handle concurrent edits without silently losing newer work.
- Submit a draft as a completed trade.
- Clean up the correct draft after successful submission.

Test both existing individual-journal workflows and origin-aware trade entry from All journals.

Use the existing draft architecture and revision mechanisms where possible.

Do not implement an unnecessarily complex collaboration system.

Do not silently overwrite user data to resolve conflicts.

If existing synchronization semantics are incomplete or ambiguous, document them and implement the safest compatible behavior.

## 4. Repair stale browser regression fixtures

Investigate the legacy theme browser suite and other existing fixtures that no longer reflect the current application structure.

Update obsolete assumptions concerning:

- Personal settings routes.
- Journal-specific settings.
- Authentication.
- Navigation.
- Journal scope.
- Theme controls.
- Language controls.
- Responsive layout.

Preserve meaningful test assertions.

Run Vite-based fixture suites serially where necessary to avoid shared optimizer-cache interference.

Distinguish test-environment failures from genuine application defects.

Do not delete failing tests simply because navigation has changed.

## 5. Full Phase A functional regression

Revalidate every previously delivered checkpoint.

### Journal configuration and persistence

- Backend-authoritative currency, type and financial configuration.
- Safe browser metadata reconciliation.
- Explicit keep/apply conflict resolution.
- Recovery metadata preservation.
- Idempotent behavior after refresh.
- Multi-device configuration consistency.
- Unknown capital and valid zero handling.

### Navigation and settings

- Four functional sidebar destinations.
- Journal selector.
- Personal settings through the profile menu.
- Journal-specific settings.
- Language and theme controls.
- Mobile navigation.
- Browser refresh, back and forward.
- Legacy URL compatibility.
- Explicit handling of invalid journal identities.

### Journal management

- Create.
- Open.
- Rename.
- Configure.
- Archive.
- Restore.
- Confirmed deletion.
- Historical data preservation.
- Ownership enforcement.

### Trade workflows

- Create, edit and delete.
- Search and filters.
- Ordering and pagination.
- Standard and custom fields.
- Rich-text notes.
- Screenshots.
- Drafts.
- Explicit destination selection from All journals.
- Origin-aware editing and deletion.

### Existing import functionality

- MT5 import.
- Duplicate prevention.
- Correct journal destination.
- Completion summaries.
- Financial values and currency labels.
- Trade-list and analytics refresh after import.

## 6. Financial and analytical regression

Use GLOBAL_API.md as the authoritative financial contract.

Revalidate:

- Originating-journal break-even thresholds.
- Manual status overrides.
- Weighted win rates.
- Missing versus zero R values.
- Realized R totals and averages.
- Expectancy.
- Normalized R profit factor.
- Exact trade-level normalized drawdown.
- Bucketed cumulative series.
- Currency separation.
- Trading/backtesting separation.
- Archived journal exclusions.
- Synthetic-data exclusions.
- Timezone-aware date filters.
- Grouping and pagination.
- Truncation indicators.
- Unsupported metric states.

Preserve the existing individual-journal financial calculations.

Do not introduce new percentage-return methodologies, cross-currency conversions or account-equity assumptions.

Re-run the manually established multi-journal financial fixtures.

Confirm that the known 53% weighted win-rate and 6R fixture remains correct.

## 7. Chart regression and visual stability

Preserve the latest Checkpoint 4 visual implementation.

Specifically retain:

- Current equity line and area treatment.
- Shape-preserving monotone interpolation for sparse observations.
- Linear rendering above the documented density threshold.
- Actual observation endpoints and date alignment.
- Compact drawdown rendering.
- Existing neighboring Dashboard and Analytics panels.
- Current monthly tables and heatmaps.

Do not reintroduce the removed monthly bar chart.

Confirm that all numerical values remain independent of chart interpolation.

Re-run applicable geometry, chart matrix, edge-case and real-API browser checks.

Validate both themes and representative widths:

- 320px.
- 390px.
- 768px.
- 1440px.

Obtain representative WebKit/Safari testing where technically available.

Clearly distinguish emulated WebKit/mobile testing from physical iPhone or Safari acceptance.

Do not claim physical-device coverage unless actually performed.

## 8. Investigate interactive preview availability

The Codex Cloud HTTP preview has repeatedly returned 503 despite the local application returning HTTP 200.

Investigate the issue using available environment diagnostics.

Check:

- Application host binding.
- Configured listening port.
- Process lifecycle.
- Preview proxy configuration.
- Frontend/backend connectivity.
- Environment-specific URL configuration.
- Available platform logs.

Do not introduce production infrastructure changes merely to repair a temporary development preview.

If the failure belongs to the hosted preview platform and cannot be resolved within the repositories, document the evidence and provide a reproducible alternative for reviewing the application.

Keep GitHub screenshots and validation logs available as durable review evidence.

Never claim that local HTTP 200 proves external preview availability.

## 9. Security and data integrity

Review the changes accumulated across Phase A.

Verify:

- Journal ownership enforcement.
- Trade ownership enforcement.
- Global API isolation between users.
- Draft isolation.
- Cache invalidation and user isolation.
- Session rotation and revocation.
- Secure authentication behavior.
- No accidental exposure of API credentials.
- No sensitive data in logs or published screenshots.
- Safe archival and restoration.
- Explicit confirmation of destructive actions.
- Preservation of journal IDs and trading history.

Use isolated test environments only.

Do not access or modify production data.

## 10. Database and migration readiness

Phase A includes the existing additive archival migration:

`core.0018_journal_is_archived`

Rehearse the migration using isolated PostgreSQL with representative existing journal and trade data.

Verify:

- Existing journals remain active by default.
- Existing trades remain intact.
- Related records remain intact.
- Archive and restore work after migration.
- Old scoped API clients remain compatible.
- No unexpected migration is required.

Run:

- Normal Django migrations.
- `makemigrations --check --dry-run`.
- Full backend tests against isolated PostgreSQL.

Document the deployment and rollback implications.

Do not apply migrations to production.

## 11. Frontend and backend quality checks

Run the complete applicable validation suites.

Frontend:

- Unit tests.
- ESLint.
- Production build.
- Browser regression tests.
- Real Django/PostgreSQL integration tests.
- Chart geometry and visual regression.
- Authentication and session tests.
- Multi-device draft tests.

Backend:

- Full PostgreSQL test suite.
- Coach streaming tests.
- Authentication and ownership tests.
- Journal persistence and archival tests.
- Global scope and analytics tests.
- Import tests.
- Draft tests.
- Migration consistency checks.

Compare results against the historical baselines.

Report newly discovered failures separately from previously known issues.

Aim for zero unresolved application regressions.

Do not skip, suppress or weaken tests to produce an artificial all-green result.

## 12. Performance verification

Preserve the existing lazy-loading improvement and chart bundle separation.

Record the final production bundle sizes.

Revalidate global API query bounds and pagination efficiency.

Avoid unnecessary requests, duplicated providers, stale caches or downloading complete historical datasets for simple global statistics.

Do not undertake major performance refactoring without evidence of a meaningful problem.

Distinguish query-count tests from actual production load measurements.

## 13. Final stabilization evidence

Publish a consolidated Checkpoint 5 report in the repository.

Include:

1. Summary of resolved defects.
2. Root cause of each previous failure.
3. Explanation of implementation and test changes.
4. Before-and-after test results.
5. Full PostgreSQL regression results.
6. Frontend validation results.
7. Multi-device draft synchronization evidence.
8. Browser and device coverage.
9. Financial regression evidence.
10. Security and data-integrity findings.
11. Database migration rehearsal results.
12. Preview availability status.
13. Bundle-size observations.
14. Remaining limitations.
15. Exact branch heads, commits and PR links.
16. Readiness assessment for Checkpoint 6.

Publish relevant logs, screenshots and reproducible validation commands.

Update the implementation checklists in both repositories.

Distinguish:

- Implemented.
- Tested.
- Independently reproducible.
- Awaiting product-owner approval.
- Blocked or unresolved.

## 14. Scope restrictions

Do not implement:

- Notion integration.
- Generic CSV or spreadsheet import.
- Reusable strategy library.
- Adaptive custom fields.
- Conditional fields.
- Journal templates.
- Automated strategy compliance.
- Multi-journal AI Coach.
- New financial aggregation methodologies.
- Another visual redesign.

Phase A must be stabilized before additional functionality is introduced.

## 15. Git delivery

Continue working on the existing development branches.

Use focused commits for each resolved issue.

Update the existing draft pull requests.

Do not merge, deploy or execute production migrations.

Checkpoint 5 should conclude with a clear technical readiness assessment, not an automatic production release.

Checkpoint 6 will be reserved for independent final review, product-owner approval and a coordinated deployment decision.