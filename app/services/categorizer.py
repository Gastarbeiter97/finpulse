import json
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Transaction
from app.services.llm import chat, _safe_json_parse

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "categorizer_v2.txt"
BATCH_SIZE = 10


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def categorize_pending(db: Session, limit: int = 100) -> int:
    """category sütunu boş olan tranzaksiyaları kateqoriyalaşdırır.
    Qaytarır: neçə tranzaksiya dolduruldu."""
    stmt = select(Transaction).where(Transaction.category.is_(None)).limit(limit)
    pending = db.scalars(stmt).all()
    if not pending:
        return 0

    system_prompt = _load_prompt()
    updated =0

    for i in range(0, len(pending), BATCH_SIZE):
        batch = pending[i:i + BATCH_SIZE]

        payload = [
            {
            "id": tx.id,
            "merchant": tx.merchant,
            "mcc": tx.mcc,
            "channel": tx.channel,
            "amount": float(tx.amount)
            }
            for tx in batch
        ]

        messages = [
              {"role": "system", "content": system_prompt},
              {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ]
        result = chat(messages, json_mode=True)

        data = _safe_json_parse(result.text)
        by_id = {tx.id: tx for tx in batch}
        for item in data["results"]:
            tx = by_id.get(item["id"])
            if not tx:
                continue
            tx.category = item["category"]
            tx.category_confidence = item["confidence"]
            tx.categorized_at = datetime.now(timezone.utc)
            updated += 1

    db.commit()
    return updated