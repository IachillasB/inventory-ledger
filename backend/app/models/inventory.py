import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDMixin


class Inventory(Base, UUIDMixin):
    """Current stock position of one variant in one warehouse.

    Available stock is on hand minus reserved and is never stored.
    """

    __tablename__ = "inventory"

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouses.id"), nullable=False, index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_variants.id"), nullable=False
    )
    quantity_on_hand: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quantity_reserved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    average_unit_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=0, server_default=text("0"), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("warehouse_id", "variant_id", name="uq_inventory_warehouse_variant"),
    )


class StockMovement(Base, UUIDMixin):
    """One row per stock change. Rows are only ever inserted."""

    __tablename__ = "stock_movements"

    __table_args__ = (
        Index(
            "ix_stock_movements_position",
            "warehouse_id",
            "variant_id",
            "created_at",
            postgresql_where=text("on_hand_change <> 0"),
        ),
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouses.id"), nullable=False, index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_variants.id"), nullable=False
    )
    movement_type: Mapped[str] = mapped_column(
        Enum(
            "intake",
            "adjustment",
            name="movement_type_enum",
            create_type=True,
        ),
        nullable=False,
    )
    on_hand_change: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_change: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_on_hand_after: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_reserved_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    inventory_value_before: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    inventory_value_after: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StockAdjustment(Base, UUIDMixin):
    __tablename__ = "stock_adjustments"

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouses.id"), nullable=False, index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_variants.id"), nullable=False
    )
    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
