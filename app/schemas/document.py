from typing import Literal

from pydantic import BaseModel


class IngestIn(BaseModel):
    collection: Literal["regulations", "internal_procedures"]
    directory: str | None = None


class IngestedDoc(BaseModel):
    title: str
    status: Literal["new", "new_version", "unchanged"]
    chunks_created: int


class IngestOut(BaseModel):
    collection: str
    documents: list[IngestedDoc]
    total_chunks: int
    elapsed_ms: int