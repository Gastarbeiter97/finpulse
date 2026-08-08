from datetime import datetime
from decimal import Decimal

from sqlalchemy import String, Text, Integer, Numeric, ForeignKey, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AlertExplanation(Base):
    __tablename__ = "alert_explanations"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    explanation: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(String(10))
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(10), default="ok")
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AlertSource(Base):
    __tablename__ = "alert_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    explanation_id: Mapped[int] = mapped_column(ForeignKey("alert_explanations.id", ondelete="CASCADE"), index=True)
    chunk_id: Mapped[int] = mapped_column(ForeignKey("doc_chunks.id"))
    collection: Mapped[str] = mapped_column(String(30))
    similarity: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))