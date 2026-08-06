from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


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