# Laboratorul 2: Cuantifică citirile Dashboard-ului

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

Acest laborator transformă comportamentul din Laboratorul 1 în ținte măsurabile de calitate, estimează traficul de citire pentru 300, 3,000 și 30,000 de Utilizatori concurenți și estimează stocarea datelor de piață. Nu alege încă arhitectura internă, baza de date sau cache-ul.

### Punctul de pornire (revizuit față de Laboratorul 1)

Pentru laboratoarele comune folosesc punctul de pornire dat de curs:

- **Actor uman direct:** Utilizatorul autentificat.
- **Sistem extern:** Market Data Provider.
- **Prima versiune:** Overview, Filter, Search, Stock detail cu prețul cel mai recent, price history și un Watchlist privat.
- Prețul afișează ora furnizorului sau întârzierea. Un preț lipsă este „indisponibil”, nu zero.
- Un Utilizator nu poate citi sau modifica Watchlist-ul altui Utilizator.

Am făcut două schimbări față de varianta mea din Laboratorul 1:

- **Furnizorul de cursuri valutare și totalul convertit au fost scoase.** Prima versiune afișează fiecare preț în moneda bursei (USD pentru bursele alese mai jos), deci nu are nevoie de conversie valutară.
- **Portofoliul cu poziții și câștig/pierdere este amânat.** Cursul îl exclude explicit din domeniul de aplicare, iar Watchlist-ul acoperă nevoia de a urmări simboluri.

---

## 1. Cerințe de calitate

Fiecare cerință are forma `măsură + țintă + condiție de operare`. Un rezultat **indisponibil** nu este numărat niciodată ca rezultat corect.

### 1.1 Definiții comune

| Termen | Definiție în acest laborator |
|--------|------------------------------|
| **Ore de tranzacționare** | Luni–vineri, în zilele de tranzacționare NYSE/Nasdaq, **09:00–16:00 ET**. Ședința obișnuită este 09:30–16:00 ET ([NYSE: Holidays & Trading Hours](https://www.nyse.com/markets/hours-calendars)). Am adăugat 30 de minute înainte de deschidere, pentru că Utilizatorii își verifică Watchlist-ul înainte de deschiderea pieței. |
| **Restul zilei** | Orice moment care nu este în orele de tranzacționare: seri, nopți, weekenduri și sărbători bursiere. |
| **Citire corectă** | Răspunsul conține datele cerute, cu ora furnizorului, și respectă regula de actualitate de la 1.4. |
| **Rezultat indisponibil** | Răspuns explicit („Prețul nu este disponibil acum”), fără valoare inventată și fără zero. |
| **Încărcare țintă** | Ținta la deschiderea pieței pentru nivelul folosit: 103 / 1,030 / 10,296 RPS (secțiunea 3). |

### 1.2 Latența citirilor

**Puncte de măsurare:**
- **În sistem:** de la primirea cererii la intrarea în Dashboard până la trimiterea ultimului octet al răspunsului.
- **Observată de Utilizator:** de la trimiterea cererii de către Browser până când rezultatul poate fi folosit pe ecran (preț afișat, listă afișată sau mesaj de indisponibilitate afișat).

| ID | Citire | Cerință |
|----|--------|---------|
| LAT-1 | Stock price | La încărcarea țintă, **95%** dintre citirile corecte ale prețului se termină **în sistem în ≤ 300 ms** și **99% în ≤ 1 s**. Așa prețul „pare imediat”. |
| LAT-2 | Overview, Watchlist | La încărcarea țintă, **95%** dintre citirile corecte se termină **în sistem în ≤ 500 ms**. |
| LAT-3 | Filter, Search, History | La încărcarea țintă, **95%** dintre citirile corecte se termină **în sistem în ≤ 1 s**. |
| LAT-4 | Toate cele șase citiri | În perioadele aglomerate (deschiderea pieței inclusă), **95%** dintre citirile corecte sunt utilizabile pentru Utilizator **în ≤ 2 s**, măsurat în Browser. |

**Ce se întâmplă la limita de 2 secunde:** fiecare cerere are un termen-limită de 2 s. Dacă datele corecte nu sunt gata până atunci, Dashboard-ul oprește așteptarea și arată un rezultat explicit de indisponibilitate. Nu afișează date parțiale ca și cum ar fi complete. O citire terminată după 2 s este numărată ca **încălcare** a LAT-4, chiar dacă datele au fost corecte.

> Un „indisponibil” rapid poate respecta LAT-1, dar încalcă disponibilitatea (1.3) și debitul (1.5). De aceea latența se măsoară **numai pe citirile corecte**, iar indisponibilitatea se raportează separat.

### 1.3 Disponibilitate bazată pe timpul de funcționare

**Dashboard-ul este utilizabil într-un minut** dacă, în acel minut, cel puțin **99%** dintre citirile valide de Stock price și Watchlist returnează un rezultat corect în ≤ 2 s. Un minut în care prețurile sunt marcate „indisponibil” pentru că datele furnizorului au depășit limita de actualitate este numărat **neutilizabil**: sistemul răspunde, dar nu oferă ce promite produsul.

| ID | Interval | Țintă | Număr de nouari |
|----|----------|-------|-----------------|
| AV-1 | Ore de tranzacționare | **99.9%** din minutele măsurate | 3 nouari |
| AV-2 | Restul zilei | **99%** din minutele măsurate | 2 nouari |

**De ce ținte diferite:** În orele de tranzacționare prețurile se schimbă, iar Utilizatorii verifică piața des (vârful este la deschidere). O cădere atunci îi lasă fără informație exact când contează. În restul zilei prețurile nu se schimbă, iar ultimul preț de închidere rămâne valabil. O întrerupere de o oră noaptea afectează puțini Utilizatori. Un al treilea nouar și în afara orelor de tranzacționare ar costa mai multă proiectare și monitorizare, cu beneficiu mic ([Google SRE: Embracing Risk](https://sre.google/sre-book/embracing-risk/)). Lucrul de întreținere planificat se face în restul zilei.

**Bugetul de indisponibilitate pe 30 de zile** (cele două intervale se măsoară separat):

```text
Presupunere: 30 de zile conțin 21 de zile de tranzacționare (≈ 4.3 săptămâni x 5 zile, minus o sărbătoare).

Ore de tranzacționare:
  21 zile x 7 h = 147 h = 147 x 3,600 = 529,200 s
  buget AV-1 = 529,200 s x (1 - 0.999) = 529.2 s ≈ 8 min 49 s

Restul zilei:
  30 x 24 h - 147 h = 720 h - 147 h = 573 h = 2,062,800 s
  buget AV-2 = 2,062,800 s x (1 - 0.99) = 20,628 s = 5 h 43 min 48 s
```

O singură întrerupere de 10 minute la deschiderea pieței consumă tot bugetul AV-1 al lunii. De aceea deschiderea pieței primește atenție separată în secțiunile 3 și 5.

### 1.4 Consistență

**CONS-1 — Stock price (actualitate limitată):**

Furnizorul livrează prețuri întârziate cu aproximativ 15 minute. Vechimea se măsoară întotdeauna de la **ora furnizorului**, nu de la ora la care Dashboard-ul a preluat sau a citit prețul.

| Vechimea prețului acceptat (`now - provider_time`) | Ce afișează Dashboard-ul |
|------------------------------------------------------|--------------------------|
| ≤ 20 minute, în orele de tranzacționare | Prețul, ora furnizorului și eticheta „întârziat ~15 min”. Este o citire **corectă**. |
| 20–60 minute, în orele de tranzacționare | Prețul, ora furnizorului și avertismentul vizibil „date vechi – actualizat acum X min”. Este o citire **degradată** și nu se numără drept corectă pentru AV-1. |
| > 60 minute, în orele de tranzacționare | **„Preț indisponibil”**. Ultima valoare nu este prezentată ca preț curent. |
| În restul zilei | Ultimul preț de închidere, cu data și ora ședinței și eticheta „la închidere”. Este valabil până la 20 de minute după următoarea deschidere. |
| Nu există niciun preț acceptat | **„Preț indisponibil”**, niciodată 0. |

Limita de 20 de minute este întârzierea furnizorului (15 min) plus 5 minute toleranță pentru sincronizare. Un preț preluat de mai multe ori nu devine „mai nou” dacă ora furnizorului este aceeași. După ce un Utilizator a văzut un preț cu o anumită oră a furnizorului, citirile lui ulterioare nu arată un preț mai vechi ca fiind curent (citire monotonă).

**CONS-2 — Watchlist (citirea propriilor scrieri):**

După ce Dashboard-ul **confirmă** adăugarea sau eliminarea unui Stock, următoarea citire a Watchlist-ului de către **același Utilizator** include această modificare sau returnează un rezultat explicit de indisponibilitate. Nu arată niciodată lista veche ca fiind curentă. Dacă modificarea nu poate fi salvată, Dashboard-ul nu confirmă succesul, iar lista rămâne cea anterioară. Nimeni altcineva nu vede Watchlist-ul.

### 1.5 Debit (completare la cele patru calități)

| ID | Cerință |
|----|---------|
| THR-1 | La deschiderea pieței, Dashboard-ul finalizează cel puțin **1,030 de citiri corecte pe secundă** pentru nivelul de 3,000 de Utilizatori (respectiv 103 și 10,296 pentru celelalte niveluri), în timp ce LAT-1…LAT-4 și CONS-1 sunt respectate. Citirile indisponibile sau mai lente de 2 s nu se numără. |

---

## 2. Estimări RPS în regim stabil

**Formula:**

```text
RPS = Utilizatori concurenți x pondere participantă x acțiuni per Utilizator / secunde
```

**Ipoteze:** fiecare acțiune creează exact o cerere către Dashboard. Reîncercările, cererile către furnizor și resursele statice (pagini, imagini) nu sunt incluse. Rotunjesc numai ținta finală de capacitate.

### Calcul pe rând (unități: cereri/secundă)

| Citire | Comportament | Formula per N Utilizatori | N = 300 | N = 3,000 | N = 30,000 |
|--------|--------------|---------------------------|---------|-----------|------------|
| Overview | 70% reîmprospătează o dată la 30 s | `N x 0.70 x 1 / 30` | `300 x 0.70 / 30` = **7** | `3,000 x 0.70 / 30` = **70** | `30,000 x 0.70 / 30` = **700** |
| Filter | 50% modifică filtrul de 3 ori pe minut | `N x 0.50 x 3 / 60` | `300 x 0.50 x 3 / 60` = **7.5** | **75** | **750** |
| Stock price | 20% cer o dată pe secundă | `N x 0.20 x 1 / 1` | `300 x 0.20` = **60** | **600** | **6,000** |
| History | 20% cer o dată la 5 minute | `N x 0.20 x 1 / 300` | `300 x 0.20 / 300` = **0.2** | **2** | **20** |
| Watchlist | 60% reîmprospătează o dată pe minut | `N x 0.60 x 1 / 60` | `300 x 0.60 / 60` = **3** | **30** | **300** |
| Search | 10% caută de 3 ori pe minut | `N x 0.10 x 3 / 60` | `300 x 0.10 x 3 / 60` = **1.5** | **15** | **150** |

### Tabelul cerut

| Citire | 300 Utilizatori | 3,000 Utilizatori | 30,000 Utilizatori |
|--------|-----------------|-------------------|--------------------|
| Overview | 7 RPS | 70 RPS | 700 RPS |
| Filter | 7.5 RPS | 75 RPS | 750 RPS |
| Stock price | 60 RPS | 600 RPS | 6,000 RPS |
| History | 0.2 RPS | 2 RPS | 20 RPS |
| Watchlist | 3 RPS | 30 RPS | 300 RPS |
| Search | 1.5 RPS | 15 RPS | 150 RPS |
| **Total în regim stabil** | `7 + 7.5 + 60 + 0.2 + 3 + 1.5` = **79.2 RPS** | `70 + 75 + 600 + 2 + 30 + 15` = **792 RPS** | `700 + 750 + 6,000 + 20 + 300 + 150` = **7,920 RPS** |

**Observații:**
- **Stock price** produce `600 / 792 ≈ 75.8%` din traficul stabil la fiecare nivel. Este prima cale care trebuie testată sub încărcare, dar acest procent nu dovedește că este un blocaj.
- Nivelurile cresc exact de 10 ori, pentru că toate ponderile și frecvențele sunt fixe. Acesta este un **test de sensibilitate la 10x**, nu o prognoză: la 30,000 de Utilizatori, comportamentul, limitele furnizorului și capacitatea instanțelor pot fi diferite.

---

## 3. Estimări RPS la deschiderea pieței

**Fluxuri suplimentare** (în intervalul de 10 secunde de la deschidere, adăugate peste traficul stabil, care continuă):

```text
Overview suplimentar  = N x 0.30 / 10
Watchlist suplimentar = N x 0.30 x 0.60 / 10      (60% din grupul care reîmprospătează Overview)
Subtotal              = trafic stabil + Overview suplimentar + Watchlist suplimentar
Marjă 10%             = subtotal x 0.10
Țintă                 = subtotal x 1.10, rotunjită în sus doar la final
```

| Calcul la deschiderea pieței | 300 Utilizatori | 3,000 Utilizatori | 30,000 Utilizatori |
|------------------------------|-----------------|-------------------|--------------------|
| Trafic stabil de citire | 79.2 RPS | 792 RPS | 7,920 RPS |
| Flux suplimentar de reîmprospătare Overview | `300 x 0.30 / 10` = 9 RPS | `3,000 x 0.30 / 10` = 90 RPS | `30,000 x 0.30 / 10` = 900 RPS |
| Flux suplimentar de reîmprospătare Watchlist | `300 x 0.30 x 0.60 / 10` = 5.4 RPS | `3,000 x 0.30 x 0.60 / 10` = 54 RPS | `30,000 x 0.30 x 0.60 / 10` = 540 RPS |
| **Subtotal la deschiderea pieței** | `79.2 + 9 + 5.4` = **93.6 RPS** | `792 + 90 + 54` = **936 RPS** | `7,920 + 900 + 540` = **9,360 RPS** |
| Marjă de capacitate de 10% | `93.6 x 0.10` = 9.36 RPS | `936 x 0.10` = 93.6 RPS | `9,360 x 0.10` = 936 RPS |
| **Țintă rotunjită în sus la deschiderea pieței** | `93.6 x 1.10 = 102.96` → **103 RPS** | `936 x 1.10 = 1,029.6` → **1,030 RPS** | `9,360 x 1.10 = 10,296` → **10,296 RPS** |

Traficul stabil pentru Overview și Watchlist **nu** este numărat de două ori. Rândurile suplimentare conțin doar reîmprospătările în plus din cele 10 secunde. Pentru 30,000 de Utilizatori rezultatul este deja întreg, deci rotunjirea nu îl schimbă.

---

## 4. Estimări de stocare

### 4.1 Cercetare: ce înseamnă un „Stock”

| Sursă | Ce am aflat |
|-------|-------------|
| [Investor.gov (SEC) — Stocks FAQs](https://www.investor.gov/introduction-investing/investing-basics/investment-products/stocks) | Un stock este o hârtie de valoare care dă o parte din proprietatea unei companii. Există două tipuri principale: **common stock** (drept de vot și dividende) și **preferred stock** (prioritate la dividende, de obicei fără vot). |
| [Investor.gov — American Depositary Receipts](https://www.investor.gov/introduction-investing/investing-basics/glossary/american-depositary-receipts-adrs) | Un **ADR** reprezintă acțiuni ale unei companii străine și se tranzacționează pe bursele din SUA la fel ca un stock american. |
| [Nasdaq Trader — Symbol Directory definitions](https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs) și fișierele [`nasdaqlisted.txt`](https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt) / [`otherlisted.txt`](https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt) | Lista oficială a tuturor simbolurilor listate pe bursele din SUA. Conține la un loc common stock, ADR-uri, ETF-uri, warrants, units, rights, preferred și **simboluri de test**, cu coloanele `ETF` și `Test Issue`. |

Fișierul Nasdaq arată că un „simbol” nu este întotdeauna un stock. În aceeași listă apar ETF-uri, warrants, units și simboluri de test:

![nasdaqlisted.txt — începutul fișierului](assets/nasdaqlisted-head.jpg)

![nasdaqlisted.txt — sfârșitul fișierului, cu simboluri de test, preferred și ora creării fișierului](assets/nasdaqlisted-footer.jpg)

![Investor.gov — tipurile de stocks](assets/investor-gov-stock-types.jpg)

### 4.2 Definiția „Stock” pentru acest Dashboard

| Decizie | Alegere pentru prima versiune | De ce |
|---------|-------------------------------|-------|
| Țări și burse | **SUA: Nasdaq și NYSE** | Acolo sunt companiile urmărite de cei mai mulți investitori individuali. Furnizorul livrează datele întârziate cu ~15 minute. O singură monedă (USD) înseamnă că nu e nevoie de conversie valutară. |
| Instrumente incluse | **Common stock** (inclusiv clasele A/B și „ordinary shares”) și **ADR-uri** | Asta caută Utilizatorul când spune „acțiunea X”. ADR-urile (de ex. companii europene sau asiatice) se tranzacționează exact ca acțiunile. |
| Instrumente excluse | ETF-uri, fonduri, preferred stock, warrants, rights, units, note, simboluri de test | Au alte reguli (de exemplu NAV la fonduri sau dată de expirare la warrants) și alt Utilizator. Le pot adăuga într-o versiune ulterioară. |
| Instrumente delistate | **Rămân ca înregistrări inactive** (`active = false`): istoricul păstrat rămâne citibil, iar Watchlist-ul arată Stock-ul ca „nu se mai tranzacționează” | Un Stock din Watchlist nu trebuie să dispară fără explicație. Nu se mai sincronizează prețuri noi pentru el. |
| Număr de Stocks | **5,273 observate → planific pentru 5,300** | Calculat mai jos. Rotunjesc în sus pentru listările noi. |

**Cum am numărat** (pe fișierele Nasdaq Trader cu `File Creation Time: 1104202621:31`, adică **4 noiembrie 2026, 21:31 ET**; observat pe 5 noiembrie 2026):

```text
Filtre: Test Issue = N, ETF = N, bursa = Nasdaq sau NYSE (Exchange = N în otherlisted.txt),
        numele conține "Common Stock", "Ordinary Share(s)", "Common Shares" sau "American Depositary",
        și NU conține warrant / right / unit / preferred / notes / debenture.

Nasdaq:            3,322
NYSE:              1,951
Total:             5,273   (din care 270 de ADR-uri)
Lungime medie: simbol 3.6 caractere; nume companie 30 de caractere (fără sufixul „- Common Stock”).
```

Filtrul după nume este o aproximare. Un furnizor real dă tipul instrumentului într-un câmp separat, iar numărul exact trebuie verificat pe datele furnizorului ales.

### 4.3 Datele sincronizate și de ce sunt necesare

| Set de date | Câmpuri stocate | Nevoia produsului |
|-------------|-----------------|-------------------|
| **Date de referință Stock** | `stock_id`, `symbol`, `name`, `exchange`, `instrument_type`, `currency`, `country`, `sector`, `industry`, `active`, `listed_on`, `delisted_on`, `provider_symbol`, `updated_at` | **Search** după simbol sau nume; **Filter** după bursă, sector și tip; afișarea numelui în Stock detail și Watchlist; `active` pentru Stock-urile delistate. |
| **Cele mai recente prețuri** (un rând per Stock, suprascris) | `stock_id`, `last_price`, `previous_close`, `day_open`, `day_high`, `day_low`, `day_volume`, `currency`, `provider_time`, `fetched_at`, `accepted_at` | **Stock price** și **Overview** (variația zilei se **calculează** din `last_price` și `previous_close`, nu se stochează). `provider_time` este necesar pentru regula CONS-1. |
| **Price history** (o bară zilnică per Stock per zi de tranzacționare) | `stock_id`, `trade_date`, `open`, `high`, `low`, `close`, `volume`, `provider_time`, `fetched_at` | Graficul **History** pe 1 lună, 1 an și 5 ani. Am ales bare zilnice, nu intraday, ca prima versiune să rămână mică. |
| **Alte date selectate:** jurnalul de sincronizare și calendarul bursier | Sincronizare: `run_id`, `dataset`, `scope_key`, `position`, `status`, `started_at`, `finished_at`, `record_count`, `error_code`, `next_allowed_at`. Calendar: `session_date`, `open_at`, `close_at`, `status` | Sincronizarea trebuie să știe de unde să reia după o defectare. Calendarul spune dacă o zi este de tranzacționare, ca regula „la închidere” din CONS-1 să fie corectă. |

**Nu copiez** câmpuri ale furnizorului fără nevoie: descrierea companiei, știrile, datele fundamentale, opțiunile și cotațiile bid/ask nu sunt folosite de niciun flux din prima versiune.

**Frecvența de sincronizare (presupunere):** cele mai recente prețuri o dată la 60 de secunde în orele de tranzacționare; bara zilnică o dată pe zi după închidere; datele de referință o dată pe zi înainte de ora 09:00 ET. Traficul către furnizor nu este estimat în acest laborator.

### 4.4 Octeți per înregistrare (înregistrare reprezentativă)

Estimez dimensiunea logică a fiecărui câmp: UUID = 16 B, număr zecimal sau timestamp = 8 B, dată = 4 B, text = lungimea medie + 1 B. Nu includ indexurile, replicile sau overhead-ul bazei de date.

**Exemplu — Stock de referință:**

```json
{
  "stock_id": "7b0c6a2e-5d1f-4f7e-9a3b-1c2d3e4f5a6b",
  "symbol": "AAPL",
  "name": "Apple Inc.",
  "exchange": "NASDAQ",
  "instrument_type": "common",
  "currency": "USD",
  "country": "US",
  "sector": "Technology",
  "industry": "Consumer Electronics",
  "active": true,
  "listed_on": "1980-12-12",
  "delisted_on": null,
  "provider_symbol": "AAPL.O",
  "updated_at": "2026-11-05T13:55:00Z"
}
```

| Set de date | Calculul octeților | Total | Folosit |
|-------------|--------------------|-------|---------|
| Stock de referință | id 16 + symbol 8 + name 31 + exchange 7 + type 1 + currency 3 + country 2 + sector 21 + industry 31 + active 1 + listed_on 4 + delisted_on 4 + provider_symbol 8 + updated_at 8 | 145 B | **150 B** |
| Cel mai recent preț | id 16 + 6 valori x 8 + currency 3 + provider_time 8 + fetched_at 8 + accepted_at 8 | 91 B | **96 B** |
| Bară zilnică de istoric | id 16 + trade_date 4 + 4 prețuri x 8 + volume 8 + provider_time 8 + fetched_at 8 | 76 B | **80 B** |
| Lot de sincronizare | run_id 16 + dataset 1 + scope_key 24 + position 16 + status 1 + 2 x 8 + count 4 + error 8 + next_allowed 8 | 94 B | **100 B** |
| Zi de calendar | date 4 + open 8 + close 8 + status 1 | 21 B | **24 B** |

Am rotunjit în sus pentru alinierea câmpurilor și pentru valorile nule.

### 4.5 Calculul stocării

**Presupuneri:** 5,300 de Stocks; 252 de zile de tranzacționare pe an; **istoric inițial pe 5 ani** = `252 x 5 = 1,260` zile; istoricul se păstrează **10 ani** (după aceea, cele mai vechi bare se șterg); jurnalul de sincronizare se păstrează **30 de zile**. Lotul de sincronizare are 100 de Stocks, deci `ceil(5,300 / 100) = 53` de loturi la fiecare rulare. Rulez de `6.5 h x 60 = 390` de ori pe zi, deci `390 x 53 = 20,670` de înregistrări pe zi.

```text
raw storage = record count x average bytes per record
history record count = supported Stocks x history points per Stock per day x retained days
```

| Set de date | Decizia despre produs și perioada de păstrare | Calculul numărului de înregistrări | Octeți per înregistrare | Stocare brută |
|-------------|-----------------------------------------------|------------------------------------|-------------------------|---------------|
| Date de referință Stock | Toate Stocks acceptate, inclusiv cele delistate (inactive); păstrate permanent | `5,300` | 150 B | `5,300 x 150` = 795,000 B ≈ **0.76 MiB** |
| Cele mai recente prețuri | Un singur rând per Stock, suprascris la fiecare sincronizare; fără creștere | `5,300` | 96 B | `5,300 x 96` = 508,800 B ≈ **0.49 MiB** |
| Price history | O bară zilnică per zi de tranzacționare; încărcare inițială pe 5 ani; păstrare 10 ani | `5,300 x 1 x 1,260` = 6,678,000 | 80 B | `6,678,000 x 80` = 534,240,000 B ≈ **509.5 MiB** |
| Alte date selectate | Jurnal de sincronizare pe 30 de zile + calendar pe 2 ani | sync: `20,670 x 30` = 620,100; calendar: `2 x 260` = 520 | 100 B / 24 B | 62,010,000 + 12,480 B ≈ **59.1 MiB** (la 30 de zile) |
| **Total** | | | | **≈ 569.9 MiB** (istoricul inițial + jurnalul plin de 30 de zile) |

**Inițial, zilnic și pentru un an:**

| Moment | Calcul | Stocare brută |
|--------|--------|---------------|
| **Inițial** (ziua 0, după încărcarea istoricului) | 0.76 + 0.49 + 509.5 + 0.01 (calendar) MiB, fără jurnal de sincronizare | **≈ 510.8 MiB** |
| **Creștere zilnică** (zi de tranzacționare) | istoric `5,300 x 80 = 424,000 B` ≈ 414 KiB; jurnal `20,670 x 100 = 2,067,000 B` ≈ 1.97 MiB, dar acesta se șterge după 30 de zile | **≈ 414 KiB permanent + 1.97 MiB temporar** |
| **După un an** | inițial 510.8 MiB + istoric `5,300 x 252 x 80 = 106,848,000 B` ≈ 101.9 MiB + jurnal plafonat la 59.1 MiB + Stocks noi `~300 x 150 B` ≈ 0.04 MiB | **≈ 671.9 MiB** |

**Concluzie:** datele de piață pentru acest domeniu de aplicare sunt mici, sub 1 GiB în primul an. Stocarea nu creează presiune asupra proiectării. Presiunea vine din **numărul de citiri** (secțiunile 2–3) și din **actualitatea** prețurilor.

---

## 5. Posibile blocaje

| Calitate | Posibil blocaj | Dovezi din acest laborator | Efect posibil | Ce trebuie măsurat în continuare |
|----------|----------------|----------------------------|---------------|----------------------------------|
| **Latență** | Calea de citire **Stock price** | 600 din 792 RPS (≈ 75.8%) la 3,000 de Utilizatori; fiecare Utilizator activ cere o dată pe secundă; ținta LAT-1 este p95 ≤ 300 ms | Dacă fiecare citire face o interogare nouă în stocare sau un apel la furnizor, coada crește și p95 depășește 300 ms, apoi 2 s | p50/p95/p99 pentru Stock price la 600 și 1,030 RPS; timpul petrecut în stocare față de restul cererii; procentul de cereri care ar ajunge la furnizor |
| **Consistență** | **Sincronizarea prețurilor** cu Market Data Provider | CONS-1 permite cel mult 20 min de vechime; furnizorul are deja ~15 min întârziere, deci rămân doar ~5 min pentru sincronizare; 5,300 de Stocks = 53 de loturi pe rulare | O rulare întârziată sau limitată de furnizor face ca prețurile să treacă de 20 de minute. Utilizatorii văd „date vechi” sau „indisponibil”, iar fiecare minut astfel consumă bugetul AV-1. | Durata unei rulări complete; vechimea maximă și p95 a `provider_time` în stocare; numărul de răspunsuri 429 sau timeout de la furnizor; ce vede Utilizatorul după ce adaugă un Stock în Watchlist (CONS-2), dacă citirea ajunge pe o copie întârziată |
| **Debit** | **Vârful de la deschiderea pieței** pe Overview + Watchlist | Traficul crește de la 792 la 936 RPS (+18%) în 10 secunde; ținta cu marjă este 1,030 RPS; Overview calculează variații pentru mii de Stocks | Dacă sistemul are capacitate doar pentru regimul stabil, cererile se adună în primele secunde, iar citirile corecte finalizate scad sub 1,030/s | Un test de încărcare cu rată fixă de sosire (de exemplu [k6 constant-arrival-rate](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/constant-arrival-rate/)): 792 RPS stabil plus un salt de 10 s la 1,030 RPS; citirile corecte finalizate pe secundă și p95 în acel interval |
| **Disponibilitate** | **Market Data Provider** (singura dependență externă) | System Context: toate prețurile vin de la un singur furnizor; acesta poate limita cererile, poate da timeout sau poate fi indisponibil; bugetul AV-1 este doar 8 min 49 s / 30 zile | Dacă citirile Utilizatorilor depind direct de furnizor, o cădere a lui face toate prețurile indisponibile, iar bugetul lunar se consumă în câteva minute | Disponibilitatea și latența furnizorului în orele de tranzacționare; limita lui de cereri pe minut; cât timp rămân prețurile acceptate sub 20 min când furnizorul nu răspunde |

**Explicații pe scurt:**

1. **Latență – Stock price.** Este calea cea mai folosită: o cerere pe secundă de la 20% din Utilizatori. Dacă fiecare cerere repetă aceeași muncă (aceeași citire pentru același simbol popular), timpul de așteptare crește odată cu traficul. Volumul mare este doar un motiv de investigare; numai un test de încărcare care măsoară p95 pe această cale confirmă sau respinge ipoteza.
2. **Consistență – sincronizarea.** Regula de 20 de minute lasă puțină toleranță peste întârzierea de 15 minute a furnizorului. Dacă rularea este lentă sau furnizorul răspunde cu 429, prețurile trec limita. Ipoteza se confirmă dacă `now - provider_time` urcă peste 20 de minute în timpul unui test cu furnizorul limitat.
3. **Debit – deschiderea pieței.** Mulți Utilizatori reîmprospătează în aceleași 10 secunde. Ipoteza se confirmă dacă, în fereastra de 10 s, citirile corecte finalizate pe secundă scad sub 1,030, chiar dacă media pe minut pare bună.
4. **Disponibilitate – furnizorul.** Un singur furnizor extern este un punct comun de defectare. Ipoteza se confirmă dacă, oprind furnizorul în test, citirile Utilizatorilor devin indisponibile **imediat**. Rezultatul bun ar fi ca ele să devină indisponibile abia când prețurile acceptate depășesc limita de actualitate.

```text
Concluzie: Calea Stock price și sincronizarea cu Market Data Provider sunt puncte de presiune
potențiale pentru latență, consistență și disponibilitate, din cauza celor ~76% din trafic și a
limitei de 20 de minute pentru actualitate. Următoarea proiectare trebuie să servească citirile
din date acceptate deja stocate și să separe citirile Utilizatorilor de sincronizarea cu
furnizorul. Mai avem nevoie de teste de încărcare și de limitele reale ale furnizorului înainte
să alegem un mecanism.
```

---

## Listă de verificare

- [x] Am scris cerințe măsurabile pentru toate calitățile de bază (latență, disponibilitate, consistență, plus debit).
- [x] Am ales și am justificat ținte ale timpului de funcționare pentru ambele părți ale zilei (99.9% / 99%).
- [x] Am arătat calculele RPS în regim stabil și la deschiderea pieței pentru toate cele trei niveluri.
- [x] Am cercetat și am definit domeniul de aplicare pentru Stocks acceptate (5,273 observate pe 4 nov. 2026 → 5,300).
- [x] Am estimat stocarea brută inițială, zilnică și pentru un an a datelor despre piață.
- [x] Am precizat presupunerile, unitățile, intervalele și rotunjirea finală.
- [x] Am analizat un posibil blocaj pentru fiecare calitate de bază.

## Surse

- [Investor.gov — Stocks FAQs](https://www.investor.gov/introduction-investing/investing-basics/investment-products/stocks)
- [Investor.gov — American Depositary Receipts (ADRs)](https://www.investor.gov/introduction-investing/investing-basics/glossary/american-depositary-receipts-adrs)
- [Nasdaq Trader — Symbol Directory definitions](https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs), [`nasdaqlisted.txt`](https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt), [`otherlisted.txt`](https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt) — observate pe 5 nov. 2026 (fișiere create 4 nov. 2026, 21:31 ET)
- [NYSE — Holidays & Trading Hours](https://www.nyse.com/markets/hours-calendars)
- [Google SRE Book — Service Level Objectives](https://sre.google/sre-book/service-level-objectives/), [Embracing Risk](https://sre.google/sre-book/embracing-risk/)
- [Lecția 3 a cursului](../../lectures/lecture-03-quality-requirements-workload-and-capacity-ro.md)
