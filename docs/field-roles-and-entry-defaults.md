# Field roles and journal entry defaults

Step 1 of the field model plan. Renaming a field must never disconnect it from analytics or built-in features.

## Custom field roles

`TradeCustomField.role` ties a custom field to a built-in feature. The app finds these fields by role, so the trader can rename them freely.

| Role | Used by | Can be deleted |
| --- | --- | --- |
| `exit_reason` | Exit reason picker | Yes; the app recreates it on next use |
| `side_buy` | Buy labels in the side picker | No |
| `side_sell` | Sell labels in the side picker | No |

- `POST /api/journals/<id>/custom-fields/` accepts `role` for a `select` field. Each role exists at most once per journal.
- `PATCH` edits `label`, `options` and `config`; the role cannot change.
- `PATCH` with `field_type` changes the type of a field without a role and converts the values its trades hold, all or nothing. If some values don't fit, nothing changes and the answer is a 409 with `lost`, the number of trades affected; repeat it with `clear_values: true` to clear them. It also takes `label`, `options`, `config` and `value` (the open form's unsaved value, returned converted). An Images field must be emptied first.
- Migration `0019` gives the role to the oldest `select` field whose trimmed label is "Exit reason", "BUY side labels" or "SELL side labels" (any case). Labels are untouched, so a frontend that still matches by label keeps working. Reversing it clears the roles.

## Journal entry defaults

| Field | Values | Default |
| --- | --- | --- |
| `entry_risk_unit` | `PCT`, `USD` | `PCT` |
| `entry_pnl_unit` | `R`, `USD`, `PCT` | `R` |
| `rating_style` | `score`, `stars` | copied from the owner's account setting by migration `0020` |

Money units need a starting capital above zero. The entry form starts from these values; its per-field toggles change only the trade being edited.

## Field order

`PATCH /api/auth/me/` with `entry_order_update: {journal_id, order}` saves the entry form's field order for one journal in `entry_configuration.orders`. Order items are core field keys, `screenshots`, `trade-exit-reason` or `custom-<id>`, each once, at most 200. Saving a layout for future journals also copies that journal's order to `entry_configuration.default_order`.

Older clients ignore all of these fields, so the live site keeps working while frontend and backend ship separately.

A `date` field has two settings, both off by default: `time` and `end`. With `end`, a trade may store an ISO 8601 interval such as `2026-12-01/2026-12-05` (start first, end optional); without it, one date. `end` can't be turned off while a trade holds an end date. Breakdown groups an interval by its start.
