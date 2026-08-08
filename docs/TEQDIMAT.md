# FinPulse+ — Təqdimat bələdçisi

> Bu sənəd müəllimə (və ya işəgötürənə) təqdimat üçündür.
> Texniki detal yox — **nə üçün var, kimə lazımdır, nə göstərmək lazımdır.**

---

## 1. Bir cümlə — əzbərlə

> **FinPulse+ bank monitorinq analitikinin şübhəli tranzaksiyanı sənədləşdirmə işini avtomatlaşdırır: sistem anomaliyanı tapır və onun hansı tənzimləyici qaydanı, hansı daxili proseduru pozduğunu mənbə göstərərək izah edir.**

Bunu 8 saniyəyə deyə bilməlisən. Qalan hər şey bunun üstündə qurulur.

---

## 2. Problem — real hekayə ilə başla

Təqdimatı **koddan yox, problemdən** başla. Belə de:

> «Bankın monitorinq şöbəsində analitik işləyir. Sistem ona gündə 50 şübhəli tranzaksiya göstərir. Analitik qaydanı **bilir** — gecə saatı, qeyri-adi məbləğ, yeni ölkə. Problem tapmaqda deyil.
>
> Problem **sənədləşdirmədədir**. Hər hadisə üçün yazmalıdır: bu tranzaksiya hansı AML qaydasının hansı maddəsini pozur, daxili prosedura görə növbəti addım nədir, kimə eskalasiya olunmalıdır. Bunun üçün 200 səhifəlik qaydalar toplusunu açıb müvafiq bəndi tapmalıdır.
>
> Bir hadisə 15 dəqiqə. 50 hadisə — bütün iş günü. Halbuki qərar özü 2 dəqiqəlik işdir.
>
> FinPulse+ məhz həmin 13 dəqiqəni götürür.»

**Bu, layihənin bütün mənasıdır.** Anomaliya tapmaq asandır — onu **əsaslandırmaq** çətindir.

---

## 3. Nə üçün AI lazımdır — və nə üçün lazım deyil

Bu, təqdimatın **ən güclü nöqtəsidir**. Çoxu «AI hər yerdə» deyir; sən əksini deyəcəksən:

| Hissə | AI işlədilir? | Niyə |
|---|---|---|
| Anomaliya tapmaq | **Xeyr** | Eyni tranzaksiya iki dəfə fərqli nəticə verməməlidir. Bank qərarı auditə açıq olmalıdır. Deterministik qaydalar. |
| Kateqoriyalaşdırma | **Bəli** | «Bravo Market» → `groceries`. Qayda yazmaq mümkün deyil, mağazalar minlərlədir. |
| Əsaslandırma yazmaq | **Bəli** | Sənədlərdən müvafiq bəndi tapıb insan dilində yazmaq — LLM-in əsl işi budur. |
| Sual-cavab | **Bəli** | «Neçə alert var?» → SQL. «Hansı qaydanı pozur?» → sənədlər. |

Bu cümləni de:

> «LLM-i hər yerə soxmadım. Anomaliya detektoru deterministikdir, çünki bank qərarı təkrarlana bilən olmalıdır. LLM yalnız orada işləyir ki, qayda yazmaq mümkün deyil.»

Bu, **mühəndis mühakiməsi** göstərir — kod yazmaq bacarığından qiymətlidir.

---

## 4. Demo skripti — 3 dəqiqə, addım-addım

Əvvəlcədən hazırla: `docker compose up -d`, brauzerdə `localhost:8000` açıq, sənədlər ingest olunub.

### 0:00 — 0:20 · Problem
Ekranı **açmadan** yuxarıdakı problem hekayəsini danış.

### 0:20 — 0:40 · Sistem qalxır
```
docker compose up -d
```
> «Bir əmr. Dörd konteyner: PostgreSQL pgvector ilə, Redis, n8n, FastAPI. Heç bir pullu bulud asılılığı yoxdur, hamısı lokal işləyir.»

### 0:40 — 1:00 · Dashboard
`localhost:8000` aç.

> «Üstdə ümumi mənzərə. Sağ tərəfdə diqqət edin — bu sorğu Redis-də keşlənir. İndi `bazadan` yazır, 194 millisaniyə. Yeniləyirəm — indi `keşdən`, 1 millisaniyədən az.»

Yenilə düyməsini bas, fərqi göstər. **Bu, ölçülmüş nəticədir, iddia deyil.**

### 1:00 — 1:20 · Alert siyahısı
> «Solda alert-lər, riskə görə sıralanıb. Hər birində hansı qaydaların pozulduğu görünür. Yuxarıdakı ən riskli olan iki qaydanı birdən pozub — gecə saatı və yeni ölkə.»

Ən yuxarıdakına klik.

### 1:20 — 2:10 · Əsas an — əsaslandırma
> «Bu, tranzaksiyanın təfərrüatlarıdır. İndi analitikin əl ilə edəcəyi işi göstərirəm.»

**«Niyə şübhəlidir?»** düyməsini bas. Gözlə.

> «Sistem iki ayrı sənəd kolleksiyasında axtarış apardı — tənzimləyici qaydalar və bankın daxili prosedurları. Hər ikisindən sitat gətirdi.
>
> Diqqət edin: mətndə `[R1]` və `[P1]` istinadları var. Aşağıda həmin mənbələr və oxşarlıq balları görünür. **Yəni sistem uydurmur — hansı sənədə əsaslandığını göstərir.**»

**Bu, təqdimatın zirvəsidir.** Burada dayan, izah et.

### 2:10 — 2:35 · Çat
Yuxarıdan **«Sual ver»**.

Birinci: `Neçə alert var?`
> «Bu, rəqəm sualıdır. Sistem onu SQL kimi təsnif etdi, sorğunu özü yazdı — sorğu ekranda görünür — və icra etdi. `SQL_QUERY` etiketinə diqqət edin, 1.7 saniyə.»

İkinci: `Gecə saatı əməliyyatları üçün tələb nədir?`
> «Bu isə qayda sualıdır. Eyni çat qutusu, amma indi sənədlərə getdi — `DOC_QUERY`. Router qərarı özü verir.»

Üçüncü: `Hava necədir?`
> «Sistem başa düşmədi və bunu **etiraf etdi** — `FALLBACK`. Uydurmadı.»

### 2:35 — 3:00 · Avtomatlaşdırma
n8n-i aç (`localhost:5679`).

> «Bunlar əl ilə çağırılmır. n8n cədvəl üzrə işə salır: hər 10 dəqiqə tranzaksiya çəkir, hər 15 dəqiqə kateqoriyalaşdırır. HTTP node-da 3 dəfə təkrar cəhd və ayrıca xəta qolu var — API sınsa sistem dayanmır.»

Bitir:
> «Hamısı `docker compose up` ilə qalxır. README-də quraşdırma və ölçülmüş nəticələr var.»

---

## 5. Ölçülmüş nəticələr — rəqəmlərlə danış

Təqdimatda **iddia yox, rəqəm** işlət. Bunları əzbərlə:

| Nə | Nəticə |
|---|---|
| Redis keşi | 194 ms → 1 ms-dən az |
| Sənəd təkrar yüklənməsi (hash yoxlaması) | 10 072 ms → 25 ms |
| Router: SQL yolu | 1.7 saniyə |
| Router: RAG yolu | 11 saniyə |
| LLM fallback: Groq vs NVIDIA | 1.2 s vs 20.3 s |
| Cross-retrieval eval | 10 sualdan 10-da hər iki kolleksiya |
| Kateqoriyalaşdırma v1→v2 | «Wolt» 3 fərqli kateqoriya → 1 |

Sonuncu ikisi xüsusilə güclüdür — **öz işini ölçmüsən**.

---

## 6. Nə soruşacaqlar — hazır cavablar

### «Bu, ChatGPT-yə sual verməkdən nə ilə fərqlənir?»
> «ChatGPT bizim sənədlərimizi görmür və uydura bilər. Burada cavab yalnız yüklənmiş sənədlərdən gəlir, hər cümlə mənbəyə bağlıdır, mənbələr bazada saxlanılır. Auditə açıqdır.»

### «Niyə anomaliya üçün AI işlətmədin?»
> «Çünki bank qərarı təkrarlana bilən olmalıdır. Eyni tranzaksiya bu gün alert olub sabah olmamalı deyil. Üstəlik regulator "niyə" soruşanda "model belə dedi" cavab deyil. Qaydalar açıq və çəkilidir.»

### «Data haradandır?»
> «Süni generatordan. Real bank datası əlçatan deyil. Amma generator təsadüfi deyil — hər hesaba sabit "ev ölkəsi" verilib, çünki ilk versiyada 100 tranzaksiyadan 73-ü "yeni ölkə" alert-i alırdı. Real müştəri davranışı ardıcıl olur, süni datada da bunu təqlid etməli oldum.»

**Bu cavab çox güclüdür** — problemi özün tapıb həll etdiyini göstərir.

### «Neçə sənəd var?»
> «Hazırda hər kolleksiyada bir nümunə sənəd. Sistem sənəd sayından asılı deyil — qovluğa yeni fayl atırsan, n8n tutur, chunk-lara bölür, embedding hesablayır. Hash yoxlaması sayəsində dəyişməyən fayl yenidən emal olunmur.»

### «Təhlükəsizlik?»
> «LLM SQL yazır, amma birbaşa icra olunmur. Dörd qat yoxlama var: yalnız SELECT, qadağan olunmuş açar sözlər, çox ifadə yoxlaması, məcburi LIMIT. Bilinən məhdudiyyət: hazırda sorğu yazma hüquqlu istifadəçi ilə qaçır — production-da ayrıca oxu-only istifadəçi olmalıdır. Bunu README-də qeyd etmişəm.»

**Məhdudiyyəti özün deməyin dəyəri var** — tapılmasını gözləmək əvəzinə.

### «Ən çətin nə oldu?»
Hazır hekayə: router problemi.
> «"Neçə alert var?" sualı sənədlərə gedirdi. Promptu təkmilləşdirdim — dəyişmədi. İki log sətri əlavə etdim və məlum oldu ki, router düzgün işləyirmiş: LLM SQL-i markdown blokuna bükürdü, mənim yoxlayıcım isə onu rədd edirdi. Səhv tamam başqa yerdə idi.»

Dərs: **əvvəlcə hansı mərhələdə səhv olduğunu tap, sonra düzəlt.**

---

## 7. Nə göstərmə

- Kodu sətir-sətir oxuma — heç kim dinləmir
- Bütün endpoint-ləri sadalama — 3-4 kifayətdir
- Texnologiya adlarını sadalama — nə üçün seçdiyini de
- Üzr istəmə («sadə oldu», «vaxt çatmadı») — nə etdiyini de, nə etmədiyini soruşanda de

---

## 8. Fərqləndirici üç şey

Digər tələbələrdə çox güman olmayacaq:

**1. Ölçülmüş nəticələr.** Keş fərqi, prompt v1 vs v2, retrieval eval. Çoxu «işləyir» deyir; sən rəqəm göstərirsən.

**2. İzah edilə bilən qərarlar.** Niyə pgvector, niyə deterministik qaydalar, niyə cross-retrieval. Hər birinin səbəbi var.

**3. Tapılmış və düzəldilmiş səhvlər.** `NEW_COUNTRY` 73 → 10 hekayəsi, router diaqnozu. Bunlar öyrənmə prosesinin sübutudur.

---

## 9. Son cümlə

Təqdimatı belə bitir:

> «Bu proyekt anomaliya tapmaq haqqında deyil — onu **əsaslandırmaq** haqqındadır. Fərq odur ki, birincisi qaydadır, ikincisi isə iş günüdür.»

---

## 10. Hazırlıq siyahısı — təqdimatdan əvvəl

- [ ] `docker compose up -d` işləyir, dörd konteyner qalxır
- [ ] Sənədlər ingest olunub (hər iki kolleksiya)
- [ ] Bazada ən azı 200 tranzaksiya və bir neçə `medium`/`high` alert var
- [ ] Ən azı bir alert iki qaydanı birdən pozur (demo üçün ən yaxşısı)
- [ ] Kateqoriyalaşdırma işlədilib (`category` sütunu dolu)
- [ ] `localhost:8000` və `localhost:5679` brauzerdə açıq tablar
- [ ] İnternet var (LLM çağırışları üçün)
- [ ] Groq açarı işləyir — əvvəlcədən bir `/ask` sınağı at
- [ ] README repo-da hazırdır
