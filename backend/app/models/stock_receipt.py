import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDMixin


class StockReceipt(Base, UUIDMixin):
    """Goods received into a warehouse. Lifecycle: draft -> confirmed | cancelled."""

    __tablename__ = "stock_receipts"

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouses.id"), nullable=False
    )
    reference_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Enum(
            "draft",
            "confirmed",
            "cancelled",
            name="stock_receipt_status_enum",
            create_type=True,
        ),
        default="draft",
        nullable=False,
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )

    items: Mapped[list["StockReceiptItem"]] = relationship(
        "StockReceiptItem", back_populates="receipt", cascade="all, delete-orphan"
    )


class StockReceiptItem(Base, UUIDMixin):
    __tablename__ = "stock_receipt_items"
    __table_args__ = (Index("ix_stock_receipt_items_receipt", "stock_receipt_id"),)

    stock_receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stock_receipts.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_variants.id"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    receipt: Mapped[StockReceipt] = relationship("StockReceipt", back_populates="items")
