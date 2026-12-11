"""Warehouses, variants, inventory positions, movements, adjustments and receipts.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

uuid = postgresql.UUID(as_uuid=True)
now = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "warehouses",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, server_default=now),
    )
    op.create_table(
        "product_variants",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("sku", sa.String(100), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, server_default=now),
    )
    op.create_table(
        "inventory",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("warehouse_id", uuid, sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("variant_id", uuid, sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quantity_reserved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("average_unit_cost", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, server_default=now),
        sa.UniqueConstraint("warehouse_id", "variant_id", name="uq_inventory_warehouse_variant"),
    )
    op.create_index("ix_inventory_warehouse_id", "inventory", ["warehouse_id"])

    op.create_table(
        "stock_movements",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("warehouse_id", uuid, sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("variant_id", uuid, sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column(
            "movement_type",
            sa.Enum("intake", "adjustment", name="movement_type_enum"),
            nullable=False,
        ),
        sa.Column("on_hand_change", sa.Integer(), nullable=False),
        sa.Column("reserved_change", sa.Integer(), nullable=False),
        sa.Column("quantity_on_hand_after", sa.Integer(), nullable=False),
        sa.Column("quantity_reserved_after", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.String(100), nullable=True),
        sa.Column("reference_id", uuid, nullable=True),
        sa.Column("unit_cost", sa.Numeric(14, 2), nullable=True),
        sa.Column("inventory_value_before", sa.Numeric(14, 2), nullable=True),
        sa.Column("inventory_value_after", sa.Numeric(14, 2), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.create_index("ix_stock_movements_warehouse_id", "stock_movements", ["warehouse_id"])
    op.create_index(
        "ix_stock_movements_position",
        "stock_movements",
        ["warehouse_id", "variant_id", "created_at"],
        postgresql_where=sa.text("on_hand_change <> 0"),
    )

    op.create_table(
        "stock_adjustments",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("warehouse_id", uuid, sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("variant_id", uuid, sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.create_index("ix_stock_adjustments_warehouse_id", "stock_adjustments", ["warehouse_id"])

    op.create_table(
        "stock_receipts",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("warehouse_id", uuid, sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("reference_number", sa.String(200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("draft", "confirmed", "cancelled", name="stock_receipt_status_enum"),
            nullable=False,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, server_default=now),
    )
    op.create_table(
        "stock_receipt_items",
        sa.Column("id", uuid, primary_key=True),
        sa.Column(
            "stock_receipt_id",
            uuid,
            sa.ForeignKey("stock_receipts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("variant_id", uuid, sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(14, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(14, 2), nullable=False),
    )
    op.create_index("ix_stock_receipt_items_receipt", "stock_receipt_items", ["stock_receipt_id"])


def downgrade() -> None:
    op.drop_table("stock_receipt_items")
    op.drop_table("stock_receipts")
    op.drop_table("stock_adjustments")
    op.drop_table("stock_movements")
    op.drop_table("inventory")
    op.drop_table("product_variants")
    op.drop_table("warehouses")
    op.execute("DROP TYPE stock_receipt_status_enum")
    op.execute("DROP TYPE movement_type_enum")
