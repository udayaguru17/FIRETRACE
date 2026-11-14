from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="FIRETRACE API",
    description="Satellite Fire Intelligence and Historical Analysis",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {
        "project": "FIRETRACE",
        "status": "running",
        "message": "Satellite Fire Intelligence API"
    }

@app.get("/api/health")
def health():
    return {"status": "healthy"}
