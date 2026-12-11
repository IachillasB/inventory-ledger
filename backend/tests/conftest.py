import os
import subprocess
import sys
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://ledger:ledger@postgres:5432/ledger_test"
)

# Tests truncate every table, so they must never run against a real database.
_db_name = make_url(TEST_DATABASE_URL).database or ""
if not _db_name.endswith("_test"):
    pytest.exit(
        f"TEST_DATABASE_URL points at database {_db_name!r}, which does not end with '_test'. "
        "Refusing to run tests.",
        returncode=2,
    )

os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
TABLES = (
    "stock_receipt_items, stock_receipts, stock_adjustments, stock_movements, "
    "inventory, product_variants, warehouses"
)


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Build the schema with the real migration, so the migration itself is tested."""
    for command in (["downgrade", "base"], ["upgrade", "head"]):
        subprocess.run([sys.executable, "-m", "alembic", *command], cwd=BACKEND, check=True)


@pytest.fixture
async def session_factory() -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        # One session per request, as in production, so concurrent requests really compete.
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http
    app.dependency_overrides.clear()


@pytest.fixture
async def warehouse_id(client: AsyncClient) -> str:
    response = await client.post("/api/v1/warehouses", json={"code": "MAIN", "name": "Main"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
async def variant_id(client: AsyncClient) -> str:
    response = await client.post("/api/v1/variants", json={"sku": "SKU-1", "name": "Item 1"})
    assert response.status_code == 201, response.text
    return response.json()["id"]
