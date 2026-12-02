# Design de funcționalitate: Colectarea prețurilor, cu progres salvat și recuperare după repornire

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

| Câmp | Valoare |
|------|---------|
| Tip document | RFC pentru o funcționalitate (nivel mediu) |
| Stare | Propus, pentru review |
| Cititori | Inginerii Market Data Collector și Dashboard Application |
| Document părinte | [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md), decizia ADR-1 |
| Domeniu | Sync-ul `latest_prices` în orele de tranzacționare. Lista de acțiuni, barele zilnice și calendarul folosesc același mecanism, dar nu sunt detaliate aici. |

---

## 1. Problema și de ce are nevoie de un design de nivel mediu

ADR-1 mută tot contactul cu furnizorul în **Market Data Collector**. Prin urmare,
prospețimea fiecărui preț afișat (CONS-1: ≤ 20 min) depinde doar de Collector.
Bugetul este mic: furnizorul întârzie ~15 min, așa că Collectorul are doar
**~5 minute** de toleranță pentru ~5.300 de acțiuni.

Funcționalitatea are nevoie de un design de nivel mediu deoarece:

- implică un sistem extern (Market Data Provider), două containere (Collector, Market Data Store) și efectul lor asupra Dashboard Application;
- are reguli de corectitudine: un preț nu poate merge înapoi în timp și doar un singur Collector poate scrie progresul;
- are defecțiuni reale: procesul cade la jumătatea unui ciclu, furnizorul răspunde 429 sau nu răspunde, commit-ul eșuează;
- există două soluții viabile, cu costuri diferite.

**Limita funcționalității:** de la timerul de 60 s până la commit-ul prețurilor validate
și al progresului. Citirea prețurilor de către Utilizatori (cache, replici) este în afara
documentului și este folosită doar ca efect observabil.

---

## 2. Cerințe funcționale

### MUST

- **C-1.** Cere prețurile tuturor acțiunilor active în loturi de câte 100 de simboluri (53 de loturi), într-un ciclu care începe la fiecare 60 s în orele de tranzacționare.
- **C-2.** Validează fiecare înregistrare: acțiune cunoscută și activă, `last_price > 0`, `provider_time` prezent, nu în viitor (toleranță 60 s) și mai nou decât cel stocat.
- **C-3.** Face commit, într-o singură tranzacție, pentru prețurile valide ale unui lot și pentru noua poziție din `SYNC_PROGRESS`.
- **C-4.** După repornire sau preluare, continuă de la poziția salvată, nu de la început.
- **C-5.** Respectă `Retry-After` la `429` și pune o pauză (backoff cu jitter) la timeout.
- **C-6.** Înregistrează fiecare rulare în `SYNC_RUN` (stare, număr de înregistrări, cod de eroare).

### MUST NOT

- **C-7.** Înlocuirea unui preț cu unul mai vechi (`provider_time` monoton pentru fiecare acțiune).
- **C-8.** Ștergerea sau anularea prețurilor acceptate la o eroare: ele îmbătrânesc normal și FreshnessPolicy le marchează.
- **C-9.** Scrierea progresului de către două instanțe de Collector în același timp.
- **C-10.** Mutarea poziției fără commit-ul datelor lotului.

---

## 3. Ținte de calitate

Condiție comună: orele de tranzacționare, ~5.300 de acțiuni active, furnizorul răspunde
în ≤ 5 s și acceptă ~1 cerere/s, Market Data Store (leader) funcționează.

| ID | Măsură | Țintă |
|----|--------|-------|
| SYNC-1 | Durata unui ciclu complet (53 de loturi) | p95 ≤ 45 s, deci ciclul următor nu se suprapune |
| SYNC-2 | `now − provider_time` în `LATEST_PRICE`, pentru acțiunile active | ≤ 17 min pentru ≥ 99% dintre acțiuni (lasă 3 min marjă până la limita de 20 min) |
| SYNC-3 | Timpul de la căderea Collectorului activ până la commit-ul primului lot de către altă instanță | ≤ 90 s |
| SYNC-4 | Loturi pierdute sau repetate cu date mai vechi după o repornire | 0 |

Calculul care leagă țintele:

```text
53 loturi × (≤ 0,6 s cerere + ≤ 0,2 s commit) ≈ 42 s / ciclu  → SYNC-1
întârziere furnizor 15 min + 1 ciclu (60 s) + cel mult 1 ciclu ratat ≈ 17 min  → SYNC-2
lease 30 s + pornire standby ≤ 30 s + primul lot ≤ 1 s ≈ 61 s ≤ 90 s  → SYNC-3
cerere către furnizor: 53 / 60 s ≈ 0,9 cereri/s (ipoteză: limita furnizorului ≥ 1/s)
```

---

## 4. Arhitectură și contracte

### 4.1. Container View pentru funcționalitate

```mermaid
flowchart LR
    mdp["Market Data Provider<br/>[External]<br/>Prețuri întârziate ~15 min"]

    subgraph pid["Personal Investment Dashboard: colectarea prețurilor"]
        cola["Market Data Collector A<br/>[Container: proces, activ]<br/>Ține lease-ul, rulează ciclul"]
        colb["Market Data Collector B<br/>[Container: proces, standby]<br/>Încearcă lease-ul la 10 s"]
        leader[("Market Data Store — leader<br/>[Container: DB]<br/>STOCK, LATEST_PRICE, SYNC_PROGRESS, SYNC_RUN")]
        replica[("Replici de citire ×3<br/>[Container: DB]")]
        app["Dashboard Application<br/>[Container: FastAPI]<br/>FreshnessPolicy"]
    end

    cola -->|"GET lot de 100 simboluri (cheie API, timeout 5 s)"| mdp
    cola -->|"Commit prețuri + poziție, condiționat de epoch"| leader
    colb -->|"Încearcă preluarea lease-ului"| leader
    leader -->|"Replicare asincronă"| replica
    app -->|"Citește prețuri + providerTime"| replica
```

Două instanțe de Collector rulează mereu, dar **doar cea care ține lease-ul** lucrează.
Cealaltă doar încearcă preluarea la fiecare 10 s.

### 4.2. Date și reguli de stare

`SYNC_PROGRESS` din Laboratorul 5 primește trei câmpuri noi pentru lease:

| Câmp | Tip | Sens |
|------|-----|------|
| `dataset`, `scope_key` | text, PK | ex. `latest_prices`, `US:all` |
| `position` | int | indexul următorului lot (0…52) |
| `cycle_started_at` | timestamp | începutul ciclului curent |
| `next_allowed_at` | timestamp | nu se cere furnizorului înainte de acest moment (429 / backoff) |
| `lease_owner` | text | ex. `collector-a` **(nou)** |
| `lease_until` | timestamp | lease-ul expiră dacă nu este reînnoit **(nou)** |
| `lease_epoch` | bigint | crește la fiecare preluare; servește ca fencing token **(nou)** |

**Reguli (invariante):**

1. **Un singur scriitor.** Preluarea lease-ului:
   ```sql
   UPDATE sync_progress
      SET lease_owner = :me, lease_until = now() + interval '30 s',
          lease_epoch = lease_epoch + 1
    WHERE dataset = 'latest_prices' AND scope_key = 'US:all'
      AND lease_until < now()
   RETURNING lease_epoch;
   ```
   Instanța reține `lease_epoch`. Lease-ul se reînnoiește la fiecare lot (+30 s).
2. **Fencing.** Fiecare commit de lot verifică epoch-ul. Dacă alt Collector a preluat
   lease-ul, `UPDATE` afectează 0 rânduri, tranzacția se anulează și vechiul Collector se oprește:
   ```sql
   UPDATE sync_progress SET position = :next, lease_until = now() + interval '30 s'
    WHERE dataset = 'latest_prices' AND scope_key = 'US:all' AND lease_epoch = :my_epoch;
   ```
3. **Preț monoton.** Upsert-ul unui preț este condiționat:
   ```sql
   INSERT INTO latest_price (...) VALUES (...)
   ON CONFLICT (stock_id) DO UPDATE SET ...
    WHERE latest_price.provider_time < EXCLUDED.provider_time;
   ```
   Repetarea unui lot este deci sigură (idempotentă): datele egale sau mai vechi nu schimbă nimic.
4. **Poziția se mută doar cu datele.** Regulile 2 și 3 rulează în aceeași tranzacție (C-3, C-10).
5. **Lot parțial invalid.** Înregistrările valide se salvează. Cele invalide se numără în
   `SYNC_RUN.error_code` / jurnal. Poziția avansează: o înregistrare greșită nu blochează celelalte 5.200.

**Tranziții `SYNC_RUN.status`:**

```text
running → succeeded        (toate cele 53 de loturi au commit)
running → rate_limited     (429; next_allowed_at = now + Retry-After)
running → timeout          (fără răspuns în 5 s; next_allowed_at = now + backoff cu jitter)
running → failed           (commit eșuat sau lease pierdut; poziția rămâne neschimbată)
```

### 4.3. Contractul cu furnizorul (din Laboratorul 3)

| Cerere | Răspuns folosit | Erori tratate |
|--------|-----------------|---------------|
| `GET /quotes?symbols=AAPL,MSFT,…` (100 simboluri, cheie API pe server) | `symbol, last, prevClose, open, high, low, volume, currency, providerTime` | `429` + `Retry-After`; `5xx`; timeout 5 s; simbol necunoscut în răspuns |

Contractul real (nume de câmpuri, limita de cereri) depinde de furnizorul ales — vezi
întrebarea deschisă Q-1.

---

## 5. Fluxuri

### 5.1. Calea normală: un ciclu

```mermaid
sequenceDiagram
    participant T as Timer (60 s)
    participant C as Collector A (lease epoch 7)
    participant DB as Market Data Store (leader)
    participant P as Market Data Provider

    T->>C: Pornește ciclul
    C->>DB: Citește SYNC_PROGRESS (position 0, next_allowed_at)
    C->>DB: INSERT SYNC_RUN (running)
    loop lot 0 … 52
        C->>P: GET lot de 100 simboluri
        P-->>C: 100 prețuri cu providerTime
        C->>C: Validează (C-2)
        C->>DB: BEGIN, upsert prețuri mai noi, position+1 WHERE epoch = 7, COMMIT
        DB-->>C: Commit OK (lease prelungit +30 s)
    end
    C->>DB: SYNC_RUN = succeeded, position = 0
```

**Punctul de succes:** commit-ul fiecărui lot. După commit, prețul este vizibil pe replici
după întârzierea de replicare și apoi în cache (TTL 15 s). Prospețimea afișată vine din
`providerTime`, nu din momentul commit-ului.

### 5.2. Defecțiune și recuperare: Collectorul cade la jumătatea ciclului

```mermaid
sequenceDiagram
    participant A as Collector A (epoch 7)
    participant DB as Market Data Store (leader)
    participant P as Market Data Provider
    participant B as Collector B (standby)

    A->>P: GET lot 27
    P-->>A: 100 prețuri
    A--xDB: Procesul cade înainte de COMMIT
    Note over DB: Tranzacția se anulează. position rămâne 27.
    Note over A,DB: Lease-ul expiră după ≤ 30 s
    B->>DB: UPDATE lease WHERE lease_until < now()
    DB-->>B: OK, epoch 8
    B->>DB: Citește position = 27
    B->>P: GET lot 27 (din nou)
    P-->>B: 100 prețuri
    B->>DB: COMMIT prețuri + position 28 WHERE epoch = 8
    Note over A: Dacă A revine și încearcă un commit cu epoch 7: 0 rânduri, rollback, A devine standby
```

Rezultatul vizibil pentru Utilizator: prețurile din loturile 27–52 sunt mai vechi cu cel
mult ~1,5 min. Ele rămân `delayed` (≤ 20 min). Niciun preț nu dispare și niciunul nu devine 0.

### 5.3. Alte defecțiuni

| Defecțiune | Comportament | Ce vede Utilizatorul |
|------------|--------------|----------------------|
| `429` cu `Retry-After: 120` | `SYNC_RUN = rate_limited`; `next_allowed_at = now + 120 s`; poziția rămâne | Prețurile îmbătrânesc ~2 min, rămân `delayed` |
| Timeout de 5 s | Backoff 10 s → 20 s → 40 s (max. 120 s) cu jitter ±20%; poziția rămâne | La fel; după > 20 min devin `stale` cu vârsta afișată |
| Furnizorul cade > 60 min | Collectorul încearcă cu backoff; nu șterge nimic | `Preț indisponibil` (> 60 min), niciodată 0 |
| Leader-ul DB este indisponibil | Commit-ul eșuează; `failed`; nu se cere furnizorului până la revenire | Citirile de pe replici continuă; prețurile îmbătrânesc |
| Un Collector „zombie” scrie după pierderea lease-ului | Fencing-ul pe `lease_epoch` respinge commit-ul | Nimic |

**Alertă:** `max(provider_time)` peste toate acțiunile mai vechi de 5 min în orele de
tranzacționare → alertă către inginerul Collector. Pragul lasă timp de reacție înainte de 20 min.

---

## 6. Soluții și decizie

Ambele soluții îndeplinesc C-1…C-10 și sunt comparate cu SYNC-1…SYNC-4.

### A. Un Collector activ cu lease și progres în baza de date

Descris mai sus: o instanță activă, una în standby, `SYNC_PROGRESS` cu lease și fencing
token, o tranzacție per lot.

### B. Coadă de joburi per lot și mai mulți workers

Un scheduler pune la fiecare 60 s 53 de joburi (`latest_prices`, lot N, `cycle_id`) într-o
coadă (de ex. Redis Streams cu consumer group). Trei workers iau joburi, cer lotul,
fac commit cu aceeași regulă de preț monoton, apoi confirmă (ACK) jobul. Un job neconfirmat
în 30 s este preluat de alt worker.

| Criteriu | A. Lease + progres în DB | B. Coadă de joburi |
|----------|--------------------------|--------------------|
| Recuperare după cădere | Standby preia lease-ul; continuă de la `position` (≤ 90 s) | Jobul neconfirmat este redat altui worker (~30 s) |
| Duplicate | Un lot se poate repeta o dată; regula `provider_time` îl face inofensiv | Joburi redate; aceeași regulă le face inofensive |
| Limita furnizorului | Un singur proces controlează ritmul și `Retry-After` | Trei workers trebuie să împartă o limită comună (rate limiter distribuit) |
| Furnizorul cade 30 min | Un singur `next_allowed_at`; nu se acumulează nimic | Se adună 30 × 53 = 1.590 de joburi vechi, care trebuie aruncate după `cycle_id` |
| Debit | ~0,9 cereri/s, suficient pentru 5.300 de acțiuni | Paralelism mare, care nu este necesar acum |
| Componente noi | 3 coloane în `SYNC_PROGRESS` | Coada (Redis persistent — Redis-ul actual nu are persistență), scheduler, rate limiter distribuit |

**Decizie: A.** Motivul decisiv: volumul este mic (0,9 cereri/s) și **limita furnizorului
este o resursă comună**, mai ușor de respectat de un singur proces care deține și ritmul,
și pauza. Coada din B ar rezolva o problemă de debit pe care nu o avem și ar adăuga o
problemă reală: joburi învechite când furnizorul cade.

**Consecință negativă:** colectarea nu se scalează orizontal. Dacă numărul de acțiuni sau
frecvența cresc mult (de ex. 30.000 de simboluri la 60 s ≈ 300 de loturi/min), un singur
proces nu mai încape în ciclu și trebuie împărțit pe `scope_key` (de ex. `US:nasdaq`,
`US:nyse`), fiecare cu propriul lease. În plus, o preluare durează până la 30 s plus pornirea.

### ADR-2: Colectarea prețurilor folosește un singur Collector activ, cu lease în baza de date

| Câmp | Înregistrare |
|------|--------------|
| Stare | Propus |
| Context | 53 de loturi/min, limită comună la furnizor, CONS-1 lasă ~5 min toleranță, recuperare necesară după cădere |
| Decizie | A: lease cu `lease_epoch` (fencing) în `SYNC_PROGRESS`, o tranzacție per lot, preț monoton |
| Alternativă | B: coadă de joburi per lot cu mai mulți workers |
| Consecințe | Puține componente noi și control simplu al limitei; în schimb, fără scalare orizontală și o preluare de până la ~90 s |

---

## 7. Pregătirea implementării și verificări

1. Migrare: `lease_owner`, `lease_until`, `lease_epoch` în `sync_progress`; condiția `provider_time` în upsert-ul `latest_price`.
2. Collector: buclă de lease (preluare, reînnoire, oprire la 0 rânduri), ciclu pe loturi, `SYNC_RUN`.
3. Rulează două instanțe (A activ, B standby) pe noduri diferite.
4. Metrici: `sync_cycle_seconds`, `sync_batches_total{status}`, `price_age_seconds` (p50, p99, max), `lease_takeovers_total`.

| Test | Pași | Rezultat așteptat |
|------|------|-------------------|
| Cădere la mijlocul ciclului | `kill -9` pe A la lotul 27 | B preia în ≤ 90 s, reia de la 27; niciun preț nu scade în timp (SYNC-3, SYNC-4) |
| Zombie | Pune A pe pauză (`SIGSTOP`) 40 s, apoi `SIGCONT` | Commit-ul lui A cu epoch vechi afectează 0 rânduri; A devine standby |
| Lot repetat | Rulează același lot de două ori | Al doilea commit nu schimbă `LATEST_PRICE` |
| Preț vechi de la furnizor | Răspuns simulat cu `providerTime` mai vechi | Înregistrare respinsă, contorizată ca invalidă |
| 429 | Furnizor simulat cu `Retry-After: 120` | Nicio cerere înainte de 120 s; `rate_limited` |
| Ciclu complet | 5.300 de simboluri simulate, latență 0,5 s | p95 ≤ 45 s (SYNC-1) |

---

## 8. Riscuri și întrebări deschise

| Risc | Efect | Răspuns | Responsabil |
|------|-------|---------|-------------|
| Ceasul Collectorului diferă de cel al DB | Lease-ul pare expirat prea devreme → două instanțe active | Folosește doar `now()` din DB pentru lease; fencing-ul pe epoch protejează scrierile oricum | Inginerul Collector |
| Furnizorul schimbă formatul sau trimite `providerTime` greșit | Prețuri respinse în masă → `stale` | Alertă pe procentul de înregistrări invalide > 5% per ciclu | Inginerul Collector |
| Ciclul depășește 60 s la vârf de latență a furnizorului | Ciclurile se suprapun sau se rup | Un singur ciclu activ per `scope_key`; ciclul următor începe doar după terminarea celui curent | Inginerul Collector |
| Lag-ul de replicare crește | Prețurile noi apar mai târziu pe replici | Prospețimea vine din `providerTime`, deci starea afișată rămâne corectă; monitorizează lag-ul | Inginerul backend |

| ID | Întrebare deschisă | Acțiune următoare | Responsabil | Când este necesar răspunsul |
|----|--------------------|-------------------|-------------|-----------------------------|
| Q-1 | Limita reală de cereri și dimensiunea maximă a lotului la furnizorul ales? | Citește contractul; test de 1 h la 53 de loturi/min | Inginerul Collector | **Înainte de acceptarea designului** — decide dacă 60 s și 100 de simboluri/lot sunt posibile |
| Q-2 | Ce toleranță acceptăm pentru `providerTime` în viitor (acum 60 s)? | Măsoară diferența de ceas față de furnizor timp de o zi | Inginerul Collector | Înainte de implementarea validării |
| Q-3 | Trebuie împărțit sync-ul pe burse de la început? | Decide după Q-1; dacă un ciclu > 45 s, împarte pe `scope_key` | Inginerul Collector | Înainte de lansarea limitată |
