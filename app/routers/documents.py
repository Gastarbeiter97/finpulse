from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import IngestIn, IngestOut
from app.services.ingest import ingest_collection

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/ingest", response_model=IngestOut)
def ingest(payload: IngestIn, db: Session = Depends(get_db)):
    result = ingest_collection(db, payload.collection, payload.directory)
    return result
    # TODO: ingest_collection(db, payload.collection, payload.directory) çağır
    # TODO: nəticəni qaytar