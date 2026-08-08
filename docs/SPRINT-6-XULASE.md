# Sprint 6 — Xülasə və yekun

> FinPulse+ · Frontend və təhvil
> **Proyekt bitdi.** Son məhsulun 9 meyarından 9-u bağlandı.

---

## 1. Bu sprintdə nə edildi

| İş | Kim yazdı |
|---|---|
| Dashboard (alert siyahısı, əsaslandırma paneli, çat çekmecəsi) | AI-assisted, tam kod |
| README.md (ingiliscə, ölçülmüş nəticələrlə) | AI-assisted |
| ARCHITECTURE.md (ingiliscə, as-built) | AI-assisted |
| TEQDIMAT.md (demo skripti, sual-cavab) | AI-assisted |
| FastAPI static mount | Sən |

Frontend sənin danışılmaz qaydalarında «öyrənmədiyim hər şey AI-assisted» kateqoriyasındadır — ona görə tam kod verildi.

---

## 2. Frontend necə qoşuldu

Üç addım, build sistemi yoxdur:

**1.** `frontend/index.html` — tək fayl, vanilla HTML/CSS/JS

**2.** `docker-compose.yml`, `api` blokuna:
```yaml
      - ./frontend:/code/frontend
```

**3.** `app/main.py`, **ən sonda**:
```python
from fastapi.staticfiles import StaticFiles
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
```

**Niyə ən sonda:** `mount("/")` bütün yolları tutur. Router-lardan əvvəl yazsan, `/alerts` və `/docs` işləməyəcək — FastAPI qeydiyyat sırası ilə həll edir.

**Niyə React/Vite yox:** build addımı əlavə konteyner və `npm install` deməkdir. «`docker compose up` ilə hər şey qalxır» meyarı mürəkkəbləşərdi. Tək HTML faylı FastAPI tərəfindən birbaşa verilir.

**CORS problemi yoxdur** — səhifə və API eyni mənşədən (`localhost:8000`) gəlir. Frontend `fetch('/alerts')` yazır, tam ünvan lazım deyil.

---

## 3. Dizayn qərarları

### Konsol ≠ landing səhifəsi

| | Landing | Konsol (FinPulse+) |
|---|---|---|
| İstifadəçi | Yeni ziyarətçi | Gündəlik analitik |
| Vaxt | 10 saniyə | 8 saat |
| Məqsəd | İnandırmaq | Sürətli qərar |
| Dizayn | Böyük, effektli, hero | Sıx, tez oxunan |

Hero bölməsi və 3D mesh konsolda yer tutur, məlumat daşımır. Gmail, Jira, Bloomberg terminalı — heç birində məhsulun içində hero yoxdur.

**Landing ayrıca səhifə kimi qalır** (vaxt qalsa) — orada hero da, 3D də yerinə düşür.

### Rəng dili — risk vs sistem

Terrakota (`#D97757`) **yalnız üç yerdə**: loqo, əsas düymə, `[R1]` istinad çipləri.

Risk rəngləri ondan qəsdən aralandı:

| Səviyyə | Rəng | Niyə |
|---|---|---|
| `low` | boz-mavi `#6F8598` | rəng yoxdur = narahatlıq yoxdur |
| `medium` | qızılı-sarı `#E3BE3E` | terrakotadan daha sarı, daha parlaq |
| `high` | təmiz qırmızı `#D4413C` | narıncıdan uzaq |

**Problem:** əsas rəng narıncı olsa və `medium` kəhrəba qalsa, analitik «bu düymədir, yoxsa yüksək riskli alert?» sualını verər. Monitorinq konsolunda bu ciddi problemdir.

**Prinsip:** semantik rəng (risk) ilə brend rəngi (sistem) bir-birini basmamalıdır.

### Frontend-də tətbiq olunanlar

- **Skeleton yükləmə** — siyahı və stat strip üçün
- **Boş vəziyyət** — «bu filtrlə alert yoxdur», nə etmək lazım olduğu ilə
- **Xəta vəziyyəti** — «API cavab vermir, konteynerləri yoxlayın»
- **Toast bildirişləri** — import nəticəsi
- **Klaviatura** — siyahıda ox düymələri, `Esc` panelləri bağlayır
- **Mobil** — 900px-dən aşağıda detal paneli tam ekran overlay, «geri» düyməsi
- **`esc()` funksiyası** — bütün API məlumatı HTML-escape edilir

Sonuncusu təhlükəsizlik məsələsidir: `merchant` sahəsində `<script>` olsaydı, escape olmadan icra olunardı.

---

## 4. Sənədlər — hansı nə üçün

| Fayl | Dil | Kim üçün |
|---|---|---|
| `README.md` | İngiliscə | İşəgötürən — repo-nun üzü |
| `ARCHITECTURE.md` | İngiliscə | Texniki qiymətləndirən |
| `TEQDIMAT.md` | Azərbaycanca | Sən — demo hazırlığı |
| `SPRINT-N-XULASE.md` | Azərbaycanca | Sən — öyrənmə arxivi |

**Sprint xülasələri portfolio üçün deyil.** Onlar sənin «niyə belə etdik» arxivindir. İstəsən `docs/` qovluğuna yığ ki, repo kökü səliqəli görünsün.

**README-nin strukturu qəsdən belədir:** problem → əsas qərar → **ölçülmüş nəticələr** → texniki detal. Repo-nu açan adam 30 saniyədə rəqəmləri görür.

---

## 5. Son məhsul meyarları — 9/9

| # | Meyar | Sprint |
|---|---|---|
| 1 | `docker compose up` ilə hər şey qalxır | 1 |
| 2 | Postgres-də real data, SQLAlchemy ilə oxunur/yazılır | 2 |
| 3 | FastAPI endpoint-ləri işləyir, `/docs` Pydantic modellərini göstərir | 2 |
| 4 | Ağır sorğu Redis-də keşlənir, **fərq ölçülüb** (194 ms → <1 ms) | 3 |
| 5 | RAG işləyir və **mənbə göstərir** | 4 |
| 6 | n8n workflow error handling və retry ilə işləyir | 5 |
| 7 | Veb səhifə nəticəni vizual göstərir | 6 |
| 8 | README var | 6 |
| 9 | 3 dəqiqəlik demo skripti hazırdır | 6 |

**Razılaşdırılmış şərtlər:**

| # | Şərt | Nəticə |
|---|---|---|
| 1 | Sprint 2-nin sonunda ən azı 2 adapter işlək | ✅ `FakeDataSource`, `FileSource` |
| 2 | Cross-retrieval üçün 10 sual + gözlənilən mənbə | ✅ `eval/questions.yaml` |
| 3 | Sprint 4-ün sonunda əsas axın tam işləyir | ✅ import → alert → RAG |
| 4 | `PROGRESS.md` | ❌ keçildi — Git tarixçəsi əvəz etdi |

---

## 6. Bütün ölçülmüş nəticələr — bir yerdə

| Nə | Nəticə | Sprint |
|---|---|---|
| Redis keşi (soyuq → isti) | 194 ms → <1 ms | 3 |
| Sənəd ingest (soyuq model → isti → hash) | 10 072 → 141 → 25 ms | 4 |
| Router: SQL yolu | 1 765 ms | 5 |
| Router: RAG yolu | 11 000 ms | 5 |
| Router: fallback | 566 ms | 5 |
| LLM: Groq vs NVIDIA | 1 192 ms vs 20 310 ms | 3 |
| Cross-retrieval eval | both_collections 10/10 | 4 |
| Categorizer v1→v2 (Wolt) | 3 kateqoriya → 1 | 3 |
| Anomaliya balansı (NEW_COUNTRY) | 73 → 41 → 10 | 3 |
| Embedding (latın → əsl hərflər) | fərq 0.029 → 0.046 | 4 |

**Bu cədvəl portfolio-nun ən güclü hissəsidir.** Çoxu «işləyir» deyir; sən rəqəm göstərirsən.

---

## 7. Proyekt boyu tapılan üç əsl problem

Bunlar müsahibədə danışmağa dəyər — dərslikdə olmayan hallardır.

### 1. Data strukturu qaydanı mənasız edirdi

`NEW_COUNTRY` 100 tranzaksiyadan 73-ündə tetiklənirdi. **İki ayrı səbəb, eyni simptom:**

- **Kod:** `db.flush()` profil qurulmasından **əvvəl** idi — profil emal edilən tranzaksiyanın özünü görürdü. Sıra dəyişdi: 73 → 41.
- **Data:** generator ölkəni tamamilə təsadüfi seçirdi. Real müştəri coğrafi olaraq ardıcıldır. Hər hesaba sabit «ev ölkəsi» verildi (85%): 41 → **10**.

**Dərs:** anomaliya detektoru datanın paylanmasından asılıdır. Qayda düzgün ola bilər, data yanlış — simptom eynidir.

### 2. Router düzgün işləyirdi, səhv başqa yerdə idi

«Neçə alert var?» `DOC_QUERY` qaytarırdı. Prompt v2-yə keçirildi — dəyişmədi.

İki `print` sətri məsələni bağladı:

```
[router] 'Neçə alert var?' → {'route': 'SQL_QUERY', ...}
[sql] generated: '```sql\nSELECT COUNT(*) FROM alerts;\n```'
[sql] failed: UnsafeSQL: Only SELECT is allowed
```

LLM SQL-i markdown blokuna bükürdü, guard onu rədd edirdi. `except: return None` səbəbi udurdu.

**Dərs:** «nəticə səhvdir» → dərhal koda düzəliş etmə. Əvvəlcə **hansı mərhələdə** səhv olduğunu tap.

**Nəticə:** `except` bloklarında log qalır, uğurlu hallarınkı silinir.

### 3. Hərflər embedding keyfiyyətinə təsir edir

```
"gece saatinda supheli emeliyyat"   → fərq 0.029
"gecə saatında şübhəli əməliyyat"   → fərq 0.046
```

Latın transliterasiyası çoxdilli model üçün naməlum token ardıcıllığıdır.

**Dərs:** bütün sənədlər, suallar və eval dəsti əsl hərflərlə yazılır.

---

## 8. Bilinən məhdudiyyətlər — README-də açıq yazılıb

Bunları özün deməyin dəyəri var. Tapılmasını gözləmək əvəzinə.

| Məhdudiyyət | Niyə belədir |
|---|---|
| LLM SQL-i yazma hüquqlu istifadəçi ilə icra olunur | Production-da ayrıca read-only rol lazımdır |
| Reranker yoxdur | Eval harness məhz onun üçün qurulub |
| Hər kolleksiyada bir sənəd | Sistem sənəd sayından asılı deyil, sadəcə nümunə azdır |
| Obraz ~3 GB (`torch`) | CPU-only torch buildi ilə ~80% azala bilər |
| Deploy yoxdur | Pulsuz pillələr 3 GB qəbul etmir |

---

## 9. Nə qaldı (istəsən)

**Landing səhifəsi** — `frontend/landing.html`, `/` yolunda; konsol `/app`-a keçər. Hero, 3D, marketinq dili — orada yerinə düşür. Portfolio baxımından dashboard-ı bəzəməkdən faydalıdır. ~2 saat.

**CPU-only torch** — `requirements.txt`-ə:
```
--extra-index-url https://download.pytorch.org/whl/cpu
torch
```
Obraz 3 GB → ~800 MB. ~15 dəqiqə + rebuild.

**Reranker** — `cross-encoder/ms-marco-MiniLM-L-6-v2`, eyni eval dəsti ilə ölçülür. ~2 saat.

**Alembic filtri** — `migrations/env.py`-a `include_object` funksiyası əlavə et ki, HNSW indeksi hər `--autogenerate`-də silinmək istənilməsin. ~20 dəqiqə.

---

## 10. Vaxt

| Sprint | Plan | Mövzu |
|---|---|---|
| 1 | 6 s | Skelet və infrastruktur |
| 2 | 9 s | Data qatı və adapterlər |
| 3 | 8 s | Anomaliya və API |
| 4 | 11 s | RAG və əsaslandırma |
| 5 | 9 s | n8n və router |
| 6 | 6 s | Frontend və təhvil |
| | **~50 s** | 2 həftəlik büdcə: 60–70 s |

Bufer öyrənməyə getdi — hər TODO-nu özün yazdın, səhvləri birlikdə tapdıq. Bu, plandan geri qalmaq deyil; sənədin öz məqsədi bu idi.

---

## 11. Son söz

Proyekt **anomaliya tapmaq** haqqında deyil — onu **əsaslandırmaq** haqqındadır.

Birincisi qaydadır. İkincisi iş günüdür.

Təqdimatda bu cümlə ilə bitir.
