from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DocChunk, Document
from app.rag.embedder import embed_query

COLLECTIONS = ["regulations", "internal_procedures"]
TOP_K_PER_COLLECTION = 3
KEEP_PER_COLLECTION = 2


@dataclass
class RetrievedChunk:
    chunk_id: int
    collection: str
    document_title: str
    content: str
    similarity: float


def _search_collection(
    db: Session, query_vector: list[float], collection: str, k: int
) -> list[RetrievedChunk]:
    """Bir kolleksiyada vektor axtarışı."""
    distance = DocChunk.embedding.cosine_distance(query_vector)

    stmt = (
        select(DocChunk, Document.title, distance.label("distance"))
        .join(Document, Document.id == DocChunk.document_id)
        .where(
            DocChunk.collection == collection,
            Document.is_current.is_(True),
            DocChunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(k)
    )

    rows = db.execute(stmt).all()
    return  [
        RetrievedChunk(
            chunk_id=chunk.id,
            collection=chunk.collection,
            document_title=title,
            content=chunk.content,
            similarity=round(1 - float(dist), 4)
        )
        for chunk, title, dist in rows
    ]

def cross_retrieve(db: Session, question: str) -> list[RetrievedChunk]:
    """Hər kolleksiyadan ayrıca çəkir, hər birindən ən yaxşıları saxlayır."""
    query_vector = embed_query(question)
    results = []
    for collection in COLLECTIONS:
        found = _search_collection(db, query_vector, collection, TOP_K_PER_COLLECTION)
        results.extend(found[:KEEP_PER_COLLECTION])
    results.sort(key=lambda r: r.similarity, reverse=True)
    return results