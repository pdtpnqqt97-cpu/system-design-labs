# Laboratorul 5: Modelează Dashboard-ul și definește-i API-ul

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

```text
Data model -> endpoints -> source definitions -> OpenAPI -> client flow
```

Acest fișier este soluția (`SOLUTION.md` din cerință). Regulile cursului cer ca fiecare laborator să aibă exact un `README.md`, de aceea soluția este aici. Fișierele laboratorului:

| Fișier | Conținut |
|--------|----------|
| [`README.md`](README.md) | Modelul datelor, diagrama ER, inventarul endpoint-urilor, exemplele JSON, politicile API, fluxul clientului |
| [`api/main.py`](api/main.py) | Rutele FastAPI, validarea, erorile, autentificarea, exemplele |
| [`api/models.py`](api/models.py) | Modelele Pydantic pentru cereri și răspunsuri (câmpuri API în camelCase) |
| [`api/demo_data.py`](api/demo_data.py) | **Date DEMO în memorie** (nu sunt stocarea reală) |
| [`api/generate_openapi.py`](api/generate_openapi.py) | Generează `openapi.yaml` și `openapi.json` din codul sursă |
| [`api/smoke_test.py`](api/smoke_test.py) / [`smoke_test_output.txt`](smoke_test_output.txt) | Apeluri reale ale API-ului în proces și rezultatele lor |
| [`api/requirements.txt`](api/requirements.txt) | Dependențele |
| [`openapi.yaml`](openapi.yaml) / [`openapi.json`](openapi.json) | Documentul OpenAPI **generat** |

**Proiectarea pe care se bazează (Laboratoarele 1–4):**
- Actorul direct este Utilizatorul autentificat. Datele de piață vin de la Market Data Provider, întârziate cu ~15 minute.
- Stocks acceptate: common stock și ADR-uri de pe Nasdaq și NYSE (~5,300). Istoric zilnic. Fără conversie valutară (Laboratorul 2).
- Market Data Collector este singurul care scrie datele de piață. Dashboard Application doar citește datele acceptate (Laboratorul 3).
- Regula de actualitate CONS-1: `delayed` ≤ 20 min, `stale` 20–60 min, `unavailable` > 60 min sau lipsă, `at_close` în afara orelor de tranzacționare. Watchlist-ul respectă „citește propriile scrieri” (CONS-2).
- Prețul și Overview sunt citiri publice puse în cache (Laboratorul 4). Cache-ul nu are endpoint-uri pentru client.

---

## 1. Modelul datelor

### 1.1 Entități

Toate câmpurile stocate sunt în **snake_case**. Câmpurile booleene au nume directe (`active`). Tipurile sunt logice: tipurile SQL, constrângerile și indexurile vor veni într-un laborator ulterior.

#### STOCK — un instrument acceptat (date de referință)

**Scop:** identitatea unui Stock pentru Search, Filter, Stock detail și Watchlist. **Identitate:** `stock_id`. `symbol` este unic între Stocks active. **Proprietar:** Market Data Store. Îl scrie doar Market Data Collector.

| Câmp | Sens | Exemplu | Dacă lipsește |
|------|------|---------|---------------|
| `stock_id` | Identificator intern stabil (nu se schimbă dacă simbolul se schimbă) | `7b0c6a2e-5d1f-4f7e-9a3b-1c2d3e4f5a6b` | Obligatoriu |
| `symbol` | Simbolul de tranzacționare | `AAPL` | Obligatoriu |
| `name` | Numele companiei | `Apple Inc.` | Obligatoriu; înregistrarea furnizorului fără nume este respinsă |
| `exchange` | Bursa: `NASDAQ` sau `NYSE` | `NASDAQ` | Obligatoriu |
| `instrument_type` | `common` sau `adr` | `common` | Obligatoriu |
| `currency` | Moneda prețurilor | `USD` | Obligatoriu |
| `country` | Țara emitentului (ISO 3166) | `US` | Obligatoriu |
| `sector` | Sectorul pentru Filter | `Technology` | `null`; Stock-ul nu apare la filtrarea după sector |
| `industry` | Industria, afișată în Stock detail | `Consumer Electronics` | `null`; nu se afișează |
| `active` | `true` cât timp se tranzacționează | `true` | Obligatoriu |
| `listed_on` | Data listării | `1980-12-12` | `null`; necunoscută |
| `delisted_on` | Data delistării | `null` | `null` cât timp `active = true` |
| `provider_symbol` | Codul la furnizor, folosit doar de Collector | `AAPL.O` | Obligatoriu pentru sincronizare |
| `updated_at` | Ultima actualizare acceptată a datelor de referință | `2026-11-05T13:55:00Z` | Obligatoriu |

#### LATEST_PRICE — ultimul preț acceptat (0 sau 1 per Stock)

**Scop:** prețul cel mai recent pentru Stock price, Overview și Watchlist. **Identitate:** `stock_id`. **Proprietar:** Market Data Store / Collector. Este actualizat numai dacă `provider_time` este mai nou.

| Câmp | Sens | Exemplu | Dacă lipsește |
|------|------|---------|---------------|
| `stock_id` | Stock-ul căruia îi aparține prețul | `7b0c…5a6b` | Obligatoriu |
| `last_price` | Ultimul preț acceptat (zecimal) | `271.40` | Rândul nu există → API: `price: null`, `state: unavailable` (niciodată 0) |
| `previous_close` | Prețul de închidere al ședinței anterioare | `268.95` | `null` → `change` și `changePct` sunt `null` |
| `day_open`, `day_high`, `day_low` | Valorile zilei curente | `269.10`, `272.30`, `267.85` | `null` înainte de primul preț al zilei |
| `day_volume` | Volumul tranzacționat azi | `41200300` | `0` înainte de deschidere; `null` dacă furnizorul nu îl dă |
| `currency` | Moneda | `USD` | Obligatoriu |
| `provider_time` | Când a observat **furnizorul** prețul | `2026-11-05T15:45:00Z` | Obligatoriu; o înregistrare fără el este respinsă de validare |
| `fetched_at` | Când a primit Collector răspunsul | `2026-11-05T15:46:02Z` | Obligatoriu |
| `accepted_at` | Când a fost salvat ca acceptat | `2026-11-05T15:46:03Z` | Obligatoriu |

#### DAILY_PRICE_BAR — istoricul zilnic

**Scop:** graficul History. **Identitate:** (`stock_id`, `trade_date`). Repetarea aceleiași zile nu creează dubluri. **Proprietar:** Market Data Store / Collector.

| Câmp | Sens | Exemplu | Dacă lipsește |
|------|------|---------|---------------|
| `stock_id` | Stock-ul | `7b0c…5a6b` | Obligatoriu |
| `trade_date` | Ziua de tranzacționare (ET) | `2026-11-04` | Obligatoriu |
| `open`, `high`, `low`, `close` | Prețurile zilei | `267.85`, `270.35`, `266.90`, `268.95` | Bara incompletă este respinsă; ziua lipsește din istoric (nu se umple cu 0) |
| `volume` | Volumul zilei | `50000000` | `null` dacă furnizorul nu îl dă |
| `provider_time` | Momentul barei la furnizor | `2026-11-04T21:00:00Z` | Obligatoriu |
| `fetched_at` | Momentul preluării | `2026-11-04T21:20:11Z` | Obligatoriu |

#### MARKET_SESSION — calendarul bursier

**Scop:** spune dacă o zi și o oră sunt în ședință, pentru stările `at_close` și pentru orele de tranzacționare. **Identitate:** `session_date`.

| Câmp | Sens | Exemplu | Dacă lipsește |
|------|------|---------|---------------|
| `session_date` | Ziua | `2026-11-05` | Obligatoriu |
| `open_at`, `close_at` | Deschiderea și închiderea (UTC) | `2026-11-05T14:30:00Z`, `2026-11-05T21:00:00Z` | `null` când `status = closed` |
| `status` | `regular`, `early_close` sau `closed` | `regular` | Ziua lipsește din calendar → se folosește regula implicită Lu–Vi 09:30–16:00 ET și se înregistrează o alertă |

#### SYNC_PROGRESS și SYNC_RUN — înregistrări interne de sincronizare (din Laboratorul 3)

**Scop:** Collector reia munca de unde a rămas și respectă `Retry-After`. **Identitate:** `SYNC_PROGRESS` (`dataset`, `scope_key`); `SYNC_RUN` (`run_id`). Nu sunt expuse clientului.

| Entitate | Câmpuri (exemplu) | Dacă lipsește |
|----------|-------------------|---------------|
| `SYNC_PROGRESS` | `dataset` = `latest_prices`, `scope_key` = `US:all`, `position` = `batch-27`, `next_allowed_at` = `2026-11-05T15:48:00Z`, `updated_at` | Rândul lipsește → rularea pornește de la poziția inițială |
| `SYNC_RUN` | `run_id`, `dataset`, `scope_key`, `status` (`running`/`succeeded`/`failed`/`rate_limited`/`timeout`), `started_at`, `finished_at`, `record_count`, `error_code` | `finished_at` și `error_code` sunt `null` cât timp rularea este activă sau a reușit |

#### WATCHLIST și WATCHLIST_ITEM — date private

**Scop:** lista privată a Utilizatorului. **Identitate:** `WATCHLIST.watchlist_id`, cu un singur Watchlist per `owner_subject`. `WATCHLIST_ITEM` are identitatea (`watchlist_id`, `stock_id`), deci același Stock nu apare de două ori. **Proprietar:** User Data Store. Este scris de Dashboard Application **doar pentru proprietarul din token**.

| Câmp | Sens | Exemplu | Dacă lipsește |
|------|------|---------|---------------|
| `watchlist_id` | Identificatorul listei | `c1d2e3f4-…` | Lista se creează la prima adăugare; până atunci `GET` returnează o listă goală |
| `owner_subject` | ID-ul extern al Utilizatorului (`sub` din token) | `auth0\|u-123` | Obligatoriu; nu există un tabel local User |
| `created_at` | Momentul creării | `2026-11-05T15:52:10Z` | Obligatoriu |
| `stock_id` (item) | Stock-ul urmărit | `7b0c…5a6b` | Obligatoriu |
| `added_at` (item) | Momentul adăugării, folosit pentru ordonare | `2026-11-05T15:52:10Z` | Obligatoriu |

**Utilizatorul autentificat** este o **identitate externă**, administrată de Identity Provider. Dashboard-ul păstrează doar `owner_subject`.

### 1.2 Diagrama ER

```mermaid
erDiagram
    AUTHENTICATED_USER ||--o| WATCHLIST : "owns (external identity, not stored)"
    WATCHLIST ||--o{ WATCHLIST_ITEM : contains
    STOCK ||--o{ WATCHLIST_ITEM : "is followed in"
    STOCK ||--o| LATEST_PRICE : "has latest accepted"
    STOCK ||--o{ DAILY_PRICE_BAR : "has history"
    MARKET_SESSION ||--o{ DAILY_PRICE_BAR : "dates"
    SYNC_PROGRESS ||--o{ SYNC_RUN : "advanced by"

    AUTHENTICATED_USER {
        text subject "sub from Identity Provider"
    }
    WATCHLIST {
        id watchlist_id PK
        text owner_subject UK "User Data Store"
        time created_at
    }
    WATCHLIST_ITEM {
        id watchlist_id PK, FK
        id stock_id PK, FK
        time added_at
    }
    STOCK {
        id stock_id PK
        text symbol UK
        text name
        text exchange
        text instrument_type
        text currency
        text country
        text sector "nullable"
        text industry "nullable"
        flag active
        date listed_on "nullable"
        date delisted_on "nullable"
        text provider_symbol
        time updated_at
    }
    LATEST_PRICE {
        id stock_id PK, FK
        decimal last_price
        decimal previous_close "nullable"
        decimal day_open "nullable"
        decimal day_high "nullable"
        decimal day_low "nullable"
        count day_volume "nullable"
        text currency
        time provider_time
        time fetched_at
        time accepted_at
    }
    DAILY_PRICE_BAR {
        id stock_id PK, FK
        date trade_date PK, FK
        decimal open
        decimal high
        decimal low
        decimal close
        count volume "nullable"
        time provider_time
        time fetched_at
    }
    MARKET_SESSION {
        date session_date PK
        time open_at "nullable"
        time close_at "nullable"
        text status
    }
    SYNC_PROGRESS {
        text dataset PK
        text scope_key PK
        text position
        time next_allowed_at "nullable"
        time updated_at
    }
    SYNC_RUN {
        id run_id PK
        text dataset FK
        text scope_key FK
        text status
        time started_at
        time finished_at "nullable"
        count record_count
        text error_code "nullable"
    }
```

**Cardinalitate și apartenență:**
- Un Stock are **cel mult un** preț acceptat (0 înainte de prima sincronizare) și **zero sau mai multe** bare zilnice.
- Un Utilizator are **cel mult un** Watchlist, cu zero până la 100 de elemente. Un Stock poate apărea în multe Watchlist-uri, dar o singură dată în fiecare.
- **Market Data Store** deține STOCK, LATEST_PRICE, DAILY_PRICE_BAR, MARKET_SESSION, SYNC_PROGRESS și SYNC_RUN. **User Data Store** deține WATCHLIST și WATCHLIST_ITEM și se referă la Stock prin `stock_id`.

### 1.3 Informații stocate și valori derivate

| Valoare din API | Derivată din | De ce nu o stochez |
|-----------------|--------------|--------------------|
| `change` | `last_price - previous_close` | Ar putea contrazice prețul stocat |
| `changePct` | `change / previous_close x 100`, rotunjit la 2 zecimale (aritmetică zecimală) | La fel |
| `state` (`delayed` / `stale` / `at_close` / `unavailable`) | `provider_time`, ora curentă, `MARKET_SESSION` | Se schimbă cu fiecare secundă, chiar dacă datele nu se schimbă |
| `ageSeconds` | `now - provider_time` | La fel |
| `itemCount` | Numărul de `WATCHLIST_ITEM` ale listei | Ar putea contrazice elementele |
| `advancing` / `declining` / `unchanged` | Numărarea `change` pentru Stocks active | Se recalculează la fiecare sincronizare (și se pune în cache, Laboratorul 4) |
| `rank` în lista de tendințe | Ordonarea de mai jos | La fel |

### 1.4 Ordonarea Stocks în tendințe

Endpoint-ul `GET /v1/stocks/trending?category=…` ordonează astfel:
- **`gainers`**: `changePct` descrescător (doar `changePct > 0`).
- **`losers`**: `changePct` crescător (doar `changePct < 0`).
- **`most_active`**: `dayVolume` descrescător.

Egalitățile se departajează după `symbol`, crescător. Sunt incluse doar Stocks **active** cu preț în starea `delayed` sau `at_close`. Prețurile `stale` și `unavailable` nu sunt clasate, ca un preț vechi să nu ajungă în top.

---

## 2. Endpoint-urile clientului

Toate endpoint-urile cer autentificare (`Authorization: Bearer <token>`). Datele de piață sunt publice pentru orice Utilizator autentificat. Watchlist-ul este accesibil doar proprietarului.

| Acțiunea produsului | Metodă și cale cu versiune | Parametri sau corp | Succes | Regulă de acces |
|---------------------|----------------------------|--------------------|--------|-----------------|
| Consultarea generală a pieței | `GET /v1/market/overview` | — | `200` MarketOverview | Utilizator autentificat |
| Stocks în tendințe | `GET /v1/stocks/trending` | `category` (implicit `gainers`), `limit` 1–50 (implicit 20), `cursor` | `200` TrendingPage | Utilizator autentificat |
| Filtrare și căutare după nume sau simbol | `GET /v1/stocks` | `q`, `exchange`, `sector`, `instrumentType`, `active` (implicit `true`), `limit` 1–100 (implicit 20), `cursor` | `200` StockPage (poate fi goală) | Utilizator autentificat |
| Detaliile unui Stock | `GET /v1/stocks/{symbol}` | `symbol` | `200` StockDetail (include `latestPrice`) | Utilizator autentificat |
| Cel mai recent preț acceptat | `GET /v1/stocks/{symbol}/price` | `symbol` | `200` Price (`price: null` dacă e indisponibil) | Utilizator autentificat |
| Istoricul zilnic | `GET /v1/stocks/{symbol}/history` | `symbol`, `from`, `to` (implicit ultimul an, max 10 ani), `limit` 1–1000 (implicit 260), `cursor` | `200` PriceHistory | Utilizator autentificat |
| Citirea Watchlist-ului meu | `GET /v1/me/watchlist` | — | `200` Watchlist (poate fi goală) | **Doar proprietarul** (din token) |
| Adăugarea unui Stock | `POST /v1/me/watchlist/items` | corp `{"symbol": "MSFT"}` | `201` adăugat / `200` deja există | **Doar proprietarul** |
| Eliminarea unui Stock | `DELETE /v1/me/watchlist/items/{symbol}` | `symbol` | `204` | **Doar proprietarul** |

### 2.1 Validarea datelor de intrare

| Intrare | Regulă | Eroare |
|---------|--------|--------|
| `symbol` (cale sau corp) | `^[A-Z][A-Z0-9.\-]{0,9}$` (ex. `AAPL`, `BRK.B`) | `400 invalid_symbol` |
| `q` | 1–50 caractere; caută în simbol și nume, fără diferență între majuscule și minuscule | `400 invalid_query` |
| `exchange` | `NASDAQ` sau `NYSE` | `400 invalid_exchange` |
| `instrumentType` | `common` sau `adr` | `400 invalid_instrument_type` |
| `category` | `gainers`, `losers` sau `most_active` | `400 invalid_category` |
| `limit` | Întreg în limitele endpoint-ului | `400 invalid_limit` |
| `cursor` | Token opac creat de server, valabil doar cu **aceleași filtre** | `400 invalid_cursor` |
| `from` / `to` | Date ISO; `from ≤ to`; interval ≤ 10 ani | `400 invalid_date_range` |
| Corpul POST | Doar câmpul `symbol`. Câmpurile controlate de server (`userId`, `addedAt`, `watchlistId`) sunt **respinse** | `400 invalid_request` |

### 2.2 Coduri de stare și structura erorilor

O singură structură JSON pentru toate erorile:

```json
{ "error": { "code": "invalid_symbol", "message": "symbol must be 1-10 characters: A-Z, 0-9, '.' or '-'" } }
```

| Stare | Când | Exemple de `code` |
|-------|------|-------------------|
| `400` | Date de intrare invalide (FastAPI ar da implicit 422; aici returnez 400) | `invalid_symbol`, `invalid_limit`, `invalid_cursor`, `invalid_request` |
| `401` | Token lipsă, expirat sau invalid | `authentication_required` |
| `404` | Stock în afara domeniului; element care nu este în Watchlist-ul **tău** | `stock_not_found`, `watchlist_item_not_found` |
| `409` | Watchlist plin (100 de elemente) | `watchlist_full` |
| `429` | Limită de frecvență depășită, cu antetul `Retry-After` | `rate_limited` |
| `503` | Stocarea nu răspunde sau termenul de 2 s a expirat | `price_unavailable`, `watchlist_unavailable`, `overview_unavailable` |

> Un preț care **există ca Stock, dar nu are valoare acceptată** returnează `200` cu `"price": null, "state": "unavailable"`. Acesta este un rezultat corect, nu o eroare. `503` înseamnă că sistemul nu a putut citi stocarea.

### 2.3 Modele și exemple JSON

Exemplele de mai jos sunt **răspunsuri reale** ale codului (vezi [`smoke_test_output.txt`](smoke_test_output.txt)), cu ora DEMO fixată la 2026-11-05 11:00 ET.

**`GET /v1/stocks/AAPL`** → `200`

```json
{
  "symbol": "AAPL",
  "name": "Apple Inc.",
  "exchange": "NASDAQ",
  "instrumentType": "common",
  "sector": "Technology",
  "active": true,
  "industry": "Consumer Electronics",
  "currency": "USD",
  "country": "US",
  "listedOn": "1980-12-12",
  "delistedOn": null,
  "latestPrice": {
    "symbol": "AAPL",
    "price": "271.40",
    "previousClose": "268.95",
    "change": "2.45",
    "changePct": "0.91",
    "currency": "USD",
    "providerTime": "2026-11-05T15:45:00Z",
    "state": "delayed",
    "ageSeconds": 900
  }
}
```

**`GET /v1/stocks/XYZ/price`**: prețul acceptat are 110 minute → `200`, dar indisponibil

```json
{
  "symbol": "XYZ",
  "price": null,
  "previousClose": "12.40",
  "change": null,
  "changePct": null,
  "currency": "USD",
  "providerTime": "2026-11-05T14:10:00Z",
  "state": "unavailable",
  "ageSeconds": 6600
}
```

**Pagină filtrată: `GET /v1/stocks?exchange=NASDAQ&sector=Technology&limit=2`** → `200`

```json
{
  "items": [
    { "symbol": "AAPL", "name": "Apple Inc.", "exchange": "NASDAQ", "instrumentType": "common", "sector": "Technology", "active": true },
    { "symbol": "AMD", "name": "Advanced Micro Devices, Inc.", "exchange": "NASDAQ", "instrumentType": "common", "sector": "Technology", "active": true }
  ],
  "nextCursor": "eyJhIjogIkFNRCIsICJmIjogImMyMDQ2YTA5ZjExZCJ9"
}
```

Pentru pagina următoare, clientul trimite **aceleași filtre** plus `cursor=eyJhIjog…`. Dacă schimbă filtrele, primește `400 invalid_cursor`.

**Rezultat gol: `GET /v1/stocks?q=zzzz`** → `200`

```json
{ "items": [], "nextCursor": null }
```

**`GET /v1/stocks/trending?category=gainers&limit=3`** → `200`

```json
{
  "category": "gainers",
  "asOf": "2026-11-05T15:45:00Z",
  "items": [
    { "rank": 1, "symbol": "NVDA", "name": "NVIDIA Corporation", "price": "201.12", "changePct": "4.31", "dayVolume": 312004500, "providerTime": "2026-11-05T15:45:00Z", "state": "delayed" },
    { "rank": 2, "symbol": "AMD", "name": "Advanced Micro Devices, Inc.", "price": "256.70", "changePct": "3.85", "dayVolume": 60100200, "providerTime": "2026-11-05T15:45:00Z", "state": "delayed" },
    { "rank": 3, "symbol": "TSM", "name": "Taiwan Semiconductor Manufacturing Company Limited", "price": "298.40", "changePct": "2.53", "dayVolume": 15300200, "providerTime": "2026-11-05T15:45:00Z", "state": "delayed" }
  ],
  "nextCursor": "eyJhIjogIlRTTSIsICJmIjogImZmZTVlMmY0NmJiMCJ9"
}
```

**`POST /v1/me/watchlist/items`** cu corpul `{"symbol": "MSFT"}` → `201` (și `Location: /v1/me/watchlist/items/MSFT`). La a doua trimitere a aceleiași cereri → `200`, fără duplicat.

```json
{
  "itemCount": 1,
  "maxItems": 100,
  "items": [
    {
      "symbol": "MSFT",
      "name": "Microsoft Corporation",
      "active": true,
      "addedAt": "2026-11-05T16:00:00Z",
      "latestPrice": { "symbol": "MSFT", "price": "512.30", "previousClose": "509.80", "change": "2.50", "changePct": "0.49", "currency": "USD", "providerTime": "2026-11-05T15:45:00Z", "state": "delayed", "ageSeconds": 900 }
    }
  ]
}
```

**Corp cu un câmp controlat de server** `{"symbol": "MSFT", "userId": "auth0|u-777"}` → `400`

```json
{ "error": { "code": "invalid_request", "message": "unknown field 'userId' is not accepted" } }
```

**Ștergerea unui Stock din lista altcuiva:** Utilizatorul `u-123` trimite `DELETE /v1/me/watchlist/items/KO`. `KO` există doar în lista lui `u-777`, deci răspunsul este `404 watchlist_item_not_found`. Nu se poate afla nimic despre lista altui Utilizator.

### 2.4 Acces și apartenență

- Proprietarul este luat **numai din token** (`sub`). Căile private sunt sub `/v1/me/…`, deci nu primesc un ID de Utilizator în URL.
- La fiecare citire sau modificare a Watchlist-ului, serverul caută rândurile cu `owner_subject = sub`. Un element care nu aparține apelantului returnează același `404` ca unul inexistent ([OWASP API1: BOLA](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/)).
- Datele de piață nu conțin date private, de aceea pot fi puse în cache pentru toți Utilizatorii (Laboratorul 4).

### 2.5 Politici API comune

**1. Versiuni.** Versiunea majoră stă în cale: `/v1/…`.
- **Compatibilă** (rămâne în `v1`): adăugarea unui câmp opțional în răspuns, de exemplu `marketCap` în StockDetail; adăugarea unei valori noi în `category`. Clienții trebuie să ignore câmpurile necunoscute și să trateze o valoare `state` necunoscută ca `unavailable`.
- **Incompatibilă** (necesită `/v2`): redenumirea `price` în `lastPrice`, transformarea prețului din șir zecimal în număr sau schimbarea sensului lui `stale`. `v1` rămâne disponibil cel puțin 6 luni după publicarea `v2`, cu data retragerii anunțată.

**2. Autentificare.** OAuth 2.0 / OpenID Connect prin Identity Provider. Clientul trimite `Authorization: Bearer <access token>` (JWT). AccessGuard verifică semnătura cu cheile publice (JWKS), plus `exp`, `iss` și `aud`. Dashboard-ul nu are endpoint-uri de login și nu stochează parole. În cod, verificarea reală este marcată **NOT IMPLEMENTED**, iar tokenurile DEMO sunt `demo-token-u123` și `demo-token-u777`.

**3. Paginare.**
- Endpoint-urile de listă folosesc **cursor opac** (`nextCursor`) și `limit`. Ordonarea este stabilă:
  - `/v1/stocks`: după grupul de potrivire, apoi `symbol`;
  - `/v1/stocks/trending`: regula din 1.4;
  - `/history`: `tradeDate` crescător.
- Filtrele se aplică **înainte** de limită. `nextCursor: null` înseamnă final. O listă goală este tot `200`.
- Cursorul conține un hash al filtrelor, iar o schimbare de filtre dă `400 invalid_cursor`.
- Watchlist-ul nu are paginare, pentru că are cel mult 100 de elemente.

**4. Limite de frecvență și `429`.** Traffic Distributor (Laboratorul 4) aplică limita **per Utilizator** (`sub`): 10 cereri/s în rafală și 300 de cereri/minut. Peste limită răspunde cu `429 rate_limited` și `Retry-After: <secunde>`. Clientul:
- **nu** reîncearcă înainte de `Retry-After`;
- pentru prețul reîmprospătat la 1 s, sare peste ciclurile următoare până expiră `Retry-After`;
- păstrează pe ecran ultimul preț cu ora furnizorului, fără să pretindă că este nou.

### 2.6 Integrările serverului (fără endpoint-uri pentru client)

Market Data Collector apelează Market Data Provider **de pe server**, cu cheia API păstrată doar acolo (Laboratorul 3, secvența A):

| Apel către furnizor | Când | Rezultat salvat |
|---------------------|------|-----------------|
| Lista de instrumente (referință) | Zilnic, înainte de 09:00 ET | `STOCK` (inserări, actualizări, `active=false` pentru delistări) |
| Prețuri în lot (100 de simboluri) | La 60 s în orele de tranzacționare | `LATEST_PRICE` (doar dacă `provider_time` este mai nou), `SYNC_PROGRESS`, `SYNC_RUN` |
| Bara zilnică | După închidere (~16:20 ET) | `DAILY_PRICE_BAR` (idempotent pe `stock_id` + `trade_date`) |
| Calendarul bursier | Lunar | `MARKET_SESSION` |

Un răspuns `429` de la furnizor setează `next_allowed_at` din `Retry-After`. Un timeout sau date invalide nu modifică datele acceptate anterior. Cache-ul L1/Redis nu are endpoint-uri pentru client.

---

## 3. Generarea și inspectarea OpenAPI

**Framework:** FastAPI 0.162.0 + Pydantic 2. Rutele, modelele, validarea, erorile, schema de securitate și exemplele sunt definite în `api/main.py` și `api/models.py`. Documentul este **generat**, nu scris de mână.

```bash
cd SD/lab-5/api
pip install -r requirements.txt
python generate_openapi.py        # scrie ../openapi.yaml și ../openapi.json
python smoke_test.py              # apelează fiecare endpoint în proces (fără server)
# opțional: uvicorn main:app --reload  ->  http://localhost:8000/docs
```

Rezultatul rulării:

```text
OpenAPI 3.1.0 - 9 paths written to .../SD/lab-5
```

**Ce am corectat în sursă și apoi am regenerat:**
1. FastAPI adaugă implicit răspunsuri `422` și schemele `HTTPValidationError` / `ValidationError`. Contractul meu spune `400` pentru date invalide. Am adăugat un handler care transformă erorile de validare în `400` cu structura comună. `custom_openapi()` elimină `422` din document. După regenerare: `0` apariții „422”.
2. Valorile implicite pentru `limit` și `cursor` erau puse în `Query(...)` în interiorul `Annotated`. FastAPI 0.162 refuză acest lucru, așa că le-am mutat după `=`.
3. Exemplul de pagină filtrată avea inițial un cursor inventat. L-am înlocuit cu cursorul real returnat de cod pentru aceleași filtre.

**Verificarea în instrumentul de vizualizare:** am deschis `openapi.json` generat în **Swagger UI 5.34.1**, același vizualizator folosit de [Swagger Editor](https://editor.swagger.io/) și de pagina `/docs` din FastAPI. Apoi l-am comparat cu inventarul din secțiunea 2:

| Verificare | Rezultat |
|------------|----------|
| 9 operații, toate cu `operationId`, grupate în „Market data” și „Watchlist” | ✅ (captura 1) |
| Securitatea `HTTPBearer` (butonul „Authorize”, lacătul pe fiecare operație) | ✅ (captura 1) |
| `/v1/stocks`: exemplul de **pagină filtrată** și exemplul de **listă goală** | ✅ (capturile 2 și 3) |
| Eroare `400 invalid_symbol` cu structura comună | ✅ (captura 4) |
| `/v1/stocks/{symbol}/price`: exemplul `unavailable` cu `price: null` | ✅ (captura 5) |
| `429 rate_limited` cu antetul `Retry-After` | ✅ (captura 6) |
| Fără răspunsuri `422` | ✅ (`grep -c 422 openapi.yaml` → `0`) |

**1. Toate operațiile și schema de autentificare**

![Swagger UI - toate operațiile](assets/swagger-ui-overview.jpg)

**2. Pagină filtrată pentru `GET /v1/stocks`**

![Swagger UI - pagină filtrată](assets/swagger-ui-filtered-example.jpg)

**3. Listă goală pentru `GET /v1/stocks`**

![Swagger UI - listă goală](assets/swagger-ui-empty-example.jpg)

**4. Eroare 400**

![Swagger UI - eroare 400](assets/swagger-ui-error-400.jpg)

**5. Preț indisponibil (200 cu `price: null`)**

![Swagger UI - preț indisponibil](assets/swagger-ui-price-unavailable.jpg)

**6. 429 cu `Retry-After`**

![Swagger UI - 429](assets/swagger-ui-429.jpg)

---

## 4. Fluxul clientului

```text
Open trending Stocks -> open one Stock for more market data -> add it to Watchlist
```

**URL de bază:** `https://api.pid.example` (configurat per mediu; local `http://localhost:8000`). **Fiecare cerere:** `Authorization: Bearer <access token>`, `Accept: application/json`.

| # | Ecran | Cerere | Răspuns folosit |
|---|-------|--------|-----------------|
| 1 | Lista „În creștere azi” | `GET /v1/stocks/trending?category=gainers&limit=20` | `items[]` cu `rank`, `symbol`, `price`, `changePct`, `state`; `asOf` |
| 2 | Utilizatorul alege NVDA → Stock detail | `GET /v1/stocks/NVDA` | Nume, bursă, sector, `latestPrice` (preț, variație, `providerTime`, `state`) |
| 3 | Graficul din Stock detail (în paralel cu 2) | `GET /v1/stocks/NVDA/history?from=2025-11-05&to=2026-11-04&limit=260` | `bars[]`; dacă `nextCursor` nu e `null`, cere pagina următoare cu același `from`/`to` |
| 4 | Reîmprospătarea prețului cât timp ecranul e deschis | `GET /v1/stocks/NVDA/price` o dată pe secundă | `price`, `state`, `ageSeconds` |
| 5 | Butonul „Adaugă în Watchlist” | `POST /v1/me/watchlist/items` cu `{"symbol":"NVDA"}` | `201` sau `200` → lista actualizată |
| 6 | (opțional) Deschide Watchlist | `GET /v1/me/watchlist` | Include NVDA (CONS-2) |

**Exemplu concret (pașii 1 și 5):**

```http
GET https://api.pid.example/v1/stocks/trending?category=gainers&limit=20
Authorization: Bearer eyJhbGciOiJSUzI1NiIs...
Accept: application/json
```

```http
POST https://api.pid.example/v1/me/watchlist/items
Authorization: Bearer eyJhbGciOiJSUzI1NiIs...
Content-Type: application/json

{"symbol": "NVDA"}
```

```http
HTTP/1.1 201 Created
Location: /v1/me/watchlist/items/NVDA
Content-Type: application/json

{"itemCount": 1, "maxItems": 100, "items": [{"symbol": "NVDA", "name": "NVIDIA Corporation", "active": true, "addedAt": "2026-11-05T16:00:00Z", "latestPrice": {"symbol": "NVDA", "price": "201.12", "previousClose": "192.81", "change": "8.31", "changePct": "4.31", "currency": "USD", "providerTime": "2026-11-05T15:45:00Z", "state": "delayed", "ageSeconds": 900}}]}
```

**Ce afișează UI-ul:**

| Stare | Tendințe (1) | Stock detail (2–4) | Adăugare în Watchlist (5) |
|-------|--------------|--------------------|---------------------------|
| **Încărcare** | Schelet de listă (rânduri gri) | Schelet pentru preț și grafic | Butonul arată „Se adaugă…” și este dezactivat |
| **Succes** | Lista cu „Întârziat ~15 min · actualizat 10:45 ET” | Prețul cu eticheta stării: `delayed` → „Întârziat ~15 min”, `stale` → avertisment galben „Date vechi – acum X min”, `at_close` → „La închidere”, `unavailable` → „Preț indisponibil” (fără număr) | `201` → „Adăugat în Watchlist” și butonul devine „În Watchlist”; `200` → „Este deja în Watchlist” |
| **Listă goală** | „Nicio acțiune nu crește acum” (de ex. înainte de deschidere) | Istoric gol → „Nu există istoric pentru acest interval” | — |
| **Cerere eșuată** | `503` → „Lista nu este disponibilă acum” + buton „Reîncearcă”; `429` → așteaptă `Retry-After` | `404` → „Acțiune nesuportată”; `503` → „Preț indisponibil acum”; graficul eșuat nu ascunde prețul | `401` → cere autentificarea; `404` → „Acțiune nesuportată”; `409` → „Watchlist-ul are deja 100 de acțiuni”; `503` → „Nu s-a putut salva, încearcă din nou” și butonul revine la starea inițială (**nu** se arată succes) |

---

## Ce am predat

- [x] Modelul datelor: entități, câmpuri cu sens, exemplu și regula pentru valoarea lipsă, relații, valori derivate, ordonarea Stocks în tendințe.
- [x] Diagrama ER în Mermaid, cu cardinalitatea și apartenența datelor; Utilizatorul este identitate externă.
- [x] Inventarul endpoint-urilor, validarea, structura unică pentru erori, accesul, paginarea, o pagină filtrată și un rezultat gol.
- [x] Politicile API: versiune, autentificare, paginare, `429`.
- [x] Definițiile din codul sursă (FastAPI + Pydantic), dependențele, comanda de generare și documentul OpenAPI generat.
- [x] Verificarea în Swagger UI (6 capturi) și un flux al clientului cu stările UI.

## Surse

- [Lecția 6 a cursului](../../lectures/lecture-06-api-design-and-data-modeling-ro.md)
- [FastAPI — First Steps](https://fastapi.tiangolo.com/tutorial/first-steps/), [Handling Errors](https://fastapi.tiangolo.com/tutorial/handling-errors/), [Extending OpenAPI](https://fastapi.tiangolo.com/how-to/extending-openapi/)
- [OpenAPI Specification 3.1](https://spec.openapis.org/oas/v3.1.0.html), [Swagger Editor](https://editor.swagger.io/), [Swagger UI](https://github.com/swagger-api/swagger-ui)
- [Google AIP-158: Pagination](https://google.aip.dev/158), [AIP-180: Backwards compatibility](https://google.aip.dev/180)
- [RFC 6585 §4 — 429 Too Many Requests](https://www.rfc-editor.org/rfc/rfc6585.html#section-4)
- [OWASP API Security — Broken Object Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/)
