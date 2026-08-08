import time

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Alert, Transaction
from app.schemas import SummaryOut
from app.services.cache import cache_get, cache_set

router = APIRouter(prefix="/stats", tags=["stats"])

CACHE_KEY = "fp:stats:summary"
CACHE_TTL = 300


def _build_summary(db: Session) -> dict:
    """Ağır aqreqasiya — üç SQL sorğusu."""
    stmt = select(func.count(Transaction.id), func.sum(Transaction.amount))
    total_count, total_amount = db.execute(stmt).one()
    if total_amount is None:
        total_amount = 0

    stmt = select(Alert.severity, func.count(Alert.id)).group_by(Alert.severity)
    rows = db.execute(stmt).all()
    alerts_by_severity = {severity: count for severity, count in rows}

    stmt = (
        select(Transaction.country,
               func.count(Transaction.id),
               func.sum(Transaction.amount))
               .group_by(Transaction.country)
               .order_by(func.count(Transaction.id).desc())
               .limit(5)
    )
    top_rows = db.execute(stmt).all()
    top_countries = [
        {"country": c, "tx_count": n, "total_amount": s}
        for c, n, s in top_rows
    ]

    return {
        "total_transactions": total_count,
        "total_amount": total_amount,
        "alerts_by_severity": alerts_by_severity,
        "top_countries": top_countries,
    }

@router.get("/summary", response_model=SummaryOut)
def summary(db: Session = Depends(get_db)):
    started = time.perf_counter()

    cached_data = cache_get(CACHE_KEY)
    if cached_data is not None:
        latency = int((time.perf_counter() - started) * 1000)
        return SummaryOut(**cached_data, cached=True, latency_ms=latency)

    data = _build_summary(db)
    cache_set(CACHE_KEY, data, CACHE_TTL)
    latency = int((time.perf_counter() - started) * 1000)
    return SummaryOut(**data, cached=False, latency_ms=latency)