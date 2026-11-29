from contextlib import asynccontextmanager
from typing import AsyncIterator

import uvicorn
from fastapi import FastAPI

from app.api.v1.endpoints import router as api_router
from app.core.config import get_settings
from app.services.model_service import ModelService


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    model_service = ModelService(settings=settings)
    application.state.model_service = model_service
    try:
        yield
    finally:
        await model_service.close()


app = FastAPI(
    title="DocForge AI Service",
    description="Hosted-LLM processing service for DocForge AI.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "docforge-ai"}


app.include_router(api_router, prefix="/api/v1")


if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.environment == "development",
    )
