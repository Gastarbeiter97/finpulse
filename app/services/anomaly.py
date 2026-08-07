from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.models import Transaction

RULE_WEIGHTS = {
    "NIGHT_HOUR": Decimal("2.0"),
    "HIGH_AMOUNT": Decimal("3.0"),
    "NEW_COUNTRY": Decimal("2.5"),
    "ROUND_AMOUNT": Decimal("1.5"),
}


@dataclass
class AccountProfile:
    """Bir hesabın tarixçəsindən çıxarılan profil."""
    avg_amount: Decimal
    known_countries: set[str]


def build_profile(db: Session, account_id: int) -> AccountProfile:
    """Hesabın son 90/180 günlük davranışını çıxarır."""
    cutoff_90 = datetime.now(timezone.utc) - timedelta(days=90)

    stmt = select(func.avg(Transaction.amount)).where(
        Transaction.account_id == account_id,
        Transaction.occurred_at >= cutoff_90,
    )
    avg_amount = db.scalar(stmt)
    if avg_amount is None:
        avg_amount = Decimal("0")

    cutoff_180 = datetime.now(timezone.utc) - timedelta(days=180)

    stmt = select(Transaction.country).where(
        Transaction.account_id == account_id,
        Transaction.occurred_at >= cutoff_180,
    ).distinct()
    known_countries = set(db.scalars(stmt).all())

    return AccountProfile(avg_amount=avg_amount, known_countries=known_countries)

def _check_night_hour(tx: Transaction, profile: AccountProfile) -> bool:
    """Saat 00:00–04:59 arasındadırmı."""
    return tx.occurred_at.hour < 5


def _check_high_amount(tx: Transaction, profile: AccountProfile) -> bool:
    if profile.avg_amount == 0:
        return False
    return tx.amount > profile.avg_amount * 5 and tx.amount > 1000

def _check_new_country(tx: Transaction, profile: AccountProfile) -> bool:
    if not profile.known_countries:
        return False
    return tx.country not in profile.known_countries

def _check_round_amount(tx: Transaction, profile: AccountProfile) -> bool:
    if tx.amount % 1000 == 0 and tx.amount > 5000:
        return True
    return False

CHECKS = {
    "NIGHT_HOUR": _check_night_hour,
    "HIGH_AMOUNT": _check_high_amount,
    "NEW_COUNTRY": _check_new_country,
    "ROUND_AMOUNT": _check_round_amount,
}


def evaluate(tx: Transaction, profile: AccountProfile) -> tuple[list[str], Decimal, str]:
    """Tranzaksiyanı qiymətləndirir → (rule_codes, score, severity)."""
    codes = []
    score = Decimal("0")

    for code, fn in CHECKS.items():
        if fn(tx, profile):
            codes.append(code)
            score += RULE_WEIGHTS[code]
    if score >= Decimal("5.0"):
        severity = "high"
    elif score >= Decimal("3.0"):
        severity = "medium"
    else:
        severity = "low"
    return codes, score, severity
