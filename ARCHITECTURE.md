# FinPulse+ — Arxitektura Sənədi

> Mərhələ C · versiya 1.2
> Bu sənəd repo-nun kökündə `ARCHITECTURE.md` kimi saxlanılır və sprintlər boyunca yenilənir.

---

## 0. Üç arxitektura qərarı (əvvəldən bağlanır)

**Qərar 1 — vektor DB kimi Qdrant yox, pgvector.**
Səbəb: vaxt büdcəsində Docker bloku 3 saatdır və orada yalnız Postgres + Redis + n8n var. Ayrıca vektor konteyner = 4-cü servis, ayrıca client, ayrıca backup məntiqi. `pgvector/pgvector:pg16` obrazına keçsən, vektorlar elə tranzaksiyaların yanında, eyni DB-də qalır — `alert_sources` cədvəli ilə chunk-lar arasında adi `JOIN` yaza bilirsən. Bu, portfolio müsahibəsində izah etməli olduğun bir şeyi azaldır.
Nə itirirsən: Qdrant-ın filtrləmə performansı. Sənin datanın həcmində (bir neçə min chunk) fərq hiss olunmayacaq.

**Qərar 2 — anomaliyanı LLM tapmır.**
Anomaliya aşkarlanması **deterministik qaydalarla** (SQL + Python) olur. LLM yalnız iki yerdə işləyir: kateqoriyalaşdırma və əsaslandırma mətni. Səbəb: eyni tranzaksiya iki dəfə fərqli nəticə verməməlidir, əks halda bank monitorinqi üçün sistem yararsızdır. Bu, həm də sənin lehinə arqumentdir — «LLM-i hər yerə soxmadım» deyə bilmək portfolioda yetkinlik göstəricisidir.

**Qərar 3 — tək Groq yox, 4 provayderli fallback zənciri.**
Groq **primary** qalır (Mərhələ B qaydası pozulmur), amma sınanda sistem dayanmır: sıra ilə NVIDIA → Gemini → Cerebras sınanılır. Səbəb: rate-limit demo günü gəlir, digər günlər yox. Portfolio proyektində «API cavab vermədi» ekranı bütün işi udur.
Nə itirirsən: cavabların modeldən modelə bir qədər fərqlənməsi. Buna görə hansı provayderin işlədiyi `alert_explanations.model` sütununa yazılır — nəticə izlənə bilən qalır.

---

## 1. Tərif və istifadəçi ssenariləri

**Bir cümlə:** FinPulse+ — tranzaksiya axınını PostgreSQL-ə yığan, LLM ilə kateqoriyalaşdıran, qaydalarla anomaliyaları alert kimi işarələyən və hər alert üçün RAG vasitəsilə «hansı xarici qaydanı və hansı daxili proseduru pozur» sualına mənbəli cavab verən monitorinq sistemidir.

**US-1 — Monitorinq analitiki (əsas istifadəçi)**
> Analitik kimi mən gecə saatı / qeyri-adi məbləğ / yeni ölkə üzrə işarələnmiş tranzaksiyaların siyahısını görmək və «niyə şübhəlidir?» düyməsi ilə hazır əsaslandırma mətni almaq istəyirəm ki, hər hadisəni əl ilə sənədləşdirməyə vaxt sərf etməyim.
> *Uğur meyarı:* alert siyahısından əsaslandırılmış nəticəyə 3 klikdən az.

**US-2 — Şöbə rəhbəri**
> Rəhbər kimi mən çat qutusuna «keçən ay Türkiyə üzrə neçə yüksək riskli alert oldu?» yaza bilmək istəyirəm ki, SQL bilmədən rəqəmi əldə edim.
> *Uğur meyarı:* sual SQL_QUERY kimi düzgün təsnif olunur, cavab rəqəm + istifadə olunmuş şərtlərlə birlikdə gəlir.

**US-3 — Compliance zabiti**
> Compliance zabiti kimi mən tənzimləyici sənədin yeni versiyası sistemə düşəndə nəyin dəyişdiyini görmək istəyirəm ki, köhnə əsaslandırmaların hansının yenidən baxılmalı olduğunu biləm.
> *Uğur meyarı:* yeni versiya yüklənəndə diff siyahısı yaranır və təsirlənən alert-lərin keşi silinir.

---

## 2. Arxitektura sxemi

```mermaid
flowchart TB
    U[İstifadəçi<br/>brauzer] --> FE[Frontend<br/>HTML + JS dashboard]
    FE -->|REST| API[FastAPI<br/>app/main.py]

    subgraph N8N[n8n avtomatlaşdırma qatı]
      W1[wf_ingest_documents<br/>File Trigger]
      W2[wf_transaction_feed<br/>Schedule Trigger]
      W3[wf_alert_enrichment<br/>Webhook]
      WE[wf_error_handler<br/>Error Trigger]
    end

    FS[(data/regulations/<br/>data/internal_procedures/)] --> W1
    W1 -->|POST /documents/ingest| API
    W2 -->|POST /transactions/import| API
    API -->|webhook: alert yarandı| W3
    W3 -->|POST /alerts/id/explain| API
    W1 & W2 & W3 -.error branch.-> WE

    API --> PG[(PostgreSQL + pgvector<br/>tranzaksiya · alert · chunk)]
    API --> RD[(Redis<br/>cache)]
    API --> LLM[llm.py<br/>provayder zənciri]
    LLM -->|1| GQ[Groq · primary]
    LLM -.2.-> NV[NVIDIA]
    LLM -.3.-> GM[Gemini]
    LLM -.4.-> CB[Cerebras]
    API --> EMB[sentence-transformers<br/>lokal embedding + reranker]
    EMB --> PG

    subgraph SRC[Adapter qatı — BaseSource]
      S1[FileSource]
      S2[ApiSource]
      S3[WebSource]
      S4[FakeDataSource]
    end
    API --> SRC
    SRC --> PG
```

**Axının bir cümləlik izahı:** hər şey FastAPI-dən keçir — n8n heç vaxt birbaşa DB-yə toxunmur, yalnız HTTP çağırır. Səbəb: biznes məntiqi bir yerdə qalır, n8n isə yalnız *nə vaxt* və *nə qədər cəhdlə* sualına cavab verir.

**Adapter prinsipi:** adapter «haradan gəlir» sualına cavab verir, «hansı formatdadır» sualına yox. `.pdf`, `.txt`, `.md` — hamısı eyni qovluqdan gəlir, ona görə hamısı `FileSource`-un içindədir: uzantıya baxılır və uyğun oxuyucu seçilir. Yeni format üçün yeni adapter yazılmır, `FileSource`-a bir sətir əlavə olunur.

---

## 3. Komponent cədvəli

| # | Komponent | Texnologiya | Hansı dərsdən | Kim yazır |
|---|---|---|---|---|
| 1 | Konteyner mühiti | Docker Compose (`postgres+pgvector`, `redis`, `n8n`, `api`) | Docker + n8n əsasları | **Mən** |
| 2 | Data modeli | PostgreSQL 16, SQLAlchemy 2.x, Alembic | Python ilə DB | **Mən** |
| 3 | CRUD qatı | SQLAlchemy Session, `session.get()` + 404 nümunəsi | Python ilə DB | **Mən** |
| 4 | API qatı | FastAPI + Pydantic v2 | FastAPI + Pydantic | **Mən** |
| 5 | Cache qatı | Redis (`redis-py`), dekorator əsaslı | DB inteqrasiyası və Redis caching | **Mən** |
| 6 | Adapterlər | `BaseSource` ABC + 4 realizasiya (`FileSource` uzantıya görə pdf/txt/md oxuyur) | Python OOP + API inteqrasiyası | **Mən** (2 ədəd), qalanı skelet |
| 7 | RAG pipeline | chunker → embedder → pgvector → retriever → reranker | RAG + Memory | **Mən** |
| 8 | Embedding / rerank modeli | `sentence-transformers`, lokal | RAG + Memory | AI-assisted (wrapper) |
| 9 | LLM çağırışları | Provayder zənciri: Groq (primary) → NVIDIA → Gemini → Cerebras | GenAI, Groq API | **Mən** |
| 10 | Prompt dizaynı | 3 prompt: categorizer / router / explainer | Prompt engineering | **Mən** |
| 11 | Anomaliya qaydaları | SQL pəncərə funksiyaları + Python | Python ilə DB | **Mən** |
| 12 | n8n workflow-ları | Webhook, Schedule, File Trigger, HTTP Request, Error Trigger | n8n production patterns | **Mən** |
| 13 | Frontend dashboard | Vanilla HTML/CSS/JS + Chart.js (CDN) | — (proqramda yoxdur) | **AI-assisted, tam kod** |
| 14 | Çat UI komponenti | Vanilla JS, `/ask` endpoint-inə bağlanır | — | **AI-assisted, tam kod** |
| 15 | Eval skripti | Python + YAML, retrieval@k ölçür | RAG + Memory | AI-assisted skelet, məntiq mənim |
| 16 | README + demo skripti | Markdown | — | **Mən** (AI redaktə edir) |

---

## 4. Data modeli

### 4.1 Cədvəllər

**`accounts`** — hesab sahibləri (fake data ilə doldurulur)

| sütun | tip | qeyd |
|---|---|---|
| `id` | `BIGSERIAL PK` | |
| `account_no` | `VARCHAR(32) UNIQUE NOT NULL` | |
| `customer_name` | `VARCHAR(120) NOT NULL` | |
| `home_country` | `CHAR(2) NOT NULL` | ISO-3166 alpha-2 |
| `risk_level` | `VARCHAR(10) NOT NULL DEFAULT 'low'` | low / medium / high |
| `opened_at` | `DATE NOT NULL` | |

**`transactions`** — onurğa cədvəl

| sütun | tip | qeyd |
|---|---|---|
| `id` | `BIGSERIAL PK` | |
| `external_id` | `VARCHAR(64) UNIQUE NOT NULL` | idempotentlik açarı — təkrar import dublikat yaratmır |
| `account_id` | `BIGINT FK → accounts.id` | |
| `occurred_at` | `TIMESTAMPTZ NOT NULL` | |
| `amount` | `NUMERIC(14,2) NOT NULL` | **float yox** |
| `currency` | `CHAR(3) NOT NULL` | |
| `merchant` | `VARCHAR(160)` | |
| `mcc` | `CHAR(4)` | merchant category code |
| `country` | `CHAR(2) NOT NULL` | tranzaksiyanın baş verdiyi ölkə |
| `channel` | `VARCHAR(20) NOT NULL` | card / transfer / atm / online |
| `category` | `VARCHAR(40)` | LLM doldurur, əvvəlcə NULL |
| `category_confidence` | `NUMERIC(3,2)` | 0.00–1.00 |
| `categorized_at` | `TIMESTAMPTZ` | |
| `source` | `VARCHAR(20) NOT NULL` | hansı adapterdən gəldi |
| `raw` | `JSONB` | orijinal cavab, debug üçün |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | |

**`alerts`**

| sütun | tip | qeyd |
|---|---|---|
| `id` | `BIGSERIAL PK` | |
| `transaction_id` | `BIGINT FK → transactions.id` | |
| `rule_codes` | `TEXT[] NOT NULL` | məs. `{NIGHT_HOUR,NEW_COUNTRY}` |
| `score` | `NUMERIC(4,2) NOT NULL` | qaydaların çəkili cəmi |
| `severity` | `VARCHAR(10) NOT NULL` | low / medium / high |
| `status` | `VARCHAR(15) NOT NULL DEFAULT 'open'` | open / explained / closed |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | |
| `closed_at` | `TIMESTAMPTZ` | |

**`documents`** — RAG mənbələrinin metadatası

| sütun | tip | qeyd |
|---|---|---|
| `id` | `BIGSERIAL PK` | |
| `collection` | `VARCHAR(30) NOT NULL` | `regulations` / `internal_procedures` |
| `title` | `VARCHAR(200) NOT NULL` | |
| `source_type` | `VARCHAR(10) NOT NULL` | file / api / web / fake |
| `source_ref` | `TEXT NOT NULL` | fayl yolu və ya URL |
| `version` | `INT NOT NULL DEFAULT 1` | |
| `content_hash` | `CHAR(64) NOT NULL` | SHA-256 — diff məntiqinin özəyi |
| `is_current` | `BOOLEAN NOT NULL DEFAULT true` | köhnə versiya `false` olur, silinmir |
| `ingested_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | |

**`doc_chunks`** — vektorlar burada yaşayır

| sütun | tip | qeyd |
|---|---|---|
| `id` | `BIGSERIAL PK` | |
| `document_id` | `BIGINT FK → documents.id ON DELETE CASCADE` | |
| `collection` | `VARCHAR(30) NOT NULL` | `documents`-dan denormallaşdırılıb — filtrləmə sürətli olsun |
| `chunk_index` | `INT NOT NULL` | |
| `content` | `TEXT NOT NULL` | |
| `token_count` | `INT` | |
| `embedding` | `VECTOR(384)` | pgvector |

**`alert_explanations`**

| sütun | tip | qeyd |
|---|---|---|
| `id` | `BIGSERIAL PK` | |
| `alert_id` | `BIGINT FK → alerts.id` | |
| `explanation` | `TEXT` | |
| `prompt_version` | `VARCHAR(10) NOT NULL` | `v1`, `v2` — keş açarının bir hissəsi |
| `provider` | `VARCHAR(20) NOT NULL` | groq / nvidia / gemini / cerebras — fallback statistikası buradan çıxır |
| `model` | `VARCHAR(60) NOT NULL` | |
| `status` | `VARCHAR(10) NOT NULL` | ok / failed |
| `latency_ms` | `INT` | |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | |

**`alert_sources`** — cross-retrieval-in sübutu

| sütun | tip | qeyd |
|---|---|---|
| `id` | `BIGSERIAL PK` | |
| `explanation_id` | `BIGINT FK → alert_explanations.id ON DELETE CASCADE` | |
| `chunk_id` | `BIGINT FK → doc_chunks.id` | |
| `collection` | `VARCHAR(30) NOT NULL` | |
| `similarity` | `NUMERIC(5,4)` | |
| `rerank_score` | `NUMERIC(5,4)` | |

**`ask_log`** — router-in keyfiyyətini ölçmək üçün

| sütun | tip |
|---|---|
| `id` | `BIGSERIAL PK` |
| `question` | `TEXT NOT NULL` |
| `route` | `VARCHAR(15) NOT NULL` (SQL_QUERY / DOC_QUERY / FALLBACK) |
| `generated_sql` | `TEXT` |
| `cache_hit` | `BOOLEAN NOT NULL DEFAULT false` |
| `latency_ms` | `INT` |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` |

### 4.2 Əlaqələr

```
accounts 1 ──< transactions 1 ──< alerts 1 ──< alert_explanations 1 ──< alert_sources
                                                                            │
documents 1 ──< doc_chunks 1 ───────────────────────────────────────────────┘
```

### 4.3 CREATE TABLE nümunəsi (yalnız biri tam — qalanını sən yazırsan)

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE transactions (
    id                  BIGSERIAL PRIMARY KEY,
    external_id         VARCHAR(64)  NOT NULL UNIQUE,
    account_id          BIGINT       NOT NULL REFERENCES accounts(id),
    occurred_at         TIMESTAMPTZ  NOT NULL,
    amount              NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    currency            CHAR(3)      NOT NULL,
    merchant            VARCHAR(160),
    mcc                 CHAR(4),
    country             CHAR(2)      NOT NULL,
    channel             VARCHAR(20)  NOT NULL,
    category            VARCHAR(40),
    category_confidence NUMERIC(3,2),
    categorized_at      TIMESTAMPTZ,
    source              VARCHAR(20)  NOT NULL,
    raw                 JSONB,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX ix_tx_account_time ON transactions (account_id, occurred_at DESC);
CREATE INDEX ix_tx_country_time ON transactions (country, occurred_at DESC);
CREATE INDEX ix_tx_uncategorized ON transactions (id) WHERE category IS NULL;
```

Qalan cədvəllər üçün `# TODO`:

```sql
-- TODO: accounts
-- TODO: alerts        (ipucu: rule_codes üçün TEXT[], GIN indeks lazım olacaq)
-- TODO: documents     (ipucu: UNIQUE (collection, title, version))
-- TODO: doc_chunks    (ipucu: embedding sütunu doldurulandan SONRA indeks qur:
--                      CREATE INDEX ... USING hnsw (embedding vector_cosine_ops))
-- TODO: alert_explanations
-- TODO: alert_sources
-- TODO: ask_log
```

> Yoxlama sualı özün üçün: `ix_tx_uncategorized` niyə *partial* indeksdir? Cavabı Sprint 2-də yoxlayacağıq.

---

## 5. API müqaviləsi

| Metod | Yol | Request modeli | Response modeli | Nə edir |
|---|---|---|---|---|
| `GET` | `/health` | — | `HealthOut` | DB + Redis + 4 LLM provayderinin əlçatanlığı |
| `POST` | `/transactions/import` | `ImportIn` | `ImportOut` | Adapteri işə salır, tranzaksiyaları yazır, qaydaları qaçırır, alert yaradır |
| `GET` | `/transactions` | query params | `Page[TransactionOut]` | Filtr: tarix, ölkə, kanal, kateqoriya |
| `GET` | `/alerts` | query params | `Page[AlertOut]` | Filtr: status, severity, tarix |
| `GET` | `/alerts/{alert_id}` | — | `AlertDetailOut` | Alert + tranzaksiya + mövcud əsaslandırma |
| `POST` | `/alerts/{alert_id}/explain` | — | `ExplanationOut` | Cross-retrieval + LLM → əsaslandırma (keşlənir) |
| `POST` | `/documents/ingest` | `IngestIn` | `IngestOut` | Sənədi oxu → hash → yeni/dəyişib/eyni → chunk → embed |
| `GET` | `/documents` | query params | `list[DocumentOut]` | Versiya tarixçəsi |
| `POST` | `/ask` | `AskIn` | `AskOut` | Router: SQL_QUERY / DOC_QUERY / FALLBACK |
| `GET` | `/stats/summary` | `from`, `to` | `SummaryOut` | Dashboard aqreqasiyası — **ağır sorğu, Redis-də keşlənir** |

### Pydantic modelləri — sahə spesifikasiyası

`schemas/` qovluğunda yazılacaq. Sahələri verirəm, kodu sən yazırsan.

```
HealthOut       db: str
                redis: str
                llm: dict[str, str]       # {"groq":"ok","nvidia":"ok",...}

ImportIn        source: Literal["fake","file","api","web"]
                limit: int = 100          (ge=1, le=1000)
                since: datetime | None

ImportOut       imported: int
                skipped_duplicates: int
                categorized: int
                alerts_created: int
                elapsed_ms: int

TransactionOut  id, external_id, account_no, occurred_at, amount: Decimal,
                currency, merchant, country, channel, category, category_confidence

AlertOut        id, transaction_id, rule_codes: list[str], score: Decimal,
                severity: Literal["low","medium","high"], status, created_at

AlertDetailOut  alert: AlertOut
                transaction: TransactionOut
                explanation: ExplanationOut | None

ExplanationOut  alert_id, explanation: str, prompt_version, provider, model,
                sources: list[SourceOut], cached: bool, latency_ms

SourceOut       collection: Literal["regulations","internal_procedures"]
                document_title, chunk_index, snippet: str, rerank_score

IngestIn        collection: Literal["regulations","internal_procedures"]
                file_path: str
                title: str | None

IngestOut       document_id, status: Literal["new","new_version","unchanged"]
                chunks_created: int
                diff_summary: str | None

AskIn           question: str (min_length=3, max_length=500)
AskOut          route, answer: str, sql: str | None,
                sources: list[SourceOut], cached: bool, latency_ms

SummaryOut      total_transactions, total_amount: Decimal,
                alerts_by_severity: dict[str,int],
                top_countries: list[CountryStat],
                daily_volume: list[DailyPoint],
                cached: bool, latency_ms
```

**Diqqət nöqtəsi:** `TransactionOut` və SQLAlchemy `Transaction` modeli eyni adı daşımasın — ad toqquşması. `schemas/` içində `...Out` / `...In` şəkilçisi bunu həll edir.

**Status kodları:**
- `422` — Pydantic avtomatik (səhv format)
- `404` — `session.get()` `None` qaytardıqda **əl ilə** `raise HTTPException(404)`
- `409` — təkrar `external_id` (adapter idempotentliyi)
- `503` — Groq və ya embedding modeli əlçatmazdır (n8n retry bunu tutur)

---

## 6. RAG pipeline

### 6.1 Sənədlər

| Kolleksiya | Məzmun | Mənbə | Təxmini həcm |
|---|---|---|---|
| `regulations` | Tənzimləyici qaydalar (AML/KYC tipli, PDF) | `data/regulations/` | 5–8 sənəd |
| `internal_procedures` | Bankın daxili prosedurları (Markdown/PDF) | `data/internal_procedures/` | 5–8 sənəd |

Sənədlər əl ilə qovluğa atılır — canlı scraping yoxdur (Mərhələ B qərarı).

### 6.2 Chunking

- **Strategiya:** əvvəlcə struktur üzrə (başlıq / bənd nömrəsi: `4.2`, `Maddə 7`), sonra ölçü üzrə bölmə.
- **v1 parametrləri:** `chunk_size = 900 simvol`, `overlap = 150 simvol` (~17%).
- Səbəb: tənzimləyici mətnlərdə bir bənd ortalama 400–800 simvoldur; 900 çox vaxt bütöv bəndi saxlayır, overlap isə bənd sərhədində kəsilmiş cümləni xilas edir.
- Hər chunk-ın əvvəlinə **sənəd başlığı + bənd nömrəsi prefiks kimi əlavə olunur**. Bu, kiçik embedding modellərində retrieval keyfiyyətini nəzərəçarpacaq artırır.

### 6.3 Embedding

- **Model:** `intfloat/multilingual-e5-small` — 384 ölçü, CPU-da işləyir, çoxdilli (sənədlərin bir hissəsi Azərbaycan dilində olacaqsa vacibdir).
- **Yer:** FastAPI konteynerində lokal `sentence-transformers` — pullu bulud asılılığı yoxdur.
- **Vacib detal:** e5 ailəsi prefiks tələb edir — sənəd üçün `passage: `, sual üçün `query: `. Bunu unutsan, oxşarlıq balları səssizcə pisləşir.
- **Saxlama:** `doc_chunks.embedding VECTOR(384)`, `hnsw` indeks, `vector_cosine_ops`.

### 6.4 Retrieval — cross-retrieval

```
sual
 ├─→ regulations kolleksiyasından top-5
 └─→ internal_procedures kolleksiyasından top-5
        ↓
   10 namizəd → reranker
        ↓
   hər kolleksiyadan ən yaxşı 2 → 4 chunk konteksti
```

**Kritik qayda:** hər kolleksiyadan ən azı 1 chunk *zorla* saxlanılır, hətta balı aşağı olsa belə. Səbəb: məhsulun vədi «hansı xarici qayda + hansı daxili prosedur» cütlüyüdür. Sadə top-k reranking bəzən hər 4 nəticəni bir kolleksiyadan gətirər və vəd pozular.

**Alert üçün sual necə qurulur:** sual istifadəçidən gəlmir, tranzaksiyadan generasiya olunur —
`"{amount} {currency} tranzaksiya, {country}, {channel}, {occurred_at saatı}, işarələnmiş qaydalar: {rule_codes}"`.

### 6.5 Re-ranking

- **Model:** `cross-encoder/ms-marco-MiniLM-L-6-v2` (lokal, CPU).
- **v1-də açılırmı:** xeyr. Sprint 4-də əvvəlcə re-rank**sız** işlədib eval nəticəsini yazırsan, Sprint 5-də reranker əlavə edib **eyni eval dəsti ilə fərqi ölçürsən**. Bu ölçmə README-də bir cədvəl olacaq — portfolioda bu cədvəl kodun özündən qiymətlidir.

### 6.6 Eval dəsti (razılaşdırılmış şərt #2)

`eval/questions.yaml` — 10 sual, hər biri üçün gözlənilən mənbə cütlüyü:

```yaml
- id: 1
  question: "Gecə saatında 15 000 AZN köçürmə hansı qaydanı pozur?"
  expect_regulation: "AML-Qaydalar-2024 § 4.2"
  expect_procedure: "Monitorinq-Proseduru § 3.1"
```

Ölçülən metriklər: `recall@4` (gözlənilən mənbə 4 chunk içindədirmi), `both_collections_hit` (hər iki kolleksiyadan nəticə gəldimi), orta latency.

---

## 7. Redis cache strategiyası

| Nə keşlənir | Açar formatı | TTL | Niyə |
|---|---|---|---|
| Dashboard aqreqasiyası | `fp:stats:summary:{from}:{to}` | 300 s | Ağır `GROUP BY` — **əsas nümayiş nöqtəsi** |
| Alert əsaslandırması | `fp:alert:{alert_id}:expl:{prompt_version}` | 24 s· | LLM + retrieval = ~2–4 s, təkrar hesablamağın mənası yoxdur |
| `/ask` cavabı | `fp:ask:{sha256(normalized_question)[:16]}` | 600 s | Eyni sual demo zamanı təkrarlanır |
| Sual embedding-i | `fp:emb:{sha256(text)[:16]}` | 3600 s | Embedding hesablanması CPU-da ~80 ms |

**Normalizasiya:** `/ask` açarı üçün sual `.strip().lower()` + ardıcıl boşluqların sıxılması ilə normallaşdırılır, əks halda keş demək olar heç vaxt vurmur.

**İnvalidasiya:**
- Yeni import bitdikdə → `fp:stats:*` silinir (`SCAN` + `DEL`, `KEYS` yox).
- Sənədin yeni versiyası düşdükdə → həmin kolleksiyaya istinad edən alert-lərin `fp:alert:*` açarları silinir.
- Prompt versiyası dəyişdikdə → heç nə silinmir, açar özü dəyişir (`v1` → `v2`), köhnə açarlar TTL ilə ölür. Bu, «versiya açarın içindədir» nümunəsidir.

**Ölçmə:** `/stats/summary` cavabında `cached: bool` və `latency_ms` qaytarılır. README-də iki sətir: soyuq çağırış vs isti çağırış. Son məhsul meyarlarından biri məhz budur.

---

## 8. n8n workflow-ları

### WF-1 · `ingest_documents`
```
Local File Trigger (data/regulations/, data/internal_procedures/)
  → Function: fayl yolundan collection müəyyən et
  → HTTP Request: POST http://api:8000/documents/ingest
  → IF status == "new_version"
      ├─ true  → Telegram/log: diff xülasəsi
      └─ false → NoOp
```
- `retryOnFail: true`, `maxTries: 3`, `waitBetweenTries: 5000`
- HTTP node-da `onError: continueErrorOutput` → error branch log node-una gedir

### WF-2 · `transaction_feed`
```
Schedule Trigger (hər 10 dəqiqə)
  → HTTP Request: POST /transactions/import {"source":"fake","limit":50}
  → IF alerts_created > 0
      └─ true → Telegram bildirişi: "{n} yeni alert"
```
- `retryOnFail: true`, `maxTries: 2`
- **Vacib:** `4xx` xətalarda retry mənasızdır (sənin sorğun səhvdir, təkrar da səhv olacaq). Retry yalnız `5xx`/timeout üçün — bunu HTTP node-un ayarında yox, IF ilə status koduna baxaraq idarə edirsən.

### WF-3 · `alert_enrichment`
```
Webhook (FastAPI alert yaradanda çağırır)
  → Split In Batches (batch size 1)
  → HTTP Request: POST /alerts/{{$json.alert_id}}/explain
  → Postgres: alerts.status = 'explained'
```
- Error branch: `alert_explanations`-a `status='failed'` yazır ki, sonradan yenidən cəhd edilə bilsin. Alert itmir.

### WF-4 · `error_handler`
```
Error Trigger → Format mesajı → Telegram
```
- Qeyd: Error Trigger yalnız **production** icralarında və tutulmamış xətalarda işə düşür, manual run-da yox.

**Docker qeydi:** n8n konteynerindən FastAPI-yə `localhost` yox, servis adı ilə müraciət olunur: `http://api:8000`.

---

## 9. LLM provayder zənciri

Bütün LLM çağırışları tək qapıdan — `app/services/llm.py` — keçir. Router, categorizer və explainer birbaşa heç bir SDK çağırmır.

### 9.1 Sıra

| # | Provayder | Rol | Qeyd |
|---|---|---|---|
| 1 | **Groq** | primary | `llama-3.3-70b-versatile`, ən sürətlisi |
| 2 | NVIDIA | fallback | Nemotron ailəsi |
| 3 | Gemini | fallback | |
| 4 | Cerebras | dərin ehtiyat | yalnız üçü də sınanda |

Açarlar `.env`-dən: `GROQ_API_KEY`, `NVIDIA_API_KEY`, `GEMINI_API_KEY`, `CEREBRAS_API_KEY`.

### 9.2 Keçid qaydaları

| Vəziyyət | Nə olur |
|---|---|
| `401` / `403` (açar səhv və ya yoxdur) | Bu provayderi **atla**, təkrar cəhd etmə — təkrar da eyni olacaq |
| `400` (sorğu səhvdir) | Növbətiyə keç, amma logda **xəbərdarlıq** yaz — bu sənin promptunun problemidir |
| `429` (rate limit) | Növbəti provayderə keç |
| `5xx` / timeout | Növbəti provayderə keç |
| Cavab gəldi, amma JSON parse olunmadı | Həmin provayderi **uğursuz** say, növbətiyə keç |
| Dördü də sınadı | `LLMUnavailable` qaldır → endpoint `503` qaytarır → n8n retry-i bunu tutur |

**Kritik nüans — JSON.** Categorizer və router ciddi JSON tələb edir, amma provayderlər JSON rejimini eyni dəstəkləmir. Ona görə parse mərhələsi provayderdən **asılı olmamalıdır**: cavabdan ```` ``` ```` bloklarını təmizlə → `json.loads` → alınmasa həmin provayder uğursuz sayılır. Tək bir provayderin `response_format` parametrinə bel bağlama.

### 9.3 Skelet

```python
# app/services/llm.py

PROVIDERS = [
    ("groq",     "llama-3.3-70b-versatile"),
    ("nvidia",   "..."),
    ("gemini",   "..."),
    ("cerebras", "..."),
]


class LLMUnavailable(Exception):
    ...


def chat(messages: list[dict], json_mode: bool = False) -> LLMResult:
    """Sıra ilə provayderləri sınayır, ilk uğurlu cavabı qaytarır.
    LLMResult: text, provider, model, latency_ms
    """
    # TODO: PROVIDERS üzrə dövr
    # TODO: hər provayder üçün try/except — 9.2 cədvəlindəki qaydalar
    # TODO: json_mode=True olduqda _safe_json_parse() çağır, alınmasa növbətiyə keç
    # TODO: hamısı sınarsa LLMUnavailable qaldır
    # TODO: uğurlu nəticədə hansı provayderin işlədiyini LLMResult-a yaz


def _safe_json_parse(text: str) -> dict:
    # TODO: ``` bloklarını təmizlə, sonra json.loads
    ...
```

### 9.4 Nə vaxt qurulur

Sprint 1-də **yalnız yoxlama**: dörd açar oxunurmu, dördünə də bir sətirlik çağırış gedirmi (`/health` üçün).
Tam zəncir məntiqi Sprint 3-də, categorizer yazılanda qurulur. Əvvəlcə işlət, sonra gözəlləşdir.

---

## 10. Prompt dizaynı

Promptlar `app/prompts/` qovluğunda **fayl kimi** saxlanılır, koda hardcode edilmir. Səbəb: versiyalaşdırma və keş açarı.

### 10.1 `categorizer_v1.txt`

```
Sən bank tranzaksiyalarını kateqoriyalara ayıran təsnifatçısan.
Yalnız bu siyahıdan seç: groceries, transport, utilities, transfer,
cash_withdrawal, entertainment, travel, healthcare, other.

Yalnız JSON qaytar, başqa heç nə yazma:
{"category": "<siyahıdan biri>", "confidence": <0.0-1.0>}

Əmin deyilsənsə "other" seç və confidence 0.5-dən aşağı ver.
```
Təkmilləşdirmə yolu: v2-də 5 few-shot nümunə (xüsusilə çətin MCC-lər), v3-də toplu rejim (10 tranzaksiya bir çağırışda → çağırış sayı 10 dəfə azalır).

### 10.2 `router_v1.txt`

```
İstifadəçi sualını təsnif et.

SQL_QUERY  — cavab rəqəm, say, cəm, siyahı və ya tarix aralığı tələb edirsə
DOC_QUERY  — cavab qayda, prosedur, tələb və ya "niyə/hansı qayda" tələb edirsə
UNKNOWN    — heç birinə uyğun deyilsə

Yalnız JSON: {"route": "...", "reason": "<10 sözdən qısa>"}
```

**Fallback məntiqi (Mərhələ B-də əsas risk kimi qeyd olunub):**
1. LLM cavabı JSON kimi parse olunmursa → `UNKNOWN`
2. `route == SQL_QUERY`, amma generasiya olunan SQL `SELECT`-lə başlamırsa və ya `;` ilə çox ifadə saxlayırsa → **icra etmə**, `DOC_QUERY`-yə keç
3. SQL icra olunur, amma 0 sətir qaytarırsa → cavaba «bu şərtlərlə nəticə tapılmadı» + istifadə olunan şərtlər əlavə olunur (boş cavab yox)
4. `UNKNOWN` → RAG işə düşür, cavabın əvvəlində «sualı dəqiq başa düşmədim, sənədlərdən belə tapdım:» yazılır

**Təhlükəsizlik:** SQL yalnız oxu hüququ olan ayrıca DB istifadəçisi ilə icra olunur. LLM-in yazdığı SQL heç vaxt `api` istifadəçisi ilə qaçmır.

### 10.3 `explainer_v1.txt`

```
Sən bank monitorinq analitikinə kömək edirsən.
Aşağıda bir tranzaksiya, işarələnmiş qaydalar və iki mənbədən çıxarışlar var.

Yaz:
1. Bir cümlə — bu tranzaksiya niyə şübhəlidir
2. Hansı tənzimləyici qaydanı pozur — [R1], [R2] kimi istinadla
3. Hansı daxili prosedur tətbiq olunmalıdır — [P1], [P2] kimi istinadla
4. Növbəti addım — bir cümlə

Qaydalar:
- Yalnız verilmiş çıxarışlara əsaslan. Çıxarışda yoxdursa "mənbələrdə tapılmadı" yaz.
- Rəqəm uydurma. Məbləğ və tarixi tranzaksiya datasından götür.
- 150 sözdən uzun yazma.
```
Təkmilləşdirmə yolu: v2-də 1 tam nümunə cavab (few-shot), v3-də hallüsinasiya yoxlaması — cavabdakı hər `[R#]` istinadının həqiqətən kontekstdə olduğunu kod səviyyəsində yoxla, olmasa cavabı `status='failed'` işarələ.

---

## 11. Qovluq strukturu

```
finpulse/
├─ docker-compose.yml
├─ Dockerfile                     # api servisi
├─ .env.example
├─ requirements.txt
├─ README.md
├─ ARCHITECTURE.md                # bu sənəd
├─ PROGRESS.md                    # şərt #4
│
├─ data/
│  ├─ regulations/                # PDF-lər əl ilə bura atılır
│  ├─ internal_procedures/
│  └─ fake/                       # generasiya olunmuş tranzaksiya JSON-ları
│
├─ app/
│  ├─ main.py                     # FastAPI app, router-ların qoşulması
│  ├─ config.py                   # pydantic-settings, .env oxunuşu
│  ├─ db.py                       # engine, SessionLocal, get_db dependency
│  │
│  ├─ models/                     # SQLAlchemy
│  │  ├─ __init__.py
│  │  ├─ account.py
│  │  ├─ transaction.py
│  │  ├─ alert.py
│  │  └─ document.py
│  │
│  ├─ schemas/                    # Pydantic
│  │  ├─ transaction.py
│  │  ├─ alert.py
│  │  ├─ document.py
│  │  └─ ask.py
│  │
│  ├─ routers/
│  │  ├─ transactions.py
│  │  ├─ alerts.py
│  │  ├─ documents.py
│  │  ├─ ask.py
│  │  └─ stats.py
│  │
│  ├─ services/
│  │  ├─ anomaly.py               # qaydalar + score
│  │  ├─ categorizer.py           # LLM təsnifatı
│  │  ├─ explainer.py             # cross-retrieval + LLM
│  │  ├─ router_service.py        # SQL_QUERY / DOC_QUERY
│  │  ├─ sql_guard.py             # LLM SQL-inin yoxlanışı
│  │  ├─ cache.py                 # Redis wrapper + dekorator
│  │  └─ llm.py                   # 4 provayderli fallback zənciri
│  │
│  ├─ rag/
│  │  ├─ chunker.py
│  │  ├─ embedder.py
│  │  ├─ store.py                 # pgvector yazma/oxuma
│  │  ├─ retriever.py             # cross-retrieval
│  │  └─ reranker.py
│  │
│  ├─ sources/
│  │  ├─ base.py                  # BaseSource ABC, Document dataclass
│  │  ├─ fake_source.py           # ✅ Sprint 2
│  │  ├─ file_source.py           # ✅ Sprint 2 — pdf / txt / md, uzantiya gore
│  │  ├─ api_source.py            # skelet → NotImplementedError
│  │  └─ web_source.py            # skelet → NotImplementedError
│  │
│  └─ prompts/
│     ├─ categorizer_v1.txt
│     ├─ router_v1.txt
│     └─ explainer_v1.txt
│
├─ migrations/                    # Alembic
│  └─ versions/
│
├─ n8n/
│  └─ workflows/
│     ├─ ingest_documents.json
│     ├─ transaction_feed.json
│     ├─ alert_enrichment.json
│     └─ error_handler.json
│
├─ frontend/                      # AI-assisted
│  ├─ index.html
│  ├─ app.js
│  └─ style.css
│
├─ eval/
│  ├─ questions.yaml
│  └─ run_eval.py
│
└─ tests/
   ├─ test_anomaly.py
   └─ test_chunker.py
```

---

## 12. Vaxt büdcəsinə təsir

Arxitektura Mərhələ B-dəki ~49 saatlıq büdcəyə uyğundur. Üç dəyişiklik var:

| Dəyişiklik | Təsir |
|---|---|
| Qdrant əvəzinə pgvector | **−1 saat** (ayrıca servis, ayrıca client yoxdur) |
| `sql_guard.py` + router fallback məntiqi | **+1 saat** (router blokuna əlavə) |
| 4 provayderli LLM zənciri (`llm.py`) | **+1 saat** |
| **Nəticə** | ~50 saat (bufer 10–20 saat qalır) |

---

## 13. Bu sənəd nə vaxt yenilənir

Hər sprintin sonunda — dəyişən qərar olubsa, burada düzəldilir və `PROGRESS.md`-də bir sətir qeyd olunur. Portfolioda «arxitektura sənədi var, amma koda uyğun deyil» ən çox rast gəlinən zəiflikdir.
