import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from app.sources.base import BaseTransactionSource, RawTransaction

COUNTRIES = ["AZ", "AZ", "AZ", "AZ", "TR", "GE", "RU", "AE", "DE", "US"]
HOME_COUNTRIES = ["AZ", "AZ", "AZ", "TR", "GE"]
CHANNELS = ["card", "transfer", "atm", "online"]
MERCHANTS = [
    ("Bravo Market", "5411"),
    ("Araz Supermarket", "5411"),
    ("Socar Petrol", "5541"),
    ("Bolt", "4121"),
    ("Wolt", "5812"),
    ("Kontakt Home", "5732"),
    ("Amazon", "5942"),
    ("Steam", "5816"),
    ("ATM Withdrawal", None),
]


class FakeDataSource(BaseTransactionSource):
    source_type = "fake"

    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)

    def _pick_occurred_at(self) -> datetime:
        """Son 30 gün içində təsadüfi an. 12% ehtimalla gecə saatı (00:00–05:00)."""
        days_back = self.rng.randint(0, 29)
        if self.rng.random() < 0.12:
            hour = self.rng.randint(0, 4)
        else:
            hour = self.rng.randint(7, 23)
        return (
            datetime.now(timezone.utc) - timedelta(days=days_back)
        ).replace(
            hour=hour,
            minute=self.rng.randint(0, 59),
            second=self.rng.randint(0, 59),
            microsecond=0,
        )

    def _pick_amount(self) -> Decimal:
        if self.rng.random() < 0.08:
            value = self.rng.uniform(3000, 20000)
        else:
            value = self.rng.uniform(5, 400)
        return Decimal(str(round(value, 2)))

    def _pick_merchant(self) -> tuple[str | None, str | None]:
        merchant = self.rng.choice(MERCHANTS)
        return merchant

    def fetch(self, limit: int = 100, **kwargs) -> list[RawTransaction]:
        results=[]
        for _ in range(limit):
            merchant, mcc = self._pick_merchant()
            account_no = f"AZ{self.rng.randint(1, 20):04d}"
            if self.rng.random() < 0.15:
                country = self.rng.choice(COUNTRIES)
            else:
                country = self._home_country(account_no)
            results.append(RawTransaction(
                external_id=f"fake-{uuid4().hex[:16]}",
                account_no=account_no,
                occurred_at=self._pick_occurred_at(),
                amount=self._pick_amount(),
                currency="AZN",
                country=country,
                channel=self.rng.choice(CHANNELS),
                merchant=merchant,
                mcc=mcc,
                raw={"generator": "FakeDataSource", "v": 1}
            ))
        return results

    def _home_country(self, account_no: str) -> str:
        """Hesab nömrəsindən sabit 'ev ölkəsi' çıxarır."""
        digits = int(account_no[2:])
        return HOME_COUNTRIES[digits % len(HOME_COUNTRIES)]
