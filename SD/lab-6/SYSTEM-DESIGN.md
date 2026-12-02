# Design de sistem: Personal Investment Dashboard

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

| Câmp | Valoare |
|------|---------|
| Tip document | Propunere pentru întregul sistem (nivel înalt) |
| Stare | Propus, pentru review |
| Cititori | Proprietarul produsului, echipa de inginerie |
| Bază | Laboratoarele 1–5 (produs, calitate, C4, scalare, model de date și API) |
| Document conex | [FEATURE-DESIGN.md](FEATURE-DESIGN.md): colectarea datelor de piață |

Termenii `MUST`, `SHOULD`, `MUST NOT` au sensul din RFC 2119 / RFC 8174.

---

## 1. Problema și domeniul de aplicare

Un Utilizator autentificat vrea să urmărească piața de acțiuni din SUA într-un singur loc:
ce se mișcă azi, cât costă o acțiune, cum a evoluat ea și ce acțiuni urmărește personal.

**Promisiunea produsului:** Dashboard-ul afișează prețuri întârziate de aproximativ
15 minute pentru acțiunile Nasdaq și NYSE. Fiecare preț arată **cât de vechi este**.
Un preț lipsă apare ca **indisponibil**, niciodată ca 0. Utilizatorul are o Watchlist
privată, pe care doar el o vede și o modifică.

| Element | Conținut |
|---------|----------|
| Actor | Utilizatorul autentificat (Browser, prin Web App) |
| Sisteme externe | **Market Data Provider** (prețuri, bare zilnice, listă de acțiuni), **Identity Provider** (autentificare, tokenuri JWT) |
| Obiective | Prezentarea pieței (Overview, trending), filtrare și căutare, detaliul acțiunii cu preț întârziat, istoricul zilnic, Watchlist privată |
| Obiective excluse | Tranzacționare sau mutare de bani; portofoliu și profit/pierdere (amânate); conversie valutară (totul în USD); recomandări, analiză tehnică, alerte; prețuri în timp real; ETF-uri, fonduri, acțiuni preferențiale, warrants |
| Constrângeri | Un singur furnizor de date, cu întârziere ~15 min și limită de cereri; ~5.300 de acțiuni (common + ADR); ore de tranzacționare NYSE/Nasdaq; fiecare Utilizator vede doar propria Watchlist |

---

## 2. Cerințe funcționale

### MUST

- **FR-1.** Afișează Overview-ul pieței SUA și listele trending (gainers, losers, most active), cu timpul datelor.
- **FR-2.** Permite filtrarea după bursă, sector, tip de instrument și căutarea după simbol sau nume, cu paginare.
- **FR-3.** Afișează detaliul unei acțiuni și ultimul preț acceptat, cu `providerTime` și starea `delayed`, `stale`, `at_close` sau `unavailable`.
- **FR-4.** Afișează istoricul zilnic al prețului pentru un interval de cel mult 10 ani.
- **FR-5.** Permite Utilizatorului să citească, să adauge și să elimine acțiuni din propria Watchlist (maximum 100).
- **FR-6.** Colectează datele de piață în fundal și păstrează doar datele validate.
- **FR-7.** Identifică proprietarul Watchlist-ului doar din token (`sub`), niciodată din corpul cererii.

### SHOULD

- **FR-8.** Arată ultima valoare cunoscută cu `refreshing: true` când Overview-ul se recalculează. Excepție: dacă nu există nicio copie, returnează `overview_unavailable`.
- **FR-9.** Pregătește cache-ul înainte de deschiderea pieței (08:50 ET).

### MUST NOT

- **FR-10.** Afișarea unui preț lipsă ca 0 sau a unui preț mai vechi de 60 de minute ca preț curent.
- **FR-11.** Apelarea furnizorului de date dintr-o cerere a Utilizatorului.
- **FR-12.** Dezvăluirea existenței sau a conținutului Watchlist-ului altui Utilizator (răspuns `404 watchlist_item_not_found`).
- **FR-13.** Confirmarea unei modificări a Watchlist-ului înainte ca scrierea să fie durabilă.

---

## 3. Calitate și volum de lucru

Volumul de referință este nivelul de **3.000 de Utilizatori concurenți** din Laboratorul 2.

| ID | Măsură | Țintă | Condiție de funcționare |
|----|--------|-------|-------------------------|
| LAT-1 | Latența citirii prețului unei acțiuni, în sistem | p95 ≤ 300 ms, p99 ≤ 1 s | 720 RPS pentru prețuri (600 × 1,2), dependențele funcționează |
| LAT-4 | Latența celor 6 citiri, văzută de Browser | p95 ≤ 2 s | Vârful de la deschidere: 1.030 citiri/s |
| AV-1 | Disponibilitate (minute utilizabile) | 99,9% → buget 8 min 49 s / 30 zile | Ore de tranzacționare, 09:00–16:00 ET |
| AV-2 | Disponibilitate | 99% → buget 5 h 43 min / 30 zile | Restul zilei |
| CONS-1 | Prospețimea prețului: `now − providerTime` | ≤ 20 min = corect („întârziat ~15 min”); 20–60 min = `stale`; > 60 min = `unavailable` | Ore de tranzacționare; în afara lor se afișează închiderea |
| CONS-2 | Read-your-writes pentru Watchlist | După o modificare confirmată, următoarea citire o arată sau returnează explicit indisponibil | Aceeași cerere a aceluiași Utilizator |
| THR-1 | Debit la deschiderea pieței | ≥ 1.030 citiri corecte/s | Fereastra de 10 s de la 09:30 ET |

**Ipoteze care trebuie confirmate:**

- Comportamentul Utilizatorilor (de exemplu, 20% citesc prețul în fiecare secundă) provine din estimări, nu din măsurători.
- Furnizorul livrează prețuri cu întârziere de ~15 min și acceptă ~1 cerere/s pentru loturi de 100 de simboluri.
- Capacitatea sigură este de 250 RPS pe instanță și de 400 RPS pe replică (vor fi confirmate prin testul k6).
- Stocarea nu este presiunea principală: ~511 MiB inițial, ~672 MiB după un an.

---

## 4. Arhitectură

### 4.1. System View (C4 System Context)

```mermaid
flowchart LR
    user["Utilizator autentificat<br/>[Person]"]
    pid["Personal Investment Dashboard<br/>[Software System]<br/>Piață, detalii acțiuni, istoric, Watchlist privată"]
    idp["Identity Provider<br/>[External System]<br/>Autentificare, tokenuri JWT"]
    mdp["Market Data Provider<br/>[External System]<br/>Prețuri întârziate, bare zilnice, listă de acțiuni"]

    user -->|"Citește piața, gestionează Watchlist (HTTPS)"| pid
    user -->|"Se autentifică"| idp
    pid -->|"Verifică tokenuri cu cheile publice (JWKS)"| idp
    pid -->|"Cere loturi de prețuri și referințe (HTTPS, cheie API)"| mdp
```

### 4.2. Container View (prezentare generală)

```mermaid
flowchart LR
    user["Utilizator<br/>[Person]"]
    idp["Identity Provider<br/>[External]"]
    mdp["Market Data Provider<br/>[External]"]

    subgraph pid["Personal Investment Dashboard"]
        web["Web App<br/>[Container: SPA]<br/>Ecrane, stări delayed/stale/unavailable"]
        td["Traffic Distributor<br/>[Container: L7 LB]<br/>TLS, round robin, limită 429"]
        app["Dashboard Application<br/>[Container: FastAPI, 4–10 instanțe]<br/>Auth, validare, citiri, FreshnessPolicy, Watchlist"]
        redis[("Shared Cache<br/>[Container: Redis]<br/>price:v1:*, overview:v1:*")]
        mds[("Market Data Store<br/>[Container: DB, 1 leader + 3 replici]<br/>Acțiuni, prețuri, istoric, progres sync")]
        uds[("User Data Store<br/>[Container: DB, primar + backup]<br/>Watchlists")]
        col["Market Data Collector<br/>[Container: proces de fundal]<br/>Sync programat, validare"]
    end

    user -->|"HTTPS"| web
    web -->|"/v1/* + Bearer token"| td
    td -->|"Distribuie cererile"| app
    app -->|"Citește valori din cache"| redis
    app -->|"Citește date acceptate (replici)"| mds
    app -->|"Citește și scrie Watchlist"| uds
    app -->|"Ia cheile JWKS"| idp
    col -->|"Cere loturi"| mdp
    col -->|"Scrie date validate și progresul (leader)"| mds
```

| Container | Responsabilitate | Nu face |
|-----------|------------------|---------|
| Web App | Afișează datele și stările lor; trimite tokenul | Nu calculează prospețimea |
| Traffic Distributor | TLS, distribuie cererile, verifică `/ready`, limitează 10 req/s per `sub` | Nu păstrează sesiuni |
| Dashboard Application | Verifică tokenul, validează intrarea, citește datele acceptate, calculează starea prețului, aplică regula proprietarului | Nu apelează furnizorul (FR-11) |
| Shared Cache (Redis) | Copii temporare: preț 15 s, Overview 120 s | Nu este sursă de adevăr; fără persistență |
| Market Data Store | Datele de piață acceptate și progresul colectării | Nu păstrează date private |
| User Data Store | Watchlists, cheie = `sub` din token | Nu are replici de citire (CONS-2) |
| Market Data Collector | Singurul care apelează furnizorul și scrie date de piață | Nu servește cereri ale Utilizatorilor |

### 4.3. Înregistrările care stabilesc starea importantă

| Stare | Înregistrarea care decide | Regulă |
|-------|---------------------------|--------|
| Prețul curent al unei acțiuni | `LATEST_PRICE` în Market Data Store (leader) | Se actualizează doar dacă `provider_time` este mai nou; cache-ul nu decide prospețimea |
| Prospețimea afișată | Calculată la fiecare citire din `providerTime` și `MARKET_SESSION` | Nu se stochează; nu vine din `cachedAt` |
| Unde a ajuns colectarea | `SYNC_PROGRESS` | Se mută doar în aceeași tranzacție cu datele lotului |
| Conținutul Watchlist-ului | `WATCHLIST_ITEM` în User Data Store | Succesul vine după commit-ul durabil |
| Identitatea Utilizatorului | Tokenul semnat de Identity Provider (`sub`) | Nu există tabel local de Utilizatori |

---

## 5. Fluxul principal și defecțiunile

Parcursul ales: **Utilizatorul deschide o acțiune și o adaugă în Watchlist**, la limita sistemului.

```mermaid
sequenceDiagram
    actor U as Utilizator
    participant IdP as Identity Provider
    participant PID as Personal Investment Dashboard
    participant MDP as Market Data Provider

    Note over PID,MDP: În fundal, la fiecare 60 s: PID cere loturi și păstrează doar datele validate
    PID->>MDP: Cere lot de prețuri
    MDP-->>PID: Prețuri cu providerTime

    U->>IdP: Autentificare
    IdP-->>U: Token JWT
    U->>PID: Deschide NVDA (detaliu + istoric)
    PID-->>U: Preț 182,40 USD, „întârziat ~15 min”, istoric
    U->>PID: Adaugă NVDA în Watchlist
    PID->>PID: Scrie durabil elementul (proprietar = sub)
    PID-->>U: 201 Adăugat
    U->>PID: Deschide Watchlist
    PID-->>U: Lista conține NVDA
```

**Punctul de succes:** commit-ul durabil al `WATCHLIST_ITEM` în User Data Store. Abia apoi
Utilizatorul primește `201` (sau `200` dacă acțiunea era deja în listă).

**Ce vede Utilizatorul când o dependență cade:**

| Dependență căzută | Rezultat vizibil |
|-------------------|------------------|
| Market Data Provider | Citirile continuă din datele acceptate. Prețul îmbătrânește: după 20 min devine „date vechi – actualizat acum X min”, după 60 min „Preț indisponibil”. Watchlist funcționează normal. |
| User Data Store | `503 watchlist_unavailable`. Nu se afișează o listă veche sau goală; nu se confirmă un succes fals. Prețurile funcționează. |
| Redis | Citirile merg direct la replici, limitate la 60 de cereri concurente per instanță. La depășire: `503` + `Retry-After: 2` și mesajul „Prețul nu este disponibil acum – reîncercăm automat”. |
| Identity Provider | Utilizatorii deja autentificați continuă cât timp tokenul și cheile JWKS din cache sunt valide. Autentificările noi eșuează. |

---

## 6. Soluții și decizie

Ambele soluții îndeplinesc FR-1…FR-7 și sunt comparate cu aceleași ținte.

### A. Colectare în fundal și citiri din datele acceptate (propunerea din Lab 3–4)

Market Data Collector cere la fiecare 60 s 53 de loturi de câte 100 de simboluri
(~0,9 cereri/s către furnizor), le validează și le scrie în Market Data Store.
Dashboard Application citește doar datele acceptate, prin L1 (2 s), Redis (15 s) și replici.

### B. Citire prin proxy la furnizor, cu cache

Nu există Collector. La un cache miss, Dashboard Application cere prețul direct de la
furnizor, îl validează, îl pune în Redis cu TTL 15 s și îl returnează. Istoricul și
lista de acțiuni se iau de la furnizor la cerere și se păstrează în cache.

| Criteriu | A. Colectare în fundal | B. Proxy cu cache |
|----------|------------------------|-------------------|
| Cum produce rezultatul | Citire din date validate, stocate | Citire din cache sau de la furnizor |
| LAT-1 (p95 ≤ 300 ms) | Citire locală (cache sau replică), fără apel extern | Un miss adaugă latența furnizorului (sute de ms, până la timeout 5 s) |
| Încărcarea furnizorului | Constantă: ~0,9 cereri/s, indiferent de numărul de Utilizatori | Crește cu traficul: 720 RPS pe prețuri, TTL 15 s, până la ~5.300 / 15 ≈ 350 cereri/s pe chei diferite; limita furnizorului este depășită la deschidere |
| CONS-1 (prospețime) | Garantată de colectare la 60 s + regula `provider_time` monotonă | Bună pentru acțiunile populare, dar o limită 429 de la furnizor blochează chiar citirile |
| Furnizorul cade (AV-1) | Citirile continuă; datele îmbătrânesc vizibil până la 60 min | Cache-ul expiră în 15 s, apoi prețurile devin indisponibile; un incident de 10 min consumă tot bugetul AV-1 |
| Cost | Un Collector, tabele de sync, ~511 MiB de stocare, replici | Mai puține componente, dar cost per cerere la furnizor și cotă mai mare |
| Risc principal | Collectorul se oprește și nu observă nimeni | Limita de cereri a furnizorului devine limita produsului |

**Decizie: A.** Motivul decisiv este că **încărcarea furnizorului nu depinde de numărul
de Utilizatori**: vârful de 1.030 citiri/s de la deschidere nu ajunge la furnizor, iar o
cădere a furnizorului nu oprește citirile.

**Consecință negativă:** prețul poate fi cu până la ~1 minut mai vechi decât ce are deja
furnizorul (ciclul de 60 s se adaugă celor ~15 min de întârziere), iar sistemul are un
container în plus (Collector) care trebuie monitorizat. Prospețimea lui devine o
responsabilitate a noastră; vezi [FEATURE-DESIGN.md](FEATURE-DESIGN.md).

### ADR-1: Datele de piață ajung la Utilizatori doar prin colectare în fundal

| Câmp | Înregistrare |
|------|--------------|
| Stare | Propus |
| Context | 720 RPS pe prețuri la vârf, un singur furnizor cu limită de cereri, AV-1 = 99,9%, CONS-1 ≤ 20 min |
| Decizie | A: Market Data Collector + citiri din Market Data Store; FR-11 interzice apelul la furnizor dintr-o cerere |
| Alternativă | B: proxy la furnizor cu cache Redis |
| Consecințe | Încărcare constantă a furnizorului și citiri izolate de căderile lui; în schimb, un ciclu de 60 s de întârziere în plus și un container care trebuie operat |

---

## 7. Riscuri și întrebări deschise

| Risc | Efect | Răspuns | Responsabil |
|------|-------|---------|-------------|
| Collectorul se oprește fără să fie observat | După 20 min toate prețurile devin `stale` → minutele nu mai sunt utilizabile pentru AV-1 | Alertă pe vârsta celui mai nou `provider_time` > 5 min; preluare automată prin lease (vezi feature) | Inginerul Collector |
| Furnizorul unic cade sau schimbă limita | Prețurile îmbătrânesc; nu există sursă alternativă | Contract cu limita scrisă; măsurarea zilnică a erorilor 429 | Proprietarul produsului |
| O cădere de 10 min la deschidere | Consumă tot bugetul AV-1 de 8 min 49 s | Scalare programată la 6 instanțe la 08:50 ET, prewarm al cache-ului, test k6 pe vârf | Inginerul backend |
| Cache gol după repornirea Redis la vârf | Replicile primesc tot traficul de 720 RPS | Limitator de 60 de citiri concurente per instanță; 3 replici × 400 = 1.200 RPS; prewarm cu `lock:prewarm` | Inginerul backend |

| Întrebare deschisă | Acțiune următoare | Responsabil | Când este necesar răspunsul |
|--------------------|-------------------|-------------|-----------------------------|
| Care este limita reală de cereri a furnizorului ales? | Citește contractul; testează 53 de loturi/min timp de o oră | Inginerul Collector | **Înainte de acceptarea designului** (decide dacă 60 s este posibil) |
| Comportamentul presupus al Utilizatorilor este corect? | Măsoară în lansarea limitată; repetă calculul RPS | Proprietarul produsului | Înainte de lansarea publică |
| Capacitatea reală per instanță și per replică | Test k6 constant-arrival-rate la 1.030 citiri/s | Inginerul backend | Înainte de stabilirea `minReplicas` |
| Este nevoie de un al doilea furnizor? | Estimează costul și diferențele de simboluri | Proprietarul produsului | Poate rămâne după lansare; nu blochează designul |
