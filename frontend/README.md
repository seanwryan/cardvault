# CardVault Frontend

React + TypeScript + Vite client for the CardVault sports card collection manager.

## Prerequisites

- Node.js 20+
- Backend API running locally (see below)

## Environment

Copy `.env.example` to `.env` if needed. The default API URL is:

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000
```

## Run backend and frontend together

From two terminals:

**Terminal 1 — API**

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 — UI**

```bash
cd frontend
npm install
npm run dev
```

Then open http://127.0.0.1:5173

API docs: http://127.0.0.1:8000/docs

## Database migrations

Schema changes (including collections and card provenance) are applied with Alembic. From `backend/`:

```bash
source .venv/bin/activate
alembic upgrade head
```

This is additive and preserves existing SQLite card and collection data.

## Catalog search

Add Card defaults to **Search Catalog**. Import checklists from **Catalog** to
improve matches for real cards. See `backend/docs/LOCAL_CATALOG.md`.

## Scripts

| Command | Description |
| --- | --- |
| `npm run dev` | Start Vite development server |
| `npm run build` | Typecheck and production build |
| `npm run preview` | Preview the production build |
| `npm run lint` | Run Oxlint |

## Features

- Dashboard with inventory totals and collections summary
- Cards inventory with search, sport/rookie/folder filters, and delete
- Nested Collections folders (independent of sport)
- Add Card form with optional collection assignment
- Card detail with move-to-collection action

## Project structure

```text
src/
  api/          API client, cards, and collections endpoints
  components/   Shared UI building blocks
  layouts/      Application shell / sidebar
  pages/        Route-level screens
  types/        Shared TypeScript types
  utils/        Formatting and dashboard helpers
```
