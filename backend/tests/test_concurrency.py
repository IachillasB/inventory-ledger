import asyncio

from httpx import AsyncClient

from tests.helpers import position, receive


async def test_concurrent_receipts_for_one_position_do_not_lose_updates(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    """Ten receipts confirmed at once, including the ones that create the position."""
    drafts = [
        await receive(client, warehouse_id, variant_id, 5, "20.00", confirm=False)
        for _ in range(10)
    ]

    responses = await asyncio.gather(
        *(client.post(f"/api/v1/stock-receipts/{draft['id']}/confirm") for draft in drafts)
    )
    assert [r.status_code for r in responses] == [200] * 10

    stock = await position(client, warehouse_id, variant_id)
    assert stock["quantity_on_hand"] == 50
    assert stock["average_unit_cost"] == "20.00"

    movements = (await client.get("/api/v1/inventory/movements")).json()
    assert movements["total"] == 10
    # Each movement saw a different running balance, so no confirmation read a stale row.
    assert sorted(m["quantity_on_hand_after"] for m in movements["items"]) == list(range(5, 55, 5))


async def test_one_receipt_confirmed_twice_at_once_counts_once(
    client: AsyncClient, warehouse_id: str, variant_id: str
) -> None:
    draft = await receive(client, warehouse_id, variant_id, 5, "20.00", confirm=False)

    responses = await asyncio.gather(
        *(client.post(f"/api/v1/stock-receipts/{draft['id']}/confirm") for _ in range(5))
    )
    assert sorted(r.status_code for r in responses) == [200, 400, 400, 400, 400]
    assert (await position(client, warehouse_id, variant_id))["quantity_on_hand"] == 5
