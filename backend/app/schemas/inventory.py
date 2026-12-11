import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, computed_field

# Money is Decimal in Python and a string in JSON (Pydantic's default for Decimal). Never float.


class WarehouseCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)


class WarehouseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    is_active: bool


class VariantCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)


class VariantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    name: str
    is_active: bool


class InventoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    warehouse_id: uuid.UUID
    variant_id: uuid.UUID
    quantity_on_hand: int
    quantity_reserved: int
    average_unit_cost: Decimal
    updated_at: datetime | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def available_quantity(self) -> int:
        return self.quantity_on_hand - self.quantity_reserved


class StockMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    warehouse_id: uuid.UUID
    variant_id: uuid.UUID
    movement_type: str
    on_hand_change: int
    reserved_change: int
    quantity_on_hand_after: int
    quantity_reserved_after: int
    reference_type: str | None
    reference_id: uuid.UUID | None
    unit_cost: Decimal | None
    inventory_value_before: Decimal | None
    inventory_value_after: Decimal | None
    reason: str | None
    created_at: datetime


class StockMovementListResponse(BaseModel):
    items: list[StockMovementResponse]
    total: int


class StockAdjustmentCreate(BaseModel):
    warehouse_id: uuid.UUID
    variant_id: uuid.UUID
    quantity_after: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=2000)
    # Optimistic check: the quantity the user saw when reviewing the adjustment.
    expected_quantity_before: int | None = Field(default=None, ge=0)


class StockAdjustmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    warehouse_id: uuid.UUID
    variant_id: uuid.UUID
    quantity_before: int
    quantity_after: int
    reason: str
    created_at: datetime


class ReceiptItemCreate(BaseModel):
    variant_id: uuid.UUID
    quantity: int = Field(gt=0)
    unit_cost: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class ReceiptCreate(BaseModel):
    warehouse_id: uuid.UUID
    reference_number: str | None = Field(default=None, max_length=200)
    notes: str | None = None
    items: list[ReceiptItemCreate] = Field(default_factory=list)


class ReceiptItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    variant_id: uuid.UUID
    quantity: int
    unit_cost: Decimal
    line_total: Decimal


class ReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    warehouse_id: uuid.UUID
    reference_number: str | None
    notes: str | None
    status: str
    confirmed_at: datetime | None
    created_at: datetime
    items: list[ReceiptItemResponse]
