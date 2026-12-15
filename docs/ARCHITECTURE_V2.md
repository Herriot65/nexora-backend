# Architecture direction

Status: target architecture, not a claim that all endpoints or workflows exist. See PHASE_A_CHECKLIST.md for implementation status.

Retain React/Vite/Tailwind/Recharts and Django/DRF/PostgreSQL. No new microservices, chart library or separate deployments. Journal owns financial settings, fields, trades, imports and Coach context. Reusable user-level services may reference journals without replacing this boundary.

One JournalProvider is authoritative. Workspace imports remain compatibility re-exports while active consumers migrate incrementally. Preserve existing journal-scoped APIs. Add explicit global scope endpoints only with ownership validation, filters before aggregation/pagination, bounded retrieval and no N+1 queries. Never retrieve all history in the browser simply to compute aggregate summary statistics.

Target routes: /dashboard, /trades, /analytics, /coach, /journals, /journals/:id/settings and /settings. Prefer ?journal=all or ?journal=<id>. Existing /journal/:id?tab=... links require compatible handling. Back, forward and refresh must preserve scope. Do not show All journals while retaining a hidden journal context in Coach; require an individual journal if aggregation is unsupported.

Incrementally separate journals, trades, analytics, fields, imports, Coach and integrations into focused modules. Do not move Django model identities between apps for cosmetic organization.

Existing configuration API: GET/POST /api/journals/ and GET/PATCH/DELETE /api/journals/:id/. Fields include journal_type (trading|backtest), currency, starting_capital, display_unit (R|USD|PCT), break_even_method (ratio|profit), break_even_value. UI camelCase values must map explicitly. No database migration is required for these existing properties.

Future adaptive fields: standardized core financial fields, optional standard fields, typed custom properties, trading-specific types, semantic descriptions, ordered timeframe sequences, stable field/option IDs, safe archival, reusable templates, strategy-based conditional visibility, and missing versus non-applicable values.

Future Strategy Library: reusable strategies owned by the user; journals enable/reference appropriate strategies. Descriptions, setups, rules and playbooks determine relevant fields. Cross-journal strategy analytics is a future feature. Automated compliance, enforcement and advanced versioning are deferred.

Universal Import pipeline: source adapters → schema discovery → deterministic type mapping → AI-assisted semantic mapping → validation → preview/confirmation → transactional ingestion. Discover custom fields, detect duplicates, retain provenance, support rollback and multi-source reconciliation/enrichment. Users should not rebuild their journal schema manually. Future adapters: Notion, CSV/Excel, Google Sheets, MT4/MT5, Word, PDF and trading journal exports. Only existing MT5 import is in Phase A.

## Checkpoint 2 implementation update

Functional routes and the JournalProvider URL scope boundary are now implemented, including explicit unavailable All states and journal-required Coach. Existing card management moved to /journals. Personal settings are at /settings; journal settings is /journals/:id/settings. Additive migration 0018 introduces is_archived on Journal through existing CRUD. The Checkpoint 2 aggregation proposal was implemented by Checkpoint 3; GLOBAL_API.md defines the current additive global read contract and explicitly unsupported metrics. See CHECKPOINT_2_REPORT.md for evidence and compatibility details.

Global scope resolution and aggregation now live in core/global_scope.py, core/global_analytics.py and core/global_api.py. Existing classification/threshold and drawdown services are reused; existing scoped endpoints retain their calculation semantics. Frontend global views use JournalProvider scope and bounded server aggregates instead of downloading all history.
