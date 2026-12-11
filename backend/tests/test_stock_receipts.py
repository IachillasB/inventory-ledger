from httpx import AsyncClient

from tests.helpers import position, receive


async def test_draft_receipt_has_no_inventory_effect(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    receipt = await receive(client, warehouse_id, variant_id, 10, "50.00", confirm=False)

    assert receipt["status"] == "draft"
    assert receipt["items"][0]["line_total"] == "500.00"
    response = await client.get(f"/api/v1/inventory/{warehouse_id}/{variant_id}")
    assert response.status_code == 404


async def test_weighted_average_from_zero_stock(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    await receive(client, warehouse_id, variant_id, 10, "50.00")

    stock = await position(client, warehouse_id, variant_id)
    assert stock["quantity_on_hand"] == 10
    assert stock["available_quantity"] == 10
    assert stock["average_unit_cost"] == "50.00"


async def test_weighted_average_with_existing_stock(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    await receive(client, warehouse_id, variant_id, 10, "50.00")
    await receive(client, warehouse_id, variant_id, 30, "70.00")

    # (10 * 50 + 30 * 70) / 40 = 65
    stock = await position(client, warehouse_id, variant_id)
    assert stock["quantity_on_hand"] == 40
    assert stock["average_unit_cost"] == "65.00"


async def test_average_cost_is_rounded_to_cents_and_stays_a_string(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    await receive(client, warehouse_id, variant_id, 3, "10.00")
    await receive(client, warehouse_id, variant_id, 4, "10.10")

    # (3 * 10.00 + 4 * 10.10) / 7 = 10.057142..., stored as 10.06
    stock = await position(client, warehouse_id, variant_id)
    assert stock["average_unit_cost"] == "10.06"
    assert isinstance(stock["average_unit_cost"], str)


async def test_confirmation_writes_one_movement_per_line(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    first = await receive(client, warehouse_id, variant_id, 10, "50.00")
    await receive(client, warehouse_id, variant_id, 30, "70.00")

    response = await client.get("/api/v1/inventory/movements", params={"variant_id": variant_id})
    body = response.json()
    assert body["total"] == 2
    movements = sorted(body["items"], key=lambda m: m["quantity_on_hand_after"])
    assert [m["movement_type"] for m in movements] == ["intake", "intake"]
    assert movements[0]["reference_id"] == first["id"]
    assert movements[0]["inventory_value_before"] == "0.00"
    assert movements[0]["inventory_value_after"] == "500.00"
    assert movements[1]["inventory_value_before"] == "500.00"
    assert movements[1]["inventory_value_after"] == "2600.00"


async def test_empty_receipt_rejected(client: AsyncClient, warehouse_id: str) -> None:
    response = await client.post(
        "/api/v1/stock-receipts", json={"warehouse_id": warehouse_id, "items": []}
    )
    receipt_id = response.json()["id"]

    response = await client.post(f"/api/v1/stock-receipts/{receipt_id}/confirm")
    assert response.status_code == 400
    assert response.json()["detail"] == "Receipt has no items"


async def test_double_confirmation_rejected(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    receipt = await receive(client, warehouse_id, variant_id, 10, "50.00")

    response = await client.post(f"/api/v1/stock-receipts/{receipt['id']}/confirm")
    assert response.status_code == 400
    assert (await position(client, warehouse_id, variant_id))["quantity_on_hand"] == 10


async def test_cancelled_receipt_has_no_inventory_effect_and_cannot_be_confirmed(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    receipt = await receive(client, warehouse_id, variant_id, 10, "50.00", confirm=False)

    response = await client.post(f"/api/v1/stock-receipts/{receipt['id']}/cancel")
    assert response.json()["status"] == "cancelled"
    response = await client.post(f"/api/v1/stock-receipts/{receipt['id']}/confirm")
    assert response.status_code == 400
    response = await client.get(f"/api/v1/inventory/{warehouse_id}/{variant_id}")
    assert response.status_code == 404


async def test_confirmed_receipt_cannot_be_cancelled(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    receipt = await receive(client, warehouse_id, variant_id, 10, "50.00")

    response = await client.post(f"/api/v1/stock-receipts/{receipt['id']}/cancel")
    assert response.status_code == 400
    assert response.json()["detail"] == "Only draft receipts can be cancelled"


async def test_unknown_variant_rejected(client: AsyncClient, warehouse_id: str) -> None:
    missing = "00000000-0000-0000-0000-000000000001"
    response = await client.post(
        "/api/v1/stock-receipts",
        json={
            "warehouse_id": warehouse_id,
            "items": [{"variant_id": missing, "quantity": 1, "unit_cost": "1.00"}],
        },
    )
    assert response.status_code == 422
    assert "inactive or missing variant" in response.json()["detail"]


async def test_invalid_quantities_and_costs_rejected(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    for item in (
        {"variant_id": variant_id, "quantity": 0, "unit_cost": "1.00"},
        {"variant_id": variant_id, "quantity": 1, "unit_cost": "-1.00"},
        {"variant_id": variant_id, "quantity": 1, "unit_cost": "1.005"},
    ):
        response = await client.post(
            "/api/v1/stock-receipts", json={"warehouse_id": warehouse_id, "items": [item]}
        )
        assert response.status_code == 422, item
