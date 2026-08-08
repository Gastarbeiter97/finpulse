# Sprint 2 — Xülasə və öyrənmə qeydləri

> FinPulse+ · Data qatı və adapterlər
> Məqsəd: tranzaksiyalar həqiqətən bazaya düşür. Sprint 1-də boş boru qurduq, indi içindən data axır.

---

## 1. Nə qurduq — bir şəkildə

```
POST /transactions/import
        │
        ▼
   ImportIn (Pydantic)          ← giriş qapısı: source + limit yoxlanır
        │
        ▼
   FakeDataSource.fetch(limit)  ← süni tranzaksiya generatoru
        │
        ▼
   list[RawTransaction]         ← adapterin vahid çıxış forması
        │
        ├─▶ external_id dublikat yoxlaması (1 SQL sorğusu, set-də axtarış)
        ├─▶ _get_or_create_account()  → flush() ilə id alınır
        │
        ▼
   Transaction (SQLAlchemy)     ← bazanın forması
        │
        ▼
   db.commit()  ← BİR dəfə, dövrün xaricində
        │
        ▼
   ImportOut (Pydantic)         ← çıxış: imported / skipped / elapsed_ms
```

**Paralel axın — sənədlər:**

```
FileSource.fetch("data/regulations")
        │
        ▼
   list[Document]   ← Sprint 4-də chunk → embed → pgvector
```

---

## 2. İki adapter ailəsi — ən vacib dizayn qərarı

Sprint 2-də məlum oldu ki, **bir ABC kifayət etmir**. İki fərqli data axını var:

| Ailə | Baza sinfi | Qaytarır | Hara gedir | Realizasiya |
|---|---|---|---|---|
| Sənəd | `BaseSource` | `Document` | chunk → embed → pgvector | `FileSource` ✅, `ApiSource` skelet, `WebSource` skelet |
| Tranzaksiya | `BaseTransactionSource` | `RawTransaction` | `transactions` cədvəli | `FakeDataSource` ✅ |

**Niyə ayırdıq:** `Document` mətn saxlayır və RAG-a gedir. `RawTransaction` strukturlaşdırılmış datadır və cədvələ gedir. Eyni ABC-də birləşdirsək, hər iki tərəfdə lazımsız sahələr olardı və `fetch()` metodunun qaytardığı tip qeyri-müəyyən qalardı.

**Adapter prinsipi:** adapter «**haradan** gəlir» sualına cavab verir, «**hansı formatdadır**» sualına yox.
`.pdf`, `.txt`, `.md` — hamısı eyni qovluqdan gəlir → hamısı `FileSource`-un içindədir, uzantıya görə oxuyucu seçilir. Yeni format üçün yeni adapter yazılmır, bir `elif` əlavə olunur.

---

## 3. Yoxlama sualının tam cavabı — `flush` vs `commit`

**Sual:** `_get_or_create_account` içində `db.flush()`, funksiyanın sonunda bir dənə `db.commit()`. Fərq nədir və `commit` niyə dövrün içində olmamalıdır?

### `flush` — «indi lazımdır, amma hələ yekun deyil»

SQL-i bazaya **göndərir**, tranzaksiyanı **bağlamır**.

`_get_or_create_account`-da ona görə lazımdır: `INSERT` gedir, Postgres `id` dəyərini yaradır, sən onu `account.id` kimi oxuya bilirsən. Bu `id` dərhal lazımdır — `Transaction(account_id=account.id, ...)` sətrində.

Amma heç nə qəti deyil: `rollback` etsən, hər şey geri qayıdır.

### `commit` — «yekun»

Tranzaksiyanı **bağlayır**. Bundan sonra data qəti yazılıb.

### Niyə dövrün xaricində

| | Dövrün içində (100 commit) | Dövrün xaricində (1 commit) |
|---|---|---|
| 47-ci tranzaksiya sınsa | İlk 46-sı bazada qalır → **yarımçıq import** | Heç biri yazılmır → **təmiz vəziyyət** |
| Bazaya gediş-gəliş | 100 dəfə | 1 dəfə |
| Nəticə | Aralıq vəziyyət mümkündür | Ya hamısı, ya heç biri |

Sonuncu sətir **atomarlıq** prinsipidir. Maliyyə datasında bu, danışılmazdır: baza ya 100 tranzaksiyalı olur, ya 0 — «46 tranzaksiyalı və səbəbi bilinməyən» vəziyyət olmamalıdır.

Sürət ikinci dərəcəli səbəbdir, amma o da real: hər `commit` ayrıca şəbəkə gediş-gəlişi və disk yazısıdır.

---

## 4. Fayl-fayl: nə yazdıq və niyə

### `app/models/` — SQLAlchemy modelləri

Üç fayl: `account.py`, `transaction.py`, `alert.py`.

**SQLAlchemy 2.x üslubu:**

```python
class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_no: Mapped[str] = mapped_column(String(32), unique=True)
    merchant: Mapped[str | None] = mapped_column(String(160))
```

| Hissə | Nə edir |
|---|---|
| `Mapped[int]` | **Python** tipi — IDE və tip yoxlayıcı üçün |
| `mapped_column(String(32))` | **SQL** tipi — bazada necə saxlanır |
| `Mapped[str]` | `NOT NULL` |
| `Mapped[str \| None]` | `NULL` icazəlidir |

**Yəni nullable olub-olmamağı Python tipi ilə bildirirsən.** Bu, köhnə `Column(String, nullable=True)` üslubundan fərqlidir.

**Nullable qaydası — özünə ver:** «bu sahə **insert anında** dəyər alırmı?»

| Sahə | Cavab | Nəticə |
|---|---|---|
| `amount`, `country`, `channel` | Bəli | `NOT NULL` |
| `category`, `category_confidence`, `categorized_at` | Xeyr — LLM sonra dolduracaq | nullable |
| `merchant`, `mcc` | Bəzən yoxdur (ATM) | nullable |
| `closed_at` | Alert yaranarkən bağlanmayıb | nullable |

**Üç texniki qərar:**

`amount` → `Numeric(14, 2)`, **`Float` yox**. Float-da `0.1 + 0.2 != 0.3`. Pulda qəbuledilməzdir.

`external_id` → `unique=True`. İdempotentlik açarıdır: eyni tranzaksiyanı iki dəfə import etsən, baza özü qarşısını alır.

`created_at` → `server_default=func.now()`. Dəyəri **Postgres** qoyur, Python yox. Kod hansı zonada işləsə də bazada ardıcıl qalır.

**`default` vs `server_default`:**
- `default="open"` → **Python** qoyur (SQLAlchemy insert edərkən)
- `server_default=func.now()` → **Postgres** qoyur

Fərqin nəticəsi: `status` sütununda bazada standart dəyər **yoxdur**. Xam SQL ilə `INSERT` etsən (`status` vermədən), Postgres xəta verər. Bizim halda hər insert SQLAlchemy-dən keçir, ona görə problem deyil.

### `app/models/__init__.py` — Alembic üçün kritik

```python
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.alert import Alert
```

**Bu fayl olmasa Alembic boş migrasiya yaradır.** Səbəb: `Base.metadata` yalnız **idxal olunmuş** modelləri tanıyır. Model faylı heç yerdən idxal olunmayıbsa, Python onu oxumur və `Base` ondan xəbərsiz qalır.

---

### Alembic

**Nədir:** SQLAlchemy modellərinə baxıb `CREATE TABLE` skriptlərini avtomatik yazan və onları versiyalayan alət.

**Niyə əl ilə `CREATE TABLE` yazmırıq:** Sprint 4-də `documents` və `doc_chunks` gələcək, Sprint 3-də mövcud cədvəllərə sütun düşə bilər. Alembic olmasa hər dəfə bazanı silib yenidən qurmalısan — və içindəki data itir.

**`alembic.ini` — yalnız lazım olan sətirlər:**

```ini
[alembic]
script_location = migrations
prepend_sys_path = .
file_template = %%(year)d%%(month).2d%%(day).2d_%%(hour).2d%%(minute).2d_%%(slug)s
```

`prepend_sys_path = .` — Alembic işə düşəndə `/code` qovluğunu Python yoluna əlavə edir. Onsuz `from app.db import Base` sınır.

`file_template` — standart olaraq Alembic yalnız təsadüfi kod verir (`a3f9c21b_.py`). Bu şablonla tarix də düşür (`20260806_0013_initial_tables.py`) və qovluq oxunaqlı qalır.

**`sqlalchemy.url` qəsdən yoxdur** — şifrə `alembic.ini`-də olsa, Git-ə düşərdi.

**`migrations/env.py` — üç sətirlik dəyişiklik:**

```python
from app.db import Base
from app.config import settings
import app.models  # noqa: F401 — modelləri Base.metadata-ya qeyd edir

target_metadata = Base.metadata
config.set_main_option("sqlalchemy.url", settings.database_url)
```

Sonuncu sətir `alembic.ini`-dən sildiyimiz URL-i işləmə anında `settings`-dən doldurur. Tək mənbə qalır, sirr sızmır.

**İki cədvəl, hansı nədir:**

| | Harada | Nə saxlayır |
|---|---|---|
| `alembic_version` | Postgres-in içində | Bir sətir: hazırda hansı migrasiyadayıq |
| `migrations/versions/` | Git-də | Migrasiyaların özləri — bazanın tarixçəsi |

Alembic `alembic_version`-a baxır («haradayam?»), sonra qovluğa baxır («daha nə var?»), fərqi tətbiq edir.

**Vərdiş: `autogenerate` nəticəsi tətbiq etməzdən əvvəl OXUNUR.** Alembic müqayisə alətidir, sehr deyil. Sütun adının dəyişməsini «birini sil, yenisini yarat» kimi başa düşür — və data itir.

---

### `app/sources/base.py` — müqavilə qatı

```python
@dataclass
class Document:
    content: str
    title: str
    source_type: str
    source_ref: str
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseSource(ABC):
    source_type: str = "base"

    @abstractmethod
    def fetch(self, **kwargs) -> list[Document]:
        raise NotImplementedError
```

**`@dataclass`** — `__init__`, `__repr__`, `__eq__` metodlarını avtomatik yazır. Sən yalnız sahələri sadalayırsan.

**`field(default_factory=dict)` — klassik Python tələsi.**
`metadata: dict = {}` yazsan, həmin **bir** dict bütün obyektlərdə paylaşılar: birinə əlavə etsən, hamısında görünər. `default_factory` hər obyekt üçün yeni dict yaradır.

**`ABC` + `@abstractmethod`** — miras alan sinif `fetch` yazmağa **məcburdur**. Yazmasa, obyekt yaradarkən:

```
TypeError: Can't instantiate abstract class BaseSource without an implementation for abstract method 'fetch'
```

Bu, «yarımçıq adapter səssizcə boş nəticə qaytarır» probleminin qarşısını alır — razılaşdırılmış şərt #1-i təhlükəsiz edən elə budur.

**`metadata` sahəsi qəsdən sərbəstdir:** PDF-də səhifə nömrəsi, API-də cavab kodu, fake-də seed. Ortaq sahələr sabit, xüsusi sahələr `metadata`-da — adapter naxışının klassik həlli.

---

### `app/sources/fake_source.py` — süni data generatoru

**Niyə birinci məhz bu:** qalan hər şey (anomaliya qaydaları, alert-lər, dashboard, LLM kateqoriyalaşdırması) data olmadan yoxlanıla bilmir.

**Dörd dizayn qərarı:**

**1. `random.Random(seed)`, `random.xxx()` birbaşa yox.**
Öz generator obyektin olsun ki, `seed` verəndə eyni data çıxsın. Demo göstərəndə «bu tranzaksiya niyə alert oldu?» sualını təkrar-təkrar eyni data üzərində göstərə bilirsən.

**2. `COUNTRIES`-də `AZ` dörd dəfə.**
Sadə çəkiləndirmə — tranzaksiyaların ~40%-i yerli. Xarici ölkə nadir olmasa, «yeni ölkə» qaydası mənasını itirir.

**3. Gecə saatı 12%, böyük məbləğ 8%.**
Anomaliyalar **nadir** olmalıdır. Hər ikinci tranzaksiya şübhəli olsa, alert siyahısı mənasız olur.

Real nəticə: 100 tranzaksiyadan **19** anomaliya namizədi — 6 böyük məbləğ, 13 gecə saatı, **1 kəsişmə** (00:57, 19364 AZN). Sonuncu Sprint 3-də `severity = high` alacaq.

**4. `Decimal(str(round(value, 2)))` — niyə `str` vasitəsilə.**
`Decimal(3.7)` yazsan, float-un ikilik təqribi keçir: `3.70000000000000017763568394002504646778...`. `str` vasitəsilə dəqiq `3.7` alınır. Pul hesablamalarında bu vərdiş olmalıdır.

**`:04d` formatı:** `f"AZ{7:04d}"` → `"AZ0007"`. «4 rəqəmə çatdır, çatmasa sıfırla doldur». 20 hesab seçdik ki, bir hesaba bir neçə tranzaksiya düşsün — Sprint 3-də «bu hesab üçün adi məbləğ nədir?» sualına cavab vermək mümkün olsun.

---

### `app/sources/file_source.py` — sənəd oxuyucu

```python
def _read(self, path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return self._read_pdf(path)
    elif suffix in (".txt", ".md"):
        return self._read_text(path)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")
```

**`pathlib.Path`, `os.path` yox.** `path.suffix` uzantını, `path.stem` uzantısız adı, `path.read_text()` məzmunu verir. Windows/Linux fərqini də özü həll edir — kod Windows-da yazılır, Linux konteynerində qaçır.

**`page.extract_text() or ""`** — PDF-in bəzi səhifələri (yalnız şəkil olanlar) `None` qaytarır. `or ""` onu boş sətrə çevirir, yoxsa `"\n".join(...)` sınar.

**`sorted(base.iterdir())`** — qovluqdakı fayl sırası əməliyyat sistemindən asılıdır. `sorted` ilə nəticə həmişə eyni olur, yəni chunk sırası da sabit qalır. Sprint 4-də eval nəticələrinin təkrarlana bilməsi üçün vacibdir.

**`title=p.stem`** — `aml-qaydalari.md` → `aml-qaydalari`. Bu ad chunk prefiksinə düşəcək və retrieval keyfiyyətini artıracaq.

**İki `continue`:** birincisi alt qovluqları, ikincisi boş faylları kənarlaşdırır. Boş `Document` embedding mərhələsində mənasız vektor yaradır və retrieval nəticələrini korlayır.

---

### `app/schemas/` — Pydantic sxemləri

**Niyə ayrı qat:** SQLAlchemy modelləri **bazanın** formasıdır, Pydantic sxemləri **API-nin** forması.

`transactions` cədvəlində `raw` (JSONB) və `account_id` var. API cavabında `raw` lazımsızdır, `account_id` isə bazanın daxili nömrəsidir — onu göstərmək daxili quruluşu sızdırmaqdır. Ona görə `TransactionOut`-da hər ikisi **yoxdur**.

```python
class ImportIn(BaseModel):
    source: Literal["fake", "file", "api", "web"] = "fake"
    limit: int = Field(default=100, ge=1, le=1000)


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ...
```

**`Literal[...]`** — yalnız dörd dəyər qəbul olunur. Başqası gəlsə FastAPI avtomatik `422` qaytarır və `/docs`-da açılan siyahı kimi görünür. Bu, `if source not in [...]` yoxlamasını əvəz edir.

**`Field(ge=1, le=1000)`** — `limit=99999` göndərilsə, sorğu endpoint-ə **çatmadan** rədd olunur. Sadə DoS qoruması.

**`ConfigDict(from_attributes=True)` — ən vacib sətir.** Pydantic-ə deyir: «SQLAlchemy obyektindən sahələri oxuya bilərsən».

Onsuz:
```python
TransactionOut(id=tx.id, external_id=tx.external_id, amount=tx.amount, ...)
```
Onunla:
```python
TransactionOut.model_validate(tx)   # və ya response_model avtomatik edir
```

**Ad təkrarı qəsdəndir:** `app/models/transaction.py` və `app/schemas/transaction.py`. Python-da problem yoxdur, çünki tam yol fərqlidir. Sinif adları isə fərqlidir — `Transaction` vs `TransactionOut`. `...In` / `...Out` şəkilçisi bir faylda hər ikisini idxal edəndə toqquşmanın qarşısını alır.

---

### `app/routers/transactions.py` — import məntiqi

**Dublikat yoxlaması — 3 sətir, öyrədici:**

```python
ids = [r.external_id for r in raw_list]
stmt = select(Transaction.external_id).where(Transaction.external_id.in_(ids))
existing = set(db.scalars(stmt).all())
```

Hər tranzaksiya üçün ayrıca `SELECT` atmaq 100 sorğu deməkdir. `IN (...)` ilə **bir** sorğuda hamısını çəkirik.

`set` seçimi təsadüfi deyil: `x in list` siyahını əvvəldən sona gəzir, `x in set` demək olar ani. 100 × 100 = 10 000 müqayisə əvəzinə 100 müqayisə.

**`existing.add(r.external_id)` dövrün içində** — eyni partiya daxilində təkrar `external_id` gəlsə, ikincisi atılsın. `uuid4` ehtimalı çox aşağıdır, amma sıfır deyil, və baza `UNIQUE` pozuntusunda **bütün** əməliyyatı sındırardı.

**`db.add(tx)` INSERT göndərmir** — SQLAlchemy obyektləri sessiyada yığır, hamısını `commit` anında göndərir.

**`file`/`api`/`web` üçün `400`** — onlar `Document` qaytarır, `RawTransaction` yox. Bu endpoint tranzaksiya üçündür. Sənəd import-u Sprint 4-də ayrıca endpoint olacaq.

**`response_model=list[TransactionOut]`** — SQLAlchemy obyektləri avtomatik çevrilir. `from_attributes=True` yazmağımızın səbəbi budur.

---

## 5. Yol boyu öyrənilən dərslər

| Problem | Səbəb | Dərs |
|---|---|---|
| `Integer(3, 2)` yazıldı | `Integer` tam ədəddir, parametr qəbul etmir | Onluq dəyər üçün `Numeric(p, s)` + `Mapped[Decimal]` |
| `Mapped[JSONB \| None]` | `JSONB` **SQL** tipidir, Python tipi deyil | `Mapped[...]` içinə Python tipi yazılır → `dict \| None` |
| `String(15, default="open")` | Mötərizə səhv yerdə | `mapped_column(SQL_TİPİ, parametr=...)` — tip bir arqument, parametr ayrı |
| `DateTime(timezone=True)server_default=...` | Vergül çatmır | Sintaksis xətası — fayl ümumiyyətlə idxal olunmur |
| `from pygments.styles import default` | Avtomatik tamamlama gözlənilməz idxal əlavə etdi | Faylın yuxarısındakı idxal siyahısına ara-sıra bax |
| `merchant=self.rng.choice(CHANNELS)` | Sahə adı ilə dəyər uyuşmurdu | **Səssiz səhv** — hər ikisi mətndir, Python etiraz etmir. Sahə adlarını bir-bir yoxla |
| `merchant = self._pick_merchant()` | Unpacking edilməyib | Metod cüt qaytarır → `merchant, mcc = ...` |
| `fetch`-də girinti sürüşdü | `content` sətrindən sonrası dövrdən çıxdı | `continue` dövrün xaricində = `SyntaxError` |
| `db.commit()` dövrün içində | 100 ayrı commit | Atomarlıq pozulur + yavaşdır |
| `Expected ColumnElement[bool], got bool` | PyCharm SQLAlchemy-nin `__eq__` üstələməsini görmür | **Yalançı siqnal** — koda toxunma |

---

## 6. Gündəlik əmrlər — Sprint 2-də əlavə olanlar

```bash
# Alembic
docker compose exec api alembic current                          # haradayam
docker compose exec api alembic revision --autogenerate -m "..."  # yeni migrasiya
docker compose exec api alembic upgrade head                     # tətbiq et
docker compose exec api alembic downgrade -1                     # bir addım geri

# Konteynerdə sürətli yoxlama
docker compose exec api python -c "from app.models import Transaction; print('ok')"

# Git ritmi: hər tapşırıq = bir commit
git add -A
git commit -m "..."
git log --oneline
```

**Commit ölçüsü:** «bu commit-i geri qaytarsam, nə itirərəm?» sualına bir cümlə ilə cavab verə bilirsənsə, ölçü düzgündür.

---

## 7. Definition of Done — hamısı ✅

- Alembic migrasiyası `accounts`, `transactions`, `alerts` cədvəllərini yaradır
- `POST /transactions/import` 100 tranzaksiya yazır (`elapsed_ms` ~400)
- `GET /transactions` filtrlə (`country`, `limit`) işləyir
- 100 tranzaksiya → 20 hesab (`_get_or_create_account` düzgün işləyir)
- 19 anomaliya namizədi generasiya olunub
- **2 adapter işlək** (`FakeDataSource`, `FileSource`), **2 skelet** (`ApiSource`, `WebSource`) — razılaşdırılmış şərt #1

---

## 8. Sprint 3-də nə gəlir

**Məqsəd:** sistem «ağıllı» olmağa başlayır — qaydalar işləyir, alert yaranır, keş ölçülür.

- **Anomaliya qaydaları** (`services/anomaly.py`): gecə saatı, qeyri-adi məbləğ (hesabın öz tarixçəsinə görə), yeni ölkə, velocity. Deterministik — **LLM yox** (arxitektura qərarı #2)
- `score` hesablanması və `severity` təyini
- Alert yaradılması import axınına qoşulur
- **LLM kateqoriyalaşdırması** — `llm.py` provayder zənciri burada qurulur (4 provayder, keçid qaydaları, JSON parse)
- `GET /alerts`, `GET /alerts/{id}`
- **`GET /stats/summary` + Redis keşi** — soyuq vs isti çağırış fərqi ölçülür (son məhsul meyarlarından biri)

**Sprint 2-dən daşınan biliklər:** `Transaction`, `Alert` modelləri, `get_db`, Pydantic sxem naxışı, `flush`/`commit` fərqi — hamısı Sprint 3-də birbaşa işlənəcək.
