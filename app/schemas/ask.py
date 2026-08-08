from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.alert import SourceOut


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class AskOut(BaseModel):
    route: Literal["SQL_QUERY", "DOC_QUERY", "FALLBACK"]
    answer: str
    sql: str | None = None
    rows: list[dict] | None = None
    sources: list[SourceOut] = []
    latency_ms: int