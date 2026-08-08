import redis
from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.db import get_db
from app.routers import transactions, alerts, stats, documents, ask


app = FastAPI(title="FinPulse+")

app.include_router(transactions.router)
app.include_router(alerts.router)
app.include_router(stats.router)
app.include_router(documents.router)
app.include_router(ask.router)
app.mount("/app", StaticFiles(directory="frontend/app", html=True), name="dashboard")
app.mount("/", StaticFiles(directory="frontend", html=True), name="landing")

@app.get("/health")
def health(db: Session = Depends(get_db)):

    try:
        db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as e:
        db_status = f"error: {type(e).__name__}"

    try:
        redis.Redis.from_url(settings.redis_url).ping()
        redis_status = "ok"
    except Exception as e:
        redis_status = f"error: {type(e).__name__}"

    llm_status = {
        "groq": "key_set" if settings.groq_api_key else "missing",
        "nvidia": "key_set" if settings.nvidia_api_key else "missing",
        "gemini": "key_set" if settings.gemini_api_key else "missing",
        "cerebras": "key_set" if settings.cerebras_api_key else "missing",
    }

    return {"db": db_status, "redis": redis_status, "llm": llm_status}