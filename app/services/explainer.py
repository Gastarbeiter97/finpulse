import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, AlertExplanation, AlertSource, Transaction
from app.rag.retriever import RetrievedChunk, cross_retrieve
from app.services.llm import chat

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "explainer_v1.txt"
PROMPT_VERSION = "v1"

def _build_question(tx: Transaction, rule_codes: list[str]) -> str:
    """Tranzaksiyadan retrieval sualı qurur."""
    hour = tx.occurred_at.hour
    return (
        f"{tx.amount} {tx.currency} məbləğində tranzaksiya, "
        f"ölkə {tx.country}, kanal {tx.channel}, saat {hour}, "
        f"işarələnmiş qaydalar: {', '.join(rule_codes)}"
    )

def _format_context(chunks: list[RetrievedChunk]) -> str:
    """Chunk-ları [R1], [P1] etiketləri ilə mətnə çevirir."""
    r_index = 1
    p_index = 1
    parts = []
    for chunk in chunks:
        if chunk.collection == "regulations":
            label = f"R{r_index}"
            r_index += 1
        else:
            label = f"P{p_index}"
            p_index += 1
        parts.append(f"[{label}] ({chunk.document_title}) {chunk.content}")
    return "\n\n".join(parts)

def explain_alert(db: Session, alert: Alert, tx: Transaction) -> AlertExplanation:
    """Alert üçün RAG əsaslandırması yaradır."""
    started = time.perf_counter()

    question = _build_question(tx, alert.rule_codes)
    chunks = cross_retrieve(db, question)

    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    context = _format_context(chunks)
    user_content = (
        f"TRANZAKSİYA:\n"
        f"- məbləğ: {tx.amount} {tx.currency}\n"
        f"- ölkə: {tx.country}\n"
        f"- kanal: {tx.channel}\n"
        f"- vaxt: {tx.occurred_at}\n"
        f"- mağaza: {tx.merchant}\n\n"
        f"İŞARƏLƏNMİŞ QAYDALAR: {', '.join(alert.rule_codes)} (score {alert.score})\n\n"
        f"ÇIXARIŞLAR:\n{context}"
    )

    result = chat([
        {"role":"system", "content":system_prompt},
        {"role": "user", "content": user_content},

    ])

    expl = AlertExplanation(
        alert_id=alert.id,
        explanation=result.text,
        prompt_version=PROMPT_VERSION,
        provider=result.provider,
        model=result.model,
        status="ok",
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    db.add(expl)
    db.flush()

    for chunk in chunks:
        db.add(AlertSource(
            explanation_id = expl.id,
            chunk_id = chunk.chunk_id,
            collection = chunk.collection,
            similarity = chunk.similarity
        ))

    alert.status = "explained"
    db.commit()
    return expl