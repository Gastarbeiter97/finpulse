from decimal import Decimal

from pydantic import BaseModel


class CountryStat(BaseModel):
    country: str
    tx_count: int
    total_amount: Decimal


class SummaryOut(BaseModel):
    total_transactions: int
    total_amount: Decimal
    alerts_by_severity: dict[str, int]
    top_countries: list[CountryStat]
    cached: bool
    latency_ms: int