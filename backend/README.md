# CardVault Backend

FastAPI + SQLAlchemy sports card inventory API.

## Setup

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Migrations

Alembic is initialized under `alembic/`.

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
```

Migrations are additive and preserve existing SQLite rows.

## Catalog providers

See:

- [docs/CATALOG_PROVIDERS.md](docs/CATALOG_PROVIDERS.md)
- [docs/LOCAL_CATALOG.md](docs/LOCAL_CATALOG.md)

### Import the development sample

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Then in the UI: **Catalog → Import Checklist**, choose
`data/catalog_examples/2025-26_topps_nba_hoops_sample.csv`, validate, confirm.

Or via curl:

```bash
curl -F "file=@data/catalog_examples/2025-26_topps_nba_hoops_sample.csv" \
  "http://127.0.0.1:8000/api/catalog/imports?confirm=true"
```

## Tests

```bash
pytest
```
