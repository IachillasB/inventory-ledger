from fastapi import FastAPI

from app.api.v1.router import api_router

app = FastAPI(title="Inventory ledger", version="0.1.0")
app.include_router(api_router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
