# Architecture overview

TxnWeave has two parts: a React single-page app and a FastAPI backend that keeps its data in one SQLite file. Users never draw the graph themselves. They enter **documents** (Transactions, Gift Cards, Online Orders, Misc), and the backend works out how the documents relate and returns a ready-to-draw graph.

The full, agreed design is in `docs/development/claudedesigns/`, starting at `master-plan.md`. This page is the short tour.

## System diagram

```
 Browser
 ┌──────────────────────────────────────────────┐
 │ React SPA (apps/web)                         │
 │  pages ─► components ─► api/*.ts ── fetch ───┼──┐  relative /api/... URLs
 │             │                                │  │
 │             └─► graph/ (Cytoscape.js)        │  │
 └──────────────────────────────────────────────┘  │
                                                   ▼
 web container :5173      Vite dev server ── proxies /api ──► api container :8000
                                                   │
 ┌─────────────────────────────────────────────────▼────┐
 │ FastAPI (apps/api/src/txnweave_api)                  │
 │  routes/  ─►  services/  ─►  db/ (SQLAlchemy ORM)    │
 │   (HTTP)      (logic)          │                     │
 │  schemas/ (Pydantic) at the edges                    │
 └────────────────────────────────┼─────────────────────┘
                                  ▼
                   SQLite file (TXNWEAVE_DB_PATH)
                   on the txnweave-data Docker volume
```

## Runtime

- **Docker Compose** (`compose.yaml`) runs two containers: `api` (Python 3.12, uvicorn) and `web` (Node 22, Vite dev server). Both bind to `127.0.0.1` only. The hosted instance can be reached remotely only over a VPN.
- The Vite dev server proxies `/api` to `http://api:8000`. Because of the proxy, the browser only ever talks to one origin, so CORS is never needed.
- The database is created on startup (`init_db` in `db/database.py`), including any missing tables. There are no migrations yet.

## Backend (`apps/api/src/txnweave_api`)

| Layer | What it does |
|---|---|
| `main.py` | Creates the app, mounts every router under `/api`, and turns `AppError` into the standard error body `{"detail": {"code", "message"}}`. Its 422 handler strips the echoed input and masks long digit runs, so a card number in a bad request is never sent back. |
| `routes/` | Thin HTTP handlers, one file per area: `investigations`, `documents`, `settings`, `graphs`, `layout`, `imports` (CSV). Each one gets a database session through `SessionDep` and calls a service. |
| `services/` | All business logic. The two core steps are **pure functions** with no database access, which makes them easy to test: `relationship_service` (resolution) and `graph_service.build_graph`. Helpers: `keys` (transaction keys and matching), `money` (the amount sign convention), `titles` (display titles), `errors`. |
| `schemas/` | Pydantic request and response models. `DocumentIn`/`DocumentOut` are unions with one variant per document type. |
| `db/` | `database.py` sets up the engine (SQLite with foreign keys switched on) and gives each request its own session. `models.py` holds the SQLAlchemy 2.0 typed ORM tables. |

**Main tables:** `investigations`. `documents` holds the fields every document shares, and one table per type holds the rest (`transactions`, `gift_cards`, `online_orders`, `misc_nodes`). Repeating rows go in `payments` and `gift_card_history_entries`. `investigation_settings` stores colors and shapes, and `node_positions` stores where nodes sit on the graph. Deleting an investigation cascades to all of its rows.

**Incomplete nodes are never stored.** When a document refers to something that hasn't been entered yet, such as a payment by a gift card with no Gift Card document, resolution creates a placeholder for it each time the graph is built. A placeholder's ID is derived from what is known about it, so the position saved for it stays attached. When the real document is saved later, it takes over that position.

## How the graph is built

```
saved documents ──► relationship_service ──► graph_service ──► GraphOut (Cytoscape elements)
                     • index by number         • one node per document/placeholder
                     • apply rules R1–R6        • merge links into edges
                     • match or create          • mark important paths
                       placeholders             • attach saved positions
```

1. Each rule (R1 to R6 in `relationship-resolution.md`) turns a reference field into a reference. For example, a payment's gift card number refers to a Gift Card, and a card's activation refers to a Transaction.
2. A Transaction reference matches every saved Transaction that agrees on all the parts the reference knows (number, plus date and store when given). One match makes an exact link. Several matches make **ambiguous** links. No match makes a placeholder.
3. `graph_service` turns documents, placeholders and links into nodes and edges, with classes for type, incomplete, ambiguous and important. The frontend only adds label text and styles.

## Frontend (`apps/web/src`)

| Folder | What it does |
|---|---|
| `App.tsx` | The router (`/`, `/documents`, `/settings`), the open investigation, the top bar and footer, and the guard against leaving with unsaved edits. |
| `pages/` | `InvestigationPage` (the graph), `DocumentsPage` (search, list and the document forms), `SettingsPage` (per-investigation colors and shapes). |
| `components/` | Graph canvas, toolbar and legend, dialogs (start, export, load report, confirm), panels, toasts. `forms/` holds one form per document type and a shared `useDocumentForm` hook. |
| `api/` | One small fetch module per backend area, all built on `client.ts`, which throws `ApiError` (HTTP status plus the app's error code). |
| `graph/` | `graphMapper` (backend graph to Cytoscape elements), `cytoscapeConfig` (stylesheet and layout), `nodeStyles` (settings to style values), `placement` (where to put nodes that have no saved position yet). |
| `documents/` | Pure helpers for search and sort, field rules and date handling. |
| `types/` | TypeScript types that mirror the API schemas. |
| `styles/` | `palette.ts` (the five palette colors) and `global.css`. |

## Main data flows

- **Saving a document:** form → `POST`/`PUT /api/investigations/{id}/documents`. The change is committed right away, because the database is the autosave. The backend rejects a duplicate key with a 409 `duplicate_key`.
- **Viewing the graph:** `InvestigationPage` → `GET .../graph` and `GET .../settings` → `graphMapper` adds labels → Cytoscape renders it with a stylesheet built from the settings.
- **Moving nodes:** the backend never lays out the graph. The frontend places new nodes (`placement.ts`) and sends positions back with `PATCH .../layout` (or `PUT` to replace them all). The backend stores them and returns them with the next graph.
- **CSV save and load:** `GET .../export.csv` downloads the investigation as one sectioned file. `POST /api/investigations/import?dry_run=true` checks a file and returns a report, and a second call without `dry_run` creates a new investigation from it. Placeholders are not exported, because loading the file recreates them.

## Testing

- Backend: `pytest` in `apps/api/src/tests/`, with one file per area. The tests run against a temporary SQLite database through FastAPI's `TestClient`.
- Frontend: `vitest` in `apps/web/src/tests/`. It covers only the pure modules (search, graph mapping, placement) and does no DOM testing.
