# Intended user flows

These are acceptance targets; consult the checklist for completion.

Header: journal scope selector, language, theme, profile. Sidebar: Dashboard, Trades, Analytics, AI Coach, with existing desktop collapse and mobile drawer. Profile opens personal settings and sign out.

Selector: All journals, individual journals, separator, New journal, Manage journals. No deletion. Selection preserves functional destination. Manage journals opens /journals without a new sidebar item.

Journal management reuses existing card identity. Create, open, rename, configure, archive/restore and explicitly confirm deletion. Archive preserves history. Creation exposes name, Trading/Backtesting type, currency and optional known capital; break-even configuration is advanced.

Trades under All journals identifies origin and preserves search, filters, ordering and pagination. Detail uses its originating journal's configuration. Creation and import require an explicit destination. Never silently choose an arbitrary journal.

Personal settings: profile/preferences/language/appearance/timezone/security/sessions where supported, plus AI provider/model. Journal settings: general, financial, standard/custom fields, import, management/destructive actions. Field customization remains accessible in trade entry. MT5 import is discoverable from Trades or journal settings.

Configuration review: backend values remain active. A browser conflict shows both versions and requires an explicit choice. Applying browser configuration persists it through the API; keeping server settings does not change backend values. Retain local recovery copy. Failed application must not acknowledge the conflict.
