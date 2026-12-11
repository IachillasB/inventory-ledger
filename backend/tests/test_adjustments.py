from httpx import AsyncClient

from tests.helpers import position, receive


async def adjust(client: AsyncClient, warehouse_id: str, variant_id: str, **fields):
    return await client.post(
        "/api/v1/inventory/adjustments",
        json={
            "warehouse_id": warehouse_id,
            "variant_id": variant_id,
            "reason": "Stock count",
            **fields,
        },
    )


async def test_adjustment_changes_stock_and_writes_a_movement(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    await receive(client, warehouse_id, variant_id, 10, "50.00")

    response = await adjust(client, warehouse_id, variant_id, quantity_after=7)
    assert response.status_code == 201, response.text
    adjustment = response.json()
    assert (adjustment["quantity_before"], adjustment["quantity_after"]) == (10, 7)

    stock = await position(client, warehouse_id, variant_id)
    assert stock["quantity_on_hand"] == 7
    assert stock["average_unit_cost"] == "50.00"  # an adjustment never changes the unit cost

    response = await client.get(
        "/api/v1/inventory/movements", params={"movement_type": "adjustment"}
    )
    movement = response.json()["items"][0]
    assert movement["on_hand_change"] == -3
    assert movement["reference_type"] == "stock_adjustment"
    assert movement["reference_id"] == adjustment["id"]
    assert movement["inventory_value_before"] == "500.00"
    assert movement["inventory_value_after"] == "350.00"


async def test_negative_quantity_rejected(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    response = await adjust(client, warehouse_id, variant_id, quantity_after=-1)
    assert response.status_code == 422


async def test_blank_reason_rejected(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    await receive(client, warehouse_id, variant_id, 10, "50.00")

    response = await adjust(client, warehouse_id, variant_id, quantity_after=5, reason="   ")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "ADJUSTMENT_REASON_REQUIRED"


async def test_unchanged_quantity_rejected(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    await receive(client, warehouse_id, variant_id, 10, "50.00")

    response = await adjust(client, warehouse_id, variant_id, quantity_after=10)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ADJUSTMENT_NO_CHANGE"


async def test_stale_review_rejected(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    """The user reviewed 10 on hand, but a receipt arrived before they submitted."""
    await receive(client, warehouse_id, variant_id, 10, "50.00")
    await receive(client, warehouse_id, variant_id, 5, "50.00")

    response = await adjust(
        client, warehouse_id, variant_id, quantity_after=8, expected_quantity_before=10
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "INVENTORY_CHANGED"
    assert (await position(client, warehouse_id, variant_id))["quantity_on_hand"] == 15
