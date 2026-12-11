from fastapi import APIRouter

from app.api.v1.catalog import router as catalog_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.stock_receipts import router as stock_receipts_router

api_router = APIRouter()
api_router.include_router(catalog_router)
api_router.include_router(inventory_router)
api_router.include_router(stock_receipts_router)
