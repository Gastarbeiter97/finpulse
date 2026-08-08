# Sprint 3 — Xülasə və öyrənmə qeydləri

> FinPulse+ · Anomaliya və API
> Məqsəd: sistem «ağıllı» olur. Tranzaksiyalar qiymətləndirilir, alert yaranır, ağır sorğu keşlənir.

---

## 1. Nə qurduq — bir şəkildə

```
POST /transactions/import
        │
        ▼
   FakeDataSource.fetch()
        │
        ▼
   hər tranzaksiya üçün:
        │
        ├─▶ db.add(tx)
        ├─▶ build_profile(db, account_id)   ← KEŞLƏNİR (profiles dict)
        ├─▶ db.flush()                      ← tx.id yaranır
        ├─▶ evaluate(tx, profile)           ← 4 DETERMİNİSTİK qayda
        │       ↓
        │   (codes, score, severity)
        │       ↓
        └─▶ codes boş deyilsə → Alert yaradılır
        │
        ▼
   db.commit()  +  cache_delete_prefix("fp:stats:")


POST /transactions/categorize          ← AYRI endpoint, LLM burada
        │
        ▼
   10-luq partiyalar → llm.chat(json_mode=True)
        │
        ▼
   Groq → NVIDIA → Gemini → Cerebras   ← ilk uğurlu cavab qaytarılır
        │
        ▼
   transactions.category doldurulur


GET /stats/summary
        │
        ├─ keşdə var?  → dərhal qaytar        (cached=true,  <1 ms)
        └─ yoxdur      → 3 SQL aqreqasiyası   (cached=false, 194 ms)
                          → keşə yaz (TTL 300 s)
```

---

## 2. İki əsas dizayn qərarı

### Anomaliyanı LLM tapmır

Qaydalar **deterministikdir** — SQL + Python. LLM yalnız kateqoriyalaşdırma və (Sprint 4-də) əsaslandırma yazır.

**Səbəb:** eyni tranzaksiya iki dəfə fərqli nəticə verməməlidir. Bank monitorinqində qərar auditə açıq olmalıdır — «model belə dedi» kifayət etmir.

Bu, portfolio müsahibəsində danışmağa dəyən qərardır: *LLM-i hər yerə soxmadım.*

### Kateqoriyalaşdırma import-a qoşulmur

Ayrı endpoint (`POST /transactions/categorize`).

**Səbəb:** LLM çağırışı yavaşdır (~15 s) və sına bilər. İmport isə sürətli və etibarlı olmalıdır. Ayrı olanda LLM sınsa da tranzaksiyalar bazada qalır. Sprint 5-də n8n bu endpoint-i cədvəl üzrə çağıracaq.

---

## 3. Anomaliya qaydaları

| Kod | Şərt | Çəki |
|---|---|---|
| `NIGHT_HOUR` | Saat 00:00–04:59 | 2.0 |
| `HIGH_AMOUNT` | Məbləğ hesabın 90 günlük ortalamasının 5 qatından çox **və** > 1000 AZN | 3.0 |
| `NEW_COUNTRY` | Hesab bu ölkədən son 180 gündə əməliyyat etməyib | 2.5 |
| `ROUND_AMOUNT` | 1000-ə tam bölünür **və** > 5000 AZN | 1.5 |

`score` = çəkilərin cəmi · `severity`: ≥5.0 high, ≥3.0 medium, qalanı low

**Niyə çəkilər fərqlidir:** gecə saatı tək başına şübhəli deyil — insanlar gecə də alış-veriş edir. Qeyri-adi böyük məbləğ daha güclü siqnaldır. Kombinasiya ən güclüsüdür: 2.0 + 3.0 = 5.0 → `high`.

**Niyə `HIGH_AMOUNT` hesabın öz tarixçəsinə baxır:** sabit 3000 AZN həddi qoysaq, varlı müştəri hər gün alert yaradar, kasıb müştərinin 500 AZN-lik qeyri-adi əməliyyatı isə görünməz. Nisbi hədd hər hesab üçün öz normasını qurur.

### `CHECKS` lüğəti — genişlənə bilən struktur

```python
CHECKS = {
    "NIGHT_HOUR": _check_night_hour,
    "HIGH_AMOUNT": _check_high_amount,
    ...
}

def evaluate(tx, profile):
    for code, fn in CHECKS.items():
        if fn(tx, profile):
            codes.append(code)
            score += RULE_WEIGHTS[code]
```

Yeni qayda = bir funksiya + bir sətir. `evaluate`-ə toxunmursan.

Alternativi `if / if / if` zənciridir — orada hər yeni qayda `evaluate`-i şişirdir və çəkilər kodun içində dağılır.

**Bütün `_check` funksiyaları eyni imzaya malikdir** (`tx, profile → bool`), hətta `_check_night_hour` `profile`-ı işlətməsə də. Səbəb: lüğətdən çağırılanda hamısı eyni cür çağırılmalıdır.

### «Məlumat kifayət etmirsə, qaydanı tətbiq etmə»

```python
def _check_high_amount(tx, profile):
    if profile.avg_amount == 0:
        return False          # yeni hesab — müqayisə mümkün deyil
    ...

def _check_new_country(tx, profile):
    if not profile.known_countries:
        return False          # tarixçə yoxdur — hər ölkə "yeni" olardı
    ...
```

Bu sətirlər olmasa **hər** tranzaksiya alert olardı.

---

## 4. İki ciddi səhv və necə tapdıq

### Səhv 1 — `flush()` sırası (kod problemi)

**Simptom:** birinci import-da 77 alert, `NEW_COUNTRY` 73 dəfə.

**Diaqnoz sorğusu:**
```sql
SELECT unnest(rule_codes) AS rule, COUNT(*)
FROM alerts GROUP BY rule ORDER BY 2 DESC;
```

**Səbəb:** `db.flush()` `build_profile`-dan **əvvəl** idi. Yəni tranzaksiya bazaya düşürdü, profil isə onu görürdü. Hesabın profili yalnız **bir** tranzaksiyadan qurulurdu, qalan 4-ü demək olar həmişə «yeni ölkə» sayılırdı.

**Düzəliş — sıranı dəyişdik:**
```python
db.add(tx)
if account.id not in profiles:          # profil ƏVVƏLCƏ qurulur
    profiles[account.id] = build_profile(db, account.id)
db.flush()                              # SONRA tx bazaya düşür
```

`db.add()` INSERT göndərmir — ona görə bu anda `build_profile` yalnız **əvvəlki import-lardan** qalan datanı görür. Profil «keçmiş davranış» olmalıdır, indiki partiya yox.

### Səhv 2 — `NEW_COUNTRY` 41 dəfə (data problemi)

Kod düzəldi, amma rəqəm hələ yüksək idi.

**Səbəb kodda deyildi.** `FakeDataSource` ölkəni tamamilə təsadüfi seçirdi — hər tranzaksiya 10 ölkədən birini alırdı, hesabla heç bir bağlılığı yox idi. Real bankda müştəri demək olar həmişə eyni bir-iki ölkədə əməliyyat edir.

**Düzəliş — hər hesaba sabit «ev ölkəsi»:**

```python
HOME_COUNTRIES = ["AZ", "AZ", "AZ", "TR", "GE"]

def _home_country(self, account_no: str) -> str:
    digits = int(account_no[2:])                    # "AZ0007" → 7
    return HOME_COUNTRIES[digits % len(HOME_COUNTRIES)]
```

`fetch` içində: 15% xarici, 85% ev ölkəsi.

**`random` niyə işlətmirik:** ev ölkəsi **sabit** olmalıdır. `AZ0007` hesabı hər import-da eyni ölkəyə bağlı qalsın, yoxsa qayda yenə mənasız olar.

**Nəticə — üç mərhələ:**

| Mərhələ | NEW_COUNTRY | NIGHT_HOUR | HIGH_AMOUNT |
|---|---|---|---|
| flush səhvi ilə | 73 | 13 | 9 |
| flush düzəldi | 41 | 21 | 7 |
| ev ölkəsi bias-ı | **10** | 23 | 7 |

**Öyrənilən dərs:** anomaliya detektoru **datanın strukturuna bağlıdır**. Qayda düzgün ola bilər, data yanlış — və simptom eynidir. Ona görə əvvəlcə paylanmaya baxırsan, sonra koda.

---

## 5. LLM provayder zənciri

```
Groq (primary) → NVIDIA → Gemini → Cerebras
```

Dördü də **OpenAI-uyğun** endpoint verir, ona görə tək `openai` paketi kifayətdir — yalnız `base_url` və `api_key` dəyişir.

```python
PROVIDERS = [
    ("groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", settings.groq_api_key),
    ...
]

def chat(messages, json_mode=False) -> LLMResult:
    for name, base_url, model, api_key in PROVIDERS:
        if not api_key:
            continue                       # konfiqurasiya olunmayıb
        try:
            client = OpenAI(api_key=api_key, base_url=base_url)
            resp = client.chat.completions.create(...)
            text = resp.choices[0].message.content
            if json_mode:
                _safe_json_parse(text)      # YOXLAMA — nəticə saxlanmır
            return LLMResult(...)
        except Exception as e:
            print(f"[llm] {name} failed: {type(e).__name__}: {e}")
            continue
    raise LLMUnavailable("All providers failed")
```

**`json_mode` niyə burada parse edir:** provayderlərin JSON dəstəyi eyni deyil. Tək bir provayderin `response_format` parametrinə bel bağlamırıq — cavab JSON kimi oxunmursa, həmin provayderi uğursuz sayıb növbətiyə keçirik.

**`except Exception` — geniş tutmaq niyə düzgündür:** məqsəd xətanı təsnif etmək yox, növbəti provayderə keçməkdir. Hər xəta növü üçün ayrıca `except` kodu şişirdər. Log sətri hansı provayderin niyə sındığını göstərir.

### Fallback testi — real sınaq

`.env`-də `GROQ_API_KEY`-i qəsdən pozduq:

```
[llm] groq failed: AuthenticationError: Error code: 401 - Invalid API Key
nvidia meta/llama-3.3-70b-instruct 20310 | OK
```

**Rəqəmlərə diqqət:** Groq **1192 ms**, NVIDIA **20310 ms** — 17 dəfə fərq. Groq-un primary olmasının səbəbi budur.

Praktik nəticə: 20 saniyə interaktiv dashboard üçün uzundur. Ona görə əsaslandırma **fon prosesində** yaranıb keşdən oxunacaq (Sprint 4–5).

**Bu testi mütləq etmək lazımdır.** Çoxu fallback-i demo günü ilk dəfə sınayır.

---

## 6. Prompt engineering — ölçülmüş dövrə

Promptlar `app/prompts/` qovluğunda **fayl kimi** saxlanılır, koda hardcode edilmir. `_v1`, `_v2` şəkilçisi versiyalaşdırmaya imkan verir — köhnəsi qalır, müqayisə edə bilirsən.

### Toplu emal

10 tranzaksiya bir çağırışda. 100 ayrı çağırış = 2 dəqiqə + rate-limit; 10 çağırış = ~15 saniyə.

### v1 → v2 nəticələri

```sql
SELECT merchant, category, COUNT(*)
FROM transactions WHERE category IS NOT NULL
GROUP BY merchant, category ORDER BY merchant;
```

| Mağaza | v1 | v2 |
|---|---|---|
| Wolt | groceries 7, entertainment 2, other 1 | **dining 11** |
| Kontakt Home | utilities 9, transfer 2, other 2 | **electronics 9** |
| ATM Withdrawal | cash_withdrawal 11, transfer 2 | **cash_withdrawal 12** |
| Araz Supermarket | groceries 12, transfer 1 | **groceries 14** |

**v2-də iki dəyişiklik:**

1. Kateqoriya siyahısı genişləndi — `dining` və `electronics` əlavə olundu
2. **MCC bələdçisi** əlavə olundu (`5411 → groceries`, `5812 → dining`, ...)

**Əsas tapıntı:** problem promptun **ifadəsində** deyil, **kateqoriya siyahısında** idi. Siyahı mağaza dəstini əhatə etmirdi, LLM də ən yaxın uyğun olanı seçirdi — ona görə `Wolt` üç yerə bölünürdü.

**Confidence paylanması v2-də:**

| Kateqoriya | Say | avg confidence |
|---|---|---|
| cash_withdrawal | 12 | 0.94 |
| entertainment | 15 | 0.85 |
| groceries | 26 | 0.82 |
| other | 7 | **0.40** |

`other`-in aşağı confidence-i promptun düzgün işlədiyinin sübutudur: «Əmin deyilsənsə `other` seç və 0.5-dən aşağı ver» yazmışdıq. Model öz qeyri-müəyyənliyini dürüst bildirir.

**Bu cədvəli README-də saxla** — prompt engineering-in ölçülmüş dövrəsini göstərir və koddan qiymətlidir.

### Hallüsinasiyaya qarşı müdafiə

```python
by_id = {tx.id: tx for tx in batch}
for item in data["results"]:
    tx = by_id.get(item["id"])
    if not tx:
        continue                # LLM uydurma id qaytarıb
```

LLM sıranı dəyişə, element buraxa və ya uydurma `id` qaytara bilər. `id` üzrə lüğət qurub uyğunlaşdırırıq — **sıraya güvənmirik**.

---

## 7. Redis keşi — son məhsul meyarı #4

### Ölçülmüş nəticə

| Çağırış | `cached` | `latency_ms` |
|---|---|---|
| Soyuq (3 SQL aqreqasiyası) | `false` | **194** |
| İsti (Redis) | `true` | **<1** |

`cached` və `latency_ms` **cavabın içindədir** — keşin işlədiyini rəqəmlə göstərməyin ən sadə yolu.

### `cache.py` — dörd texniki qərar

**Singleton client:**
```python
_client: redis.Redis | None = None

def get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    return _client
```
Hər sorğuda yeni qoşulma yaratmaq bahalıdır.

**`decode_responses=True`** — Redis standart olaraq `bytes` qaytarır (`b'{"total": 5}'`).

**`json.dumps(..., default=str)`** — `Decimal` və `datetime` JSON-a çevrilmir. `default=str` çevirə bilmədiyini mətnə çevirir.

**`scan_iter`, `KEYS` yox** — `KEYS *` bütün bazanı bir anda gəzir və Redis-i **bloklayır**. `scan_iter` hissə-hissə gəzir. Production-da danışılmaz qayda.

### TTL vs invalidasiya — yoxlama sualının cavabı

**Sual:** `CACHE_TTL = 300` varsa, `cache_delete_prefix("fp:stats:")` niyə lazımdır?

**Cavab:** TTL olsaydı, import-dan sonra dashboard **5 dəqiqə köhnə rəqəm göstərərdi** — və heç bir səhv əlaməti olmazdı. İstifadəçi 200 görərdi, halbuki bazada 300 var. Bank monitorinqində analitik «yeni alert yoxdur» deyib gedərdi.

| Mexanizm | Nə üçün |
|---|---|
| **TTL** | Gözlənilməz dəyişikliklərə qarşı sığorta (məsələn kimsə DataGrip-dən əl ilə sətir silsə) |
| **İnvalidasiya** | Bildiyin dəyişikliyə dəqiq reaksiya |

İkisi bir-birini əvəz etmir — hər ikisi qalır.

---

## 8. Yeni Python anlayışları

| Anlayış | Harada | Nə edir |
|---|---|---|
| `@dataclass` | `AccountProfile`, `LLMResult` | `__init__`, `__repr__` avtomatik yazılır |
| Dict comprehension | `{severity: count for severity, count in rows}` | Siyahıdan lüğət qurur |
| `**` unpacking | `SummaryOut(**data, cached=True)` | Lüğəti açıb arqument kimi ötürür |
| `global` | `cache.py` singleton | Modul səviyyəsindəki dəyişəni dəyişir |
| Erkən qayıdış | `cache_get`, `summary` | Xüsusi halı əvvəldə kəsirsən, əsas axın girintisiz qalır |
| `db.execute().one()` | `_build_summary` | Bir neçə sütun qaytaran sorğu — `scalars` yox |
| `.is_(None)` | `categorizer.py` | SQL-də `IS NULL` — `== None` işləmir |
| `Path(__file__).parent` | `PROMPT_PATH` | Faylın öz yerindən nisbi yol |

**`db.execute()` vs `db.scalars()`:**

| Metod | Nə qaytarır |
|---|---|
| `db.scalars(stmt).all()` | Bir sütun — `Transaction` obyektləri, `country` dəyərləri |
| `db.execute(stmt).all()` | Bir neçə sütun, hər sətir tuple |
| `db.execute(stmt).one()` | Dəqiq bir sətir — tapılmasa xəta |

---

## 9. Yol boyu öyrənilən dərslər

| Problem | Səbəb | Dərs |
|---|---|---|
| `severity` bloku dövrün içində | Girinti | `db.commit()` səhvinin təkrarı — yekun hesablama dövrdən **sonra** |
| `if score >= 5.0` | `Decimal` vs `float` | `Decimal("5.0")` yaz — ardıcıllıq üçün |
| `if profile.known_countries is None` | `set()` ≠ `None` | Boş kolleksiya üçün `if not ...` |
| `for p in PROVIDERS` | Unpacking edilməyib | Tuple siyahısında `for a, b, c, d in ...` |
| `from openai import OpenAI, api_key` | Avtomatik idxal | **Təhlükəli** — `api_key` yoxlaması səhv dəyişənə baxırdı |
| `from pygments.styles import default` | Avtomatik idxal | 5-ci dəfə. `Settings → Auto Import` söndür |
| `key = get_client().get(key)` | Parametrin adı üzərinə yazılıb | İcazəlidir, amma səhv axtaranda vaxt yeyir |
| `setex(key, value)` | `ttl` çatmır | Metod imzasını yoxla |
| `return LLMResult(text, provider, model, latency_ms)` | Mövcud olmayan dəyişən adları | Açar sözlü arqument yaz: `provider=name` |
| Fayl iki dəfə yapışdırıldı | Köçürmə | Faylın sonuna bax |

---

## 10. Gündəlik əmrlər — Sprint 3-də əlavə olanlar

```bash
# LLM zəncirini sına
docker compose exec api python -c "from app.services.llm import chat; r = chat([{'role':'user','content':'Say OK'}]); print(r.provider, r.latency_ms, r.text)"

# Fallback testi: .env-də GROQ_API_KEY-i poz → up -d → yenidən sına

# Qayda paylanması
# SQL: SELECT unnest(rule_codes), COUNT(*) FROM alerts GROUP BY 1 ORDER BY 2 DESC;

# Kateqoriya keyfiyyəti
# SQL: SELECT merchant, category, COUNT(*) FROM transactions
#      WHERE category IS NOT NULL GROUP BY merchant, category ORDER BY merchant;

# Kateqoriyaları sıfırla (prompt v2 sınağı üçün)
# SQL: UPDATE transactions SET category=NULL, category_confidence=NULL, categorized_at=NULL;
```

---

## 11. Definition of Done — hamısı ✅

- Anomaliya qaydaları işləyir, `alerts` cədvəlində sətirlər var
- Qayda paylanması mənalıdır: NIGHT_HOUR 23, NEW_COUNTRY 10, HIGH_AMOUNT 7
- `GET /alerts` filtrlə işləyir, `GET /alerts/{id}` iç-içə cavab verir, 404 düzgündür
- 4 provayderli fallback zənciri qurulub və **real sınaqdan keçib**
- Kateqoriyalaşdırma işləyir, v1→v2 ölçülüb
- `GET /stats/summary` keşlənir: **194 ms → <1 ms**, invalidasiya işləyir ← **son məhsul meyarı #4**

---

## 12. Sprint 4-də nə gəlir (~11 saat — ən ağır sprint)

**Məqsəd:** RAG işləyir və mənbə göstərir. **Sprint 4-ün sonunda əsas axın tam bitir** — razılaşdırılmış şərt #3 («təhlükəsiz sıra»).

- Chunking — 900 simvol, 150 overlap, başlıq prefiksi ilə
- Embedding modeli — `multilingual-e5-small`, lokal, CPU
- `documents` və `doc_chunks` cədvəlləri + pgvector HNSW indeksi
- İkinci Alembic migrasiyası
- `POST /documents/ingest` — sənəd → chunk → embed → baza
- **Cross-retrieval** — iki kolleksiyadan ayrı-ayrı çəkmək, hər birindən ən azı 1 chunk zorla saxlamaq
- `POST /alerts/{id}/explain` — LLM əsaslandırması, `[R1]` `[P1]` istinadları ilə
- Eval dəsti — 10 sual + gözlənilən mənbə (razılaşdırılmış şərt #2)

**Sprint 3-dən daşınan biliklər:** `llm.chat()`, `_safe_json_parse`, `cache_get/set`, prompt fayl naxışı — hamısı Sprint 4-də birbaşa işlənəcək.
