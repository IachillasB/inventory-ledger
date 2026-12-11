from httpx import AsyncClient


async def receive(
    client: AsyncClient,
    warehouse_id: str,
    variant_id: str,
    quantity: int,
    unit_cost: str,
    confirm: bool = True,
) -> dict:
    """Create a one-line receipt and (by default) confirm it."""
    response = await client.post(
        "/api/v1/stock-receipts",
        json={
            "warehouse_id": warehouse_id,
            "items": [{"variant_id": variant_id, "quantity": quantity, "unit_cost": unit_cost}],
        },
    )
    assert response.status_code == 201, response.text
    receipt = response.json()
    if confirm:
        response = await client.post(f"/api/v1/stock-receipts/{receipt['id']}/confirm")
        assert response.status_code == 200, response.text
        receipt = response.json()
    return receipt


async def position(client: AsyncClient, warehouse_id: str, variant_id: str) -> dict:
    response = await client.get(f"/api/v1/inventory/{warehouse_id}/{variant_id}")
    assert response.status_code == 200, response.text
    return response.json()
