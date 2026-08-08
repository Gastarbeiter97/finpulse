from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import AskIn, AskOut, SourceOut
from app.services.router_service import ask as ask_service

router = APIRouter(prefix="/ask", tags=["ask"])


@router.post("", response_model=AskOut)
def ask(payload: AskIn, db: Session = Depends(get_db)):
    result = ask_service(db, payload.question)
    result["sources"] = [
        SourceOut(collection=c.collection, chunk_id=c.chunk_id, similarity=c.similarity)
        for c in result["sources"]
    ]
    return AskOut(**result)