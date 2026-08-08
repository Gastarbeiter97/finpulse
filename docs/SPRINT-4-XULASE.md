# Sprint 4 — Xülasə və öyrənmə qeydləri

> FinPulse+ · RAG və əsaslandırma
> **Sprint-in ən vacib nəticəsi:** əsas axın tamamlandı — import → alert → RAG əsaslandırma.
> Bu, razılaşdırılmış şərt #3-dür («təhlükəsiz sıra»): burada dayansan belə, əlində nümayiş oluna bilən məhsul qalır.

---

## 1. Nə qurduq — bir şəkildə

```
POST /documents/ingest
        │
        ▼
   FileSource.fetch("data/regulations")
        │
        ▼
   hər sənəd üçün:
        ├─▶ SHA-256 hash
        ├─▶ bazada var? hash eynidir?
        │      ├─ eynidir  → "unchanged", DAYAN (embedding hesablanmır)
        │      ├─ dəyişib  → köhnəni is_current=False, version+1
        │      └─ yoxdur   → version=1
        ├─▶ chunk_document(title, content)    ← başlıq üzrə, sonra ölçü üzrə
        ├─▶ embed_passages([...])             ← "passage: " prefiksi, toplu
        └─▶ doc_chunks-a yaz (embedding daxil)


POST /alerts/{id}/explain
        │
        ▼
   _build_question(tx, rule_codes)      ← sual TRANZAKSİYADAN generasiya olunur
        │
        ▼
   cross_retrieve(db, question)
        ├─→ regulations-dan top-3         → ən yaxşı 2 saxlanılır
        └─→ internal_procedures-dan top-3 → ən yaxşı 2 saxlanılır
        │
        ▼
   _format_context(chunks)              ← [R1] [R2] [P1] [P2] etiketləri
        │
        ▼
   llm.chat(system_prompt + kontekst)   ← Groq → NVIDIA → Gemini → Cerebras
        │
        ▼
   alert_explanations + alert_sources
   alert.status = "explained"
```

---

## 2. Yoxlama sualının tam cavabı — niyə cross-retrieval

**Sual:** `cross_retrieve` hər kolleksiyadan **ayrıca** axtarır. Sadəcə bütün chunk-lar arasından ən yaxşı 4-ü seçsək, nə itirərdik?

### Məhsulun struktur vədi

Analitik alert-i açanda **iki** şey görməlidir:
- hansı **xarici qaydanı** pozur → `regulations`
- hansı **daxili proseduru** tətbiq etməli → `internal_procedures`

Bu, Mərhələ B-də «udulmuş mexanika 2» kimi seçilmiş fərqləndirici xüsusiyyətdir.

### Real rəqəmlər — alert 64 testindən

```
regulations:          0.8540, 0.8355
internal_procedures:  0.8318, 0.8083
```

Fərqlər cəmi **0.02–0.03**.

Fərz et ki, `regulations`-da üçüncü chunk 0.8340 balla var. Adi top-4 seçimi bütün 6-nı bir siyahıda sıralayardı:

```
0.8540  regulations
0.8355  regulations
0.8340  regulations      ← üçüncü
0.8318  internal_procedures
```

Dördüncü regulations chunk-ı 0.8330 olsaydı, **hər 4 nəticə regulations-dan** olardı.

### Nəticə

Prompt-a heç bir prosedur çıxarışı düşməzdi. LLM «hansı daxili prosedur tətbiq olunmalıdır?» sualına cavab verə bilməzdi.

**Məhsulun yarısı səssizcə işləməzdi** — xəta çıxmazdı, sadəcə cavab natamam olardı. Bu, ən bahalı səhv növüdür.

### Ümumi prinsip

**Məhsulun struktur vədi varsa, onu alqoritmə zorla saldırmaq lazımdır.** «Ümid edirəm ki, sıralama düzgün çıxar» kifayət etmir — xüsusilə ballar bir-birinə yaxın olanda.

---

## 3. Chunking

```python
CHUNK_SIZE = 900       # simvol
OVERLAP = 150          # ~17%
HEADING_RE = re.compile(r"^#{1,6}\s+.*$", re.MULTILINE)
```

**İki mərhələli strategiya:** əvvəlcə **başlıqlar üzrə** (`_split_by_headings`), sonra uzun bölmələr **ölçü üzrə** (`_split_by_size`).

Niyə: tənzimləyici sənədlərdə bir bənd məntiqi vahiddir. Kor-koranə 900 simvola bölsək, bənd ortasından kəsilər.

**Overlap niyə lazımdır:** bənd sərhədində kəsilən cümlə hər iki chunk-da qalır.

```python
start = end - OVERLAP      # növbəti chunk 150 simvol GERİ başlayır
```

Onsuz «Saat 00:00–05:00 arasında icra olunan və 5000 AZN-dən yuxarı...» cümləsi ikiyə bölünsə, heç bir chunk tam mənanı saxlamaz.

**Başlıq prefiksi:**

```python
content = f"{title} · {part}"
```

Chunk `"## Maddə 4.2 — Gecə saatı..."` ilə başlayır, amma hansı sənəddən olduğu bilinmir. `"aml-qaydalari · ## Maddə 4.2..."` şəklində olanda kiçik embedding modelləri nəzərəçarpacaq dərəcədə yaxşı işləyir.

**`re.MULTILINE`** — `^` işarəsi hər sətrin əvvəlini bildirir, yalnız mətnin əvvəlini yox. Onsuz yalnız birinci başlıq tapılardı.

**Bilinən zəiflik:** chunk 0 bəzən yalnız sənəd başlığından ibarət olur (`# AML Qaydaları 2026`) — məzmunsuz. Real sənədlərdə başlıqdan sonra giriş mətni olur, ona görə problem yaranmır. Lazım olsa `len(part) < 50` filtri əlavə edilə bilər.

---

## 4. Embedding — e5 modelinin nüansları

```python
MODEL_NAME = "intfloat/multilingual-e5-small"
EMBEDDING_DIM = 384
```

### Prefiks məcburidir

```python
embed_passages → f"passage: {t}"
embed_query    → f"query: {text}"
```

e5 ailəsi bu prefikslərlə öyrədilib. **Unutsan, heç bir xəta çıxmır** — oxşarlıq balları səssizcə pisləşir.

### `@lru_cache(maxsize=1)`

```python
@lru_cache(maxsize=1)
def get_model() -> SentenceTransformer:
    return SentenceTransformer(MODEL_NAME)
```

Model ~470 MB-dır, yüklənməsi bir neçə saniyə çəkir. Birinci çağırışda yüklənir, sonra yaddaşdan gəlir.

**Ölçülmüş fərq:** birinci ingest **10072 ms**, ikinci **141 ms** — 70 dəfə.

Bu, `cache.py`-dakı singleton naxışının eynidir, sadəcə dekoratorla.

### `normalize_embeddings=True`

Vektorların uzunluğunu 1-ə gətirir. Kosinus oxşarlığı üçün lazımdır: normallaşdırılmış vektorlarda skalyar hasil birbaşa kosinus verir. HNSW indeksini `vector_cosine_ops` ilə yaratmağımız buna bağlıdır.

### `.tolist()`

`encode` numpy massivi qaytarır, pgvector isə adi Python siyahısı gözləyir.

### Kritik tapıntı — hərflər əhəmiyyətlidir

Test 1 (latın transliterasiyası):
```
"gece saatinda supheli emeliyyat"
0  0.8253  ← uyğun sənəd
1  0.7960  ← uyğunsuz sənəd
fərq: 0.029
```

Test 2 (əsl Azərbaycan hərfləri):
```
"gecə saatında şübhəli əməliyyat"
0  0.8040
1  0.7585
fərq: 0.046
```

**Latın transliterasiyası model üçün naməlum söz yığınıdır.** «gece» ≠ «gecə».

**Arxitektura qərarı:** sənədlər, suallar və eval dəsti **əsl Azərbaycan hərfləri ilə** yazılır.

### e5-small-ın bilinən xüsusiyyəti

Bütün ballar **0.75–0.85** aralığında sıxılır. **Mütləq rəqəm əhəmiyyətsizdir, sıralama əhəmiyyətlidir.**

Praktik nəticə: **oxşarlıq həddi (`similarity > 0.8` kimi filtr) qoymuruq** — belə hədd bu modeldə mənasızdır, ya hər şeyi keçirər, ya heç nəyi. Bunun əvəzinə top-k + (gələcəkdə) reranker işlədirik.

---

## 5. pgvector və HNSW indeksi

### Model

```python
embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
```

**Qayda:** `Mapped[...]` içinə **Python** tipi, `mapped_column(...)` içinə **SQL** tipi.

| Sol tərəf | Sağ tərəf |
|---|---|
| `str`, `int`, `dict`, `list[float]` | `String(30)`, `Integer`, `JSONB`, `Vector(384)` |

### HNSW indeksi Alembic-in görmədiyi yerdir

`--autogenerate` vektor indeksini yarada bilmir, çünki o, standart SQLAlchemy anlayışı deyil. Migrasiyaya **əl ilə** əlavə etdik:

```python
op.execute(
    "CREATE INDEX ix_doc_chunks_embedding ON doc_chunks "
    "USING hnsw (embedding vector_cosine_ops)"
)
```

**Nəticə — hər sonrakı `--autogenerate` onu silmək istəyəcək:**

```
Detected removed index 'ix_doc_chunks_embedding' on 'doc_chunks'
```

Alembic bazaya baxır, modellə müqayisə edir və «modeldə yoxdur, deməli artıqdır» qərarına gəlir.

**Ona görə hər migrasiya faylı oxunur və həmin sətir silinir.** Sprint 5–6-da `migrations/env.py`-a filtr əlavə edərik.

### Alembic `pgvector` idxalını əlavə etmir

Migrasiyada `pgvector.sqlalchemy.vector.VECTOR(dim=384)` işlədilir, amma idxal yazılmır. Əl ilə əlavə etmək lazımdır:

```python
import pgvector.sqlalchemy
```

Onsuz `NameError: name 'pgvector' is not defined`.

---

## 6. Sənəd versiyalaşdırması

```python
content_hash = _hash(d.content)      # SHA-256

if existing is not None and existing.content_hash == content_hash:
    → "unchanged", continue          # embedding HESABLANMIR

if existing is not None:
    existing.is_current = False      # köhnə SİLİNMİR, arxivləşir
    version = existing.version + 1
    status = "new_version"
else:
    version = 1
    status = "new"
```

**Ölçülmüş nəticə — üç mərhələ:**

| Hal | `elapsed_ms` |
|---|---|
| Birinci ingest (model soyuq) | 10072 |
| İkinci kolleksiya (model isti) | 141 |
| Dəyişməyib (`unchanged`) | **25** |

**Köhnə versiya niyə silinmir:** compliance zabiti «əvvəlki qayda nə idi?» soruşa bilər. Retrieval isə yalnız cari sənədləri çəkir — `Document.is_current.is_(True)` şərti ilə.

**`Document as DocumentModel`** — ad toqquşmasının həlli. `app.sources`-da da `Document` var (adapterin qaytardığı müvəqqəti obyekt), `app.models`-da isə cədvəl. Hər ikisi lazım olan faylda birini yenidən adlandırırıq.

---

## 7. Retrieval sorğusu

```python
distance = DocChunk.embedding.cosine_distance(query_vector)

stmt = (
    select(DocChunk, Document.title, distance.label("distance"))
    .join(Document, Document.id == DocChunk.document_id)
    .where(
        DocChunk.collection == collection,
        Document.is_current.is_(True),        ← köhnə versiyalar düşmür
        DocChunk.embedding.is_not(None),
    )
    .order_by(distance)                        ← ARTAN: kiçik məsafə = yaxşı
    .limit(k)
)
```

**`cosine_distance`** — **məsafə** qaytarır: 0 = eyni, 2 = tamamilə əks. Oxşarlıq isə `1 - distance`.

**`.label("distance")`** — hesablanmış sütuna ad verir ki, `order_by`-da istinad edilə bilsin.

**`select(DocChunk, Document.title, distance)`** — üç şey qaytarır (obyekt, sütun, hesablanmış dəyər), ona görə `db.execute(...)`, `db.scalars(...)` yox.

**`results.extend(...)` — `append` yox:** `extend` siyahını siyahıya qatır, `append` isə siyahını **bir element** kimi əlavə edərdi.

---

## 8. Əsaslandırma və mənbə izlənməsi

### Sual tranzaksiyadan generasiya olunur

```python
def _build_question(tx, rule_codes) -> str:
    return (
        f"{tx.amount} {tx.currency} məbləğində tranzaksiya, "
        f"ölkə {tx.country}, kanal {tx.channel}, saat {hour}, "
        f"işarələnmiş qaydalar: {', '.join(rule_codes)}"
    )
```

İstifadəçi heç nə yazmır — sistem özü sual qurur.

### `[R1]` `[P1]` etiketləri

```python
if chunk.collection == "regulations":
    label = f"R{r_index}"; r_index += 1
else:
    label = f"P{p_index}"; p_index += 1
```

Ayrı sayğaclar — hər kolleksiya öz nömrələməsini alır. LLM promptda bu formada istinad etməli olduğunu bilir.

### `alert_sources` cədvəli — «mənbə göstərir» meyarının sübutu

Hər əsaslandırma hansı chunk-lara əsaslandığını saxlayır. Dashboard-da istinadları göstərmək və sonradan audit etmək üçün.

### Real nəticə — alert 64

```json
{
  "explanation": "Bu tranzaksiya şübhəlidir, çünki gecə saatı əməliyyatı (04:50:35)
                  və müştərinin son 180 gün ərzində əməliyyat aparmadığı ölkədən (GE)...
                  Tənzimləyici qayda [R1] və [R2] pozulur.
                  Daxili prosedur [P2] tətbiq olunmalıdır.",
  "provider": "groq",
  "latency_ms": 12833,
  "sources": [
    {"collection": "regulations", "chunk_id": 2, "similarity": "0.8540"},
    {"collection": "regulations", "chunk_id": 3, "similarity": "0.8355"},
    {"collection": "internal_procedures", "chunk_id": 6, "similarity": "0.8318"},
    {"collection": "internal_procedures", "chunk_id": 5, "similarity": "0.8083"}
  ]
}
```

**Doğru olanlar:** hər iki qaydanı tanıyıb · rəqəm uydurmayıb (04:50:35 və GE tranzaksiya datasından) · dörd mənbə, hər iki kolleksiyadan.

**Aşkarlanan zəiflik — `explainer_v2` üçün qeyd:**

LLM `[P2]` yazıb, halbuki `P2` **Eskalasiya** bölməsidir (score 8.0-dan yuxarı üçün). Alert-in score-u 4.5-dir — düzgün istinad `[P1]` («Alert-in emalı») olmalıydı.

Maraqlısı: **mətn düzgündür** — «24 saat ərzində nəzərdən keçir» məhz `P1`-dəndir. Yəni LLM doğru məzmunu götürüb, səhv etiket qoyub.

v2-də lazım olan sətir: «istinad etiketini çıxarışdakı etiketlə **dəqiq** uyğunlaşdır».

---

## 9. Eval dəsti — razılaşdırılmış şərt #2

```
recall regulations : 10/10
recall procedures  : 10/10
both collections   : 10/10
avg latency        : 4904 ms
```

**Rəqəmləri dürüst oxumaq:**

`recall 10/10` hazırda **triviallıqdır** — hər kolleksiyada bir sənəd var, cross-retrieval hər birindən mütləq çəkir, səhv etmək mümkün deyil. Bu rəqəm sənəd sayı artanda mənalı olacaq.

`both collections 10/10` isə **əsl ölçüdür** — cross-retrieval-ın vədinin yerinə yetdiyini göstərir.

`avg latency 4904 ms` **şişikdir** — model yüklənməsi birinci suala düşüb (~40 s). Real orta ~200 ms.

**Bu dəstin əsl dəyəri gələcəkdədir:** reranker əlavə edəndə **eyni dəstlə** yenidən ölçüb fərqi göstərəcəyik. Cədvəl README-də qalacaq.

**Set comprehension** — yeni sintaksis:

```python
titles = {c.document_title for c in chunks}      # fiqurlu mötərizə, açar:dəyər YOX → çoxluq
collections = {c.collection for c in chunks}
if len(collections) == 2:                         # hər iki kolleksiya var
```

---

## 10. Yol boyu öyrənilən dərslər

| Problem | Səbəb | Dərs |
|---|---|---|
| Migrasiyada yalnız indeks silmə vardı, cədvəllər yox | `app/models/__init__.py`-a idxal əlavə edilməyib | `Base.metadata` yalnız **idxal olunmuş** modelləri tanıyır — Sprint 2-nin təkrarı |
| `NameError: pgvector` | Alembic idxalı əlavə etmir | Avtogenerasiya nəticəsi **həmişə oxunur** |
| `Detected removed index 'ix_doc_chunks_embedding'` | Əl ilə yaradılmış indeks modeldə yoxdur | Hər `--autogenerate`-də həmin sətir silinməlidir |
| `Mapped[text]`, `Mapped[Vector]` | SQL tipi sol tərəfə yazılıb | `Mapped[...]` = Python tipi |
| `label = f"R{i}" and i += 1` | `+=` ifadə deyil, əməliyyatdır | `and` ilə birləşdirilə bilməz |
| `p_index + 1` | Hesablayır, nəticəni atır | `+=` hesablayıb **geri yazır** |
| `chunk.collection == "regulation"` | Tək hal, bazada cəm (`regulations`) | **Səssiz səhv** — bütün chunk-lar `P` etiketi alardı |
| `result = ([...])` | `chat(...)` çağırılmayıb | Sadəcə siyahı yaranır → `result.text` sınar |
| `alert_status = "explained"` | Yeni yerli dəyişən | `alert.status = ...` — nöqtə ilə |
| `explanation_id = expl.id,` | Sondakı vergül → tuple | Dövr içində `db.add(AlertSource(...))` lazım idi |
| `FileNotFoundError: string` | Swagger nullable sahəyə `"string"` yazır | `Try it out` body-sini təmizlə |
| `Illegal trailing comma` | JSON-da sonuncu vergül | Sətri silərkən vergülü də sil |
| `_search_collection` `rows` qaytarırdı | Comprehension nəticəsi yığılmayıb | `return [` ilə başlat |
| `for query_vector, collection in query_vector` | 384 rəqəmlik vektoru gəzirdi | `COLLECTIONS` siyahısı məhz bunun üçün var |
| `results.sort(...)` dövrün içində | Girinti | Yekun əməliyyat dövrdən **sonra** — 3-cü təkrar |
| PowerShell çoxsətirli əmrdə donur | Dırnaq açıq qalır | Çoxsətirli kod → **fayl** (`app/check_*.py`), sonra sil |

---

## 11. Gündəlik əmrlər — Sprint 4-də əlavə olanlar

```bash
# Sənəd yüklə (Swagger body: {"collection": "regulations"})
# POST /documents/ingest

# Eval
docker compose exec api python -m eval.run_eval

# Müvəqqəti test skripti (app/ içində olmalıdır, volume ona görə)
docker compose exec api python -m app.check_retrieve

# Chunk-lara bax
# SQL: SELECT id, collection, chunk_index, LEFT(content, 60),
#             (embedding IS NOT NULL) AS has_vector FROM doc_chunks ORDER BY id;

# HNSW indeksi sağdırmı (hər migrasiyadan sonra yoxla)
# SQL: SELECT indexname FROM pg_indexes WHERE tablename = 'doc_chunks';
```

`.gitignore`-a əlavə olundu: `app/check_*.py` — müvəqqəti test skriptləri Git-ə düşmür.

---

## 12. Definition of Done — hamısı ✅

- `documents` + `doc_chunks` cədvəlləri, pgvector HNSW indeksi
- Chunker başlıq üzrə bölür, prefiks əlavə edir (3 chunk / sənəd)
- Embedder 384 ölçülü vektor verir, model keşlənir (10072 → 141 ms)
- `POST /documents/ingest` iki kolleksiyanı doldurur, hash ilə dublikatı tutur (25 ms)
- Cross-retrieval hər kolleksiyadan nəticə qaytarır
- `POST /alerts/{id}/explain` mənbəli əsaslandırma yazır ← **son məhsul meyarı #5**
- Eval dəsti 10 sualla işləyir ← **razılaşdırılmış şərt #2**
- **Əsas axın tamamlandı** ← **razılaşdırılmış şərt #3**

---

## 13. Sprint 5-də nə gəlir (~9 saat)

**Məqsəd:** avtomatlaşdırma qatı və router.

- **3 n8n workflow-u:** `ingest_documents` (File Trigger), `transaction_feed` (Schedule), `alert_enrichment` (Webhook)
- **`error_handler`** — Error Trigger workflow-u
- Error handling və retry naxışları (`continueErrorOutput`, `retryOnFail`)
- **`POST /ask` router** — SQL_QUERY / DOC_QUERY təsnifatı
- **`sql_guard.py`** — LLM-in yazdığı SQL-in yoxlanışı, yalnız oxu hüquqlu istifadəçi
- Router fallback məntiqi (4 addım, arxitektura sənədinin 10.2 bölməsi)

**Vacib xatırlatma:** n8n konteynerdən FastAPI-yə müraciət `http://api:8000` ilə olur, `localhost` ilə **yox**. Sprint 1-in yoxlama sualı məhz bu haqda idi.

**Sprint 4-dən daşınan biliklər:** `cross_retrieve`, `explain_alert`, `llm.chat` — hamısı n8n workflow-larından HTTP ilə çağırılacaq.
