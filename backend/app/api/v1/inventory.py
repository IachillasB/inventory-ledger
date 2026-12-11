import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.inventory import Inventory, StockAdjustment
from app.schemas.inventory import (
    InventoryResponse,
    StockAdjustmentCreate,
    StockAdjustmentResponse,
    StockMovementListResponse,
    StockMovementResponse,
)
from app.services.inventory_service import (
    create_stock_adjustment,
    get_inventory,
    list_inventory,
    list_stock_movements,
)

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("", response_model=list[InventoryResponse])
async def list_inventory_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    warehouse_id: uuid.UUID | None = None,
) -> list[Inventory]:
    return await list_inventory(db, warehouse_id)


@router.get("/movements", response_model=StockMovementListResponse)
async def list_stock_movements_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    warehouse_id: uuid.UUID | None = None,
    variant_id: uuid.UUID | None = None,
    movement_type: str | None = None,
    reference_type: str | None = None,
    reference_id: uuid.UUID | None = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> StockMovementListResponse:
    movements, total = await list_stock_movements(
        db,
        {
            "warehouse_id": warehouse_id,
            "variant_id": variant_id,
            "movement_type": movement_type,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "skip": skip,
            "limit": limit,
        },
    )
    return StockMovementListResponse(
        items=[StockMovementResponse.model_validate(m) for m in movements], total=total
    )


@router.post("/adjustments", response_model=StockAdjustmentResponse, status_code=201)
async def create_adjustment_endpoint(
    payload: StockAdjustmentCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> StockAdjustment:
    return await create_stock_adjustment(
        db,
        warehouse_id=payload.warehouse_id,
        variant_id=payload.variant_id,
        quantity_after=payload.quantity_after,
        reason=payload.reason,
        expected_quantity_before=payload.expected_quantity_before,
    )


@router.get("/{warehouse_id}/{variant_id}", response_model=InventoryResponse)
async def get_inventory_endpoint(
    warehouse_id: uuid.UUID,
    variant_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Inventory:
    return await get_inventory(db, warehouse_id, variant_id)
