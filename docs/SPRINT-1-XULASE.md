# Sprint 1 — Xülasə və öyrənmə qeydləri

> FinPulse+ · Skelet və infrastruktur
> Məqsəd: boş, amma qalxan sistem. Biznes məntiqi yoxdur — yalnız hər şeyin bir-birini görməsi.

---

## 1. Nə qurduq — bir şəkildə

```
              SƏNİN WINDOWS MAŞININ
   ┌──────────────────────────────────────────────┐
   │  Brauzer          DataGrip        PyCharm    │
   │     │                 │                      │
   │     │ :8000           │ :5433                │
   │     │ :5679           │                      │
   └─────┼─────────────────┼──────────────────────┘
         │                 │
    ═════╪═════════════════╪═══════ ports: (açılmış qapılar)
         │                 │
   ┌─────▼─────────────────▼──────────────────────┐
   │        DOCKER ŞƏBƏKƏSİ: finpulse_default     │
   │                                              │
   │   ┌────────┐   ┌────────┐   ┌────────┐       │
   │   │  api   │──▶│   db   │   │ redis  │       │
   │   │ :8000  │   │ :5432  │◀──│ :6379  │       │
   │   └───┬────┘   └────────┘   └────────┘       │
   │       │            ▲                         │
   │       └────────────┘                         │
   │   ┌────────┐                                 │
   │   │  n8n   │  (Sprint 5-də api-yə qoşulacaq) │
   │   │ :5678  │                                 │
   │   └────────┘                                 │
   └──────────────────────────────────────────────┘
```

**Şəbəkənin içində** konteynerlər bir-birini **servis adı** ilə tapır: `db`, `redis`, `api`, `n8n`.
**Şəbəkənin xaricində** (sənin Windows-un) o adlar mövcud deyil — yalnız `ports:` ilə açılmış qapılar görünür.

---

## 2. Port cədvəli — ən çox çaşdıran mövzu

| Servis | Konteyner daxili | Host (Windows) | Kim hansını işlədir |
|---|---|---|---|
| Postgres | `db:5432` | `localhost:5433` | `api` → daxili · DataGrip → host |
| Redis | `redis:6379` | `localhost:6380` | `api` → daxili |
| n8n | `n8n:5678` | `localhost:5679` | Brauzer → host |
| FastAPI | `api:8000` | `localhost:8000` | Brauzer → host · n8n → daxili (Sprint 5) |

**Qayda:** `ports: "5433:5432"` sətrində
- **sol** rəqəm = Windows-un qapısı
- **sağ** rəqəm = konteynerin öz portu

Host portlarını `5433 / 6380 / 5679` seçdik, çünki sənin maşınında `5432` (lokal Postgres), `6379` (köhnə redis-server) və `5678` (köhnə n8n) artıq tutulu idi.

---

## 3. Yoxlama sualının tam cavabı

**Sual:** `.env`-də `POSTGRES_HOST=db`, `POSTGRES_PORT=5432`; compose-da `5433:5432`. Konteynerdə `/health` işləyir, Windows-da `uvicorn` sınırdı, DataGrip isə `5433` ilə qoşulur. Niyə?

**Cavab:**

`db` — kompüter adı deyil, **Docker Compose-un yaratdığı daxili şəbəkədəki servis adıdır**. Compose `finpulse_default` adlı şəbəkə qurur və orada kiçik bir DNS işlədir: konteyner `db` deyəndə DNS ona Postgres konteynerinin daxili IP-sini qaytarır.

| Kim soruşur | Ünvan | Nəticə | Səbəb |
|---|---|---|---|
| `api` konteyneri | `db:5432` | ✅ | Eyni şəbəkədədir, DNS `db`-ni tanıyır |
| Windows-dakı `uvicorn` | `db:5432` | ❌ | Şəbəkənin xaricindədir, belə ad yoxdur |
| DataGrip (Windows) | `localhost:5433` | ✅ | `ports:` ilə açılmış qapıdan girir |

**Nəticə:** `ports:` sətrinin bütün mənası **xaricdəkilər üçün qapı açmaqdır**. Konteynerlər öz aralarında ona ehtiyac duymur.

**Sprint 5 üçün əvvəlcədən:** n8n-dən FastAPI-yə müraciət edəndə `http://localhost:8000` **yazma** — `http://api:8000` yaz. n8n də konteynerdir, yəni şəbəkənin içindədir.

---

## 4. Fayl-fayl: nə yazdıq və niyə

### `.env` və `.env.example`

```
POSTGRES_USER=finpulse
POSTGRES_PASSWORD=...
POSTGRES_DB=finpulse
POSTGRES_HOST=db          ← servis adı, localhost YOX
POSTGRES_PORT=5432        ← konteynerin daxili portu

REDIS_URL=redis://redis:6379/0

POSTGRES_PORT_HOST=5433   ← yalnız DataGrip/brauzer üçün
REDIS_PORT_HOST=6380
N8N_PORT_HOST=5679

GROQ_API_KEY=...
NVIDIA_API_KEY=...
GEMINI_API_KEY=...
CEREBRAS_API_KEY=...
```

**Niyə iki fayl:**
`.env` sirr saxlayır → Git-ə **düşmür**.
`.env.example` eyni açarları boş dəyərlərlə saxlayır → Git-ə **düşür**. O olmasa, repo-nu klonlayan (və ya 3 ay sonra sən) hansı dəyişənlərin lazım olduğunu bilməz.

**`_HOST` şəkilçisi qəsdəndir:** `POSTGRES_PORT` (5432, daxili) ilə `POSTGRES_PORT_HOST` (5433, xarici) yan-yana duranda fərq gözlə görünür.

**Redis niyə tək sətirdir:** `redis://redis:6379/0` içində protokol + host + port + baza nömrəsi hamısı var. `redis-py` birbaşa bu sətri qəbul edir. Postgres-də isə hissələr ayrı lazımdır (compose onları ayrıca tələb edir), ona görə `database_url` property-si onları yığır.

---

### `docker-compose.yml`

Dörd servis. `db` blokunun quruluşu qalanlar üçün şablon oldu:

```yaml
  db:
    image: pgvector/pgvector:pg16      # hazır obraz
    container_name: finpulse-db        # qısa ad — docker logs üçün
    restart: unless-stopped            # sən dayandırmasan, özü qalxır
    environment: POSTGRES_USER/PASSWORD/DB
    ports: "${POSTGRES_PORT_HOST}:5432"
    volumes: db_data:/var/lib/postgresql/data
    healthcheck: pg_isready ...
```

**Öyrənilən nüanslar:**

| Anlayış | İzah |
|---|---|
| **Servis adı** (`db`) vs **`container_name`** (`finpulse-db`) | Şəbəkə baxımından **servis adı** işləyir. `container_name` yalnız sənin terminal əmrlərin üçün |
| `image:` vs `build:` | `image` hazır obraz yükləyir, `build: .` isə `Dockerfile`-dan özü qurur |
| `healthcheck` | «Konteyner işə düşdü» ≠ «sorğu qəbul etməyə hazırdır». `pg_isready` ikincisini yoxlayır |
| `depends_on: condition: service_healthy` | `api` yalnız Postgres **həqiqətən hazır** olandan sonra qalxır. `healthcheck` yazmağımızın səbəbi budur |
| `volumes:` (adlı) | Data konteynerdən **kənarda** yaşayır. `docker compose down` etsən data itmir |
| `N8N_SECURE_COOKIE: "false"` | n8n standart olaraq HTTPS tələb edir; lokal HTTP-də bu olmasa giriş ekranında ilişirsən. Dırnaq vacibdir, yoxsa YAML boolean sayır |

**`env_file` ilə bağlı düzəliş:** əvvəlcə `db` blokunda `env_file: .env` var idi və bu, **bütün** LLM açarlarını Postgres konteynerinə tökürdü. Sildik. Prinsip: **hər konteyner yalnız özünə lazım olanı görsün.** `api` blokunda isə `env_file` qalır, çünki o, həqiqətən hamısını işlədir.

---

### `Dockerfile`

```dockerfile
FROM python:3.14-slim          # başlanğıc: Python quraşdırılmış kiçik Linux
WORKDIR /code                  # konteyner içində iş qovluğu

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY ../requirements.txt .        # ÖNCƏ yalnız bu fayl
RUN pip install --no-cache-dir -r requirements.txt

COPY ../app ./app               # SONRA kod

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Ən vacib iki nüans:**

**1. Sıra təsadüfi deyil.** Docker hər sətri keşləyir. `requirements.txt` koddan **əvvəl** köçürüldüyü üçün, kodu dəyişəndə yalnız son `COPY` yenidən icra olunur — `pip install` keşdən gəlir. Sırasını dəyişsən, hər kod dəyişikliyində bütün paketlər yenidən qurulur (bizim halda 8 dəqiqə).

**2. `--host 0.0.0.0` məcburidir.** Standart `127.0.0.1` yalnız konteynerin öz içindən görünür. `0.0.0.0` = «bütün şəbəkə interfeyslərini dinlə». Onsuz `ports:` açıq olsa da brauzerdən qoşula bilməzsən.

**`build-essential libpq-dev` niyə lazımdır:** `psycopg2` C kodunu kompilyasiya edir. Onsuz `pip install` sınır.

---

### `.dockerignore`

```
.venv/
.idea/
__pycache__/
*.pyc
.git/
.env
data/
```

`.venv` içində **Windows üçün** qurulmuş paketlər var — Linux konteynerində yararsızdır və ~2 GB yer tutur.

`.env` də siyahıdadır, çünki açarları obrazın **içinə yazmırıq**. Obraz paylaşıla bilən fayldır; açarlar `env_file` ilə çalışma anında verilir.

---

### `app/config.py`

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str
    postgres_port: int = 5432

    redis_url: str
    groq_api_key: str              # standart dəyər YOX
    nvidia_api_key: str = ""       # fallback → boş ola bilər
    gemini_api_key: str = ""
    cerebras_api_key: str = ""

    @property
    def database_url(self) -> str:
        return (f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}")

settings = Settings()
```

**Üç iş görür:**

1. **Tək qapı.** `.env` bütün proyektdə yalnız burada oxunur. Alternativi hər faylda `os.getenv(...)` yazmaqdır — sonra açarın adını dəyişəndə 8 fayl axtarmalı olarsan.
2. **Erkən xəta.** Proqram **başlayanda** yoxlanır. `GROQ_API_KEY` yoxdursa, FastAPI heç qalxmır və hansı sahənin çatmadığını deyir. Onsuz 40 dəqiqə kod yazıb ilk LLM çağırışında `None` xətası alardın.
3. **Tip çevirməsi.** `.env`-də hər şey mətndir — `"5432"`. `postgres_port: int` yazdığımıza görə Pydantic onu rəqəmə çevirir.

**Nüanslar:**
- Sahə adları kiçik hərflə (`postgres_user`), `.env`-də böyük (`POSTGRES_USER`) — uyğunluğu Pydantic özü qurur.
- `extra="ignore"` vacibdir: `.env`-də `POSTGRES_PORT_HOST` kimi Python-un istifadə etmədiyi açarlar var. Bu olmasa Pydantic «tanımadığım sahə» deyib sınır.
- **Standart dəyər qaydası:** onsuz proyekt işləmirsə → vermə (`groq_api_key`). İşləyirsə → ver (`nvidia_api_key: str = ""`).

**Bu, sənə tanış olan naxışın eynisidir:** FastAPI-də `QeydIn` gələn JSON-u yoxlayır; burada `Settings` gələn `.env`-i yoxlayır. Eyni məntiq, fərqli mənbə.

---

### `app/db.py`

```python
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    """Bütün SQLAlchemy modelləri bundan miras alacaq (Sprint 2)."""
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

| Element | Nə edir |
|---|---|
| `engine` | Bazaya qoşulma hovuzu. Bir dəfə yaradılır, bütün proyekt işlədir |
| `pool_pre_ping=True` | Hovuzdan sessiya götürməzdən əvvəl «qoşulma sağdır?» yoxlayır. Konteyner yenidən qalxanda ölü qoşulmalardan qoruyur |
| `SessionLocal` | Sessiya **fabriki**. Çağırdıqca yeni sessiya verir |
| `Base` | Sprint 2-də `class Transaction(Base)` yazacaqsan |
| `get_db` | FastAPI dependency-si |

**`get_db`-nin `try/finally` naxışı:** FastAPI hər sorğuda `get_db()`-ni çağırır, `yield` etdiyi sessiyanı endpoint-ə verir, cavab gedəndən sonra `finally` işə düşür. Xəta baş versə də sessiya **mütləq** bağlanır — yoxsa qoşulmalar tükənir.

---

### `app/main.py`

```python
@app.get("/health")
def health(db: Session = Depends(get_db)):

    # 1. Postgres — AYRI try
    try:
        db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as e:
        db_status = f"error: {type(e).__name__}"

    # 2. Redis — AYRI try
    try:
        redis.Redis.from_url(settings.redis_url).ping()
        redis_status = "ok"
    except Exception as e:
        redis_status = f"error: {type(e).__name__}"

    # 3. LLM açarları — try YOXDUR
    llm_status = {
        "groq": "key_set" if settings.groq_api_key else "missing",
        ...
    }

    return {"db": db_status, "redis": redis_status, "llm": llm_status}
```

**Niyə iki ayrı `try`:** eyni bloka qoysan və Postgres sınsa, Redis sətri **ümumiyyətlə icra olunmaz** — Python birinci xətada bloku tərk edir. Onda `redis_status` dəyişəni yaranmaz və `return`-da `NameError` alarsan. Halbuki `/health`-in bütün mənası odur ki, biri sınanda digərinin vəziyyətini görəsən.

**Niyə LLM-də `try` yoxdur:** orada şəbəkəyə çıxmırsan, yaddaşdakı mətnə baxırsan. Xəta baş verə biləcək yer yoxdursa, `try` da lazım deyil.
**Qayda:** `try` yalnız **çölə çıxan** əməliyyatlar üçündür — baza, şəbəkə, fayl.

**Niyə `type(e).__name__`:** xətanın tam mətnində şifrə və daxili ünvanlar ola bilər. `/health` açıq endpointdir, ona görə yalnız sinif adını qaytarırıq (`OperationalError`).

**Niyə Sprint 1-də LLM-ə real çağırış yoxdur:** hər `/health` sorğusunda 4 provayderə sorğu atmaq həm yavaşdır, həm limit yeyir. Tam zəncir Sprint 3-də, categorizer yazılanda qurulacaq.

**`text("SELECT 1")` niyə bükülüb:** SQLAlchemy 2.x xam SQL sətirlərini birbaşa qəbul etmir. Bu, təsadüfi SQL injection-un qarşısını alan qərardır.

---

### pgvector

```sql
CREATE EXTENSION IF NOT EXISTS vector;
SELECT '[1,2,3]'::vector;
```

`pgvector/pgvector:pg16` obrazında uzantı **quraşdırılıb**, amma **hər bazada ayrıca aktivləşdirilməlidir**. Onsuz Sprint 4-də `VECTOR(384)` sütunu yarada bilməzsən.

DataGrip-in `Unable to resolve object type 'vector'` xəbərdarlığı **xəta deyil** — DataGrip sxemi keşdə saxlayır, yeni tip keşdə yoxdur. `Refresh` (`Ctrl+F5`) həll edir.

---

## 5. Yol boyu öyrənilən dərslər

| Problem | Səbəb | Dərs |
|---|---|---|
| `uvicorn` lokal qaçanda `db` və `redis` sınırdı | Servis adları yalnız Docker şəbəkəsində mövcuddur | Konteyner adı ≠ host adı |
| Port münaqişəsi riski (5432, 6379, 5678) | Köhnə stack və lokal Postgres eyni portları tutur | Host portlarını əvvəlcədən planla, `.env`-də saxla |
| `PowerShell Shell path`-ə `Import-Module` yazanda venv sındı | PyCharm o sətrin sonuna öz arqumentlərini əlavə edir | Alətin konfiqurasiyasına yalnız gözlədiyi şeyi yaz |
| `main.py`-da `app = FastAPI()` iki dəfə yarandı | Köhnə skelet silinmədən yenisi yapışdırıldı | Bir faylda eyni obyekt iki dəfə yaradılmır |
| `cerebro_api_key` ≠ `CEREBRAS_API_KEY` | Pydantic adları hərfbəhərf uyğunlaşdırır | Sahə adı `.env` açarının dəqiq kiçik hərfli versiyasıdır |
| `torch` 2.5 GB CUDA paketi dartdı | Linux-da `pip install torch` standart olaraq GPU versiyasını götürür | Sprint 4-də CPU indeksinə keçəcəyik |
| Python 3.12 quraşdırıcısı tapılmadı | 3.12 «yalnız təhlükəsizlik» mərhələsindədir, binar installer verilmir | Versiya seçəndə həm kitabxana dəstəyini, həm buraxılış mərhələsini yoxla |

---

## 6. Gündəlik əmrlər

```bash
# Qaldır / dayandır
docker compose up -d
docker compose down                # data ITMIR
docker compose down -v             # data SİLİNİR — ehtiyatlı ol

# Vəziyyət və loglar
docker compose ps
docker compose logs api
docker compose logs db

# Kod dəyişəndə yenidən qur (requirements dəyişəndə lazımdır)
docker compose up -d --build

# Konfiqurasiyanı yoxla (heç nə işə salmır)
docker compose config

# Konteynerin içində SQL
docker exec -it finpulse-db psql -U finpulse -d finpulse -c "SELECT version();"

# Yer təmizliyi
docker system df
docker builder prune -a            # TƏHLÜKƏSİZ — yalnız müvəqqəti keş
# docker volume prune              # ATMA — data silir
```

---

## 7. Definition of Done — hamısı ✅

- `docker compose up -d` dörd konteyneri qaldırır
- `/health` → `{"db":"ok","redis":"ok","llm":{...}}`
- `/docs` Swagger açılır
- n8n `localhost:5679`-da işləyir
- DataGrip `localhost:5433` ilə konteyner Postgres-inə qoşulur
- `CREATE EXTENSION vector` aktivdir

---

## 8. Sprint 2-də nə gəlir

**Məqsəd:** data qatı — tranzaksiyalar həqiqətən bazaya düşür.

- `Base`-dən miras alan SQLAlchemy modelləri: `accounts`, `transactions`, `alerts`
- Alembic migrasiyaları (`CREATE TABLE` əl ilə yox, versiyalı)
- `BaseSource` ABC + `Document` dataclass
- **2 işlək adapter:** `FakeDataSource`, `PdfSource` (qalan ikisi `NotImplementedError` skeleti — razılaşdırılmış şərt #1)
- `POST /transactions/import` endpoint-i

**Sprint 1-dən daşınan biliklər:** `settings`, `SessionLocal`, `get_db`, `Base` — dördü də Sprint 2-də birbaşa işlənəcək.
