from datetime import date

from sqlalchemy import String, Date
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_no: Mapped[str] = mapped_column(String(32), unique=True)
    customer_name: Mapped[str] = mapped_column(String(120))
    home_country: Mapped[str] = mapped_column(String(2))
    risk_level: Mapped[str] = mapped_column(String(10), default="low")
    opened_at: Mapped[date] = mapped_column(Date)