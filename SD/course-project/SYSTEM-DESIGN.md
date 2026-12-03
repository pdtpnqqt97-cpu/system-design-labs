# Design de sistem: Programări online la clinica stomatologică DentaVita

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

| Câmp | Valoare |
|------|---------|
| Tip document | Propunere pentru întregul sistem (nivel înalt) |
| Stare | Propus, pentru review |
| Cititori | Administratorul clinicii (proprietarul produsului), echipa de inginerie |
| Bază | [README.md](README.md), secțiunile 1–8 (produs, calitate, containere, date, API, ADR-P1, ADR-P2) |
| Document conex | [FEATURE-DESIGN.md](FEATURE-DESIGN.md): rezervarea unui interval fără suprapuneri |

Termenii `MUST`, `SHOULD`, `MUST NOT` au sensul din RFC 2119 / RFC 8174.
Ipotezele sunt marcate cu **(I)**.

---

## 1. Problema și domeniul de aplicare

Clinica „DentaVita” **(I: nume fictiv)** are 6 medici și primește programări doar la telefon,
între 09:00 și 18:00. Recepția pierde apeluri la orele aglomerate, pacienții nu văd orele
libere, iar agenda de hârtie conține uneori aceeași oră de două ori.

**Promisiunea produsului:** Pacientul vede orele libere ale medicilor și își rezervă singur
o programare în mai puțin de 2 minute. **O oră confirmată nu este niciodată dată altui
pacient**, iar pacientul primește confirmarea și un memento prin SMS.

| Element | Conținut |
|---------|----------|
| Actori | Pacient, Recepționer, Medic |
| Sistem extern | **Furnizor SMS** (confirmări, mementouri, coduri OTP, callback de livrare) |
| Obiective | Ore libere per medic, serviciu și zi; rezervare, anulare, mutare; blocări și programări telefonice; agenda Medicului; SMS de confirmare și memento |
| Obiective excluse | Plata online, fișa medicală, mai multe filiale, aplicație mobilă nativă, liste de așteptare |
| Constrângeri | Date cu caracter personal (nume, telefon); fiecare Pacient vede doar propriile programări; durata programării = durata serviciului (30 sau 60 min); anulare online doar cu ≥ 24 h înainte |

---

## 2. Cerințe funcționale

### MUST

- **FR-1.** Afișează doar intervalele în care încape toată durata serviciului, în `WORKING_HOURS`, fără blocări și fără programări `confirmed` (CL-1).
- **FR-2.** Confirmă o rezervare doar după commit-ul durabil al programării (CL-2).
- **FR-3.** Respinge o rezervare care se suprapune cu alta `confirmed` a aceluiași medic, cu `409 slot_taken`, inclusiv la cereri simultane.
- **FR-4.** Tratează o cerere repetată cu aceeași `Idempotency-Key` ca pe aceeași rezervare: același răspuns, o singură programare.
- **FR-5.** Salvează în aceeași tranzacție cu programarea notificările SMS de confirmare și de memento.
- **FR-6.** Permite anularea și mutarea de către Pacient cu ≥ 24 h înainte; ora eliberată devine imediat liberă (CL-3).
- **FR-7.** Permite Recepționerului să blocheze intervale și să introducă programări telefonice, cu aceeași regulă anti-suprapunere (CL-4).
- **FR-8.** Arată Medicului doar agenda proprie; „neprezentare” se marchează doar după ora de început (CL-5).

### SHOULD

- **FR-9.** Trimite SMS-ul de confirmare în ≤ 5 min de la rezervare.
- **FR-10.** Pune în lista Recepției „de sunat” notificările eșuate timp de 24 h.

### MUST NOT

- **FR-11.** Apelarea Furnizorului SMS în interiorul cererii de rezervare.
- **FR-12.** Afișarea unei zile goale când programul nu poate fi citit (se afișează „Programul nu este disponibil acum”).
- **FR-13.** Dezvăluirea programării altui Pacient (răspuns `404 appointment_not_found`).
- **FR-14.** Preluarea `patient_id` din corpul cererii; vine doar din token.
- **FR-15.** Trimiterea unui memento pentru o programare anulată.

---

## 3. Calitate și volum de lucru

Volumul (din README, secțiunea 2.1): ~115 programări/zi, ~70 online, vârf ~18 rezervări/h,
≤ 2 citiri/s cu marjă ×10, ~0,01 scrieri/s, ~230 SMS/zi, ~12 MiB/an.

| ID | Măsură | Țintă | Condiție de funcționare |
|----|--------|-------|-------------------------|
| Q-LAT-1 | Latența citirii orelor libere, în sistem | p95 ≤ 500 ms | 2 citiri/s, baza de date funcționează |
| Q-LAT-2 | Latența rezervării, în sistem | p95 ≤ 1 s | Fără apel sincron la SMS |
| Q-AV-1 | Disponibilitatea rezervărilor online | 99,5% pe lună (≈ 3 h 36 min buget) | L–S 07:00–21:00 |
| Q-CONS-1 | Programări `confirmed` suprapuse pentru același medic | **0** | Întotdeauna, inclusiv la cereri simultane |
| Q-CONS-2 | Read-your-writes pentru Pacient | „Programările mele” arată rezervarea confirmată | Aceeași sesiune |
| Q-NOT-1 | Confirmarea SMS predată furnizorului | 95% în ≤ 5 min | Furnizorul funcționează |
| Q-NOT-2 | SMS duplicate trimise de sistem | 0 | Inclusiv după repornirea worker-ului |

**Ipoteze care trebuie confirmate:** 60% din programări vor fi online (Q-1); vârful de luni
09:00–10:00 conține 25% din rezervările zilei; 4 vizitatori per rezervare. Concluzia nu
depinde de ele: presiunea reală este **corectitudinea la rezervări simultane** și
**comportamentul la căderea Furnizorului SMS**, nu debitul.

---

## 4. Arhitectură

### 4.1. System View (C4 System Context)

```mermaid
flowchart LR
    patient["Pacient<br/>[Person]"]
    reception["Recepționer<br/>[Person]"]
    doctor["Medic<br/>[Person]"]
    system["Sistem de programări DentaVita<br/>[Software System]<br/>Program, programări, notificări"]
    sms["Furnizor SMS<br/>[External System]<br/>Livrează mesaje text"]

    patient -->|"Caută ore libere, rezervă, anulează"| system
    reception -->|"Blochează intervale, programări telefonice"| system
    doctor -->|"Vede agenda, marchează rezultatul"| system
    system -->|"Trimite confirmări, mementouri, coduri OTP"| sms
    sms -->|"Raportează livrarea"| system
```

### 4.2. Container View (prezentare generală)

```mermaid
flowchart LR
    patient["Pacient<br/>[Person]"]
    staff["Recepționer / Medic<br/>[Person]"]
    sms["Furnizor SMS<br/>[External]"]

    subgraph sys["Sistem de programări DentaVita"]
        web["Web App<br/>[Container: SPA]<br/>Ecrane Pacient și personal"]
        api["Booking API<br/>[Container: aplicație web, 2 instanțe]<br/>Auth, validare, disponibilitate, rezervări"]
        db[("Clinic Database<br/>[Container: PostgreSQL, primar + rezervă sincronă]<br/>Program, programări, outbox notificări")]
        worker["Notification Worker<br/>[Container: proces de fundal, 1 instanță]<br/>Trimite SMS din outbox, mementouri"]
    end

    patient -->|"HTTPS"| web
    staff -->|"HTTPS"| web
    web -->|"JSON / HTTPS"| api
    api -->|"Citește program, scrie programări + notificări (o tranzacție)"| db
    worker -->|"Ia notificări în așteptare, salvează rezultatul"| db
    worker -->|"Trimite SMS (timeout 5 s)"| sms
    sms -->|"Callback de livrare"| api
```

| Container | Responsabilitate | Nu face |
|-----------|------------------|---------|
| Web App | Ecranele; mesajele „Ora nu mai este liberă”, „Programul nu este disponibil acum”; generează `Idempotency-Key` | Nu decide dacă o oră e liberă |
| Booking API | Token, validare, regula de 24 h, calculul orelor libere, rezervarea | Nu apelează Furnizorul SMS (FR-11); nu păstrează stare locală |
| Clinic Database | Înregistrarea de referință; aplică regula anti-suprapunere prin constrângere de excludere | Nu are replici de citire (ar putea arăta liberă o oră ocupată) |
| Notification Worker | Trimite SMS din outbox, reîncearcă cu backoff, închide mementourile programărilor anulate | Nu modifică programări |

### 4.3. Înregistrările care stabilesc starea importantă

| Fapt | Înregistrarea care decide | Regulă |
|------|---------------------------|--------|
| O oră este ocupată | `APPOINTMENT` cu `status = confirmed` și `[start_at, end_at)` | Constrângerea de excludere (ADR-P1) |
| O oră este indisponibilă | `SCHEDULE_BLOCK` sau lipsa în `WORKING_HOURS` | Orele libere se calculează la citire, nu se stochează |
| O cerere a fost deja tratată | `IDEMPOTENCY_KEY` (cheie + `patient_id` + `request_hash`) | Salvată în aceeași tranzacție cu programarea; expiră după 24 h |
| Un SMS trebuie trimis | `NOTIFICATION` cu `status = pending` | Unică pe `(appointment_id, kind)` |
| Un SMS a fost predat | `NOTIFICATION.status = sent` + `provider_message_id` | Scris de worker după acceptarea furnizorului |

---

## 5. Fluxul principal și defecțiunile

Parcursul ales: **Pacientul rezervă o oră și primește SMS-ul de confirmare**, la limita sistemului.

```mermaid
sequenceDiagram
    actor P as Pacient
    participant SYS as Sistem DentaVita
    participant S as Furnizor SMS

    P->>SYS: Cere ore libere Dr. Rusu, Detartraj, luni
    SYS-->>P: 09:00, 10:00, 11:30 ...
    P->>SYS: Rezervă 10:00 (Idempotency-Key k-91)
    SYS->>SYS: Commit programare + notificări (o tranzacție)
    SYS-->>P: 201 „Programare confirmată”
    Note over SYS,S: În fundal, în câteva secunde
    SYS->>S: Trimite SMS de confirmare
    S-->>SYS: Acceptat, provider_message_id
    S-->>P: SMS „Programare luni 10:00, Dr. Rusu”
    S->>SYS: Callback de livrare
```

**Punctul de succes:** commit-ul tranzacției care conține `APPOINTMENT confirmed`,
`IDEMPOTENCY_KEY` și cele două `NOTIFICATION pending` (confirmare și memento). Abia apoi
Pacientul primește `201`. SMS-ul are punctul lui de succes separat: `NOTIFICATION = sent`.

**Ce vede Pacientul când o dependență cade:**

| Dependență căzută | Rezultat vizibil |
|-------------------|------------------|
| Furnizor SMS | Rezervarea funcționează normal și apare „Programare confirmată”. SMS-ul vine mai târziu; după 24 h de eșecuri Recepția îl sună. |
| Clinic Database (primar) | Failover la rezervă în ~30–60 s **(I)**. Între timp `503 schedule_unavailable` și „Programul nu este disponibil acum”; nu se confirmă nicio rezervare. |
| O instanță Booking API | Cererea în curs poate eșua; Web App o repetă cu aceeași `Idempotency-Key`, fără dublă programare. |
| Notification Worker | Rezervările continuă; SMS-urile rămân `pending` și pleacă după repornire. |

---

## 6. Soluții și decizie

Ambele soluții îndeplinesc FR-1…FR-15 și sunt comparate cu aceleași ținte.

### A. Aplicație modulară: Booking API + Notification Worker + o bază de date

Containerele din secțiunea 4. Toată starea de afaceri stă într-o singură bază PostgreSQL.
Regula anti-suprapunere este o constrângere a bazei de date (ADR-P1), iar SMS-ul pleacă
printr-un outbox în aceeași tranzacție (ADR-P2).

### B. Microservicii cu broker de mesaje

Trei servicii, fiecare cu baza lui: **Scheduling** (program, blocări, ore libere),
**Booking** (programări) și **Notifications** (SMS). Booking cere la Scheduling dacă ora e
liberă, salvează programarea și publică `AppointmentConfirmed` pe un broker (de ex. RabbitMQ);
Notifications consumă evenimentul și trimite SMS-ul.

| Criteriu | A. Aplicație modulară | B. Microservicii + broker |
|----------|-----------------------|---------------------------|
| Q-CONS-1 (0 suprapuneri) | O constrângere într-o singură bază; corectă și la cereri simultane | Blocările (Scheduling) și programările (Booking) sunt în baze diferite → verificare între servicii, fereastră de cursă sau tranzacție distribuită |
| Q-LAT-2 (p95 ≤ 1 s) | O tranzacție locală | Un apel sincron Booking → Scheduling în plus pe rezervare |
| Q-AV-1 (99,5%) | 3 componente de operat; failover DB | 3 servicii + 3 baze + broker; fiecare poate opri rezervarea |
| Q-NOT-2 (0 duplicate) | Outbox + unicitate `(appointment_id, kind)` | Brokerul livrează „cel puțin o dată” → deduplicare în Notifications |
| Volum | 2 citiri/s și 70 rezervări/zi încap ușor | Scalare independentă care nu este necesară |
| Cost | Mic, potrivit pentru o clinică cu 6 medici | Operare, monitorizare și deploy de 3–4 ori mai mari |

**Decizie: A.** Motivul decisiv: **invariantul Q-CONS-1 se poate garanta cu o singură
constrângere într-o singură bază de date**; în B ar traversa două servicii și ar cere
coordonare distribuită pentru un volum de 70 de rezervări/zi.

**Consecință negativă:** toate funcțiile depind de aceeași bază PostgreSQL. O cădere a ei
oprește și citirile, și rezervările (până la failover), iar un deploy al Booking API atinge
toate funcțiile simultan. Dacă clinica crește la mai multe filiale (exclus în v1), separarea
trebuie reanalizată.

### ADR-P3: Sistemul este o aplicație modulară cu o singură bază de date

| Câmp | Înregistrare |
|------|--------------|
| Stare | Propus |
| Context | 70 rezervări online/zi, ≤ 2 citiri/s, Q-CONS-1 = 0 suprapuneri, Q-AV-1 = 99,5%, o echipă mică |
| Decizie | A: Web App + Booking API (2 instanțe) + Notification Worker + Clinic Database (PostgreSQL, primar + rezervă) |
| Alternativă | B: microservicii Scheduling / Booking / Notifications cu broker |
| Consecințe | Regula anti-suprapunere și outbox-ul stau într-o singură tranzacție locală; în schimb, baza de date este un punct comun de cădere, acoperit doar de failover |
| Decizii legate | ADR-P1 (constrângere de excludere), ADR-P2 (outbox + worker) — vezi README, secțiunea 7 |

---

## 7. Riscuri și întrebări deschise

| Risc | Efect | Răspuns | Responsabil |
|------|-------|---------|-------------|
| Calculul orelor libere greșește la granițe (serviciu de 60 min la 19:30) | Pacientul vede o oră care apoi dă `422` | Teste pe cazuri-limită; constrângerea rămâne ultima apărare | Inginerul backend |
| Furnizorul SMS cade o zi întreagă | Fără confirmări și mementouri → mai multe neprezentări | Lista „de sunat” după 24 h de eșec; alertă pe notificări `pending` > 15 min | Administratorul clinicii |
| Failover-ul DB durează mai mult decât estimarea | Consumă bugetul Q-AV-1 de 3 h 36 min | Test de failover lunar; măsurarea duratei reale | Inginerul backend |
| Date personale (telefon) expuse în jurnale | Încălcarea legii protecției datelor | `404` pentru programări străine; jurnale fără numere complete | Inginerul backend |

| ID | Întrebare deschisă | Acțiune următoare | Responsabil | Când este necesar răspunsul |
|----|--------------------|-------------------|-------------|-----------------------------|
| Q-1 | Ce procent din programări vor fi online (ipoteza 60%)? | Întreabă administratorul; măsoară în prima lună | Proprietarul produsului | Înainte de lansare; nu schimbă arhitectura |
| Q-2 | Furnizorul SMS deduplică după o referință a clientului? | Citește documentația furnizorului ales | Inginerul backend | **Înainte de implementarea worker-ului** (decide Q-NOT-2) |
| Q-3 | Autentificarea Pacientului prin cod SMS este acceptată de clinică? | Discuție cu administratorul | Proprietarul produsului | **Înainte de acceptarea designului** |
| Q-4 | Ce se întâmplă cu programările când un medic se îmbolnăvește? | Definește fluxul „anulare în masă + SMS” | Proprietarul produsului | Poate rămâne pentru v2 |
