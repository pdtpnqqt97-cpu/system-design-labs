# Laboratorul 4: Scalează traseul de citire al Dashboard-ului

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

Aplic Lecția 5 pe Personal Investment Dashboard. În acest laborator:
- stabilesc câte instanțe Dashboard și câte replici de citire sunt necesare;
- aleg cum ajung cererile la instanțele pregătite;
- proiectez două citiri publice cu cache pe două niveluri: L1 în memoria locală și L2 în Redis.

### Ce păstrez și ce schimb față de laboratoarele anterioare

| Decizie anterioară | În Laboratorul 4 |
|--------------------|------------------|
| Cerințele de calitate din Laboratorul 2 (Stock price p95 ≤ 300 ms, orice citire ≤ 2 s, AV-1 = 99.9% în orele de tranzacționare, CONS-1 pentru actualitate, CONS-2 pentru Watchlist) | **Păstrate neschimbate.** |
| Limita sistemului și containerele din Laboratorul 3 | **Păstrate.** Adaug un **Traffic Distributor (L7)**, mai multe **instanțe Dashboard Application**, un **Redis** comun și **replici de citire** pentru Market Data Store. Niciun container nu primește responsabilități noi de produs. |
| Marja de capacitate de 10% din Laboratorul 2 | Pentru acest laborator folosesc marja de **20%** cerută. |
| Citirile Utilizatorilor nu apelează furnizorul (Laboratorul 3) | **Păstrat.** Cache-ul se umple din Market Data Store, niciodată direct de la furnizor. |

---

## 1. Scalează serviciul și rutează cererile

### 1.1 Numărul de instanțe Dashboard

```text
Ținta pentru prețuri  = 600 RPS x 1.20 = 720 RPS
Capacitatea sigură    = 250 RPS per instanță pregătită (test de încărcare, setările HPA din Lecția 5)

Fără defectare:  ceil(720 / 250) = ceil(2.88) = 3 instanțe

Cu pierderea unei instanțe, trebuie (N - 1) x 250 >= 720:
  N = 3  ->  2 x 250 = 500 RPS   <  720  (insuficient)
  N = 4  ->  3 x 250 = 750 RPS   >= 720  (suficient)

Minim: 4 instanțe Dashboard pregătite
```

**Pentru toate citirile (o verificare suplimentară):** ținta de 720 RPS acoperă doar prețurile. Dacă și celelalte citiri din Laboratorul 2 rulează pe aceleași instanțe, la deschiderea pieței subtotalul este 936 RPS. Presupun că au un cost asemănător, deși acest lucru trebuie măsurat. Atunci `936 x 1.20 = 1,123.2 RPS`. Trebuie `(N - 1) x 250 >= 1,123.2`, adică `N - 1 = 5` și **N = 6**. Pornesc cu **4** instanțe, pentru că aceasta este ținta cerută pentru prețuri. Setez HPA cu `minReplicas: 4` și `maxReplicas: 10`. Înaintea fiecărei deschideri a pieței (08:50 ET) cresc programat la **6**. Nu mă bazez pe cache ca să scad aceste numere.

```yaml
# Fragment: aceleași setări de resurse ca în Lecția 5, cu care s-a măsurat 250 RPS
spec:
  minReplicas: 4        # 720 RPS pentru prețuri, cu o instanță pierdută
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target: { type: Utilization, averageUtilization: 60 }
# + o scalare programată la 6 replici la 08:50 ET în zilele de tranzacționare (toate citirile, cu o instanță pierdută)
```

### 1.2 Distribuirea traficului: L7 + round robin

| Alegere | Motiv | Limita principală |
|---------|-------|-------------------|
| **Nivelul 7 (HTTP)** | Distribuitorul termină TLS și vede calea HTTP. Rutează `/v1/*` către Dashboard Application și servește fișierele statice ale Web App. Verifică `/ready` pe fiecare instanță și scoate din rutare instanțele care nu sunt pregătite. Poate aplica limite de rată per client (`429`). | Trebuie să decripteze HTTPS și să citească fiecare cerere, deci adaugă puțină latență și devine o componentă care trebuie la rândul ei să fie disponibilă: cel puțin 2 instanțe ale distribuitorului. |
| **Round robin** | Lecția și datele laboratorului spun că cererile de preț au costuri similare. Instanțele sunt identice și nu păstrează stare între cereri, deci orice instanță pregătită poate servi orice cerere. | Un număr egal de cereri nu înseamnă muncă egală: un Search sau un History poate costa mai mult decât un preț, iar o instanță lentă (dar încă „ready”) primește aceeași parte din trafic. Dacă testele arată diferențe mari, trec la **least connections**. |
| Nu folosesc **hash după IP** | Nu există sesiuni în memorie. Identitatea vine din tokenul trimis la fiecare cerere. | Ar concentra Utilizatorii din spatele aceluiași NAT pe o singură instanță, fără niciun beneficiu. |

### 1.3 Ce stare trebuie să supraviețuiască pierderii unei instanțe

| Stare | Unde stă | Dacă instanța se oprește |
|-------|----------|--------------------------|
| Watchlist-urile Utilizatorilor | **User Data Store** (durabil) | Altă instanță citește aceleași date. O adăugare confirmată nu se pierde. |
| Prețuri acceptate, istoric, date de referință, progresul sincronizării | **Market Data Store** (durabil, lider + replici) | Neafectate. |
| Copiile din cache L2 | Redis (comun, nedurabil) | Neafectate de oprirea unei instanțe Dashboard. Dacă Redis repornește, cache-ul se reconstruiește din Market Data Store. |
| Copiile din cache L1 | Memoria instanței | **Se pierd. Este acceptabil.** Următoarea cerere citește Redis sau sursa. |
| Cheile de semnare ale Identity Provider (copie locală) | Memoria instanței | Se pierd. Instanța nouă le descarcă din nou de la pornire. |
| Datele cererii curente (câmpuri, token validat) | Memoria instanței | Cererea în curs poate eșua. Browserul o reîncearcă și cererea ajunge la altă instanță. O citire este sigur de reîncercat, iar adăugarea în Watchlist este idempotentă. |

Nicio instanță nu ține sesiuni, coșuri sau scrieri neconfirmate doar în memorie.

---

## 2. Scalează Market Data Store

```text
Citiri publice de preț (fără nicio presupunere despre rata de găsire în cache) = 720 RPS
Capacitate per replică de citire = 400 RPS. Liderul NU intră în calcul.

Fără defectare:  ceil(720 / 400) = ceil(1.8) = 2 replici
Cu pierderea unei replici, trebuie (R - 1) x 400 >= 720:
  R = 2  ->  1 x 400 = 400   <  720  (insuficient)
  R = 3  ->  2 x 400 = 800   >= 720  (suficient)

Market Data Store: 1 lider de scriere + 3 replici de citire
```

- **Liderul** primește doar scrierile Market Data Collector (date acceptate și progresul sincronizării) și citirile care au nevoie de cea mai recentă valoare a sa, adică citirea progresului de către Collector.
- **Replicile** primesc toate citirile publice ale Utilizatorilor. Replicarea este **asincronă**, deci o replică poate rămâne în urmă câteva secunde. Este acceptabil, pentru că limita CONS-1 este de 20 de minute de la `provider_time`, iar `provider_time` este copiat odată cu prețul. O replică întârziată arată un preț puțin mai vechi, dar **corect etichetat**.
- **User Data Store** rămâne un singur nod primar, cu copie de rezervă. Are puține citiri (30 RPS pentru Watchlist la 3,000 de Utilizatori), iar regula „citește propriile scrieri” (CONS-2) cere să citească de unde s-a scris.

### Container View actualizat

```mermaid
flowchart LR
    user["👤 Authenticated User"]
    provider["Market Data Provider<br/>[External System]"]
    idp["Identity Provider<br/>[External System]"]

    subgraph pid["Personal Investment Dashboard - scaled runtime"]
        web["Web App<br/>[SPA in Browser]"]
        lb["Traffic Distributor<br/>[L7, TLS, round robin,<br/>/ready checks, 429 limits]<br/>2 instances"]

        subgraph apps["Dashboard Application - 4 ready instances (HPA 4-10)"]
            app1["Instance 1<br/>[L1 cache]"]
            app2["Instance 2<br/>[L1 cache]"]
            app3["Instance 3<br/>[L1 cache]"]
            app4["Instance 4<br/>[L1 cache]"]
        end

        redis[("Redis<br/>[Shared L2 cache,<br/>no persistence]")]
        userdb[("User Data Store<br/>[Primary + backups]")]
        collector["Market Data Collector<br/>[Background process]"]

        subgraph mds["Market Data Store - one logical database"]
            leader[("Write leader")]
            subgraph replicas["Read replicas - 3 x 400 RPS"]
                r1[("Read replica 1")]
                r2[("Read replica 2")]
                r3[("Read replica 3")]
            end
        end
    end

    user -->|"Uses the Dashboard"| web
    user -->|"Signs in"| idp
    web -->|"HTTPS /v1 requests with token"| lb
    lb -->|"Selects a ready instance"| app1
    lb -->|"Selects a ready instance"| app2
    lb -->|"Selects a ready instance"| app3
    lb -->|"Selects a ready instance"| app4

    apps -->|"GET / SET public cache keys"| redis
    apps -->|"Public market reads on cache miss,<br/>bounded, any replica"| replicas
    apps -->|"Owner-only Watchlist reads and writes"| userdb
    apps -->|"Fetch token signing keys"| idp

    leader -->|"Streams changes asynchronously"| replicas
    collector -->|"Requests data with server credentials"| provider
    collector -->|"Writes accepted data and progress,<br/>reads progress"| leader
```

---

## 3. Pune în cache două citiri publice

Am ales două citiri care **nu conțin date private**:

1. **Stock price** (cazul obligatoriu). Are 600 RPS și multe cereri repetate pentru aceleași simboluri populare.
2. **Overview: Stocks în tendințe** (cele mai mari creșteri, cele mai mari scăderi, cele mai active). Este **identic pentru toți Utilizatorii**. Are 70 RPS în regim stabil și încă 90 RPS la deschidere, iar fiecare calcul parcurge ~5,300 de prețuri.

**Regulă comună:** vechimea afișată Utilizatorului se calculează **întotdeauna din `providerTime`** prin FreshnessPolicy, la fiecare citire. Valoarea din cache **nu** conține eticheta „întârziat / vechi / indisponibil”. Astfel, o copie din cache nu poate face un preț vechi să pară nou. `cachedAt` spune doar când a fost făcută copia.

### 3.1 Caz 1 — Stock price (TTL simplu)

**Munca repetată eliminată:** fără cache, fiecare din cele 600 de cereri pe secundă face o interogare pe o replică pentru un rând care se schimbă cel mult o dată la 60 de secunde (ritmul sincronizării). Simbolurile populare (de exemplu AAPL, NVDA, TSLA) sunt citite de sute de ori între două sincronizări.

| Decizie | Contract |
|---------|----------|
| **Cheie și valoare** | Cheie: `price:v1:{SYMBOL}`, de exemplu `price:v1:AAPL`. Simbolul este singura intrare care schimbă rezultatul. Valoare (JSON): `symbol`, `price`, `previousClose`, `currency`, `providerTime`, `acceptedAt`, `cachedAt`. **Fără** ID de Utilizator, token sau date din Watchlist. |
| **Sursă** | Rândul din `latest_prices` + `stocks` din Market Data Store, citit de pe o **replică de citire**. Poate reconstrui oricând un cache gol. |
| **Durată de viață L1** | **2 secunde** în memoria fiecărei instanțe, maximum 10,000 de intrări (LRU). |
| **Actualitate** | **TTL simplu.** Copia este folosită cât timp `now - cachedAt <= 15 s` (Redis `EX 15`; L1 doar 2 s din acest interval). După expirare, copia nu mai este folosită și se citește sursa. Nu servesc copii expirate, pentru că prețul trebuie să „pară imediat” și citirea sursei costă puțin (un singur rând). Peste asta se aplică regula de produs CONS-1 pe `providerTime`: ≤ 20 min „întârziat”, 20–60 min „date vechi”, > 60 min „indisponibil”. |
| **Rezultat la defectare** | **L1 pierdut** → se citește Redis, fără efect vizibil. **Redis gol sau indisponibil** → se citește replica, prin accesul de rezervă limitat (3.3); Utilizatorul nu observă nimic dacă există capacitate. **Replica nu răspunde, dar există o copie validă în cache** → se servește copia (≤ 15 s). **Sursa indisponibilă și nicio copie validă** → `503`, iar Utilizatorul vede „Prețul nu este disponibil acum”, **niciodată 0** și niciodată un preț inventat. |

```mermaid
sequenceDiagram
    actor User as Authenticated User
    participant App as Dashboard Application (instance)
    participant L1 as L1 local memory
    participant Redis
    participant Replica as Market Data Store (read replica)

    User->>App: GET /v1/stocks/AAPL/price
    App->>L1: Get price:v1:AAPL
    alt L1 hit (cachedAt <= 2 s)
        L1-->>App: Price JSON
        App->>App: FreshnessPolicy labels using providerTime
        App-->>User: 200 price, providerTime, state
    else L1 miss
        App->>Redis: GET price:v1:AAPL
        alt Redis hit (key not expired, cachedAt <= 15 s)
            Redis-->>App: Price JSON
            App->>L1: Store copy for 2 s (cachedAt unchanged)
            App->>App: FreshnessPolicy labels using providerTime
            App-->>User: 200 price, providerTime, state
        else Redis miss or Redis unavailable
            Redis-->>App: nil or error
            App->>App: Take a slot from the bounded source-read limiter
            alt Limiter has capacity
                App->>Replica: Read latest accepted price for AAPL
                alt Source read succeeds
                    Replica-->>App: Row with providerTime
                    App->>Redis: SET price:v1:AAPL JSON EX 15 (skip if Redis is down)
                    App->>L1: Store copy for 2 s
                    App->>App: FreshnessPolicy labels using providerTime
                    App-->>User: 200 price, providerTime, state
                else Source unavailable or 2 s deadline expires
                    Replica--xApp: Error or timeout
                    App-->>User: 503 price_unavailable - "Price not available right now"
                end
            else Limiter full (safe fallback capacity used up)
                App-->>User: 503 price_unavailable with Retry-After 2 - no number shown
            end
        end
    end
```

### 3.2 Caz 2 — Overview: Stocks în tendințe (stale-while-revalidate)

**Munca repetată eliminată:** fiecare cerere Overview ar sorta toate cele ~5,300 de prețuri acceptate ca să găsească top 20 creșteri, top 20 scăderi și cele mai active. Rezultatul este **același pentru toți** și se schimbă doar după o sincronizare (o dată la 60 s). Cu cache, calculul se face o dată la ~30 s în loc de 70–160 de ori pe secundă.

| Decizie | Contract |
|---------|----------|
| **Cheie și valoare** | Cheie: `overview:v1:{MARKET}`, de exemplu `overview:v1:US`. Piața este singura intrare. Valoare (JSON): `market`, `sessionState`, `sourceProviderTime` (cel mai nou `providerTime` folosit), listele `gainers`, `losers` și `mostActive` (fiecare element cu `symbol`, `price`, `changePct` sau `volume` și **propriul `providerTime`**), `stockCount`, `cachedAt`. Fără date de Utilizator. |
| **Sursă** | Calcul din `latest_prices` + `stocks` pe o **replică de citire**. Ordonare: `changePct` descrescător (gainers), crescător (losers), `volume` descrescător (most active); egalitățile se departajează după `symbol`. Include doar Stocks active, cu preț corect (≤ 20 min în orele de tranzacționare). |
| **Durată de viață L1** | **5 secunde**, o singură intrare per piață. |
| **Actualitate** | **Stale-while-revalidate.** **Actual:** `now - cachedAt <= 30 s` → se returnează direct. **Învechit permis:** 30 s < vârstă ≤ 120 s → se returnează imediat cu `refreshing: true` și vârsta copiei, apoi se pornește **o singură** reîmprospătare în fundal. Lacătul Redis `SET lock:refresh:overview:v1:US <instanță> NX EX 10` previne ca 4–6 instanțe să recalculeze în același timp. **Expirat:** după 120 s (Redis `EX 120`), cheia dispare și nu mai poate fi folosită. O reîmprospătare eșuată **nu prelungește** limita de 120 s. |
| **Rezultat la defectare** | **L1 pierdut** → Redis. **Redis indisponibil** → calcul pe replică, limitat la **un calcul simultan per instanță**; celelalte cereri ale aceleiași instanțe așteaptă rezultatul lui, cel mult 300 ms. **Reîmprospătare eșuată** → Utilizatorul vede în continuare lista cu „actualizare în curs”, dar numai până la 120 s. **Nicio copie validă și sursa indisponibilă** → `503`. Utilizatorul vede „Overview temporar indisponibil”, iar restul Dashboard-ului (prețuri, Watchlist) continuă să funcționeze. |

```mermaid
sequenceDiagram
    actor User as Authenticated User
    participant App as Dashboard Application (instance)
    participant L1 as L1 local memory
    participant Redis
    participant Replica as Market Data Store (read replica)

    User->>App: GET /v1/market/overview?market=US
    App->>L1: Get overview:v1:US
    alt L1 hit (age <= 5 s)
        L1-->>App: Overview JSON
        App-->>User: 200 Overview, refreshing = false
    else L1 miss
        App->>Redis: GET overview:v1:US
        alt Redis fresh hit (age <= 30 s)
            Redis-->>App: Overview JSON
            App->>L1: Store copy for 5 s
            App-->>User: 200 Overview, refreshing = false
        else Redis allowed stale hit (30 s < age <= 120 s)
            Redis-->>App: Old Overview JSON
            App-->>User: 200 old Overview, refreshing = true, age 75 s
            App->>Redis: SET lock:refresh:overview:v1:US instance-2 NX EX 10
            alt Lock acquired
                Redis-->>App: OK
                App->>Replica: Recompute gainers, losers, most active
                alt Refresh succeeds
                    Replica-->>App: New lists with providerTime per item
                    App->>Redis: SET overview:v1:US JSON EX 120
                    App->>L1: Store copy for 5 s
                else Refresh fails in background
                    Replica--xApp: Error or timeout
                    Note over App,Redis: Keep old copy. It still expires at 120 s.<br/>Next request after 10 s may try the lock again
                end
            else Another instance holds the lock
                Redis-->>App: nil
                Note over App: Do nothing, the other instance refreshes
            end
        else Miss in L1 and Redis (or Redis unavailable)
            Redis-->>App: nil or error
            App->>Replica: Compute Overview (max 1 concurrent per instance)
            alt Source read succeeds
                Replica-->>App: Lists with providerTime per item
                App->>Redis: SET overview:v1:US JSON EX 120 (skip if Redis is down)
                App->>L1: Store copy for 5 s
                App-->>User: 200 Overview, refreshing = false
            else Source unavailable
                Replica--xApp: Error or timeout
                App-->>User: 503 overview_unavailable - "Overview temporarily unavailable"
            end
        end
    end
```

### 3.3 Încărcarea în avans și accesul de rezervă la sursă

**Ce încarc în avans** (un set limitat):

| Când | Chei | Limită |
|------|------|--------|
| **08:50 ET**, în fiecare zi de tranzacționare, înainte de fereastra care începe la 09:00 și de deschiderea de la 09:30 | `overview:v1:US` (1 cheie) + `price:v1:{SYMBOL}` pentru **cele mai folosite 500 de simboluri**: cele mai multe apariții în Watchlist-uri, la care se adaugă cele mai vizualizate în ziua precedentă | Cel mult **501 chei**; încărcare cu cel mult **50 de citiri pe secundă pe sursă** (~10 s), ca să nu concureze cu traficul real |
| **După o recuperare** (Redis repornit sau gol, deschis în orele de tranzacționare) | Același set de 501 chei | Aceeași limită de 50 de citiri/s; pornește o singură instanță, prin lacătul `lock:prewarm` (`SET NX EX 60`) |

Cheile de preț au TTL de 15 s. Încărcarea în avans pentru prețuri ajută doar dacă se repetă: între 08:50 și 09:35 un job reîmprospătează aceleași 500 de chei la fiecare 10 s. La 09:35 se oprește, iar traficul real menține cheile populare.

**Accesul de rezervă la sursă (când cache-ul nu ajută):**

- Fiecare instanță are un **limitator de concurență** pentru citirile pe replici: cel mult **60 de citiri simultane**. Peste limită, o cerere așteaptă cel mult **300 ms** un loc liber.
- Capacitatea totală este dimensionată să suporte și un cache complet gol: 3 replici x 400 = 1,200 RPS. Cu o replică pierdută rămân 800 RPS ≥ 720 RPS de prețuri. Overview nu poate consuma mai mult de un calcul simultan pe instanță.
- **Încărcare în avans incompletă:** cheile lipsă urmează traseul normal pentru valori lipsă (citire limitată din sursă). Utilizatorul vede prețul ceva mai lent, dar **corect**.
- **Capacitate de rezervă epuizată** (limitatorul plin peste 300 ms): Dashboard-ul returnează `503` cu `Retry-After: 2`. Utilizatorul vede **„Prețul nu este disponibil acum – reîncercăm automat”**. Web App reîncearcă o singură dată după 2 s. Nu se afișează un număr vechi neetichetat sau zero.

---

## 4. Implementează traseul cache-ului Redis prin comenzi

Am instalat Redis 7.0.15 și l-am pornit **fără persistență** (`--save "" --appendonly no`), exact ca în arhitectura propusă. Transcrierile de mai jos sunt **rulate efectiv** cu `redis-cli`, pe 5 noiembrie 2026. Valorile de preț sunt exemple; marcajele `cachedAt` sunt momentele reale ale comenzilor.

### 4.1 Caz 1 — Stock price

```text
127.0.0.1:6379> PING
PONG
127.0.0.1:6379> GET price:v1:AAPL
(nil)
```

> Valoarea lipsește din cache. Dashboard-ul citește rândul AAPL din `latest_prices` de pe o replică (traseul „Redis miss” din diagrama 3.1), apoi completează Redis:

```text
127.0.0.1:6379> SET price:v1:AAPL '{"symbol":"AAPL","price":"271.40","previousClose":"268.95","currency":"USD","providerTime":"2026-11-04T21:00:00Z","acceptedAt":"2026-11-04T21:01:05Z","cachedAt":"2026-11-05T03:26:05Z"}' EX 15
OK
127.0.0.1:6379> GET price:v1:AAPL
"{\"symbol\":\"AAPL\",\"price\":\"271.40\",\"previousClose\":\"268.95\",\"currency\":\"USD\",\"providerTime\":\"2026-11-04T21:00:00Z\",\"acceptedAt\":\"2026-11-04T21:01:05Z\",\"cachedAt\":\"2026-11-05T03:26:05Z\"}"
127.0.0.1:6379> TTL price:v1:AAPL
(integer) 15
127.0.0.1:6379> TTL price:v1:AAPL
(integer) 12
```

Valoarea JSON stocată:

```json
{
  "symbol": "AAPL",
  "price": "271.40",
  "previousClose": "268.95",
  "currency": "USD",
  "providerTime": "2026-11-04T21:00:00Z",
  "acceptedAt": "2026-11-04T21:01:05Z",
  "cachedAt": "2026-11-05T03:26:05Z"
}
```

### 4.2 Caz 2 — Overview (Stocks în tendințe)

```text
127.0.0.1:6379> GET overview:v1:US
(nil)
```

> Valoarea lipsește din cache. Dashboard-ul calculează Overview pe o replică (traseul „Miss in L1 and Redis” din diagrama 3.2), apoi completează Redis:

```text
127.0.0.1:6379> SET overview:v1:US '{"market":"US","sessionState":"closed","sourceProviderTime":"2026-11-04T21:00:00Z","gainers":[{"symbol":"NVDA","price":"201.12","changePct":"4.31","providerTime":"2026-11-04T21:00:00Z"},{"symbol":"AMD","price":"256.70","changePct":"3.85","providerTime":"2026-11-04T21:00:00Z"}],"losers":[{"symbol":"INTC","price":"38.02","changePct":"-2.94","providerTime":"2026-11-04T21:00:00Z"}],"mostActive":[{"symbol":"TSLA","price":"452.10","volume":98123400,"providerTime":"2026-11-04T21:00:00Z"}],"stockCount":5273,"cachedAt":"2026-11-05T03:26:08Z"}' EX 120
OK
127.0.0.1:6379> GET overview:v1:US
"{\"market\":\"US\",\"sessionState\":\"closed\",\"sourceProviderTime\":\"2026-11-04T21:00:00Z\",\"gainers\":[{\"symbol\":\"NVDA\",\"price\":\"201.12\",\"changePct\":\"4.31\",\"providerTime\":\"2026-11-04T21:00:00Z\"},{\"symbol\":\"AMD\",\"price\":\"256.70\",\"changePct\":\"3.85\",\"providerTime\":\"2026-11-04T21:00:00Z\"}],\"losers\":[{\"symbol\":\"INTC\",\"price\":\"38.02\",\"changePct\":\"-2.94\",\"providerTime\":\"2026-11-04T21:00:00Z\"}],\"mostActive\":[{\"symbol\":\"TSLA\",\"price\":\"452.10\",\"volume\":98123400,\"providerTime\":\"2026-11-04T21:00:00Z\"}],\"stockCount\":5273,\"cachedAt\":\"2026-11-05T03:26:08Z\"}"
127.0.0.1:6379> TTL overview:v1:US
(integer) 120
```

Lacătul pentru o singură reîmprospătare în stale-while-revalidate: prima instanță îl obține, a doua primește `nil` și nu recalculează.

```text
127.0.0.1:6379> SET lock:refresh:overview:v1:US instance-2 NX EX 10
OK
127.0.0.1:6379> SET lock:refresh:overview:v1:US instance-3 NX EX 10
(nil)
127.0.0.1:6379> TTL lock:refresh:overview:v1:US
(integer) 10
```

Valoarea JSON stocată:

```json
{
  "market": "US",
  "sessionState": "closed",
  "sourceProviderTime": "2026-11-04T21:00:00Z",
  "gainers": [
    { "symbol": "NVDA", "price": "201.12", "changePct": "4.31", "providerTime": "2026-11-04T21:00:00Z" },
    { "symbol": "AMD", "price": "256.70", "changePct": "3.85", "providerTime": "2026-11-04T21:00:00Z" }
  ],
  "losers": [
    { "symbol": "INTC", "price": "38.02", "changePct": "-2.94", "providerTime": "2026-11-04T21:00:00Z" }
  ],
  "mostActive": [
    { "symbol": "TSLA", "price": "452.10", "volume": 98123400, "providerTime": "2026-11-04T21:00:00Z" }
  ],
  "stockCount": 5273,
  "cachedAt": "2026-11-05T03:26:08Z"
}
```

(Lista reală are câte 20 de elemente în fiecare categorie. Aici am scurtat-o.)

### 4.3 De ce TTL-ul Redis nu dovedește actualitatea

În transcrierea de mai sus, `cachedAt` este `2026-11-05T03:26:05Z`, iar TTL-ul arată 12 secunde rămase. Cu toate acestea, `providerTime` este `2026-11-04T21:00:00Z`, adică prețul de închidere observat de furnizor cu **peste 6 ore** înainte. TTL-ul spune doar **cât timp mai păstrează Redis copia**. `cachedAt` spune **când am făcut copia**. Niciunul nu spune când a observat furnizorul prețul. Dacă sincronizarea s-a oprit de o oră, cache-ul se umple din nou cu un preț vechi de o oră, iar fiecare copie are un TTL „proaspăt”. De aceea FreshnessPolicy folosește **doar `providerTime`**. Câmpurile `cachedAt` și TTL controlează numai cât timp se refolosește o copie.

### 4.4 Persistența Redis: fără persistență

```text
127.0.0.1:6379> CONFIG GET save
1) "save"
2) ""
127.0.0.1:6379> CONFIG GET appendonly
1) "appendonly"
2) "no"
127.0.0.1:6379> DBSIZE
(integer) 3
$ redis-cli SHUTDOWN NOSAVE   # simulăm o repornire
$ redis-server --save "" --appendonly no --daemonize yes
127.0.0.1:6379> DBSIZE
(integer) 0
127.0.0.1:6379> GET price:v1:AAPL
(nil)
127.0.0.1:6379> GET overview:v1:US
(nil)
```

**Alegerea:** Redis rulează **fără RDB și fără AOF**. Motivele:
- Toate cheile sunt copii care pot fi reconstruite din Market Data Store, care este sursa durabilă.
- TTL-urile sunt scurte (15 s și 120 s). Un instantaneu RDB sau un jurnal AOF ar restaura după repornire copii deja expirate sau aproape expirate, deci nu ar câștiga aproape nimic.
- Persistența ar adăuga scrieri pe disc și timp de pornire pentru date care nu au valoare durabilă.

**După repornirea Redis**, cache-ul este gol, așa cum arată `DBSIZE = 0`:
1. Fiecare instanță merge pe traseul „Redis miss” și citește replicile prin limitatorul de concurență (3.3).
2. Replicile sunt dimensionate pentru 720 RPS **fără** cache, deci prețurile rămân disponibile.
3. Jobul de încărcare în avans umple cele 501 chei populare cu 50 de citiri/s.
4. Dacă repornirea are loc în orele de tranzacționare și limitatorul se umple, Utilizatorii văd temporar „Prețul nu este disponibil acum – reîncercăm automat”, nu date greșite.

---

## Listă de verificare

- [x] Calculul meu pentru instanțele Dashboard include marja și pierderea unei instanțe (720 RPS → 4 instanțe; 6 pentru toate citirile la deschidere).
- [x] Am ales un nivel și o metodă de distribuire a traficului (L7 + round robin) și am explicat motivul și o limită.
- [x] Container View actualizat arată distribuitorul de trafic, instanțele serviciului și instanțele bazei de date (lider + 3 replici). Starea necesară se păstrează după pierderea unei instanțe a serviciului.
- [x] Am cel puțin două cazuri de utilizare a cache-ului, cu un contract și o diagramă de secvență pentru fiecare, care arată L1, Redis și sursa durabilă.
- [x] Cheile și valorile mele din cache nu conțin date private ale Utilizatorilor.
- [x] Secvențele mele arată valori găsite în cache, valori lipsă, defectarea sursei și comportamentul stale-while-revalidate ales.
- [x] Încărcarea mea în avans este limitată (501 chei, 50 de citiri/s), iar încărcarea incompletă sau capacitatea de rezervă epuizată are un rezultat explicit vizibil pentru Utilizator.
- [x] Fiecare transcriere Redis arată o valoare lipsă la `GET`, `SET ... EX`, o valoare găsită la `GET` și `TTL`, cu o valoare JSON și o alegere de persistență.
- [x] Explic de ce TTL-ul Redis nu dovedește actualitatea datelor sursă.
- [x] Diagramele mele Mermaid se randează fără erori (verificate cu Mermaid CLI).

## Surse

- [Lecția 5 a cursului](../../lectures/lecture-05-horizontal-scaling-caching-and-availability-ro.md)
- [Redis — Install Redis](https://redis.io/docs/latest/operate/oss_and_stack/install/install-redis/), [Get started](https://redis.io/docs/latest/develop/get-started/), [redis-cli](https://redis.io/docs/latest/develop/tools/cli/)
- [Redis — SET (opțiunile EX, NX)](https://redis.io/docs/latest/commands/set/), [TTL](https://redis.io/docs/latest/commands/ttl/), [Persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [Kubernetes — Horizontal Pod Autoscaling](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/)
- [RFC 9111 / RFC 5861 — stale-while-revalidate](https://www.rfc-editor.org/rfc/rfc5861)
