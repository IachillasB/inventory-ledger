# Inventory ledger

A small FastAPI service that keeps stock positions per warehouse, receives goods at a moving weighted-average cost, and records every change as a movement row.

It is extracted and reduced from the inventory domain of a multi-branch retail ERP I built as the only developer. Multi-branch scoping, permissions, purchase orders and accounting postings belong to the full system and are left out here, so the service has no authentication.

## What it shows

- **Every stock change is a ledger row.** Positions are only changed through the service layer, which writes a `stock_movements` row with the quantity change, the balance after it, the unit cost and the inventory value before and after.
- **Moving weighted-average cost.** Confirming a receipt recalculates the average unit cost of each position from the stock on hand and the received quantity and cost.
- **Money is never a float.** Costs are `NUMERIC(14,2)` in PostgreSQL, `Decimal` in Python and strings in JSON.
- **Row locks around read-modify-write.** A position is locked with `SELECT ... FOR UPDATE` before it is changed. Positions are created with `INSERT ... ON CONFLICT DO NOTHING`, so two first receipts for the same position cannot collide.
- **Document lifecycles.** A receipt is `draft`, then `confirmed` or `cancelled`. Only drafts can be confirmed or cancelled, and a confirmed receipt cannot be changed.
- **Optimistic check on adjustments.** An adjustment can carry the quantity the user reviewed. If stock changed in the meantime, the request is rejected with `INVENTORY_CHANGED` instead of overwriting the newer value.

## API

| Method | Path | Purpose |
|---|---|---|
| POST, GET | `/api/v1/warehouses` | create and list warehouses |
| POST, GET | `/api/v1/variants` | create and list product variants |
| POST | `/api/v1/stock-receipts` | draft a receipt with its lines |
| GET | `/api/v1/stock-receipts/{id}` | read a receipt |
| POST | `/api/v1/stock-receipts/{id}/confirm` | confirm: update stock and average cost, write movements |
| POST | `/api/v1/stock-receipts/{id}/cancel` | cancel a draft |
| GET | `/api/v1/inventory` | list positions, optionally for one warehouse |
| GET | `/api/v1/inventory/{warehouse_id}/{variant_id}` | one position with available quantity |
| POST | `/api/v1/inventory/adjustments` | set a counted quantity, with a reason |
| GET | `/api/v1/inventory/movements` | the movement ledger, filterable |

Interactive documentation is at `/docs` when the service is running.

## Layout

```
backend/
  app/api/v1/          routers: catalog, inventory, stock receipts
  app/services/        inventory_service.py holds all business rules
  app/models/          SQLAlchemy 2 models
  app/schemas/         Pydantic v2 request and response models
  alembic/             one explicit initial migration
  tests/               18 tests against a real PostgreSQL database
```

## Tests

The tests run through the HTTP API against PostgreSQL 16, not SQLite and not mocks, because the behaviour under test is locking and numeric precision. The schema is built by running the Alembic migration, so the migration is tested too. The suite refuses to start unless the database name ends in `_test`.

Two tests fire requests concurrently:

- Ten receipts for one position are confirmed at once. The final quantity is exact and every movement shows a different running balance.
- One receipt is confirmed five times at once. Exactly one request succeeds.

CI runs Ruff, strict Mypy and the tests on every push.

## Running it

```bash
docker compose up --build
# API on http://127.0.0.1:8000, docs on http://127.0.0.1:8000/docs
```

Run the checks inside the container:

```bash
docker compose run --rm backend sh -c "ruff check . && mypy app && pytest -q"
```

Or without Docker, against any PostgreSQL 16 database whose name ends in `_test`:

```bash
cd backend
pip install ".[dev]"
export TEST_DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/ledger_test
pytest -q
```

## Stack

Python 3.12, FastAPI, async SQLAlchemy 2, asyncpg, Alembic, PostgreSQL 16, Pydantic v2, pytest, Ruff, Mypy.
