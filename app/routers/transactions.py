import time
from datetime import date
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Account, Transaction, Alert
from app.schemas import ImportIn, ImportOut, TransactionOut
from app.sources import FakeDataSource, RawTransaction
from app.services import AccountProfile, build_profile, evaluate, categorize_pending

router = APIRouter(prefix="/transactions", tags=["transactions"])

def _get_or_create_account(db: Session, account_no: str) -> Account:
    """Hesab varsa qaytarır, yoxdursa yaradır."""
    stmt = select(Account).where(Account.account_no == account_no)
    account = db.scalars(stmt).first()
    if account is not None:
        return account

    account = Account(
        account_no=account_no,
        customer_name=f"Customer {account_no}",
        home_country="AZ",
        risk_level="low",
        opened_at=date(2024, 1, 1),
    )
    db.add(account)
    db.flush()
    return account


@router.post("/import", response_model=ImportOut)
def import_transactions(payload: ImportIn, db: Session = Depends(get_db)):
    started = time.perf_counter()
    if payload.source != "fake":
        raise HTTPException(status_code=400, detail=f"Source '{payload.source}' does not provide transactions")
    source = FakeDataSource()

    raw_list = source.fetch(limit=payload.limit)

    ids = [r.external_id for r in raw_list]
    stmt = select(Transaction.external_id).where(Transaction.external_id.in_(ids))
    existing = set(db.scalars(stmt).all())

    imported = 0
    skipped = 0
    profiles: dict[int, AccountProfile] = {}
    alerts_created = 0

    for r in raw_list:
        if r.external_id in existing:
            skipped += 1
            continue
        account = _get_or_create_account(db, r.account_no)

        tx = Transaction(
            external_id=r.external_id,
            account_id=account.id,
            occurred_at=r.occurred_at,
            amount=r.amount,
            currency=r.currency,
            country=r.country,
            channel=r.channel,
            merchant=r.merchant,
            mcc=r.mcc,
            source=source.source_type,
            raw=r.raw,
        )

        db.add(tx)


        if account.id not in profiles:
            profiles[account.id] = build_profile(db, account.id)

        db.flush()
        
        codes, score, severity = evaluate(tx, profiles[account.id])

        if codes:
            db.add(Alert(
            transaction_id = tx.id,
            rule_codes = codes,
            score = score,
            severity = severity,
            ))
            alerts_created += 1

        imported += 1
        existing.add(r.external_id)
    db.commit()

    elapsed = int((time.perf_counter() - started) * 1000)

    return ImportOut(imported=imported, skipped_duplicates=skipped, elapsed_ms=elapsed, alerts_created=alerts_created)

@router.get("", response_model=list[TransactionOut])
def list_transactions(
    db: Session = Depends(get_db),
    country: str | None = Query(default=None, max_length=2),
    limit: int = Query(default=50, ge=1, le=200),
):
    stmt = select(Transaction).order_by(Transaction.occurred_at.desc())
    if country:
        stmt = stmt.where(Transaction.country == country)
    stmt = stmt.limit(limit)
    return db.scalars(stmt).all()

@router.post("/categorize")
def categorize(db: Session = Depends(get_db), limit: int = Query(default=100, ge=1, le=500)):
    count = categorize_pending(db, limit)
    return {"categorized": count}
    # TODO: categorize_pending(db, limit) çağır
    # TODO: {"categorized": <nəticə>} qaytar
    ...