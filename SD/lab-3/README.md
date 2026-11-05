# Laboratorul 3: Desenează limita Dashboard-ului

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

Acest laborator deschide pe rând limita Personal Investment Dashboard. Am pornit de la System Context, am trecut la Container și am deschis doar Dashboard Application în view-ul Component. Apoi am testat proiectarea cu trei diagrame de secvență. Toate cele șase diagrame sunt blocuri `mermaid`, cu sursa păstrată aici.

**Ce iau din Laboratorul 2:**

| Intrare | Valoare |
|---------|---------|
| Ținta la deschiderea pieței (3,000 de Utilizatori) | 1,030 RPS de citire, din care Stock price = 600 RPS în regim stabil (≈ 76%) |
| Latență | Stock price p95 ≤ 300 ms în sistem; orice citire ≤ 2 s pentru Utilizator, apoi „indisponibil” |
| Actualitate (CONS-1) | ≤ 20 min de la `provider_time` = „întârziat ~15 min”; 20–60 min = „date vechi”; > 60 min sau lipsă = „indisponibil” |
| Watchlist (CONS-2) | După o modificare confirmată, următoarea citire a aceluiași Utilizator arată modificarea |
| Furnizor | Date întârziate cu ~15 min; poate trimite date invalide, poate limita cererile (429) sau poate fi indisponibil |

**Decizia principală de proiectare:** citirile Utilizatorilor **nu** apelează niciodată furnizorul. Un proces separat, Market Data Collector, sincronizează datele în fundal și salvează numai datele validate. Dashboard Application citește doar datele deja acceptate. Motivele vin din blocajele găsite în Laboratorul 2: 600 RPS de prețuri nu trebuie să consume cota furnizorului, iar o cădere a furnizorului nu trebuie să facă imediat toate citirile indisponibile.

---

## 1. Diagrama System Context

```mermaid
flowchart LR
    user["👤 Authenticated User<br/>[Person]<br/>Investor who follows Stocks"]

    dashboard["Personal Investment Dashboard<br/>[Software System]<br/>Shows delayed market data and a private Watchlist"]

    provider["Market Data Provider<br/>[External System]<br/>Delayed prices, history and Stock reference data"]
    idp["Identity Provider<br/>[External System]<br/>Signs Users in and issues access tokens"]

    user -->|"Browses, filters and searches Stocks; reads prices and history; manages own Watchlist"| dashboard
    user -->|"Signs in"| idp
    dashboard -->|"Requests Stock reference data, latest prices and daily history"| provider
    provider -->|"Returns delayed data with provider time, or invalid data, 429, timeout"| dashboard
    dashboard -->|"Verifies access tokens with published signing keys"| idp
```

- **Authenticated User** este singurul actor uman direct.
- **Market Data Provider** este sursa datelor de piață. Le deține și decide cât de întârziate sunt.
- **Identity Provider** se ocupă de autentificare. Dashboard-ul nu stochează parole și nu are endpoint-uri de login (vezi și Laboratorul 5).

---

## 2. Diagrama Container

Am ales **cel mai mic set** de părți care respectă cerințele: o aplicație web în Browser, o aplicație server pentru cereri, un proces de sincronizare și două stocări.

| Container | Tip | Responsabilitate |
|-----------|-----|------------------|
| **Web App** | Single-page app în Browser | Afișează Overview, Filter, Search, Stock detail, History și Watchlist; trimite tokenul de acces la fiecare cerere; afișează stările „întârziat”, „date vechi” și „indisponibil”. |
| **Dashboard Application** | Aplicație server (API HTTP) | Verifică identitatea și datele de intrare; servește citirile publice din datele acceptate; aplică regula de actualitate; citește și modifică Watchlist-ul doar pentru proprietar. **Nu apelează furnizorul.** |
| **Market Data Collector** | Proces server în fundal | Sincronizează datele de la furnizor după program; validează datele; salvează doar datele acceptate, împreună cu progresul. Ține datele de autentificare ale furnizorului. |
| **Market Data Store** | Bază de date | Datele de referință Stock, cele mai recente prețuri acceptate, istoricul zilnic, progresul sincronizării și calendarul bursier. |
| **User Data Store** | Bază de date | Watchlist-urile private, legate de identificatorul extern al Utilizatorului. |

**De ce două stocări:** datele de piață sunt publice, au foarte multe citiri și sunt scrise doar de Collector. Watchlist-urile sunt private, au puține citiri și sunt scrise de Utilizatori. Fiind separate, Market Data Store poate primi replici de citire (Laboratorul 4) fără ca regula „citește propriile scrieri” pentru Watchlist să depindă de întârzierea replicilor.

```mermaid
flowchart LR
    user["👤 Authenticated User"]
    provider["Market Data Provider<br/>[External System]"]
    idp["Identity Provider<br/>[External System]"]

    subgraph pid["Personal Investment Dashboard"]
        web["Web App<br/>[Container: SPA in Browser]<br/>Screens and visible data states"]
        app["Dashboard Application<br/>[Container: API server]<br/>Reads accepted market data, applies freshness rule, owns Watchlist changes"]
        collector["Market Data Collector<br/>[Container: background process]<br/>Scheduled sync, validation, provider credentials"]
        marketdb[("Market Data Store<br/>[Container: database]<br/>Stocks, latest prices, daily history, sync progress, calendar")]
        userdb[("User Data Store<br/>[Container: database]<br/>Private Watchlists")]
    end

    user -->|"Uses the Dashboard over HTTPS"| web
    user -->|"Signs in"| idp
    web -->|"Sends API requests with access token"| app
    app -->|"Fetches signing keys to verify tokens"| idp
    app -->|"Reads Stocks, latest prices and history"| marketdb
    app -->|"Reads and writes the caller's Watchlist"| userdb
    collector -->|"Requests data with server-side credentials"| provider
    collector -->|"Writes validated data and progress atomically"| marketdb
```

Dashboard Application nu are nicio relație cu Market Data Provider. Singurul drum al datelor de piață este `Provider → Collector → Market Data Store → Dashboard Application → Web App`.

---

## 3. Diagrama Component (Dashboard Application)

Am deschis **doar** Dashboard Application. Toate componentele sunt părți ale aceleiași aplicații, nu servicii separate.

| Componentă | Responsabilitate |
|------------|------------------|
| **ApiRouter** | Primește cererile HTTP, validează forma datelor de intrare (simbol, filtre, interval, paginare) și trimite cererea componentei potrivite; aplică termenul-limită de 2 s. |
| **AccessGuard** | Verifică tokenul de acces (semnătură, expirare) și extrage identificatorul Utilizatorului; respinge cererile neautentificate. |
| **MarketQueryService** | Răspunde la Overview, Filter, Search, Stock detail și History, folosind doar datele acceptate. |
| **FreshnessPolicy** | Compară `provider_time` cu ora curentă și calendarul bursier; etichetează rezultatul ca „întârziat”, „date vechi”, „la închidere” sau „indisponibil” (CONS-1). |
| **WatchlistService** | Citește, adaugă și elimină Stocks din Watchlist-ul Utilizatorului autentificat; verifică apartenența înainte de orice citire sau modificare. |
| **MarketDataRepository** | Citește Market Data Store; transformă o eroare de stocare într-un rezultat „stocare indisponibilă”, nu într-o listă goală. |
| **WatchlistRepository** | Citește și scrie User Data Store; raportează succesul doar după confirmarea scrierii. |

```mermaid
flowchart LR
    web["Web App<br/>[Container]"]
    idp["Identity Provider<br/>[External System]"]
    marketdb[("Market Data Store<br/>[Container]")]
    userdb[("User Data Store<br/>[Container]")]

    subgraph app["Dashboard Application [Container]"]
        router["ApiRouter<br/>Routes requests, validates input, 2 s deadline"]
        guard["AccessGuard<br/>Verifies token, extracts User id"]
        query["MarketQueryService<br/>Overview, Filter, Search, Stock detail, History"]
        fresh["FreshnessPolicy<br/>Labels delayed, stale, at close or unavailable"]
        watch["WatchlistService<br/>Owner-only reads and changes"]
        mrepo["MarketDataRepository<br/>Reads accepted market data"]
        wrepo["WatchlistRepository<br/>Reads and writes Watchlists"]

        router -->|"Checks identity"| guard
        router -->|"Routes public market reads"| query
        router -->|"Routes Watchlist reads and changes with User id"| watch
        query -->|"Reads Stocks, prices, history"| mrepo
        query -->|"Labels each price"| fresh
        watch -->|"Reads and changes owner's items"| wrepo
        watch -->|"Checks Stock exists and reads prices for items"| query
    end

    web -->|"HTTPS API requests with token"| router
    guard -->|"Fetches and caches signing keys"| idp
    mrepo -->|"Queries accepted data"| marketdb
    wrepo -->|"Reads and writes Watchlist rows"| userdb
```

**Unde stau verificările de acces:** AccessGuard identifică Utilizatorul pentru fiecare cerere. Citirile publice de piață cer doar un Utilizator autentificat. WatchlistService primește identificatorul Utilizatorului de la AccessGuard, nu din corpul cererii. Verifică apartenența înainte de orice citire sau scriere.

---

## 4. Diagrame de secvență

Participanții au aceleași nume ca în view-urile de mai sus. O săgeată continuă trimite o cerere. O săgeată întreruptă returnează un rezultat. Blocurile `alt` arată rezultatele alternative.

### A. Sincronizează datele de piață

```mermaid
sequenceDiagram
    participant Collector as Market Data Collector
    participant Provider as Market Data Provider
    participant MarketDB as Market Data Store
    participant App as Dashboard Application

    Note over Collector: Timer fires every 60 s during trading hours (latest prices)<br/>Only one run per dataset key may be active
    Collector->>MarketDB: Load sync progress for "latest-prices"
    MarketDB-->>Collector: Next batch position (or initial position)
    Collector->>Provider: GET batch of 100 symbols (API key added on server)
    alt Provider returns a batch in time
        Provider-->>Collector: Records with provider_time
        Collector->>Collector: Validate each record: known Stock, price > 0,<br/>provider_time not in future, not older than stored value
        alt All records valid
            Collector->>MarketDB: Commit records and next position in one atomic write<br/>(update only if provider_time is newer)
            MarketDB-->>Collector: Commit confirmed
            Note over MarketDB,App: From this moment, new reads see the accepted prices
        else Some records invalid
            Collector->>MarketDB: Commit only valid records, error log and next position atomically
            MarketDB-->>Collector: Commit confirmed
            Note over Collector,MarketDB: Invalid Stocks keep their previous accepted price<br/>and age normally under the freshness rule
        else Commit fails or confirmation is lost
            MarketDB--xCollector: Error or no confirmation
            Note over Collector: Stop the run without moving progress.<br/>Next run reloads progress and repeats the batch safely (idempotent write)
        end
    else Provider rate-limits (429)
        Provider-->>Collector: 429 Too Many Requests, Retry-After: 120
        Collector->>MarketDB: Save "rate_limited" and next_allowed_at = now + 120 s
        Note over Collector: No retry before Retry-After
    else Provider times out or is unavailable
        Note over Collector,Provider: No response within 5 s request deadline
        Collector->>MarketDB: Save "timeout" and next_allowed_at with backoff and jitter
    end
    Note over MarketDB: When a run fails, previously accepted data is never deleted or overwritten.<br/>It stays readable and ages. FreshnessPolicy shows "stale" after 20 min, "unavailable" after 60 min
```

**Ipoteze inițiale:**
- Sincronizarea **nu este pornită de citirile Utilizatorilor**. O pornește doar programul: prețurile la 60 s în orele de tranzacționare, bara zilnică după închidere, datele de referință înainte de 09:00 ET.
- Datele de autentificare ale furnizorului există numai în Market Data Collector, pe server. Nu ajung niciodată în Web App sau în Dashboard Application.
- Market Data Store poate salva atomic înregistrările împreună cu progresul. Scrierea este condiționată: un preț mai vechi nu poate suprascrie unul mai nou. Așa, repetarea aceluiași lot nu produce dubluri.
- Datele devin vizibile pentru citiri **doar după confirmarea commit-ului**, niciodată direct din răspunsul furnizorului.

### B. Citește prețul unui Stock

```mermaid
sequenceDiagram
    actor User as Authenticated User
    participant Web as Web App
    participant Router as ApiRouter
    participant Guard as AccessGuard
    participant Query as MarketQueryService
    participant Fresh as FreshnessPolicy
    participant Repo as MarketDataRepository
    participant MarketDB as Market Data Store

    User->>Web: Open Stock detail for AAPL
    Web->>Router: GET /v1/stocks/AAPL/price (Bearer token)
    Router->>Guard: Verify token
    alt Token missing, expired or invalid
        Guard-->>Router: Not authenticated
        Router-->>Web: 401 authentication_required
        Web-->>User: Ask User to sign in again
    else Token valid
        Guard-->>Router: User id
        Router->>Router: Validate symbol format (1-10 letters, digits, dot)
        alt Symbol format invalid
            Router-->>Web: 400 invalid_symbol
            Web-->>User: Show "invalid symbol"
        else Symbol format valid
            Router->>Query: Get latest price for AAPL
            Query->>Repo: Read Stock and latest accepted price
            Repo->>MarketDB: Query by symbol
            alt Storage fails or 2 s deadline expires
                MarketDB--xRepo: Error or no answer
                Repo-->>Query: Storage unavailable
                Query-->>Router: Unavailable
                Router-->>Web: 503 price_unavailable
                Web-->>User: "Price not available right now", no number shown
            else Stock not in supported scope
                MarketDB-->>Repo: No Stock
                Repo-->>Query: Not found
                Query-->>Router: Not found
                Router-->>Web: 404 stock_not_found
                Web-->>User: "Stock not supported"
            else Stock found
                MarketDB-->>Repo: Stock and price row (may be empty)
                Repo-->>Query: Stock, price, provider_time
                Query->>Fresh: Label price using provider_time and calendar
                alt No accepted price yet
                    Fresh-->>Query: unavailable
                    Query-->>Router: 200 with price = null, state = unavailable
                    Web-->>User: "Price unavailable" (never 0)
                else Age > 60 min during trading hours
                    Fresh-->>Query: unavailable
                    Query-->>Router: 200 with price = null, state = unavailable, lastProviderTime
                    Web-->>User: "Price unavailable, last update 10:12 ET"
                else Age 20-60 min during trading hours
                    Fresh-->>Query: stale
                    Query-->>Router: 200 with price, providerTime, state = stale
                    Web-->>User: Price with warning "Old data - updated 35 min ago"
                else Age <= 20 min, or last close outside trading hours
                    Fresh-->>Query: delayed or at_close
                    Query-->>Router: 200 with price, providerTime, state = delayed
                    Router-->>Web: 200 price JSON
                    Web-->>User: Price with "Delayed ~15 min, 14:45 ET"
                end
            end
        end
    end
```

**Ipoteze inițiale:**
- **O citire a Utilizatorului nu face nicio cerere nouă către furnizor.** Citește doar Market Data Store. Dacă prețul lipsește sau este prea vechi, rezultatul este „indisponibil”, iar Utilizatorul nu așteaptă furnizorul.
- Limita de actualitate este cea din Laboratorul 2: 20 de minute „întârziat”, 60 de minute „date vechi”, apoi „indisponibil”. Vechimea se calculează **numai** din `provider_time`.
- Defectarea stocării nu este tratată ca „Stock inexistent” sau „listă goală”. Returnează `503`.
- Pentru simplitate, răspunsurile `200` din ramurile interne trec prin ApiRouter către Web App în același fel. Am desenat drumul complet doar în ultima ramură.

### C. Modifică un Watchlist privat

```mermaid
sequenceDiagram
    actor User as Authenticated User
    participant Web as Web App
    participant Router as ApiRouter
    participant Guard as AccessGuard
    participant Watch as WatchlistService
    participant Query as MarketQueryService
    participant WRepo as WatchlistRepository
    participant UserDB as User Data Store

    User->>Web: Add MSFT to my Watchlist
    Web->>Router: POST /v1/me/watchlist/items {"symbol":"MSFT"} (Bearer token)
    Router->>Guard: Verify token
    alt Token missing or invalid
        Guard-->>Router: Not authenticated
        Router-->>Web: 401 authentication_required
        Web-->>User: Ask User to sign in, Watchlist unchanged
    else Token valid
        Guard-->>Router: User id u-123
        Router->>Router: Validate body (only "symbol", correct format)
        alt Body invalid or has extra fields (e.g. "userId")
            Router-->>Web: 400 invalid_request
            Web-->>User: Show validation error, Watchlist unchanged
        else Body valid
            Router->>Watch: Add MSFT for owner u-123 (owner taken from token)
            Watch->>Query: Check MSFT is a supported Stock
            alt Stock not supported
                Query-->>Watch: Not found
                Watch-->>Router: 404 stock_not_found
                Router-->>Web: 404
                Web-->>User: "Stock not supported", Watchlist unchanged
            else Stock supported
                Query-->>Watch: Stock id
                Watch->>WRepo: Insert item (owner u-123, MSFT) if not present
                WRepo->>UserDB: Write row for owner u-123
                alt Write confirmed
                    UserDB-->>WRepo: Committed
                    WRepo-->>Watch: Stored
                    Note over Watch: SUCCESS POINT: only after the durable write is confirmed
                    Watch-->>Router: 201 item added (or 200 already present)
                    Router-->>Web: 201
                    Web-->>User: Show MSFT in Watchlist
                else Storage fails or no confirmation
                    UserDB--xWRepo: Error or timeout
                    WRepo-->>Watch: Unknown or failed
                    Watch-->>Router: 503 watchlist_unavailable
                    Router-->>Web: 503
                    Web-->>User: "Could not save, try again" - no success shown
                end
            end
        end
    end

    Note over User,UserDB: Unauthorized attempt: User u-123 tries to remove KO, which exists only in User u-777's Watchlist
    User->>Web: (crafted request) remove KO
    Web->>Router: DELETE /v1/me/watchlist/items/KO (token of u-123)
    Router->>Guard: Verify token
    Guard-->>Router: User id u-123
    Router->>Watch: Remove KO for owner u-123
    Watch->>WRepo: Find item KO where owner = u-123
    WRepo->>UserDB: Query items of owner u-123 only
    UserDB-->>WRepo: No matching row
    WRepo-->>Watch: Not found for this owner
    Watch-->>Router: 404 watchlist_item_not_found (no hint about u-777's list)
    Router-->>Web: 404
    Web-->>User: "This Stock is not in your Watchlist", nothing changed
```

**Ipoteze inițiale:**
- Proprietarul este luat **doar din token** (`u-123`), niciodată din URL sau din corpul cererii. Ruta normală `/v1/me/watchlist` nu primește un ID de Utilizator.
- Verificarea permisiunii are loc **înainte** de orice scriere: fiecare citire sau ștergere caută doar rândurile cu `owner = u-123`. Un element din lista altui Utilizator primește același `404` ca unul inexistent, ca să nu se afle nimic despre acea listă. Nu există nicio rută care să primească ID-ul altui Watchlist sau al altui Utilizator.
- **Punctul de succes** este confirmarea scrierii în User Data Store. Dacă scrierea eșuează sau confirmarea se pierde, Utilizatorul nu vede succes. O reîncercare este sigură, pentru că adăugarea aceluiași simbol a doua oară nu creează un duplicat.
- **Următoarea citire a aceluiași Utilizator** citește User Data Store, unde scrierea a fost confirmată, deci arată MSFT. Dacă citirea eșuează, arată „indisponibil”, nu lista veche ca și cum ar fi curentă (CONS-2).

---

## Listă de verificare

- [x] Am inclus o diagramă System Context, una Container și una Component.
- [x] Am inclus cele trei diagrame de secvență cerute.
- [x] Toate cele șase blocuri Mermaid se afișează fără erori (verificate cu Mermaid CLI și pe GitHub).
- [x] Diagrama Component deschide numai Dashboard Application.
- [x] Fluxurile mele arată rezultate normale, acțiuni respinse și rezultate în caz de defectare.
- [x] Proiectarea acoperă citirile normale, datele private, preluarea datelor de la furnizor și defectările.

## Surse

- [Lecția 4 a cursului](../../lectures/lecture-04-architecture-decomposition-and-data-flows-ro.md), inclusiv exemplul Market Data Collector
- [C4 model — Container diagram](https://c4model.com/diagrams/container) și [Component diagram](https://c4model.com/diagrams/component)
- [Mermaid — Sequence diagrams](https://mermaid.js.org/syntax/sequenceDiagram.html)
- [RFC 6585 §4 — 429 Too Many Requests](https://datatracker.ietf.org/doc/html/rfc6585#section-4)
