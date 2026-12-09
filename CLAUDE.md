# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

TxnWeave is a graphing web app for retail security agents to visualize suspicious activity and long-running fraud cases (built with gift card fraud in mind). Users enter store/transaction data and see it rendered as a graph to spot patterns.

Waves 1 and 2 of the MVP are built (FR-01 to FR-21). The agreed design lives in `docs/development/claudedesigns/` (see below). Where the code differs from the design, the design wins.

It is also a CS 420 (HCI) course project. Course requirements come from `docs/development/CS420_Project_Discovery and Specification.pdf` (FR-01 to FR-27, UC01 to UC10). `CS420_Project_Concept.pdf` has not been folded in yet, because its pages render blank (follow-up F19).

## Design documents

Start with `docs/development/claudedesigns/master-plan.md`. It holds the purpose, goals, cross-cutting decisions, glossary, tech stack, conventions and an index of every feature doc. Then load only the feature docs the task needs:

- `backend/`: data-model, persistence, api, relationship-resolution, graph-output, node-positions, csv-save-load, build-plan
- `ui/`: color-system, app-shell, investigation-page, documents-page, settings-page, build-plan
- `project/`: context (problem, persona, quality goals, risks), requirements (FR/UC coverage), traceability (design element → FR/UC map)
- `design-history.md`: changelogs and follow-ups F1 to F19 (some still open)

Rules that apply when using or editing them:

- **Build in waves (P1).** Wave 1 fully implements every Level 1 requirement (FR-01 to FR-12). Wave 2 at least starts every Level 2 requirement (FR-13 to FR-21). Everything else is Future, after the assignment is submitted. Every step in `backend/build-plan.md` and `ui/build-plan.md` is tagged with its wave. Follow that order.
- **Traceability (P2).** Every design element cites at least one FR or UC ID. New design work must be added to `project/traceability.md`. Don't invent FRs.
- **Decision IDs are stable.** These include G, P, B, BD, D, R, UI-n, F, FR and UC. Each decision is written in full in exactly one doc and cited by ID elsewhere.
- **Keep each design `.md` at or under 250 lines.** Split a doc rather than exceed the limit.
- **Leave the two historical docs unchanged.** `backend-graphing-design.md` and `page-and-ui-layout.md` are superseded but kept on purpose as a record. Don't edit or split them, and don't build from them.
- **Use the project's terms:** "Investigation page", "Documents page", "Investigation settings page", "incomplete node", "document".
- **Design changes go through the `project-designer` agent.** It does not write application code.

## Working style

The author uses Claude Code in manual-approval mode and reviews all generated code to make sure they understand it. Keep changes small and explainable, and don't run git commands (branching, committing) unless the user explicitly asks.

Don't cite design-doc IDs (such as B4, BD25, UI-14, R5 or 3.12) or `.md` files in code comments or docstrings. Explain the behavior in plain words instead. Traceability lives in the design docs, not the code.

## Commands

The full stack runs via Docker Compose from the repo root:

```bash
docker compose up --build      # api on 127.0.0.1:8000, web on 127.0.0.1:5173
```

API (`apps/api`, Python ≥3.12, FastAPI, setuptools src-layout):

```bash
pip install -e ".[dev]"
uvicorn txnweave_api.main:app --reload --port 8000
```

Web (`apps/web`, React 19 + Vite 6 + TypeScript):

```bash
npm install
npm run dev       # vite dev server on 0.0.0.0:5173
npm run build     # tsc --noEmit && vite build
npm test          # vitest run (apps/web/src/tests/)
```

Backend tests: `pytest` from `apps/api` (tests in `apps/api/src/tests/`, needs the `[dev]` install). Web tests: `npm test` from `apps/web` (vitest, pure modules only, no DOM). No linter is configured yet, and `.github/workflows/ci.yml` is empty.

## File structure

```
TxnWeave-Repo/
├── compose.yaml                 # api + web services, ports bound to 127.0.0.1, SQLite on a named volume
├── .github/workflows/ci.yml     # CI (empty)
├── docs/
│   ├── architecture/overview.md # system architecture tour
│   ├── setup/local-setup.md     # how to run locally (linked from README)
│   └── development/             # initial-plans.md, CS420 PDFs, drawio activity diagrams
│       └── claudedesigns/       # agreed design: master-plan.md, backend/, ui/, project/, design-history.md,
│                                #   visualdesigns/ (HTML mockups), alternativedesigns/
└── apps/
    ├── api/                     # FastAPI backend (Python ≥3.12)
    │   └── src/
    │       ├── txnweave_api/
    │       │   ├── main.py      # app, router wiring, 422 handler that masks card numbers
    │       │   ├── config.py    # TXNWEAVE_DB_PATH
    │       │   ├── routes/      # investigations, documents, settings, graphs, imports (CSV), layout
    │       │   ├── services/    # business logic: relationship/graph/layout/csv/document/... services, keys, money, titles, errors
    │       │   ├── schemas/     # Pydantic request/response models
    │       │   └── db/          # database.py (SQLAlchemy engine/session), models.py
    │       └── tests/           # pytest, one file per area
    └── web/                     # React 19 + Vite + TypeScript frontend
        ├── vite.config.ts       # /api proxy → http://api:8000
        └── src/
            ├── main.tsx, App.tsx    # App holds the router and the open investigation
            ├── api/             # one fetch module per backend area, shared client.ts
            ├── pages/           # InvestigationPage, DocumentsPage, SettingsPage
            ├── components/      # graph canvas/toolbar/legend, dialogs, panels; forms/ holds the document forms
            ├── documents/       # pure helpers: search/sort, field rules, dates
            ├── graph/           # Cytoscape config, element mapping, node styles, placement
            ├── types/           # TS types mirroring the API schemas
            ├── styles/          # global.css, palette.ts
            └── tests/           # vitest: documentSearch, graphMapper, placement
```

## Architecture

Pages: `InvestigationPage` (`/`), `DocumentsPage` (`/documents`) and the Investigation settings page (`/settings`). Users never draw nodes or edges by hand: they enter documents, and the backend works out every relationship and returns Cytoscape elements from `GET /api/investigations/{id}/graph`. The file maps are in `backend/build-plan.md` and `ui/build-plan.md`.

- **apps/api** — layering is `routes/` (HTTP) → `services/` (logic) → `db/` (SQLAlchemy + SQLite), with Pydantic `schemas/`. All routers are mounted under `/api` in `main.py`.
- **apps/web** — React SPA using `react-router-dom` and Cytoscape.js. `src/api/` calls the backend with relative `/api/...` URLs.
- **Frontend → backend wiring:** the Vite dev server proxies `/api` to `http://api:8000`, which is the Compose service hostname. Running the web app outside Compose needs that proxy target changed (e.g. to `http://localhost:8000`).

## Gotchas

- Compose binds ports to `127.0.0.1` only. Remote access to the author's hosted instance goes through a VPN, available on request (no doc for it).
