"""Application entry point for LendWise backend."""

from fastapi import FastAPI

from app.api.routes.calculator import router as calculator_router

app = FastAPI(
    title="LendWise API",
    description="Multi-Agent Loan Assessment Platform",
    version="1.0.0"
)

app.include_router(calculator_router)

@app.get("/")
def home():
    return {
        "message": "Welcome to LendWise",
        "status": "running"
    }

@app.get("/health")
def health():
    return {"status": "healthy"}
