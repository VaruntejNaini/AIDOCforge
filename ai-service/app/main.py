import uvicorn
from fastapi import FastAPI
from app.api.v1.endpoints import router as api_router
from app.services.model_service import ModelService

app = FastAPI(title="DocForge AI Service", version="0.1.0")

# Global model service instance (will be populated on startup)
model_service: ModelService | None = None

@app.on_event("startup")
async def startup_event():
    global model_service
    model_service = ModelService()
    # You could add additional startup checks here

@app.on_event("shutdown")
async def shutdown_event():
    # Clean up resources if needed (e.g., torch.cuda.empty_cache())
    pass

app.include_router(api_router, prefix="/api/v1")

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
