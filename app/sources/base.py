from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from decimal import Decimal


@dataclass
class Document:
    """Unified shape returned by every source adapter."""
    content: str
    title: str
    source_type: str
    source_ref: str
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseSource(ABC):
    """Every source adapter inherits from this."""

    source_type: str = "base"

    @abstractmethod
    def fetch(self, **kwargs) -> list[Document]:
        """Read from the source and return a list of Documents."""
        raise NotImplementedError

@dataclass
class RawTransaction:
    """Structured transaction returned by transaction sources."""
    external_id: str
    account_no: str
    occurred_at: datetime
    amount: Decimal
    currency: str
    country: str
    channel: str
    merchant: str | None = None
    mcc: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

class BaseTransactionSource(ABC):
    source_type: str = "base"

    @abstractmethod
    def fetch(self, limit: int = 100, **kwargs) -> list[RawTransaction]:
        raise NotImplementedError