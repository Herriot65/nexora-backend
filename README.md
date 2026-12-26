# Nexora — Backend

Django REST Framework API for tracking and analyzing trading activity. Supports multi-user trading journals, per-journal asset/tag catalogs, trade management, MT5 HTML import, and a full analytics suite.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Framework | Django 6 + Django REST Framework |
| Database | PostgreSQL 16 (Docker) |
| Auth | JWT via `djangorestframework-simplejwt` |
| Import | BeautifulSoup4 (MT5 HTML parsing) |
| Tests | pytest + pytest-django + Factory Boy |

---

## Quick Start

### Prerequisites
- Python 3.12+
- Docker & Docker Compose

### 1. Clone and set up the environment

```bash
git clone <repo-url>
cd nexora-backend

cp .env.example .env
# Edit .env if needed (defaults work for local dev)

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
```

### 2. Start the database

```bash
docker-compose up -d
```

### 3. Run migrations and start the server

```bash
python manage.py migrate
python manage.py runserver
```

The API is available at `http://localhost:8000/api/`.

---

## Environment Variables

Copy `.env.example` to `.env`. All variables have local-dev defaults.

| Variable | Default | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | `django-insecure-dev-only-change-me` | Django secret key — **change in production** |
| `POSTGRES_DB` | `tradertrack` | Database name |
| `POSTGRES_USER` | `tradertrack` | Database user |
| `POSTGRES_PASSWORD` | `tradertrack` | Database password |
| `POSTGRES_HOST` | `localhost` | Database host |
| `POSTGRES_PORT` | `5432` | Database port |

---

## Running Tests

```bash
# All tests
pytest

# Single file
pytest tests/test_trade_api.py

# With coverage
pytest --cov=core --cov=users
```

Test factories live in `tests/factories.py` (Factory Boy). Use them for all test data.

---

## Architecture

### Apps

- **`users/`** — Custom email-based `User` model. JWT auth endpoints (register, login, logout, token refresh, me).
- **`core/`** — Journals, catalog models, trades, MT5 import, and analytics. All trade data is scoped to a journal owned by the authenticated user.
- **`config/`** — Django project settings and root URL config.

### Key Design Patterns

**Multi-tenancy via journals** — Every `Trade` belongs to a `Journal`. Ownership is enforced at the view layer by filtering all querysets to `journal__user=request.user`.

**Per-journal catalogs** — `Asset`, `EmotionTag`, `MistakeTag`, and `SetupTag` are scoped to a journal. When a catalog item is deleted and is referenced by a trade, it is auto-archived (`is_archived=True`) instead of hard-deleted.

**Analytics computed in `core/services.py`** — Never in views or models. Functions receive a queryset of trades and return computed dicts.

**Break-even threshold** — Every analytics classification (WIN / LOSS / BE) respects the journal's `break_even_value` and `break_even_method` settings. The threshold is in R ("ratio", compared with `pnl_r`), in money ("profit", compared with `pnl_amount`) or in % of the trade's capital ("percent", `pnl_amount` against `capital_basis`). A trade whose PnL is not known in that unit is classified by its sign, so only an exact zero is BE.

**Capital for risk** — `risk_capital` chooses what a trade's risk % and % PnL are measured against: `"starting"` (the starting capital, saved on each trade when it is entered) or `"balance"` (the starting capital plus the money PnL of trades realized, at their exit or else their entry, before the trade's entry). In balance mode, saving or deleting a trade recalculates the capital of every trade after it; switching the setting recalculates them all (product decision, 2026-12-25).

**Status is always derived** (`effective_status`): `pnl_r > threshold` → WIN, `< -threshold` → LOSS, within threshold → BE, no PnL and no exit → OPEN. An exit date or a PnL closes a trade; an exit without a PnL reads as UNKNOWN and stays out of results. The stored `status` column is read-only: it keeps values saved by hand on older trades, which are no longer used (product decision, 2026-12-25).

---

## Data Model

```
User
└── Journal (unique per user+name)
    ├── Asset          (symbol catalog, per journal)
    ├── EmotionTag     (per journal)
    ├── MistakeTag     (per journal)
    ├── SetupTag       (per journal)
    ├── Trade          (FK → Asset, SetupTag; M2M → EmotionTag, MistakeTag)
    │   └── TradeScreenshot
    └── ImportBatch
        └── TradeImport (one per imported trade; stores raw_profit for recomputation)
```

---

## API Reference

### Authentication — `/api/auth/`

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/auth/register/` | Create account |
| POST | `/api/auth/login/` | Obtain access + refresh tokens |
| POST | `/api/auth/logout/` | Blacklist refresh token |
| POST | `/api/auth/token/refresh/` | Rotate refresh token |
| GET | `/api/auth/me/` | Current user profile |

JWT tokens: access expires in **2 days**, refresh in **7 days** (with rotation and blacklisting).

---

### Journals — `/api/journals/`

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/journals/` | List user's journals |
| POST | `/api/journals/` | Create journal |
| GET | `/api/journals/{id}/` | Journal detail |
| PATCH | `/api/journals/{id}/` | Update journal settings |
| DELETE | `/api/journals/{id}/` | Delete journal |

**Journal fields:**

| Field | Type | Notes |
|---|---|---|
| `name` | string | Unique per user |
| `journal_type` | `"trading"` \| `"backtest"` | |
| `starting_capital` | decimal | Required for pnl_r computation. Changing this **automatically recomputes `pnl_r`** for all imported trades. |
| `currency` | string | Display only (e.g. `"USD"`) |
| `break_even_method` | `"ratio"` \| `"profit"` \| `"percent"` | Threshold in R, in money, or in % of the trade's capital |
| `risk_capital` | `"starting"` \| `"balance"` | Capital that risk % and % PnL are measured against |
| `current_balance` | decimal (read-only) | Starting capital plus every realized money PnL |
| `break_even_value` | decimal | Trades within this threshold are classified as BE in all analytics |

---

### Catalog endpoints (per journal)

All follow the same pattern under `/api/journals/{id}/`:

| Resource | List/Create | Detail |
|---|---|---|
| Assets | `assets/` | `assets/{pk}/` |
| Emotion tags | `emotion-tags/` | `emotion-tags/{pk}/` |
| Mistake tags | `mistake-tags/` | `mistake-tags/{pk}/` |
| Setup tags | `setup-tags/` | `setup-tags/{pk}/` |

DELETE auto-archives instead of hard-deleting when the item is referenced by a trade.

---

### Trades — `/api/journals/{id}/trades/`

| Method | Endpoint | Description |
|---|---|---|
| GET | `trades/` | List trades (paginated, filterable) |
| POST | `trades/` | Create trade |
| GET | `trades/{pk}/` | Trade detail |
| PATCH | `trades/{pk}/` | Update trade |
| DELETE | `trades/{pk}/` | Delete trade |

**Write** (create/update) uses flat ID fields: `asset_id`, `setup_id`, `emotion_ids[]`, `mistake_ids[]`.  
**Read** (list/retrieve) returns expanded nested objects: `asset: {id, symbol}`, `setup: {id, label}`, etc.

**Filters:** `side`, `status`, `trend_direction`, `session`, `entry_datetime` range.  
**Search:** `asset__symbol`, `notes`.  
**Ordering:** `entry_datetime`, `created_at`, `pnl_r`.

---

### MT5 Import — `/api/journals/{id}/imports/mt5/`

```
POST /api/journals/{id}/imports/mt5/
Content-Type: multipart/form-data
Body: file=<MT5 HTML report>
```

Accepts an MT5 HTML account statement or history report.

**Supported formats:**
- UTF-16 LE encoded single-table reports (standard Deriv/MT5 "Save as Report")
- UTF-8 encoded multi-table legacy exports

**How it works:**
1. Parses the HTML (Deals section preferred; Positions section as fallback)
2. Pairs entry/exit deals using FIFO per symbol
3. Handles `in/out` reversal deals (closes the existing position, opens a new one)
4. Imports unmatched `in` deals as open trades (no `exit_datetime`)
5. Deduplicates by `(journal, source, external_id)` — safe to re-import the same file
6. `pnl_r` = `raw_profit / starting_capital × 100` (stored; recomputed if capital changes)

**Response:**

```json
{
  "success": true,
  "import_id": 1,
  "format_detected": "deals",
  "raw_rows_found": 110,
  "rows_parsed": 54,
  "trades_created": 52,
  "trades_skipped": 2,
  "trades_failed": 0,
  "failures": [],
  "warnings": []
}
```

---

### Analytics

All analytics endpoints are under `/api/journals/{id}/` and require authentication. The break-even threshold from journal settings is applied automatically to every classification.

#### Dashboard summary

```
GET /api/journals/{id}/dashboard/summary/
```

```json
{
  "has_data": true,
  "total_trades": 54,
  "win_rate": 62.5,
  "total_r": 18.4,
  "profit_factor": 2.1,
  "max_drawdown_r": 3.2,
  "average_r": 0.34
}
```

#### Equity curve

```
GET /api/journals/{id}/analytics/equity-curve/?period=weekly
```

`period`: `weekly` (default) | `monthly` | `yearly`

```json
[{"date": "2024-01-01", "equity_r": 4.2}, ...]
```

#### Win/loss distribution

```
GET /api/journals/{id}/analytics/win-loss-distribution/
```

```json
{"has_data": true, "wins": 34, "losses": 16, "break_even": 4}
```

#### P&L by setup

```
GET /api/journals/{id}/analytics/pnl-by-setup/
```

```json
[{"setup": "ICT BOS", "total_r": 8.4}, ...]
```

#### Career

```
GET /api/journals/{id}/analytics/career/
```

Top-level fields are all-time stats. Each `yearSummaries` entry contains the same KPI fields scoped to that year.

```json
{
  "has_data": true,
  "years": [2024, 2023],
  "total_trades": 120,
  "max_win_streak": 8,
  "max_loss_streak": 4,
  "avg_consecutive_wins": 2.5,
  "avg_consecutive_losses": 1.3,
  "expectancy": 0.42,
  "avg_win_r": 1.85,
  "avg_loss_r": -0.90,
  "max_drawdown": 6.4,
  "yearSummaries": [
    {
      "year": 2024,
      "total_r": 10.5,
      "total_trades": 54,
      "win_rate": 62.5,
      "max_win_streak": 5,
      "max_loss_streak": 3,
      "avg_consecutive_wins": 2.1,
      "avg_consecutive_losses": 1.2,
      "expectancy": 0.44,
      "avg_win_r": 1.90,
      "avg_loss_r": -0.88,
      "max_drawdown": 3.2
    }
  ],
  "heatmap": {
    "2024": {"0": 1.2, "1": -0.5, ...}
  }
}
```

`heatmap` months are 0-indexed (0 = January).

#### Performance by day

```
GET /api/journals/{id}/analytics/performance-by-day/?tz=Africa/Douala
```

Always returns all 7 weekdays (Mon→Sun). `?tz=` accepts any IANA timezone name (default: `UTC`).

```json
[
  {"day": "Monday", "day_index": 0, "trade_count": 12, "win_count": 8, "win_rate": 66.67, "total_r": 4.2},
  ...
]
```

`day_index` is 0=Monday … 6=Sunday.

#### Performance by hour

```
GET /api/journals/{id}/analytics/performance-by-hour/?tz=America/New_York
```

Returns only hours with at least one trade, sorted 0→23. `?tz=` same as above.

```json
[
  {"hour": 9, "trade_count": 11, "win_count": 7, "win_rate": 63.64, "total_r": 3.85},
  ...
]
```

---

## Project Structure

```
nexora-backend/
├── config/               # Django settings & root URLs
├── users/                # Custom User model, JWT auth, signal (auto-create journal)
├── core/
│   ├── models.py         # Journal, Asset, Tag, Trade, ImportBatch, TradeImport
│   ├── serializers.py    # DRF serializers
│   ├── views.py          # API views
│   ├── urls.py           # URL routing
│   ├── services.py       # All analytics logic
│   ├── filters.py        # Trade filtering
│   ├── permissions.py    # IsJournalOwner
│   ├── pagination.py     # JournalPagination
│   └── importers/
│       └── mt5/
│           ├── parser.py   # HTML → raw rows
│           ├── mapper.py   # Raw rows → trade dicts
│           └── importer.py # Persist + dedup
├── tests/
│   ├── factories.py
│   ├── test_auth_workspaces.py
│   ├── test_trade_model.py
│   ├── test_trade_api.py
│   ├── test_analytics.py
│   └── test_mt5_import.py
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

### Google sign-up and sign-in

Create an OAuth 2.0 Web application client in Google Cloud and configure its
consent screen and authorized JavaScript origins, including localhost and the
production frontend origin. Set backend `GOOGLE_CLIENT_ID` and frontend
`VITE_GOOGLE_CLIENT_ID` to the same client ID. No client secret is required.
Run `python manage.py migrate` and rebuild the frontend after configuration.

Both authentication screens show Continue with Google when configured.
`POST /api/auth/google/` accepts `{ "credential": "<Google ID token>" }` and
returns the existing access/refresh/user response. New users have no usable
password. Returning users are identified by Google's stable subject. Existing
Gmail and verified Workspace accounts can use their existing platform account;
other existing email domains must use their password. Disabled accounts are
rejected. Signatures, audience, issuer, expiry and verified email are checked.
Allow backend HTTPS access to `www.googleapis.com` for signing keys and browser
access to Google Identity Services. Test the live consent flow after deployment;
unit tests use locally signed tokens and do not exercise Google's UI.

### Theme preference

Authenticated users can read their `theme` through `GET /api/auth/me/` and save it
with `PATCH /api/auth/me/` using `{"theme": "light"}`, `{"theme": "dark"}`, or
`{"theme": "system"}`. The default is `system`; unsupported values return HTTP 400.
The preference is also returned at login. Migration `users.0004_user_theme` adds
this account setting for existing users. Run `python manage.py migrate` before
using the updated UI in the existing `../nexora-frontend` Compose service.

### Rich trade notes and image layout

Migration `0015_rich_notes_and_image_size` adds `Trade.notes_document` (default
empty object for legacy trades) and `TradeScreenshot.display_width` (default
100, valid range 25–100). Run `python manage.py migrate` with this backend before
releasing the rich-notes frontend. Existing plain text and image files are kept.

The version-1 notes JSON contains `general` and `sections` documents. Allowed
nodes/marks, depth, total node count and payload size are checked in
`core/note_documents.py`. No arbitrary HTML is stored or required for rendering.
The plain `notes` field remains available for search and older clients.
Screenshot uploads accept `display_width`; authenticated PATCH requests to the
existing screenshot detail URL update width and section metadata. Ownership
checks follow the existing journal/trade scope. Trade calculations are unchanged.

## Phase A journal management

Migration `core.0018_journal_is_archived` adds an indexed, default-false boolean to Journal. Existing authenticated journal CRUD exposes `is_archived`; PATCH true/false archives/restores without touching trades or financial configuration. List/detail retain archived journals for management. Apply the additive migration before using archive controls. Global reads are available at /api/trades/, /api/dashboard/summary/ and /api/analytics/performance/. Default all-active aggregation excludes archived and synthetic data, separates trading/backtesting and groups money by currency. See docs/GLOBAL_API.md for definitions and limits. See [Checkpoint 2](docs/CHECKPOINT_2_REPORT.md) and [scope proposal](docs/GLOBAL_JOURNAL_SCOPE_CONTRACT.md).
