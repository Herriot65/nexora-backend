# Notion migration — next major phase

Design only; no Notion importer is implemented in Phase A.

Start with a read-only internal integration for personal use. Store credentials securely on the backend; never put tokens in browser storage or logs. Discover authorized databases/data sources, property definitions, records, page content and recursively nested blocks. Preserve notes, screenshots and supported attachments.

Map standardized fields; propose typed custom fields from source properties; use semantic descriptions and resolve ambiguous mappings with the user. Preview validation, schema and records before confirmation. Retain original Notion IDs, source provenance and stable mappings for duplicate detection, safe reimport and reconciliation. Never modify the original journal.

Use an adapter boundary compatible with later public OAuth. Plan credential isolation, pagination/rate limits, attachment accessibility/lifetime, duplicate handling, rollback and recovery tests before implementation. Persistent journal configuration and stable field/option identities are prerequisites; unfinished Phase A scope and regression acceptance remain readiness gaps.
