import hashlib
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DocChunk, Document as DocumentModel
from app.rag.chunker import chunk_document
from app.rag.embedder import embed_passages
from app.sources import FileSource

COLLECTION_DIRS = {
    "regulations": "data/regulations",
    "internal_procedures": "data/internal_procedures",
}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ingest_collection(db: Session, collection: str, directory: str | None = None) -> dict:
    started = time.perf_counter()
    directory = directory or COLLECTION_DIRS[collection]

    docs = FileSource().fetch(directory)
    results = []
    total_chunks = 0

    for d in docs:
        content_hash = _hash(d.content)

        stmt = select(DocumentModel).where(
            DocumentModel.collection == collection,
            DocumentModel.title == d.title,
            DocumentModel.is_current.is_(True),
        )
        existing = db.scalars(stmt).first()

        if existing is not None and existing.content_hash == content_hash:
            results.append({"title": d.title, "status": "unchanged", "chunks_created": 0})
            continue

        if existing is not None:
            existing.is_current = False
            version = existing.version + 1
            status = "new_version"
        else:
            version = 1
            status = "new"

        doc = DocumentModel(
            collection=collection,
            title=d.title,
            source_type=d.source_type,
            source_ref=d.source_ref,
            version=version,
            content_hash=content_hash,
            is_current=True,
        )
        db.add(doc)
        db.flush()

        chunks = chunk_document(d.title, d.content)
        vectors = embed_passages([c.content for c in chunks])

        for c, v in zip(chunks, vectors):
            db.add(DocChunk(
                document_id=doc.id,
                collection=collection,
                chunk_index=c.index,
                content=c.content,
                token_count=len(c.content.split()),
                embedding=v,
            ))

        results.append({"title": d.title, "status": status, "chunks_created": len(chunks)})
        total_chunks += len(chunks)

    db.commit()
    elapsed = int((time.perf_counter() - started) * 1000)
    return {
        "collection": collection,
        "documents": results,
        "total_chunks": total_chunks,
        "elapsed_ms": elapsed,
    }