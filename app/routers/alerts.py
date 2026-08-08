from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Alert, Transaction, AlertSource
from app.schemas import AlertDetailOut, AlertOut, ExplanationOut, SourceOut
from app.services.explainer import explain_alert

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertOut])
def list_alerts(
    db: Session = Depends(get_db),
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
):
    stmt = select(Alert).order_by(Alert.score.desc())
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if status:
        stmt = stmt.where(Alert.status == status)
    stmt = stmt.limit(limit)
    return db.scalars(stmt).all()

@router.get("/{alert_id}", response_model=AlertDetailOut)
def get_alert(alert_id: int, db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    tx = db.get(Transaction, alert.transaction_id)
    return AlertDetailOut(alert=alert, transaction=tx)

@router.post("/{alert_id}/explain", response_model=ExplanationOut)
def explain(alert_id: int, db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    tx = db.get(Transaction, alert.transaction_id)
    expl = explain_alert(db, alert, tx)

    stmt = select(AlertSource).where(AlertSource.explanation_id == expl.id)
    sources = db.scalars(stmt).all()

    return ExplanationOut(
        alert_id=expl.alert_id, explanation=expl.explanation,
        prompt_version=expl.prompt_version, provider=expl.provider,
        model=expl.model, latency_ms=expl.latency_ms,
        sources=[SourceOut.model_validate(s) for s in sources],
    )
