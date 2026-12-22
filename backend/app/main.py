
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.observations import router as observations_router
from app.routes.jobs import router as jobs_router


app = FastAPI(
    title="FIRETRACE API",
    description=(
        "Sensor-Aware Satellite Fire Intelligence "
        "and Historical Analysis Platform"
    ),
    version="0.3.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register API routes.
app.include_router(observations_router)
app.include_router(jobs_router)


@app.get("/", tags=["System"])
def root():
    return {
        "project": "FIRETRACE",
        "status": "running",
        "message": "Satellite Fire Intelligence API",
    }


@app.get("/api/health", tags=["System"])
def health():
    return {"status": "healthy"}
