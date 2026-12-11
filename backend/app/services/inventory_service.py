"""Stock positions, receipts and adjustments.

Every change to stock goes through this module, which writes a StockMovement row for it.
Read-modify-write on a position always happens under a row lock.
"""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.catalog import ProductVariant, Warehouse
from app.models.inventory import Inventory, StockAdjustment, StockMovement
from app.models.stock_receipt import StockReceipt, StockReceiptItem
from app.schemas.inventory import ReceiptCreate


async def get_warehouse(
    db: AsyncSession, warehouse_id: uuid.UUID, active: bool = False
) -> Warehouse:
    warehouse = await db.get(Warehouse, warehouse_id)
    if warehouse is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found")
    if active and not warehouse.is_active:
        raise HTTPException(status_code=409, detail="Warehouse is inactive")
    return warehouse


async def warehouse_inventory(
    db: AsyncSession,
    warehouse_id: uuid.UUID,
    variant_id: uuid.UUID,
    lock: bool = False,
) -> Inventory:
    """Get the stock position for a warehouse and variant, creating an empty one if needed.

    Creation uses INSERT ... ON CONFLICT DO NOTHING, so two concurrent first receipts for the
    same position cannot create duplicate rows or fail on the unique constraint.
    """
    stmt = select(Inventory).where(
        Inventory.warehouse_id == warehouse_id, Inventory.variant_id == variant_id
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    inventory = (await db.execute(stmt)).scalar_one_or_none()
    if inventory is not None:
        return inventory

    await get_warehouse(db, warehouse_id, active=True)
    await db.execute(
        pg_insert(Inventory)
        .values(
            id=uuid.uuid4(),
            warehouse_id=warehouse_id,
            variant_id=variant_id,
            quantity_on_hand=0,
            quantity_reserved=0,
        )
        .on_conflict_do_nothing(index_elements=["warehouse_id", "variant_id"])
    )
    return (await db.execute(stmt)).scalar_one()


async def get_inventory(
    db: AsyncSession, warehouse_id: uuid.UUID, variant_id: uuid.UUID
) -> Inventory:
    result = await db.execute(
        select(Inventory).where(
            Inventory.warehouse_id == warehouse_id, Inventory.variant_id == variant_id
        )
    )
    inventory = result.scalar_one_or_none()
    if inventory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory record not found",
        )
    return inventory


async def list_inventory(
    db: AsyncSession, warehouse_id: uuid.UUID | None = None
) -> list[Inventory]:
    stmt = select(Inventory)
    if warehouse_id is not None:
        stmt = stmt.where(Inventory.warehouse_id == warehouse_id)
    stmt = stmt.order_by(Inventory.updated_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def create_stock_adjustment(
    db: AsyncSession,
    warehouse_id: uuid.UUID,
    variant_id: uuid.UUID,
    quantity_after: int,
    reason: str,
    expected_quantity_before: int | None = None,
) -> StockAdjustment:
    warehouse = await get_warehouse(db, warehouse_id, active=True)
    inventory = await warehouse_inventory(db, warehouse.id, variant_id, lock=True)
    if quantity_after < 0:
        raise HTTPException(400, detail="Quantity after adjustment cannot be negative")
    if not reason.strip():
        raise HTTPException(
            422,
            detail={
                "code": "ADJUSTMENT_REASON_REQUIRED",
                "message": "An adjustment reason is required",
            },
        )
    if (
        expected_quantity_before is not None
        and inventory.quantity_on_hand != expected_quantity_before
    ):
        raise HTTPException(
            409,
            detail={
                "code": "INVENTORY_CHANGED",
                "message": "Stock changed; refresh and review the adjustment",
            },
        )
    if quantity_after < inventory.quantity_reserved:
        raise HTTPException(
            409,
            detail={
                "code": "RESERVED_STOCK_PROTECTED",
                "message": "Quantity cannot be below reserved stock",
            },
        )
    if quantity_after == inventory.quantity_on_hand:
        raise HTTPException(
            409,
            detail={
                "code": "ADJUSTMENT_NO_CHANGE",
                "message": "The reviewed quantity has not changed",
            },
        )

    quantity_before = inventory.quantity_on_hand
    on_hand_change = quantity_after - quantity_before
    now = datetime.now(UTC)

    movement = StockMovement(
        warehouse_id=warehouse.id,
        variant_id=variant_id,
        movement_type="adjustment",
        on_hand_change=on_hand_change,
        reserved_change=0,
        quantity_on_hand_after=quantity_after,
        quantity_reserved_after=inventory.quantity_reserved,
        reason=reason,
        unit_cost=inventory.average_unit_cost,
        inventory_value_before=quantity_before * inventory.average_unit_cost,
        inventory_value_after=quantity_after * inventory.average_unit_cost,
        created_at=now,
    )
    db.add(movement)

    inventory.quantity_on_hand = quantity_after
    inventory.updated_at = now

    adjustment = StockAdjustment(
        warehouse_id=warehouse.id,
        variant_id=variant_id,
        quantity_before=quantity_before,
        quantity_after=quantity_after,
        reason=reason,
        created_at=now,
    )
    db.add(adjustment)
    await db.flush()
    movement.reference_type = "stock_adjustment"
    movement.reference_id = adjustment.id
    await db.commit()
    result = await db.execute(select(StockAdjustment).where(StockAdjustment.id == adjustment.id))
    return result.scalar_one()


async def list_stock_movements(db: AsyncSession, filters: dict) -> tuple[list[StockMovement], int]:
    stmt = select(StockMovement)

    if filters.get("warehouse_id"):
        stmt = stmt.where(StockMovement.warehouse_id == filters["warehouse_id"])
    if filters.get("variant_id"):
        stmt = stmt.where(StockMovement.variant_id == filters["variant_id"])
    if filters.get("movement_type"):
        stmt = stmt.where(StockMovement.movement_type == filters["movement_type"])
    if filters.get("reference_type"):
        stmt = stmt.where(StockMovement.reference_type == filters["reference_type"])
    if filters.get("reference_id"):
        stmt = stmt.where(StockMovement.reference_id == filters["reference_id"])

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = stmt.order_by(StockMovement.created_at.desc())
    stmt = stmt.offset(filters.get("skip", 0)).limit(filters.get("limit", 100))

    result = await db.execute(stmt)
    return list(result.scalars().all()), total


async def _load_receipt(
    db: AsyncSession, receipt_id: uuid.UUID, lock: bool = False
) -> StockReceipt:
    stmt = (
        select(StockReceipt)
        .options(selectinload(StockReceipt.items))
        .where(StockReceipt.id == receipt_id)
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    receipt = (await db.execute(stmt)).scalar_one_or_none()
    if receipt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stock receipt not found",
        )
    return receipt


async def get_stock_receipt(db: AsyncSession, receipt_id: uuid.UUID) -> StockReceipt:
    return await _load_receipt(db, receipt_id)


async def _require_active_variants(db: AsyncSession, variant_ids: set[uuid.UUID]) -> None:
    variants_result = await db.execute(
        select(ProductVariant).where(ProductVariant.id.in_(variant_ids))
    )
    variants = {v.id: v for v in variants_result.scalars().all()}
    for variant_id in variant_ids:
        variant = variants.get(variant_id)
        if variant is None or not variant.is_active:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Receipt contains an inactive or missing variant: {variant_id}",
            )


async def create_stock_receipt(db: AsyncSession, payload: ReceiptCreate) -> StockReceipt:
    await get_warehouse(db, payload.warehouse_id, active=True)
    await _require_active_variants(db, {item.variant_id for item in payload.items})
    receipt = StockReceipt(
        warehouse_id=payload.warehouse_id,
        reference_number=payload.reference_number,
        notes=payload.notes,
        status="draft",
    )
    for item in payload.items:
        receipt.items.append(
            StockReceiptItem(
                variant_id=item.variant_id,
                quantity=item.quantity,
                unit_cost=item.unit_cost,
                line_total=item.quantity * item.unit_cost,
            )
        )
    db.add(receipt)
    await db.commit()
    return await _load_receipt(db, receipt.id)


async def confirm_stock_receipt(db: AsyncSession, receipt_id: uuid.UUID) -> StockReceipt:
    # The receipt row lock serialises concurrent confirmations of the same receipt:
    # the second caller sees status "confirmed" and is rejected.
    receipt = await _load_receipt(db, receipt_id, lock=True)

    if receipt.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft receipts can be confirmed",
        )

    if not receipt.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Receipt has no items",
        )

    # A variant can be deactivated between drafting and confirming, so check again here.
    await _require_active_variants(db, {item.variant_id for item in receipt.items})

    now = datetime.now(UTC)

    # Lock positions in a stable order so two receipts sharing variants cannot deadlock.
    for item in sorted(receipt.items, key=lambda value: (str(value.variant_id), str(value.id))):
        inventory = await warehouse_inventory(db, receipt.warehouse_id, item.variant_id, lock=True)

        current_on_hand = inventory.quantity_on_hand
        current_avg = inventory.average_unit_cost
        item_qty = item.quantity
        item_cost = item.unit_cost

        # Moving weighted-average cost.
        new_on_hand = current_on_hand + item_qty
        new_avg = round(
            ((current_on_hand * current_avg) + (item_qty * item_cost)) / new_on_hand,
            2,
        )

        inventory.quantity_on_hand = new_on_hand
        inventory.average_unit_cost = new_avg
        inventory.updated_at = now

        movement = StockMovement(
            warehouse_id=receipt.warehouse_id,
            variant_id=item.variant_id,
            movement_type="intake",
            on_hand_change=item_qty,
            reserved_change=0,
            quantity_on_hand_after=new_on_hand,
            quantity_reserved_after=inventory.quantity_reserved,
            reference_type="stock_receipt",
            reference_id=receipt_id,
            unit_cost=item_cost,
            inventory_value_before=current_on_hand * current_avg,
            inventory_value_after=new_on_hand * new_avg,
            created_at=now,
        )
        db.add(movement)

    receipt.status = "confirmed"
    receipt.confirmed_at = now

    await db.commit()
    return await _load_receipt(db, receipt_id)


async def cancel_stock_receipt(db: AsyncSession, receipt_id: uuid.UUID) -> StockReceipt:
    receipt = await _load_receipt(db, receipt_id, lock=True)

    if receipt.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft receipts can be cancelled",
        )

    receipt.status = "cancelled"
    await db.commit()
    return await _load_receipt(db, receipt_id)
