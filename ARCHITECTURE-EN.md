# Architecture

FinPulse+ — transaction monitoring with cited, auditable explanations.
This document describes the system **as built**, not as originally planned.

---

## 1. System overview

```
                        BROWSER
                    ┌─────────────┐
                    │  dashboard  │  served by FastAPI as static files
                    └──────┬──────┘
                           │ REST (same origin)
═══════════════════════════╪═══════════════════════  host ports
                           │
┌──────────────────────────┼──────────────────────────────────┐
│   DOCKER NETWORK  finpulse_default                          │
│                          ▼                                  │
│   ┌────────┐      ┌─────────────┐      ┌────────┐           │
│   │  n8n   │─────▶│     api     │◀────▶│ redis  │           │
│   │ :5678  │ HTTP │   :8000     │      │ :6379  │           │
│   └────────┘      └──────┬──────┘      └────────┘           │
│                          │                                  │
│                          ▼                                  │
│                   ┌─────────────┐                           │
│                   │ postgres 16 │  transactions, alerts,     │
│                   │  + pgvector │  documents, doc_chunks,    │
│                   │    :5432    │  explanations, sources     │
│                   └─────────────┘                           │
│                                                             │
│   api also calls out to:                                    │
│     · sentence-transformers (in-process, CPU)               │
│     · Groq → NVIDIA → Gemini → Cerebras (HTTPS)             │
└─────────────────────────────────────────────────────────────┘
```

**All traffic goes through FastAPI.** n8n never touches the database directly — it only issues HTTP calls. Business logic stays in one place; n8n answers only *when* and *with how many retries*.

### Port mapping

| Service | Container | Host | Used by |
|---|---|---|---|
| postgres | `db:5432` | `localhost:5433` | api → container name · DataGrip → host port |
| redis | `redis:6379` | `localhost:6380` | api → container name |
| n8n | `n8n:5678` | `localhost:5679` | browser → host port |
| api | `api:8000` | `localhost:8000` | browser + n8n |

Container names resolve only inside the Compose network. Host ports were shifted (5433, 6380, 5679) because a local Postgres and a separate n8n stack already occupy the defaults.

---

## 2. Core architectural decisions

### 2.1 The LLM does not detect anomalies

Anomaly detection is **deterministic** — SQL aggregates plus Python predicates. The LLM is used in exactly three places: transaction categorization, explanation writing, and question routing.

**Rationale.** The same transaction must produce the same verdict on every run. A compliance officer asking "why was this flagged" cannot be answered with "the model decided." Rules are explicit, weighted, and stored on the alert row (`rule_codes`, `score`).

**Trade-off.** Rules only catch patterns someone thought of in advance. A learned detector might find novel patterns — but would be unauditable.

### 2.2 pgvector instead of a dedicated vector database

Vectors live in the same PostgreSQL instance as transactions (`pgvector/pgvector:pg16`).

**Rationale.** One fewer container, one fewer client library, one fewer backup path. `alert_sources` can `JOIN` directly against `doc_chunks` — provenance queries are ordinary SQL.

**Trade-off.** Dedicated engines (Qdrant, Weaviate) offer richer metadata filtering and better performance at scale. At a few thousand chunks the difference is not measurable.

### 2.3 Four-provider LLM chain

Groq is primary; the chain falls through to NVIDIA, Gemini, Cerebras.

**Rationale.** Rate limits arrive at inconvenient times. A single-provider dependency turns a transient 429 into a broken demo.

**Trade-off.** Answers vary slightly between models. Mitigated by persisting `provider` and `model` on every explanation, so any output can be traced back.

All four expose OpenAI-compatible endpoints, so one client library covers them — only `base_url` and `api_key` change.

### 2.4 Cross-retrieval instead of global top-k

Each collection is searched separately; the best 2 from each are kept.

**Rationale.** The product promises two things per alert — which external regulation, which internal procedure. Observed similarity spreads are 0.02–0.03, so a global top-4 could return four regulation chunks and zero procedures. The answer would be silently incomplete: no error, just a missing half.

**Principle.** When a product makes a structural promise, the algorithm must enforce it rather than hope the ranking cooperates.

---

## 3. Data model

```
accounts ──< transactions ──< alerts ──< alert_explanations ──< alert_sources
                                                                      │
documents ──< doc_chunks ─────────────────────────────────────────────┘
```

### transactions

| Column | Type | Note |
|---|---|---|
| `external_id` | `VARCHAR(64) UNIQUE` | idempotency key — re-import creates no duplicates |
| `amount` | `NUMERIC(14,2)` | never float |
| `occurred_at` | `TIMESTAMPTZ` | |
| `country`, `channel`, `currency` | `CHAR/VARCHAR` | |
| `merchant`, `mcc` | nullable | ATM withdrawals have no MCC |
| `category`, `category_confidence`, `categorized_at` | nullable | filled by the LLM pass, not at insert |
| `raw` | `JSONB` | original payload, debugging |

### alerts

`rule_codes TEXT[]` · `score NUMERIC(4,2)` · `severity` · `status` (`open` → `explained`)

### documents / doc_chunks

| Column | Purpose |
|---|---|
| `documents.content_hash` | SHA-256 — re-ingest skips unchanged files entirely |
| `documents.version`, `is_current` | old versions are archived, not deleted |
| `doc_chunks.collection` | denormalized from `documents` so retrieval filters without a join |
| `doc_chunks.embedding` | `VECTOR(384)`, HNSW index with `vector_cosine_ops` |

The HNSW index is created via raw SQL in the migration — Alembic's autogenerate cannot express vector indexes, and will try to **drop** it on every subsequent run. Each generated migration is reviewed and that line removed.

### alert_explanations / alert_sources

Every explanation records `provider`, `model`, `prompt_version`, `latency_ms`. Every chunk that fed it is stored in `alert_sources` with its similarity score.

This is what makes "shows its sources" an auditable property rather than a UI feature.

---

## 4. Request flows

### 4.1 Import

```
POST /transactions/import
  → FakeDataSource.fetch(limit)          → list[RawTransaction]
  → SELECT external_id WHERE IN (...)    → one query, set membership
  → for each transaction:
        get_or_create_account            (flush to obtain id)
        db.add(transaction)
        build_profile(account_id)        ← cached per account in a dict
        db.flush()                       ← obtain transaction id
        evaluate(tx, profile)            → (codes, score, severity)
        if codes: db.add(Alert(...))
  → db.commit()                          ← ONE commit
  → cache_delete_prefix("fp:stats:")
```

Two details that were bugs first:

**Profile is built before `flush()`.** Otherwise the profile sees the transaction currently being processed, and `NEW_COUNTRY` fires on nearly everything.

**One commit, not one per row.** If row 47 fails, nothing is written. A partial import is worse than no import.

### 4.2 Explanation

```
POST /alerts/{id}/explain
  → question generated FROM the transaction (not user input)
  → cross_retrieve():
        regulations         → top-3 → keep 2
        internal_procedures → top-3 → keep 2
  → chunks labelled [R1] [R2] [P1] [P2]
  → llm.chat(system_prompt + transaction facts + labelled excerpts)
  → persist explanation + sources, alert.status = "explained"
```

### 4.3 Ask router

```
POST /ask
  → _classify()  → SQL_QUERY | DOC_QUERY | UNKNOWN
        │
        ├─ SQL_QUERY → LLM writes SQL → sql_guard.validate() → execute
        │                 └─ any failure returns None ──┐
        │                                               │
        └─ DOC_QUERY / UNKNOWN ────────────────────────►│
                                                        ▼
                                              cross_retrieve + LLM
                                     (UNKNOWN prepends a "didn't understand" note)
```

Four independent fallback points: unparseable classifier JSON, guard rejection, SQL execution error, zero rows. None of them surfaces an error to the user.

---

## 5. RAG pipeline

| Stage | Configuration |
|---|---|
| Chunking | Split on markdown headings first, then by size — 900 chars, 150 overlap |
| Prefix | Each chunk is prefixed with the document title |
| Embedding | `intfloat/multilingual-e5-small`, 384d, CPU, `@lru_cache` singleton |
| Required prefixes | `passage: ` for chunks, `query: ` for questions |
| Storage | pgvector, HNSW, cosine |
| Retrieval | 3 per collection → keep 2 per collection → sort by similarity |
| Re-ranking | Not implemented — eval harness exists to measure it when added |

**Structure-first chunking** matters because regulatory text is clause-based; a naive 900-char split cuts clauses in half. **Overlap** rescues sentences that straddle a boundary.

**The `passage:`/`query:` prefixes are mandatory** for the e5 family. Omitting them produces no error — similarity scores just quietly degrade.

**Character set matters.** Latin transliteration of Azerbaijani ("gece" vs "gecə") is an unknown token sequence to the model; measured similarity spread dropped from 0.046 to 0.029. All documents and questions use proper diacritics.

**No similarity threshold is applied.** `e5-small` compresses scores into 0.75–0.85; a cutoff either passes everything or nothing. Ranking is the signal, not the absolute value.

---

## 6. Cache strategy

| Key | TTL | Invalidation |
|---|---|---|
| `fp:stats:summary` | 300 s | explicit `SCAN`+`DEL` after every import |

TTL and explicit invalidation are **not interchangeable**. TTL is insurance against changes the application doesn't know about. Invalidation is the response to changes it does know about. Relying on TTL alone would leave the dashboard showing stale counts for five minutes after an import — with no visible error.

`SCAN` is used rather than `KEYS`, which blocks Redis.

---

## 7. Automation

| Workflow | Trigger | Target | Resilience |
|---|---|---|---|
| `transaction_feed` | Schedule, 10 min | `POST /transactions/import` | retry ×3, 5 s apart, error output branch |
| `categorize_pending` | Schedule, 15 min | `POST /transactions/categorize` | retry ×2, 10 s apart, error output branch |
| `error_handler` | Error Trigger | — | formats uncaught failures |

Two distinct mechanisms:

- **`onError: continueErrorOutput`** catches *that node* failing, after retries are exhausted. The workflow continues down a second branch.
- **Error Trigger** catches anything *uncaught*, anywhere. It only fires on production executions — not on manual "Execute workflow".

An `IF` node cannot substitute for the first: when a node fails, execution stops before any `IF` is reached.

n8n reaches the API at `http://api:8000` — the Compose service name. `localhost` inside the n8n container refers to n8n itself.

---

## 8. Prompts

Stored as versioned files in `app/prompts/`, never inline in code.

| File | Purpose | Notes |
|---|---|---|
| `categorizer_v2.txt` | 11 categories + MCC lookup table | batched 10 transactions per call |
| `router_v2.txt` | SQL_QUERY / DOC_QUERY / UNKNOWN | 4 few-shot examples per class |
| `sql_gen_v1.txt` | PostgreSQL generation | schema inline, `SELECT`-only instruction |
| `explainer_v1.txt` | 4-part explanation with `[R#]` `[P#]` citations | "if not in excerpts, say so" |

Both v1 → v2 revisions were driven by measurement, not intuition:

- **Categorizer:** the failure was a missing category (`dining`, `electronics`), not weak wording. Wolt split across three categories until the list covered food delivery.
- **Router:** abstract definitions were replaced with four concrete examples per class.

`prompt_version` is persisted with every explanation, so output can be attributed to a specific prompt revision.

---

## 9. Security

SQL produced by an LLM passes four checks before execution (`app/services/sql_guard.py`):

1. Must start with `SELECT`
2. No DML/DDL keywords anywhere — word-boundary matched, so `deleted_at` is not a false positive
3. No second statement after stripping the trailing semicolon
4. `LIMIT` injected if absent

Markdown fences are stripped before validation; LLMs wrap SQL in code blocks regardless of instructions.

**Known limitation.** Queries run as the application database user, which holds write privileges. A production deployment would execute LLM-generated SQL under a separate read-only role.

All values rendered in the dashboard are HTML-escaped client-side.

---

## 10. Evaluation

`eval/questions.yaml` holds 10 questions with expected source documents. `eval/run_eval.py` reports:

| Metric | Current |
|---|---|
| `recall regulations` | 10/10 |
| `recall procedures` | 10/10 |
| `both collections` | 10/10 |

**Read honestly:** recall is currently trivial — one document per collection means retrieval cannot miss. It becomes meaningful as the corpus grows.

`both collections` is the real measurement: it verifies that cross-retrieval delivers on the product's structural promise.

The harness exists primarily as a **baseline**. Adding a cross-encoder re-ranker can be measured against the same questions rather than assessed by impression.

---

## 11. Adapter layer

Two families, because two kinds of data flow through the system:

| Base class | Returns | Destination | Implementations |
|---|---|---|---|
| `BaseSource` | `Document` | chunk → embed → pgvector | `FileSource` ✅ · `ApiSource`, `WebSource` (skeleton) |
| `BaseTransactionSource` | `RawTransaction` | `transactions` table | `FakeDataSource` ✅ |

An adapter answers *where data comes from*, not *what format it is in*. `.pdf`, `.txt` and `.md` all arrive from the same directory, so all three live inside `FileSource`, dispatched by extension. A new format adds one branch, not one adapter.

Both base classes are `ABC` with `@abstractmethod fetch` — an adapter that forgets to implement it fails at construction rather than silently returning nothing.

Unimplemented adapters raise `NotImplementedError` rather than returning `[]`, so an incomplete integration surfaces immediately.

---

## 12. Repository layout

```
finpulse/
├─ app/
│  ├─ main.py               FastAPI app, routers, static mount (must be last)
│  ├─ config.py             pydantic-settings, single .env read
│  ├─ db.py                 engine, SessionLocal, Base, get_db
│  ├─ models/               SQLAlchemy 2.x
│  ├─ schemas/              Pydantic v2
│  ├─ routers/              transactions · alerts · documents · stats · ask
│  ├─ services/             anomaly · categorizer · explainer · router_service
│  │                        sql_guard · llm · cache · ingest
│  ├─ rag/                  chunker · embedder · retriever
│  ├─ sources/              base ABCs + FileSource, FakeDataSource
│  └─ prompts/              versioned .txt files
├─ migrations/versions/     Alembic
├─ data/                    regulations/ · internal_procedures/
├─ eval/                    questions.yaml · run_eval.py
├─ n8n/workflows/           exported JSON (volume is not the source of truth)
├─ frontend/index.html      dashboard, single file
├─ docker-compose.yml
└─ Dockerfile
```

`app.mount("/", StaticFiles(...))` must be registered **after** all routers — a root mount captures every path, and FastAPI resolves in registration order.

---

## 13. Out of scope, deliberately

**Live scraping of regulator websites.** HTML changes without notice, sites rate-limit and block. That risk sits outside the project's control, and a portfolio project should own its failure modes. Documents are dropped into a directory instead; the pipeline downstream (parse → chunk → embed → diff) is identical. `WebSource` remains one of four adapters — the system's entry point simply doesn't depend on it.

**Re-ranking.** Deferred, with the eval harness in place to measure it.

**Cloud deployment.** The image is ~3 GB because of `torch`. Free tiers don't accommodate it, and paid hosting was not part of the brief. `docker compose up` is the intended entry point, and the image size could be cut roughly 80% by installing the CPU-only torch build.
