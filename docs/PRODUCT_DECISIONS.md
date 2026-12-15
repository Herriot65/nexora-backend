# Product decisions

- Journal and Trade remain principal domain models; retain Django identities and migration history.
- Journal configuration is defined once and reused by future trades. Never require selecting a template for every trade.
- Backend configuration is authoritative. Browser preferences, caches and temporary drafts may remain local. Never infer unknown starting capital or overwrite backend defaults merely because a browser has different values.
- Local configuration conflicts require explicit review. Preserve recovery values and make reconciliation idempotent. Treat zero capital as a stored value, not evidence that data is absent.
- All journals is an explicit scope, never an alias for the first journal. Journal selection must preserve the current functional page and survive navigation/refresh.
- Live trading and backtesting must remain distinguishable. Archived journals do not silently contribute to active statistics. Synthetic records require explicit inclusion.
- Aggregate underlying eligible trades after filters. Count records; compute win rate from combined outcomes; average only available R; sum valid realized R. Profit factor requires compatible gains/losses. Never sum percentages, average journal win rates, or combine currencies without valid conversion. Unsupported metrics are unavailable.
- Percentage returns require a documented capital/flow methodology; drawdown requires an explicitly ordered compatible performance series.
- Personal settings are independent of journal scope. Quick language and theme controls stay in the header.
- Do not merge, deploy to production or initiate destructive production migrations without explicit approval.

- Global realized performance is normalized recorded R, not financial account equity or drawdown. Money remains grouped by currency; percentage returns are unavailable without a valid capital/flow methodology. GLOBAL_API.md defines implemented eligibility and units. Existing scoped financial semantics remain unchanged.
