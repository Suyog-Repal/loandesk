from fastapi import FastAPI

from app.config import settings

app = FastAPI(title="LoanDesk API")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "llm_provider": settings.llm_provider}
