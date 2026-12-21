# Nexora repository handoff

## Project context

Nexora is a trading journal and performance analytics product. This repository is the Django REST Framework API; the companion React app is `Herriot65/nexora-frontend`. The local working directory may still be named `tradetrack-backend`; GitHub's current repository name is `Herriot65/nexora-backend`.

The API provides user authentication and sessions, journals and workspaces, trades and MT5 import, analytics, rich notes/screenshots, drafts, and AI Coach scheduling. See `README.md`, `docs/ai-coach.md`, `docs/trade-drafts.md`, and `docs/performance.md` for setup and feature details.

## Recent work and hosting context

- The README title and clone-directory example were updated for Nexora; the file is now named `README.md` for conventional GitHub rendering.
- `infra/render-frankfurt.yaml` now points at `https://github.com/Herriot65/nexora-backend`.
- Render reported two backend services, both connected to `Herriot65/nexora-backend` on `main`: `tradetrack-backend-frankfurt-fxf1` and `tradetrack-backend`.
- The Frankfurt service URL remains `https://tradetrack-backend-frankfurt-fxf1.onrender.com`, and the frontend Vercel rewrite still targets that URL.
- These changes are local and uncommitted. Do not assume they have been pushed.

## Audit notes

- No Git merge-conflict markers were found.
- There are two `0014` migration files (`0014_coachtask_coachtaskrun.py` and `0014_custom_trend_options.py`) and an `0016_merge_coach_and_rich_notes.py` merge migration. This looks like two migration branches intentionally merged, not an unresolved conflict. Preserve deployed migration history; do not renumber or delete these without checking migration state.
- No TODO/FIXME/XXX/HACK markers were found. The `pass` statements found by a broad scan appear in exception handling, class declarations, or parser branches; none was established as dead code by this static audit.
- The README also contains legacy database defaults (`tradertrack`) and an old directory name in its architecture example. Compose service/container names and local sibling-checkout paths still use the former repo name. These need an intentional migration plan; changing paths without matching checkout layout could break local development.
- `infra/render-frankfurt.yaml`'s service and environment variable names still contain `tradetrack`. Render's live service itself also retains its legacy name/URL; changing those names may alter deployment URLs and requires careful coordination with the frontend.

## Suggested next steps

1. Verify Render Blueprint sync behavior before applying its changed repository URL; live services already point at the renamed repo.
2. Decide whether to keep or rename Render service names and legacy public URLs. Coordinate any URL change with the frontend rewrite and CORS settings.
3. Review and update stale README directory examples and docs paths to match the expected sibling checkout names.
4. Confirm the repository description and update it via GitHub settings/API if available; the connected GitHub tool used during the prior pass exposed metadata reads but not description updates.
5. Review `git status` before continuing; README casing/content and the Render blueprint edit are pending locally.
