from fastapi import FastAPI

from app.config import settings
from app.db import database_status

app = FastAPI(title="LoanDesk API")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "database": database_status(), "llm_provider": settings.llm_provider}
