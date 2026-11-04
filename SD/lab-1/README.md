# Laboratorul 1: Definește produsul inițial — Personal Investment Dashboard

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

Cererea clientului: *„Ajută-mă să îmi urmăresc investițiile.”*

Acest document transformă cererea vagă într-un contract al produsului, urmând lanțul din Lecția 2:

```
dovezi din cercetare -> părți interesate și actori -> promisiunea produsului
-> obiective și obiective excluse -> povești de Utilizator și definiții de Făcut
-> limita sistemului -> C4 System Context view
```

Documentul nu alege arhitectura internă și nici tehnologia.

---

## 1. Cercetarea produsului

**Întrebarea de cercetare:**

> Cum ajută produsele existente un Utilizator să urmărească informațiile despre piață și ce părți aparțin primei versiuni a acestui Dashboard?

Am analizat două produse prin paginile lor publice (fără cont plătit):

| Produs | Utilizatorul probabil și obiectivul său | Model reutilizabil |
|--------|-----------------------------------------|--------------------|
| **Google Finance** (produs cu date despre piață) | Investitor individual, începător sau ocazional, care vrea să vadă rapid cât valorează ce deține și ce s-a întâmplat azi cu acțiunile urmărite, fără să tranzacționeze. | **(a)** Portofoliu introdus manual: Utilizatorul adaugă simbolul, numărul de acțiuni și prețul de cumpărare, iar produsul arată valoarea, câștigul pe o zi și câștigul total. **(b)** Listă de urmărire (watchlist) separată de portofoliu, pentru simboluri care nu sunt deținute. **(c)** Moneda portofoliului poate fi schimbată, iar valorile sunt convertite. **(d)** Produsul declară public că datele pot fi întârziate și precizează întârzierea pe fiecare bursă. |
| **TradingView** (produs de tranzacționare / analiză) | Trader activ, care analizează graficele în detaliu și vrea să reacționeze rapid la mișcările pieței; poate trimite ordine prin brokeri conectați. | **(a)** Liste de urmărire multiple, organizate pe secțiuni. **(b)** Alerte pe preț și pe indicatori, inclusiv pe o listă întreagă de simboluri, trimise prin e-mail, SMS sau notificări. **(c)** Grafice avansate și instrumente de analiză tehnică. |

### Dovezi (surse)

| # | Sursă | Ce confirmă |
|---|-------|-------------|
| 1 | [Google Finance Help — Create & manage portfolios](https://support.google.com/websearch/answer/11330383?hl=en) | Portofoliu creat manual; valoarea portofoliului și graficul pe perioade (1M, 6M, YTD); randament „1 Day” și „Total”; schimbarea monedei portofoliului cu conversie automată; vizualizarea portofoliului ca watchlist. |
| 2 | [Google Finance — Data listing and disclaimers](https://www.google.com/googlefinance/disclaimer?hl=en) | Datele vin de la burse și alți furnizori, pot fi întârziate, iar întârzierea este listată pe fiecare bursă (ex. 15–20 minute). Google nu verifică datele. |
| 3 | [Google Blog — Google Finance makes investing information more accessible](https://www.blog.google/products/search/google-finance-makes-investing-information-more-accessible/) | Watchlist-uri pentru gruparea acțiunilor urmărite; portofoliu pentru câștigurile și pierderile zilnice. |
| 4 | [TradingView Support — Watchlist Alerts](https://in.tradingview.com/support/solutions/43000739708) | Alerte create pe mai multe simboluri dintr-un watchlist, fiecare simbol urmărit separat; lista se actualizează automat când adaugi sau scoți simboluri. |
| 5 | [TradingView Support — Mastering the TradingView watchlists](https://in.tradingview.com/support/solutions/43000745825) | Watchlist-uri cu calendare de dividende și rezultate, știri și alerte. |

### Capturi de ecran

Capturi făcute pe 4 noiembrie 2026.

**Google Finance — pagina principală** ([google.com/finance](https://www.google.com/finance/)): liste (watchlist) în stânga, opțiunea „Create a portfolio”, indici cu variația zilei.

![Google Finance — liste și crearea unui portofoliu](assets/google-finance-portfolio.jpg)

**Google Finance — declarația despre date** ([disclaimer](https://www.google.com/googlefinance/disclaimer?hl=en)): datele vin de la burse și alți furnizori și pot fi întârziate; Google nu le verifică.

![Google Finance — datele pot fi întârziate](assets/google-finance-disclaimer.jpg)

**Google Finance — întârzierea pe fiecare bursă**: coloana „Delay (minutes)” arată 15–20 de minute pentru multe burse. Aceasta este dovada care a schimbat decizia despre starea „învechit”.

![Google Finance — tabelul cu întârzierile pe burse](assets/google-finance-delays.jpg)

**TradingView — watchlist și alerte** ([Watchlist alerts](https://www.tradingview.com/support/solutions/43000739708/)): alerte pe toate simbolurile dintr-un watchlist, pentru un trader activ.

![TradingView — alerte pe watchlist](assets/tradingview-watchlist-alerts.jpg)

### Decizii de domeniu luate pe baza cercetării

| Decizie | Confirmată sau schimbată | Dovada |
|---------|--------------------------|--------|
| Prima versiune urmărește un portofoliu introdus **manual** de Investitor, nu un cont de brokeraj conectat. | **Confirmată** | Google Finance oferă valoare utilă doar din pozițiile introduse manual (sursa 1). |
| Watchlist-ul este separat de portofoliu: un simbol urmărit nu intră în valoarea totală. | **Confirmată** | Google Finance separă watchlist-ul de portofoliu (sursele 1, 3). |
| Fiecare preț arătat trebuie să aibă momentul ultimei actualizări și o stare „învechit” când este prea vechi. | **Schimbată** (inițial presupuneam că prețul este mereu „live”) | Chiar Google Finance declară că datele pot fi întârziate cu 15–20 de minute (sursa 2). |
| Plasarea ordinelor, analiza tehnică și alertele sunt **excluse** din prima versiune. | **Schimbată** (inițial alertele erau pe lista de obiective) | Acestea servesc un trader activ (sursele 4, 5), nu Utilizatorul principal ales — investitorul individual care vrea doar să știe cât valorează ce deține. |
| Totalul se arată într-o singură monedă aleasă de Investitor. | **Confirmată** | Google Finance convertește portofoliul în moneda aleasă (sursa 1). Este important pentru un investitor din Moldova care deține active în USD sau EUR și gândește în MDL. |

---

## 2. Părți interesate și actori

Metoda: [ghidul Guvernului Regatului Unit pentru cartografierea părților interesate](https://analysisfunction.civilservice.gov.uk/policy-store/stakeholder-mapping/).

| Parte interesată | Motivație | Influență | Motiv |
|------------------|-----------|-----------|-------|
| **Investitorul individual** (Utilizatorul principal) | Ridicată | Ridicată | Folosește produsul zilnic, banii lui sunt urmăriți; dacă produsul nu îi spune clar cât valorează portofoliul, renunță la el — deci decide succesul produsului. |
| **Proprietarul produsului** (echipa / clientul care a cerut Dashboard-ul) | Ridicată | Ridicată | Stabilește domeniul primei versiuni, prioritățile și ce intră sau nu în ea. |
| **Furnizorul de date de piață** | Scăzută | Ridicată | Dashboard-ul este un client mic pentru el, dar condițiile lui (întârziere, simboluri acoperite, licență, disponibilitate) limitează direct ce poate arăta produsul. |
| **Furnizorul de cursuri valutare** (ex. cursul oficial publicat de o bancă centrală) | Scăzută | Ridicată | Nu îl interesează produsul, dar fără cursul lui totalul în moneda aleasă nu poate fi calculat corect. |
| **Membri ai familiei / consilier financiar** al Investitorului | Ridicată | Scăzută | Sunt afectați de deciziile luate pe baza Dashboard-ului, dar nu îl folosesc și nu pot schimba produsul. |
| **Autoritatea de protecție a datelor personale** | Scăzută | Ridicată | Nu urmărește produsul zi de zi, dar poate impune reguli despre cum sunt păstrate și arătate datele financiare personale. |
| **Brokerul la care Investitorul are contul** | Scăzută | Scăzută | Deține activele reale, dar în prima versiune nu este conectat și nu depinde de Dashboard. |

### Matricea motivație / influență

| Motivație | Influență scăzută | Influență ridicată |
|-----------|-------------------|--------------------|
| **Ridicată** | *Consultă:* Membri ai familiei / consilier financiar | *Gestionează îndeaproape:* Investitorul individual, Proprietarul produsului |
| **Scăzută** | *Informează:* Brokerul Investitorului | *Menține satisfacția:* Furnizorul de date de piață, Furnizorul de cursuri valutare, Autoritatea de protecție a datelor |

### Clasificare: parte interesată, actor uman direct sau sistem extern

| Candidat | Parte interesată? | Actor uman direct? | Sistem extern conectat direct? | Apare în System Context? |
|----------|-------------------|--------------------|--------------------------------|--------------------------|
| Investitorul individual | Da | **Da** — introduce poziții, citește valoarea portofoliului | Nu | **Da** |
| Furnizorul de date de piață | Da | Nu | **Da** — Dashboard-ul îi cere prețuri | **Da** |
| Furnizorul de cursuri valutare | Da | Nu | **Da** — Dashboard-ul îi cere cursuri | **Da** |
| Proprietarul produsului | Da | Nu — ia decizii, nu folosește fluxul | Nu | Nu |
| Membri ai familiei / consilier | Da | Nu — nu interacționează direct | Nu | Nu |
| Autoritatea de protecție a datelor | Da | Nu | Nu | Nu |
| Brokerul Investitorului | Da | Nu | Nu — nu este conectat în prima versiune | Nu |

> O **parte interesată** este afectată de produs sau poate schimba o decizie despre el. Un **actor** interacționează direct cu Dashboard-ul. Doar actorii și sistemele conectate direct apar în System Context view.

---

## 3. Promisiunea și domeniul de aplicare ale produsului

### Promisiunea produsului

> **Personal Investment Dashboard** ajută **Investitorul individual** să vadă într-un singur loc cât valorează acum investițiile pe care le deține și cum au evoluat față de prețul de cumpărare, **astfel încât să știe exact câștigul sau pierderea sa și cât de recente sunt datele pe care se bazează**, fără să tranzacționeze din produs.

### Obiective (prima versiune)

1. Investitorul poate înregistra pozițiile pe care le deține (simbol, cantitate, preț și dată de cumpărare) și le poate corecta sau șterge.
2. Investitorul vede valoarea curentă a fiecărei poziții și a întregului portofoliu, împreună cu câștigul sau pierderea față de prețul de cumpărare.
3. Investitorul poate urmări simboluri pe care nu le deține, separat de portofoliu, cu prețul curent și variația zilei.
4. Investitorul vede totalul portofoliului într-o singură monedă pe care o alege, chiar dacă pozițiile sunt în monede diferite.
5. Investitorul vede pentru fiecare valoare cât de recentă este și află clar când o valoare lipsește, este învechită sau nu este acceptată.

### Obiective excluse (nu în prima versiune)

1. **Plasarea ordinelor** de cumpărare sau vânzare și orice transfer de bani.
2. **Conectarea automată la conturi de brokeraj** sau importul extraselor; pozițiile se introduc doar manual.
3. **Recomandări de investiții, analiză tehnică și alerte** de preț trimise în afara produsului.

### Constrângeri și ipoteze

| Tip | Afirmație |
|-----|-----------|
| Constrângere | Prima versiune are un singur Utilizator principal: Investitorul individual, care își vede doar propriul portofoliu. |
| Constrângere | Sunt acceptate doar simbolurile pe care Furnizorul de date de piață le acoperă (acțiuni și ETF-uri listate). |
| Constrângere | Produsul nu tranzacționează și nu oferă sfaturi de investiții. |
| Ipoteză | Prețurile întârziate cu până la ~20 de minute sunt suficient de bune pentru un investitor pe termen lung. |
| Ipoteză | Furnizorul de cursuri valutare publică cel puțin un curs pe zi pentru monedele folosite. |
| Ipoteză | Investitorul își cunoaște prețul și data de cumpărare când adaugă o poziție. |

---

## 4. Cerințe funcționale

Poveștile urmează [ghidul Agile Alliance pentru poveștile de Utilizator](https://agilealliance.org/glossary/user-stories/) și modelul [Three Cs](https://agilealliance.org/glossary/three-cs/) (Card → Conversation → Confirmation).

| Epică | Povești |
|-------|---------|
| Înregistrează ce dețin | DASH-1 |
| Află cât valorează portofoliul | DASH-2, DASH-4 |
| Urmărește piața | DASH-3 |
| Protejează datele mele | DASH-5 |

### DASH-1 — Adaugă o poziție în portofoliu

**Obiectivul actorului:** Investitorul trebuie să înregistreze o investiție pe care o deține, ca să poată fi urmărită.

**Povestea de Utilizator:**
> Ca **Investitor**, vreau **să adaug o poziție cu simbolul, cantitatea, prețul și data de cumpărare**, astfel încât **Dashboard-ul să îmi poată calcula valoarea și câștigul pentru ea**.

**Definițiile de Făcut:**
- După adăugare, poziția apare în portofoliu cu simbolul, cantitatea, prețul și data introduse.
- Dacă simbolul nu este acceptat de Furnizorul de date de piață, Investitorul vede mesajul „simbol neacceptat” și poziția **nu** este adăugată.
- Dacă cantitatea sau prețul este zero ori negativ, sau data este în viitor, poziția nu este adăugată și Investitorul vede ce câmp trebuie corectat.
- Investitorul poate corecta sau șterge ulterior o poziție, iar valoarea portofoliului se schimbă în consecință.

### DASH-2 — Vezi valoarea și câștigul portofoliului

**Obiectivul actorului:** Investitorul trebuie să afle cât valorează acum ce deține și dacă este pe plus sau pe minus.

**Povestea de Utilizator:**
> Ca **Investitor**, vreau **să văd valoarea curentă și câștigul sau pierderea pentru fiecare poziție și pentru tot portofoliul**, astfel încât **să știu cum stau investițiile mele fără să calculez singur**.

**Definițiile de Făcut:**
- Pentru fiecare poziție se arată valoarea curentă (cantitate × ultimul preț), câștigul sau pierderea în bani și în procente, și momentul ultimului preț.
- Dacă ultimul preț este mai vechi decât întârzierea declarată pentru bursa lui, poziția este marcată **„învechit”** cu ora ultimei actualizări, și nu este prezentată ca valoare curentă.
- Dacă prețul unei poziții lipsește, poziția este marcată **„preț indisponibil”**, nu este socotită ca 0, iar totalul este marcat ca **incomplet** și precizează câte poziții lipsesc.

### DASH-3 — Urmărește simboluri pe care nu le dețin

**Obiectivul actorului:** Investitorul trebuie să urmărească acțiuni de interes înainte să decidă dacă le cumpără.

**Povestea de Utilizator:**
> Ca **Investitor**, vreau **să adaug simboluri într-o listă de urmărire separată de portofoliu**, astfel încât **să văd prețul și variația zilei fără ca ele să schimbe valoarea portofoliului meu**.

**Definițiile de Făcut:**
- Un simbol adăugat apare în lista de urmărire cu ultimul preț, variația zilei și momentul actualizării; valoarea portofoliului nu se schimbă.
- Dacă simbolul nu este acceptat, Investitorul vede „simbol neacceptat” și simbolul nu este adăugat.
- Dacă simbolul există deja în listă, nu apare a doua oară, iar Investitorul vede că este deja urmărit.

### DASH-4 — Vezi totalul în moneda mea

**Obiectivul actorului:** Investitorul cu active în monede diferite trebuie să afle valoarea totală într-o singură monedă.

**Povestea de Utilizator:**
> Ca **Investitor**, vreau **să aleg o monedă de bază și să văd totalul portofoliului convertit în ea**, astfel încât **să înțeleg valoarea întregului portofoliu fără să convertesc manual**.

**Definițiile de Făcut:**
- Totalul este afișat în moneda de bază aleasă, împreună cu cursul folosit și data acestuia.
- Dacă lipsește cursul pentru o monedă, Investitorul vede subtotalurile pe fiecare monedă, iar totalul în moneda de bază este marcat **„indisponibil”** — nu este inventat și nu ignoră pozițiile neconvertite.
- Dacă cursul folosit este mai vechi decât ultima zi lucrătoare, totalul este marcat **„curs învechit”** cu data cursului.

### DASH-5 — Doar eu îmi văd portofoliul

**Obiectivul actorului:** Investitorul trebuie să fie sigur că datele lui financiare nu sunt văzute de alții.

**Povestea de Utilizator:**
> Ca **Investitor**, vreau **ca portofoliul și lista mea de urmărire să fie vizibile doar mie**, astfel încât **datele mele financiare să rămână private**.

**Definițiile de Făcut:**
- După autentificare, Investitorul vede doar propriile poziții și propria listă de urmărire.
- O persoană neautentificată sau alt Utilizator care încearcă să deschidă portofoliul primește **„neautorizat”** și nu vede nicio poziție, valoare sau simbol.
- După deconectare, portofoliul nu mai poate fi văzut fără o nouă autentificare.

### Verificare de acoperire

| Obiectiv | Povești |
|----------|---------|
| 1. Înregistrează pozițiile | DASH-1 |
| 2. Valoare și câștig | DASH-2 |
| 3. Listă de urmărire | DASH-3 |
| 4. Total într-o monedă | DASH-4 |
| 5. Prospețimea și lipsa datelor | DASH-2, DASH-3, DASH-4 |

Rezultate alternative acoperite: **neacceptat** (DASH-1, DASH-3), **învechit** (DASH-2, DASH-4), **lipsă / indisponibil** (DASH-2, DASH-4), **neautorizat** (DASH-5). Nicio poveste nu implementează un obiectiv exclus și nicio poveste nu numește ecrane, baze de date, API-uri sau tehnologii.

---

## 5. C4 System Context view

Diagrama urmează [ghidul oficial C4 System Context](https://c4model.com/diagrams/system-context): sistemul în centru, actorul uman direct și sistemele externe conectate direct, fiecare relație etichetată cu scopul ei. Nu arată nimic din interiorul Dashboard-ului.

```mermaid
flowchart LR
    investor["👤 <b>Investitor</b><br/>[Persoană]<br/>Investitor individual care<br/>își urmărește investițiile"]

    dashboard["<b>Personal Investment Dashboard</b><br/>[Sistem software]<br/>Arată valoarea, câștigul și<br/>prospețimea datelor portofoliului"]

    market["<b>Furnizor de date de piață</b><br/>[Sistem extern]<br/>Prețuri și variații pentru<br/>simbolurile listate"]

    fx["<b>Furnizor de cursuri valutare</b><br/>[Sistem extern]<br/>Cursuri de schimb oficiale"]

    investor -->|"Adaugă poziții și simboluri urmărite;<br/>citește valoarea, câștigul și starea datelor"| dashboard
    dashboard -->|"Cere ultimul preț și verifică<br/>dacă un simbol este acceptat"| market
    market -->|"Returnează preț cu momentul lui,<br/>sau simbol neacceptat / indisponibil"| dashboard
    dashboard -->|"Cere cursul pentru moneda de bază"| fx
    fx -->|"Returnează cursul cu data lui,<br/>sau curs indisponibil"| dashboard

    classDef person fill:#08427b,stroke:#052e56,color:#ffffff
    classDef system fill:#1168bd,stroke:#0b4884,color:#ffffff
    classDef external fill:#999999,stroke:#6b6b6b,color:#ffffff
    class investor person
    class dashboard system
    class market,fx external
```

**Legendă:** albastru închis = persoană (actor uman), albastru = sistemul de interes, gri = sisteme externe.

### Verificarea sistemelor externe

| Sistem extern | Ce responsabilitate a Dashboard-ului are nevoie de el | Ce rezultat furnizează | Ce vede Investitorul când rezultatul lipsește, e învechit sau neacceptat |
|---------------|-----------------------------------------------------|------------------------|-------------------------------------------------------------------------|
| **Furnizor de date de piață** | Calcularea valorii și câștigului (DASH-2), lista de urmărire (DASH-3), validarea simbolului (DASH-1) | Ultimul preț al unui simbol, cu momentul lui; dacă simbolul este acceptat | **Lipsă:** „preț indisponibil”, poziția nu e socotită 0, totalul e „incomplet”. **Învechit:** „învechit” + ora ultimei actualizări. **Neacceptat:** „simbol neacceptat”, simbolul nu e adăugat. |
| **Furnizor de cursuri valutare** | Totalul în moneda de bază (DASH-4) | Cursul de schimb dintre două monede, cu data lui | **Lipsă:** subtotaluri pe monede, total „indisponibil”. **Învechit:** „curs învechit” + data cursului. **Neacceptat** (monedă necunoscută): moneda nu poate fi aleasă ca monedă de bază. |

### Limita sistemului

| În interiorul limitei Dashboard-ului (deține) | În afara limitei (extern) |
|-----------------------------------------------|---------------------------|
| Păstrează pozițiile și lista de urmărire ale Investitorului | Investitorul furnizează simbolul, cantitatea, prețul și data de cumpărare |
| Calculează valoarea, câștigul și totalul | Furnizorul de date de piață decide prețul și ce simboluri acoperă |
| Convertește totalul în moneda de bază | Furnizorul de cursuri valutare decide cursul oficial |
| Decide când un rezultat este „învechit”, „indisponibil” sau „neacceptat” și îl arată clar, fără succes fals | Bursa decide cât de întârziat este prețul |
| Arată portofoliul doar proprietarului lui | Brokerul deține activele reale (neconectat în prima versiune) |

> Sistemul extern deține rezultatul sursă (prețul, cursul). Dashboard-ul deține în continuare modul în care acel rezultat devine clar și sigur pentru Investitor.

---

## Listă de verificare

- [x] Am cercetat cel puțin două produse existente (Google Finance, TradingView).
- [x] Am citat dovezi pentru fiecare model de produs selectat.
- [x] Cercetarea mea a modificat sau a confirmat cel puțin o decizie despre domeniul de aplicare.
- [x] Am cartografiat motivația și influența părților interesate.
- [x] Am separat părțile interesate, actorii umani direcți și sistemele externe.
- [x] Promisiunea produsului meu este o propoziție clară.
- [x] Obiectivele și obiectivele mele excluse sunt compatibile cu promisiunea produsului.
- [x] Am scris cel puțin cinci povești de Utilizator.
- [x] Fiecare poveste are între două și patru definiții de Făcut.
- [x] Cel puțin două povești includ un rezultat alternativ important.
- [x] Dependențele mele externe includ un rezultat lipsă, învechit sau neacceptat, care este vizibil pentru Utilizator.
- [x] Am creat un C4 System Context view pentru Dashboard.
