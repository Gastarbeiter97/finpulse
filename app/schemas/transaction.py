from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ImportIn(BaseModel):
    """POST /transactions/import request body."""
    source: Literal["fake", "file", "api", "web"] = "fake"
    limit: int = Field(default=100, ge=1, le=1000)


class ImportOut(BaseModel):
    """POST /transactions/import response."""
    imported: int
    skipped_duplicates: int
    elapsed_ms: int
    alerts_created: int


class TransactionOut(BaseModel):
    """Single transaction in API responses."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_id: str
    occurred_at: datetime
    amount: Decimal
    currency: str
    country: str
    channel: str
    merchant: str | None = None
    mcc: str | None = None
    category: str | None = None