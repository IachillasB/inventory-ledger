from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.catalog import ProductVariant, Warehouse
from app.schemas.inventory import (
    VariantCreate,
    VariantResponse,
    WarehouseCreate,
    WarehouseResponse,
)

router = APIRouter(tags=["catalog"])


@router.post("/warehouses", response_model=WarehouseResponse, status_code=201)
async def create_warehouse(
    payload: WarehouseCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> Warehouse:
    warehouse = Warehouse(code=payload.code, name=payload.name)
    db.add(warehouse)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Warehouse code already exists") from None
    return warehouse


@router.get("/warehouses", response_model=list[WarehouseResponse])
async def list_warehouses(db: Annotated[AsyncSession, Depends(get_db)]) -> list[Warehouse]:
    return list((await db.execute(select(Warehouse).order_by(Warehouse.code))).scalars().all())


@router.post("/variants", response_model=VariantResponse, status_code=201)
async def create_variant(
    payload: VariantCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> ProductVariant:
    variant = ProductVariant(sku=payload.sku, name=payload.name)
    db.add(variant)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="SKU already exists") from None
    return variant


@router.get("/variants", response_model=list[VariantResponse])
async def list_variants(db: Annotated[AsyncSession, Depends(get_db)]) -> list[ProductVariant]:
    return list(
        (await db.execute(select(ProductVariant).order_by(ProductVariant.sku))).scalars().all()
    )
