# Sprint 5 — Xülasə və öyrənmə qeydləri

> FinPulse+ · n8n və router
> Bağlanan meyar: **#6 — ən azı bir n8n workflow error handling və retry ilə işləyir**

---

## 1. Nə qurduq

```
POST /ask
    │
    ▼
_classify(question)  ← router_v2.txt, few-shot, json_mode
    │
    ├── SQL_QUERY ──▶ _answer_with_sql()
    │                     ├─ sql_gen_v1.txt → LLM SQL yazır
    │                     ├─ sql_guard.validate()  ← 4 qat müdafiə
    │                     ├─ db.execute()
    │                     └─ sınarsa → None ──┐
    │                                          │
    ├── DOC_QUERY ──▶ _answer_with_docs() ◀───┤ FALLBACK
    │                     ├─ cross_retrieve()  │
    │                     └─ LLM cavab         │
    │                                          │
    └── UNKNOWN ──────────────────────────────┘
                          (cavabın əvvəlinə xəbərdarlıq əlavə olunur)


n8n (localhost:5679)
├─ transaction_feed     Schedule 10dq → POST /transactions/import
│                       retry×3, error branch
├─ categorize_pending   Schedule 15dq → POST /transactions/categorize
│                       retry×2, error branch
└─ error_handler        Error Trigger → xətanı formatlayır
                        (digər ikisinə Settings → Error Workflow ilə qoşulur)
```

---

## 2. Yoxlama sualının cavabı — iki fərqli mexanizm

| | Nə tutur | Nə vaxt işə düşür |
|---|---|---|
| `onError: continueErrorOutput` | **Həmin node**-un sınması | Retry-lar bitəndən sonra |
| `error_handler` (Error Trigger) | **Tutulmamış** xəta, istənilən node-da | Yalnız **production** icralarında |

**`continueErrorOutput` IF ilə eyni şey deyil.**

IF *nəticəni* yoxlayır — `alerts_created > 0`. Node uğurla işləyib, sən cavabın məzmununa görə yol seçirsən.

Error output *node-un özünün sınmasını* tutur — API cavab vermir, timeout, 500. Orada yoxlanacaq nəticə ümumiyyətlə yoxdur.

**IF ilə əvəz etmək mümkün deyil:** node sınanda workflow **dayanır**, IF-ə heç çatmır.

**Kritik nüans:** Error Trigger `Execute workflow` düyməsi ilə əl ilə işə salanda **işə düşmür**. Yalnız Schedule və Webhook icralarında.

---

## 3. `sql_guard` — dörd qat müdafiə

```python
if "```" in sql:                          # 0. markdown təmizləmə
    sql = sql.split("```")[1]
    if sql.lower().startswith("sql"):
        sql = sql[3:]

cleaned = sql.strip().rstrip(";").strip()

if not cleaned.lower().startswith("select"):   # 1. yalnız oxuma
    raise UnsafeSQL("Only SELECT is allowed")

if FORBIDDEN.search(cleaned):                   # 2. ortada gizlənən açar sözlər
    raise UnsafeSQL("Forbidden keyword detected")

if ";" in cleaned:                              # 3. çox ifadə
    raise UnsafeSQL("Multiple statements are not allowed")

if "limit" not in cleaned.lower():              # 4. sətir sayı limiti
    cleaned = f"{cleaned} LIMIT {MAX_ROWS}"
```

**`\b` sözün sərhədi** — `\bdelete\b` yalnız ayrıca söz kimi tutur, `deleted_at` sütun adını bloklamır.

**`rstrip(";")` sonra `";" in cleaned`** — sondakı bir nöqtəli vergül normaldır və silinir. Hələ də varsa, deməli `SELECT 1; DROP TABLE ...` naxışıdır.

**Bilinən məhdudiyyət (README-yə düşəcək):** SQL hazırda `finpulse` istifadəçisi ilə icra olunur, onun yazma hüququ var. Production-da yalnız oxu hüquqlu ayrıca DB istifadəçisi olmalıdır.

---

## 4. Diaqnoz hekayəsi — log olmadan tapıla bilməzdi

**Simptom:** «Neçə alert var?» sualı `DOC_QUERY` qaytarırdı.

**Birinci fərziyyə (səhv):** router promptu zəifdir.

Prompt `v2`-yə keçdik — few-shot nümunələr əlavə etdik. Nəticə dəyişmədi.

**İki `print` sətri məsələni bağladı:**

```
[router] 'Neçə alert var?' → {'route': 'SQL_QUERY', 'reason': 'Sayı soruşulduğu üçün'}
[sql] generated: '```sql\nSELECT COUNT(*) FROM alerts;\n```'
[sql] failed: UnsafeSQL: Only SELECT is allowed
```

**Router düzgün işləyirmiş.** Səhv `sql_guard`-da idi: LLM SQL-i markdown blokuna büküb, guard isə `` ``` `` ilə başlayan mətni rədd edib.

**Dərs:** «nəticə səhvdir» → dərhal koda düzəliş etmə. Əvvəlcə **hansı mərhələdə** səhv olduğunu tap.

**Niyə görünmürdü:** `except Exception: return None` xətanı udurdu. Fallback dizaynı düzgün idi (sistem sınmadı, RAG-a keçdi), amma səbəb gizli qalırdı.

**Ona görə `except` bloklarında log qalır**, uğurlu hallarınkı silinir.

---

## 5. Prompt v1 → v2 (router)

**v1 — mücərrəd tərif:**
```
SQL_QUERY — cavab rəqəm, say, cəm, siyahı və ya tarix aralığı tələb edirsə
```

**v2 — hər kateqoriya üçün 4 nümunə:**
```
- "Neçə alert var?" → SQL_QUERY
- "Keçən ay Türkiyə üzrə neçə tranzaksiya oldu?" → SQL_QUERY
- "Ən böyük məbləğli 5 tranzaksiya" → SQL_QUERY
- "high severity alert-lərin sayı" → SQL_QUERY
```

Few-shot prompting mücərrəd tərifdən qat-qat effektivdir. Bu, `categorizer_v2`-dəki MCC bələdçisi ilə eyni prinsipdir: **modelə qayda yox, nümunə ver.**

---

## 6. Ölçülmüş nəticələr

| Sual | Route | Latency |
|---|---|---|
| «Neçə alert var?» | `SQL_QUERY` | **1765 ms** |
| «Gecə saatında böyük məbləğli köçürmə hansı qaydanı pozur?» | `DOC_QUERY` | **11000 ms** |
| «Hava necədir?» | `FALLBACK` | **566 ms** |

SQL yolu 7 dəfə sürətlidir, çünki embedding hesablanmır.

Fallback-da LLM «mənbələrdə tapılmadı» yazıb — **uydurmayıb**. Prompt qaydası işləyir.

---

## 7. n8n — Docker şəbəkəsi qaydası

**n8n konteynerdən FastAPI-yə müraciət:**

```
http://api:8000/transactions/import        ✅
http://localhost:8000/transactions/import  ❌
```

`localhost` n8n konteynerinin özüdür. `api` isə Compose şəbəkəsindəki servis adıdır.

Bu, **Sprint 1-in yoxlama sualının** praktik tətbiqidir — o vaxt nəzəri idi, indi işlədi.

**Node parametrləri (Settings tabında, parameters-də deyil):**

```json
"retryOnFail": true,
"maxTries": 3,
"waitBetweenTries": 5000,
"onError": "continueErrorOutput"
```

**Retry testi:**

```bash
docker compose stop api      # 1. söndür
# n8n → Execute workflow     # 2. 3 cəhd, sonra error branch
docker compose start api     # 3. yandır
```

**`error_handler` avtomatik qoşulmur** — hər workflow-da `⋯` → `Settings` → `Error Workflow` sahəsindən seçilir.

**Workflow JSON-ları repo-da saxlanılır** (`n8n/workflows/`). n8n volume-u konteynerdədir; volume silinsə workflow-lar itər, JSON isə bir kliklə bərpa olunur.

---

## 8. Yol boyu öyrənilən dərslər

| Problem | Səbəb | Dərs |
|---|---|---|
| `SyntaxError: invalid character '←'` | İzah işarəsi kod blokundan köçürülüb | Kod blokuna yalnız kod yazılır |
| Router düzgün, nəticə səhv | `except` xətanı udurdu | `except` bloklarında log **qalır** |
| LLM `` ```sql `` bükürdü | Prompt qaydası pozulub | Promptla yanaşı **kodda** təmizləmə et |
| `latency_ms: []` | Boş siyahı, sxem `int` gözləyir | Sxemi kodla tutuşdur |
| `Cannot find reference 'ask'` | `app/routers/ask.py` yaradılmayıb | Fayl → idxal → `include_router`, üç addım |
| `nothing to commit` | Fayllar proyekt qovluğuna atılmayıb | Yüklənən fayl `Downloads`-da qalır |

**Ad qarışıqlığı — üç `ask`:**

| Nə | Harada |
|---|---|
| `app/routers/ask.py` | endpoint faylı |
| `app/schemas/ask.py` | `AskIn`, `AskOut` |
| `ask()` funksiyası | `router_service.py` |

`app/routers/ask.py` içində: `from app.services.router_service import ask as ask_service` — endpoint funksiyası da `ask` adlanır, toqquşmasın deyə.

---

## 9. Definition of Done ✅

- `/ask` router üç yolu da düzgün seçir (SQL / DOC / FALLBACK)
- `sql_guard` dörd qat + markdown təmizləmə
- Fallback zənciri: JSON parse xətası, guard rədd etməsi, SQL icra xətası — hamısı RAG-a düşür
- 3 n8n workflow, retry və error branch sınaqdan keçib ← **meyar #6**
- `error_handler` Error Trigger ilə qoşulub

---

## 10. Sprint 6-da nə gəlir (~6 saat) — son sprint

- **Dashboard** — alert siyahısı, qrafiklər, «niyə şübhəlidir?» düyməsi (**AI-assisted, tam kod**)
- **Çat UI** — `/ask` endpoint-inə qoşulur (**AI-assisted**)
- **README** — quraşdırma, ölçülmüş nəticələr, arxitektura qərarları
- **3 dəqiqəlik demo skripti**
- **`ARCHITECTURE.md` → İngiliscə**

**README-yə düşəcək ölçülmüş rəqəmlər:**

| Nə | Nəticə |
|---|---|
| Redis keşi | 194 ms → <1 ms |
| Sənəd ingest (hash) | 10072 → 141 → 25 ms |
| Router yolları | SQL 1.7 s · RAG 11 s · Fallback 0.6 s |
| Cross-retrieval eval | both_collections 10/10 |
| Categorizer v1→v2 | Wolt 3 kateqoriya → 1 |
| LLM fallback | Groq 1.2 s → NVIDIA 20.3 s |
