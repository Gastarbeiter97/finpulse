from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.schemas.transaction import TransactionOut


class AlertOut(BaseModel):
    """Single alert in list responses."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_id: int
    rule_codes: list[str]
    score: Decimal
    severity: str
    status: str
    created_at: datetime


class AlertDetailOut(BaseModel):
    """Alert with its transaction."""
    alert: AlertOut
    transaction: TransactionOut

class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    collection: str
    chunk_id: int
    similarity: Decimal | None = None


class ExplanationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alert_id: int
    explanation: str | None
    prompt_version: str
    provider: str
    model: str
    latency_ms: int | None
    sources: list[SourceOut] = []