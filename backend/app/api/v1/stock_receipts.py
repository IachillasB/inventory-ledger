import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.stock_receipt import StockReceipt
from app.schemas.inventory import ReceiptCreate, ReceiptResponse
from app.services.inventory_service import (
    cancel_stock_receipt,
    confirm_stock_receipt,
    create_stock_receipt,
    get_stock_receipt,
)

router = APIRouter(prefix="/stock-receipts", tags=["stock-receipts"])


@router.post("", response_model=ReceiptResponse, status_code=201)
async def create_receipt_endpoint(
    payload: ReceiptCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> StockReceipt:
    return await create_stock_receipt(db, payload)


@router.get("/{receipt_id}", response_model=ReceiptResponse)
async def get_receipt_endpoint(
    receipt_id: uuid.UUID, db: Annotated[AsyncSession, Depends(get_db)]
) -> StockReceipt:
    return await get_stock_receipt(db, receipt_id)


@router.post("/{receipt_id}/confirm", response_model=ReceiptResponse)
async def confirm_receipt_endpoint(
    receipt_id: uuid.UUID, db: Annotated[AsyncSession, Depends(get_db)]
) -> StockReceipt:
    return await confirm_stock_receipt(db, receipt_id)


@router.post("/{receipt_id}/cancel", response_model=ReceiptResponse)
async def cancel_receipt_endpoint(
    receipt_id: uuid.UUID, db: Annotated[AsyncSession, Depends(get_db)]
) -> StockReceipt:
    return await cancel_stock_receipt(db, receipt_id)
