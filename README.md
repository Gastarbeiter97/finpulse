# FinPulse+

**Transaction monitoring with cited, auditable explanations.**

A bank compliance analyst doesn't struggle to *find* suspicious transactions — the rules are known. The bottleneck is **documentation**: for every flagged transaction, the analyst must open a 200-page rulebook, locate the relevant clause, cross-reference the internal procedure, and write it up. Fifteen minutes per case. Fifty cases a day.

FinPulse+ writes that documentation — and shows exactly which document it came from.

---

## What it does

```
Transaction stream  →  Deterministic rules  →  Alert
                                                 │
                                                 ▼
                          Cross-retrieval over two document collections
                          (external regulations + internal procedures)
                                                 │
                                                 ▼
                          LLM explanation with [R1] [P1] citations
                          + sources persisted for audit
```

Plus a natural-language query interface that routes between SQL and RAG automatically.

---

## Key design decision: the LLM does *not* detect anomalies

| Component | LLM? | Why |
|---|---|---|
| Anomaly detection | **No** | The same transaction must produce the same verdict every time. A regulator asking "why" cannot be answered with "the model said so." Rules are explicit and weighted. |
| Transaction categorization | Yes | Mapping "Bravo Market" → `groceries` can't be expressed as rules — there are thousands of merchants. |
| Explanation writing | Yes | Locating the relevant clause and phrasing it in plain language is exactly what an LLM is for. |
| Question routing | Yes | "How many alerts?" → SQL. "Which rule does this violate?" → documents. |

---

## Measured results

Not claims — numbers from the running system.

### Redis cache on the dashboard aggregate

| Call | `cached` | `latency_ms` |
|---|---|---|
| Cold (3 SQL aggregations) | `false` | **194** |
| Warm (Redis) | `true` | **<1** |

Invalidated explicitly on import — TTL alone would leave the dashboard 5 minutes stale.

### Document ingestion (SHA-256 change detection)

| Case | `elapsed_ms` |
|---|---|
| First ingest (embedding model cold) | 10 072 |
| Second collection (model cached) | 141 |
| Unchanged file (hash match, no embedding) | **25** |

### Query router

| Question | Route | Latency |
|---|---|---|
| "Neçə alert var?" | `SQL_QUERY` | 1 765 ms |
| "Gecə saatında böyük məbləğli köçürmə hansı qaydanı pozur?" | `DOC_QUERY` | 11 000 ms |
| "Hava necədir?" | `FALLBACK` | 566 ms |

The fallback answer says "not found in sources" rather than inventing one.

### LLM provider chain

Groq is primary; the chain falls through on `401`, `429`, `5xx`, or unparseable JSON.

| Provider | Latency (same prompt) |
|---|---|
| Groq · llama-3.3-70b-versatile | **1 192 ms** |
| NVIDIA · llama-3.3-70b-instruct | 20 310 ms |

Verified by deliberately corrupting the Groq key — the system logged the failure and continued.

### Retrieval evaluation (10 questions, `eval/questions.yaml`)

```
recall regulations : 10/10
recall procedures  : 10/10
both collections   : 10/10
```

`both collections` is the meaningful metric — see below.

### Categorization prompt v1 → v2

Adding MCC code guidance and two missing categories:

| Merchant | v1 | v2 |
|---|---|---|
| Wolt | groceries 7, entertainment 2, other 1 | **dining 11** |
| Kontakt Home | utilities 9, transfer 2, other 2 | **electronics 9** |
| ATM Withdrawal | cash_withdrawal 11, transfer 2 | **cash_withdrawal 12** |

The problem wasn't the prompt wording — the category list didn't cover the merchant set.

---

## Why cross-retrieval, not top-k

The product promises **two** things per alert: which external regulation is violated, and which internal procedure applies.

Real similarity scores from one alert:

```
regulations:          0.8540, 0.8355
internal_procedures:  0.8318, 0.8083
```

The spread is 0.02–0.03. A plain top-4 selection across all chunks could easily return four regulation chunks and zero procedures — and the second half of the answer would silently disappear. No error, just an incomplete response.

So each collection is searched **separately**, and the best 2 from each are kept. When a product makes a structural promise, the algorithm has to enforce it.

---

## Stack

| Layer | Technology |
|---|---|
| API | FastAPI + Pydantic v2 |
| Database | PostgreSQL 16 + pgvector (HNSW, cosine) |
| ORM / migrations | SQLAlchemy 2.x + Alembic |
| Cache | Redis |
| Embeddings | `intfloat/multilingual-e5-small` (384d, CPU, local) |
| LLM | Groq → NVIDIA → Gemini → Cerebras (OpenAI-compatible) |
| Automation | n8n (schedule triggers, retry, error workflow) |
| Frontend | Vanilla HTML/CSS/JS, served by FastAPI |

Everything runs locally in Docker. No paid cloud dependency.

---

## Running it

```bash
git clone https://github.com/Gastarbeiter97/finpulse.git
cd finpulse
cp .env.example .env        # add at least GROQ_API_KEY
docker compose up -d --build
docker compose exec api alembic upgrade head
```

Then:

| URL | What |
|---|---|
| http://localhost:8000 | Dashboard |
| http://localhost:8000/docs | OpenAPI / Swagger |
| http://localhost:5679 | n8n |

Seed some data:

```bash
curl -X POST localhost:8000/transactions/import \
     -H 'Content-Type: application/json' \
     -d '{"source":"fake","limit":100}'

curl -X POST localhost:8000/documents/ingest \
     -H 'Content-Type: application/json' \
     -d '{"collection":"regulations"}'

curl -X POST localhost:8000/documents/ingest \
     -H 'Content-Type: application/json' \
     -d '{"collection":"internal_procedures"}'

curl -X POST localhost:8000/transactions/categorize
```

Run the retrieval evaluation:

```bash
docker compose exec api python -m eval.run_eval
```

---

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | DB, Redis, and 4 LLM provider keys |
| `POST` | `/transactions/import` | Pull from a source adapter, run rules, create alerts |
| `GET` | `/transactions` | Filter by country, limit |
| `POST` | `/transactions/categorize` | LLM categorization, batched 10 per call |
| `GET` | `/alerts` | Filter by severity and status, sorted by score |
| `GET` | `/alerts/{id}` | Alert + its transaction |
| `POST` | `/alerts/{id}/explain` | Cross-retrieval + LLM explanation with sources |
| `POST` | `/documents/ingest` | Read a collection directory, chunk, embed, version |
| `GET` | `/stats/summary` | Dashboard aggregate (Redis-cached) |
| `POST` | `/ask` | Natural-language query, routed to SQL or RAG |

---

## Anomaly rules

| Code | Condition | Weight |
|---|---|---|
| `NIGHT_HOUR` | 00:00–04:59 | 2.0 |
| `HIGH_AMOUNT` | > 5× the account's 90-day average **and** > 1000 AZN | 3.0 |
| `NEW_COUNTRY` | Account has no activity in that country for 180 days | 2.5 |
| `ROUND_AMOUNT` | Divisible by 1000 **and** > 5000 AZN | 1.5 |

`score` = sum of triggered weights · `severity`: ≥5.0 high, ≥3.0 medium, else low.

Weights differ because a night-hour transaction alone isn't suspicious — people shop at night. An unusually large amount is a stronger signal. The combination is strongest.

`HIGH_AMOUNT` is **relative to the account's own history**, not a fixed threshold. A fixed 3000 AZN limit would flag a wealthy customer daily while missing a 500 AZN anomaly on a small account.

Rules whose input data is missing (new account with no history) **disable themselves** rather than firing on everything.

---

## SQL safety

The router lets an LLM write SQL. Four checks before execution:

1. Must start with `SELECT`
2. No `insert|update|delete|drop|alter|create|truncate|grant|revoke|copy` anywhere (word-boundary matched, so `deleted_at` is fine)
3. No second statement after stripping the trailing semicolon
4. `LIMIT` injected if absent

Markdown fences are stripped first — LLMs wrap SQL in ```` ```sql ```` regardless of prompt instructions.

**Known limitation:** queries currently run as the application DB user, which has write privileges. Production would use a separate read-only role.

---

## Notable engineering problems solved

### Fake data was making a rule meaningless

`NEW_COUNTRY` fired on 73 of 100 transactions. Two separate causes, same symptom:

1. **Code:** `db.flush()` ran *before* the account profile was built, so the profile saw the transaction currently being processed. Reordering fixed part of it — 73 → 41.
2. **Data:** the generator picked countries uniformly at random. Real customers are geographically consistent. Assigning each account a stable "home country" (85% of its transactions) brought it to **10**.

An anomaly detector is only as meaningful as the distribution it runs against.

### The router looked broken but wasn't

"Neçə alert var?" kept returning `DOC_QUERY`. Improving the router prompt changed nothing. Two log lines revealed the actual sequence:

```
[router] 'Neçə alert var?' → {'route': 'SQL_QUERY', ...}
[sql] generated: '```sql\nSELECT COUNT(*) FROM alerts;\n```'
[sql] failed: UnsafeSQL: Only SELECT is allowed
```

The classifier was correct. The SQL guard was rejecting valid SQL because of markdown fences, and `except: return None` swallowed the reason. The fallback design worked — the system degraded to RAG instead of crashing — but it also hid the cause.

Error-path logging stays in the code; success-path logging was removed.

### Embedding quality depends on actual Azerbaijani characters

```
"gece saatinda supheli emeliyyat"   → 0.8253 / 0.7960   (spread 0.029)
"gecə saatında şübhəli əməliyyat"   → 0.8040 / 0.7585   (spread 0.046)
```

Latin transliteration is an unknown token sequence to a multilingual model. All documents, questions, and the eval set use proper diacritics.

Also worth noting: `e5-small` compresses all scores into 0.75–0.85. **Absolute similarity is not meaningful; ranking is.** No similarity threshold is applied anywhere — thresholds on this model either pass everything or nothing.

---

## Project layout

```
finpulse/
├─ app/
│  ├─ models/          SQLAlchemy — accounts, transactions, alerts, documents, chunks, explanations
│  ├─ schemas/         Pydantic request/response
│  ├─ routers/         transactions, alerts, documents, stats, ask
│  ├─ services/        anomaly, categorizer, explainer, router_service, sql_guard, llm, cache, ingest
│  ├─ rag/             chunker, embedder, retriever
│  ├─ sources/         BaseSource ABC + FileSource, FakeDataSource (+ Api/Web skeletons)
│  └─ prompts/         versioned prompt files (v1, v2)
├─ migrations/         Alembic
├─ data/               regulations/, internal_procedures/
├─ eval/               questions.yaml, run_eval.py
├─ n8n/workflows/      exported workflow JSON
├─ frontend/           dashboard (single file)
└─ docker-compose.yml
```

---

## Deliberately out of scope

- **Live web scraping of regulator sites.** HTML changes, sites block — the risk sits outside my control. Documents are dropped into a folder instead; the pipeline (parse → chunk → embed → diff) is identical. `WebSource` remains as one of four adapters, but the project's entry point doesn't depend on it.
- **Re-ranking.** The eval harness exists specifically so a cross-encoder can be added and measured against the same 10 questions.
- **Cloud deployment.** The container is ~3 GB because of `torch`. Free tiers don't fit it, and paid hosting wasn't part of the brief. `docker compose up` is the intended entry point.
