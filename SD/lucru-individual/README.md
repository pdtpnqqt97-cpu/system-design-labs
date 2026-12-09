# Proiectul de curs: Programări online la o clinică stomatologică

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

Document cumulativ. Fiecare secțiune aplică metoda unui Laborator comun unui alt domeniu
decât Personal Investment Dashboard. Diagramele sunt blocuri Mermaid păstrate în document.
Ipotezele sunt marcate cu **(I)**; întrebările nerezolvate sunt în secțiunea 8.

| Secțiune | Metoda aplicată din |
|----------|---------------------|
| 0. Variantele propuse | Cerințele proiectului |
| 1. Produsul | Lab 1 (Lecția 2) |
| 2. Calitate și volum de lucru | Lab 2 (Lecția 3) |
| 3. Limita și containerele | Lab 3 (Lecția 4) |
| 4. Scalare și disponibilitate | Lab 4 (Lecția 5) |
| 5. Modelul datelor și API-ul | Lab 5 (Lecția 6) |
| 6. Fluxuri, defecțiuni și lucru în fundal | Lecțiile 7–8 |
| 7. Soluții și decizii (ADR) | Lab 6 (Lecția 10) |
| 8. Riscuri și întrebări deschise | Lab 6 (Lecția 10) |

---

## 0. Variantele propuse

| | Varianta 1: Programări la o clinică stomatologică | Varianta 2: Rezervări la biblioteca universității |
|---|---|---|
| Parte interesată principală | Administratorul clinicii | Bibliotecarul-șef |
| Rezultat util | Pacienții rezervă singuri un interval; nicio oră nu e dată de două ori | Studenții rezervă de acasă un exemplar disponibil |
| Actori / sisteme externe | Pacient, Recepționer, Medic, Serviciu SMS | Student, Bibliotecar, autentificarea universității, Serviciu e-mail |
| Citire importantă | Intervalele libere pe zi | Căutarea cu disponibilitatea exemplarelor |
| Flux care modifică starea | Rezervarea unui interval | Rezervarea unui exemplar |
| Defecțiune realistă | SMS-ul nu răspunde; dublu-click pe „Rezervă” | Procesul de expirare cade la jumătate |

**Aleasă: Varianta 1.** Regula „un medic nu are două programări suprapuse” creează o
presiune clară de corectitudine la rezervări simultane, iar dependența de SMS oferă un
caz realist de defectare. Domeniul este dominat de scrieri, deci diferit de Dashboard.

---

## 1. Produsul

### 1.1. Problema

Clinica „DentaVita” **(I: nume fictiv)** din Chișinău are 6 medici și primește programări
doar la telefon, între 09:00 și 18:00. Recepția pierde apeluri în orele aglomerate, iar
pacienții nu pot vedea orele libere. Uneori aceeași oră este notată de două ori în agenda de hârtie.

### 1.2. Părți interesate și actori

| Parte interesată | Interes | Influență | Actor în sistem? |
|------------------|---------|-----------|------------------|
| Administratorul clinicii | Mare: agendă plină, mai puține neprezentări | Mare | Nu (primește rapoarte în afara v1) |
| Pacientul | Mare: rezervă rapid, primește confirmare | Mare | **Da** |
| Recepționerul | Mare: mai puține apeluri, agendă corectă | Medie | **Da** |
| Medicul | Mediu: își vede agenda zilei | Medie | **Da** |
| Furnizorul SMS | Mic | Mare (livrarea mesajelor) | Sistem extern |
| Autoritatea pentru protecția datelor | Mic | Mare | Nu (constrângere) |

### 1.3. Promisiunea produsului

> Pacientul vede orele libere ale medicilor și își rezervă singur o programare în mai puțin
> de 2 minute. **O oră confirmată nu este niciodată dată altui pacient**, iar pacientul
> primește confirmarea și un memento prin SMS.

### 1.4. Obiective și obiective excluse

| Obiective (v1) | Excluse |
|----------------|---------|
| Afișarea intervalelor libere per medic, serviciu și zi | Plata online și facturarea |
| Rezervarea, anularea și mutarea programării de către Pacient | Fișa medicală, radiografii, rețete |
| Blocarea intervalelor și programările telefonice de către Recepționer | Mai multe clinici sau filiale |
| Agenda zilei pentru Medic, cu marcarea „efectuată” / „neprezentare” | Aplicație mobilă nativă |
| Confirmare și memento prin SMS | Liste de așteptare și programări recurente |

**Constrângeri:** datele pacientului sunt date cu caracter personal (nume, telefon); fiecare
Pacient vede doar propriile programări; o programare durează cât serviciul ales (30 sau 60 min).

### 1.5. Povești de Utilizator

| ID | Poveste | Definiția de Făcut |
|----|---------|--------------------|
| CL-1 | Ca Pacient, vreau să văd orele libere ale unui medic pentru un serviciu, ca să aleg una. | Se arată doar intervalele în care încape toată durata serviciului; intervalele trecute și cele blocate nu apar; dacă datele nu pot fi citite, apare „Programul nu este disponibil acum”, nu o zi goală. |
| CL-2 | Ca Pacient, vreau să rezerv o oră și să primesc confirmare. | Succes doar după salvarea durabilă; dacă ora a fost luată între timp, apare „Ora nu mai este liberă” și lista actualizată; un dublu-click creează o singură programare; SMS-ul de confirmare pleacă în ≤ 5 min. |
| CL-3 | Ca Pacient, vreau să anulez sau să mut programarea. | Permis cu ≥ 24 h înainte; mai târziu apare „Sunați la recepție”; ora eliberată devine imediat liberă. |
| CL-4 | Ca Recepționer, vreau să blochez intervale și să introduc programări telefonice. | Nu se poate bloca un interval cu programare confirmată fără anularea ei explicită; programarea telefonică respectă aceeași regulă anti-suprapunere. |
| CL-5 | Ca Medic, vreau să văd agenda zilei și să marchez rezultatul. | Agenda arată doar programările medicului autentificat; „neprezentare” se poate marca doar după ora de început. |

### 1.6. Limita sistemului (C4 System Context)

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
    system -->|"Trimite confirmări și mementouri"| sms
    sms -->|"Raportează livrarea"| system
```

Sistemul **deține**: programul medicilor, intervalele blocate, programările și starea lor,
istoricul notificărilor. **Nu deține**: livrarea efectivă a SMS-ului (aparține furnizorului).

Autentificarea Pacientului se face prin cod SMS trimis pe numărul de telefon (OTP) **(I)**;
Recepționerii și Medicii au conturi create de administrator.

---

## 2. Calitate și volum de lucru

### 2.1. Estimarea volumului

```text
Medici: 6; program L–S 08:00–20:00 (12 h) → 6 × 24 intervale de 30 min = 144 intervale/zi
Ocupare țintă 80% → ~115 programări/zi; ~60% online (I) → ~70 rezervări online/zi

Vârf: 09:00–10:00 luni (I: 25% din rezervările zilei) → ~18 rezervări/h
Sesiuni la vârf: 18 rezervări × 4 vizitatori per rezervare (I) = 72 sesiuni/h
Citiri per sesiune: ~10 (medici, servicii, zile, ore libere)
→ 720 citiri/h ≈ 0,2 citiri/s; ×10 marjă pentru campanii/promoții → 2 citiri/s
Scrieri: ~18 rezervări/h + anulări ≈ 0,01 scrieri/s

Stocare: programare ~300 B; 115/zi × 365 = ~42.000/an ≈ 12 MiB/an
SMS: 2 per programare (confirmare + memento) ≈ 230 SMS/zi
```

**Concluzie:** volumul este foarte mic. O proiectare simplă (o aplicație, o bază de date)
este suficientă. Presiunea reală nu este debitul, ci **corectitudinea la rezervări simultane**
și **comportamentul la defectarea furnizorului SMS**.

### 2.2. Ținte de calitate

| ID | Măsură | Țintă | Condiție |
|----|--------|-------|----------|
| Q-LAT-1 | Latența citirii orelor libere, în sistem | p95 ≤ 500 ms | 2 citiri/s, baza de date funcționează |
| Q-LAT-2 | Latența rezervării, în sistem | p95 ≤ 1 s | Fără apel sincron la SMS |
| Q-AV-1 | Disponibilitatea rezervărilor online | 99,5% pe lună (≈ 3 h 36 min buget) | L–S 07:00–21:00 |
| Q-CONS-1 | Programări confirmate suprapuse pentru același medic | **0**, inclusiv la cereri simultane | Întotdeauna |
| Q-CONS-2 | Read-your-writes pentru Pacient | După o rezervare confirmată, „Programările mele” o arată | Aceeași sesiune |
| Q-NOT-1 | Confirmarea SMS predată furnizorului | 95% în ≤ 5 min de la rezervare | Furnizorul funcționează |
| Q-NOT-2 | SMS duplicate pentru aceeași notificare | 0 trimise de sistem (furnizorul poate livra rar dublu) | Inclusiv după repornire |

---

## 3. Limita și containerele

```mermaid
flowchart LR
    patient["Pacient<br/>[Person]"]
    staff["Recepționer / Medic<br/>[Person]"]
    sms["Furnizor SMS<br/>[External]"]

    subgraph sys["Sistem de programări DentaVita"]
        web["Web App<br/>[Container: SPA]<br/>Ecrane Pacient și personal"]
        api["Booking API<br/>[Container: aplicație web]<br/>Auth, validare, disponibilitate, rezervări"]
        db[("Clinic Database<br/>[Container: DB relațională]<br/>Program, programări, outbox notificări")]
        worker["Notification Worker<br/>[Container: proces de fundal]<br/>Trimite SMS din outbox, mementouri"]
    end

    patient -->|"HTTPS"| web
    staff -->|"HTTPS"| web
    web -->|"JSON / HTTPS"| api
    api -->|"Citește program, scrie programări + notificări (o tranzacție)"| db
    worker -->|"Ia notificări în așteptare, salvează rezultatul"| db
    worker -->|"Trimite SMS (timeout 5 s)"| sms
    sms -->|"Callback de livrare"| api
```

| Container | Responsabilitate | De ce există |
|-----------|------------------|--------------|
| Web App | Ecranele; afișează „ora nu mai e liberă”, „program indisponibil” | Interfața celor trei actori |
| Booking API | Autentificare, reguli de anulare (24 h), calculul orelor libere, rezervare | Singurul loc unde se aplică regulile de afaceri |
| Clinic Database | **Înregistrarea de referință** pentru program și programări; aplică regula anti-suprapunere | Un singur loc decide dacă o oră e ocupată |
| Notification Worker | Trimite SMS-urile din outbox, reîncearcă, programează mementouri | Rezervarea nu așteaptă furnizorul SMS (Q-LAT-2) |

**Înregistrări de referință:**

| Fapt | Înregistrarea care decide |
|------|---------------------------|
| O oră este ocupată | `APPOINTMENT` cu stare `confirmed` și intervalul ei |
| O oră este indisponibilă | `SCHEDULE_BLOCK` sau lipsa în `WORKING_HOURS` |
| Un SMS trebuie trimis | `NOTIFICATION` cu stare `pending` |
| Un SMS a fost predat | `NOTIFICATION.status = sent` + `provider_message_id` |

---

## 4. Scalare și disponibilitate

Volumul (≤ 2 citiri/s) nu cere scalare orizontală pentru capacitate. Decizii:

- **Booking API: 2 instanțe** în spatele unui load balancer, doar pentru disponibilitate
  (o instanță poate fi repornită la deploy). Fără stare în instanță; sesiunea este un token.
- **Clinic Database: un primar + o replică sincronă de rezervă (failover), fără replici de citire.**
  Replicile de citire ar putea arăta ca liberă o oră deja rezervată și nu sunt necesare la acest volum.
- **Fără cache pentru orele libere.** Un cache ar adăuga risc de afișare greșită fără câștig
  de latență (Q-LAT-1 este atins direct din baza de date la 2 citiri/s). Regula anti-suprapunere
  rămâne oricum în baza de date, deci un cache nu ar putea produce o dublă rezervare,
  doar un mesaj „ora nu mai e liberă” mai des.
- **Notification Worker: 1 instanță activă.** O cădere întârzie SMS-urile, nu rezervările.

| Defecțiune | Efect vizibil |
|------------|---------------|
| O instanță Booking API cade | Cererea în curs poate eșua; Web App reîncearcă cu același `Idempotency-Key` |
| Baza de date primară cade | Failover la rezervă (~30–60 s **(I)**); între timp `503 schedule_unavailable` |
| Worker-ul cade | SMS-urile rămân `pending`; pleacă după repornire |

---

## 5. Modelul datelor și API-ul

### 5.1. Model logic

```mermaid
erDiagram
    DOCTOR ||--o{ WORKING_HOURS : "lucrează"
    DOCTOR ||--o{ SCHEDULE_BLOCK : "are blocat"
    DOCTOR ||--o{ APPOINTMENT : "primește"
    SERVICE ||--o{ APPOINTMENT : "pentru"
    PATIENT ||--o{ APPOINTMENT : "rezervă"
    APPOINTMENT ||--o{ NOTIFICATION : "generează"
    PATIENT ||--o{ IDEMPOTENCY_KEY : "trimite"

    DOCTOR {
        uuid doctor_id PK
        text full_name
        bool active
    }
    SERVICE {
        uuid service_id PK
        text name
        int duration_min "30 sau 60"
    }
    WORKING_HOURS {
        uuid doctor_id FK
        int weekday "1-6"
        time start_time
        time end_time
    }
    SCHEDULE_BLOCK {
        uuid block_id PK
        uuid doctor_id FK
        timestamptz start_at
        timestamptz end_at
        text reason
    }
    PATIENT {
        uuid patient_id PK
        text phone UK "E.164"
        text full_name
    }
    APPOINTMENT {
        uuid appointment_id PK
        uuid doctor_id FK
        uuid patient_id FK
        uuid service_id FK
        timestamptz start_at
        timestamptz end_at
        text status "confirmed|cancelled|completed|no_show"
        text source "online|phone"
        timestamptz created_at
    }
    NOTIFICATION {
        uuid notification_id PK
        uuid appointment_id FK
        text kind "confirmation|reminder|cancellation"
        timestamptz send_after
        text status "pending|sent|failed"
        int attempts
        text provider_message_id
    }
    IDEMPOTENCY_KEY {
        text key PK
        uuid patient_id FK
        text request_hash
        int response_status
        jsonb response_body
        timestamptz expires_at
    }
```

**Invariante:**

1. **Fără suprapuneri:** pentru același `doctor_id`, două programări `confirmed` nu au
   intervalele `[start_at, end_at)` suprapuse (vezi ADR-P1).
2. `end_at = start_at + SERVICE.duration_min`; intervalul este în `WORKING_HOURS` și nu
   intersectează un `SCHEDULE_BLOCK`.
3. O programare `cancelled`, `completed` sau `no_show` nu mai ocupă ora și nu se mai schimbă.
4. `NOTIFICATION (appointment_id, kind)` este unică → cel mult un SMS de confirmare per programare.
5. Valorile derivate (orele libere, „se poate anula”) nu se stochează; se calculează la citire.

### 5.2. API HTTP

Toate răspunsurile de eroare au forma `{"error": {"code", "message"}}`.

| Metodă și cale | Cine | Succes | Erori |
|----------------|------|--------|-------|
| `GET /v1/doctors?serviceId=` | Oricine | 200 lista medicilor activi | 400 `invalid_service` |
| `GET /v1/doctors/{doctorId}/availability?serviceId=&date=` | Oricine | 200 `{date, durationMin, slots:[{startAt,endAt}]}` | 400 `invalid_date` (trecut sau > 60 zile), 404 `doctor_not_found`, 503 `schedule_unavailable` |
| `POST /v1/appointments` + `Idempotency-Key` | Pacient | 201 + `Location` | 400 `invalid_request`, 409 `slot_taken`, 422 `outside_working_hours`, 409 `idempotency_key_reused` (alt corp), 503 |
| `GET /v1/me/appointments` | Pacient | 200 programările proprii | 401 `authentication_required` |
| `POST /v1/appointments/{id}/cancel` | Pacientul proprietar sau Recepționer | 200 `cancelled` (și la repetare) | 404 `appointment_not_found` (inclusiv pentru alt Pacient), 409 `too_late_to_cancel` |
| `POST /v1/appointments/{id}/reschedule` | Pacientul proprietar | 200 programarea mutată | 409 `slot_taken`, 409 `too_late_to_cancel` |
| `POST /v1/doctors/{doctorId}/blocks` | Recepționer | 201 | 409 `block_conflicts_appointments` (cu lista lor) |
| `GET /v1/doctors/me/agenda?date=` | Medic | 200 agenda zilei | 403 `forbidden` |
| `POST /v1/appointments/{id}/outcome` `{completed\|no_show}` | Medicul programării | 200 | 409 `too_early` |
| `POST /v1/sms/delivery-callbacks` | Furnizor SMS (semnătură) | 204 | 401 `invalid_signature` |

**Reguli de acces:**

- `patient_id` vine doar din token, niciodată din corpul cererii.
- Accesul la programarea altui Pacient întoarce `404`, nu `403`, ca să nu dezvăluie existența ei.
- Mutarea unei programări înseamnă anularea celei vechi și crearea celei noi, într-o singură
  tranzacție. Dacă ora nouă e ocupată, cea veche rămâne neschimbată.

---

## 6. Fluxuri, defecțiuni și lucru în fundal

### 6.1. Rezervarea (flux principal)

```mermaid
sequenceDiagram
    actor P as Pacient
    participant W as Web App
    participant A as Booking API
    participant D as Clinic Database
    participant N as Notification Worker
    participant S as Furnizor SMS

    P->>W: Alege Dr. Rusu, Detartraj, 10:00
    W->>A: POST /v1/appointments (Idempotency-Key k-91)
    A->>D: BEGIN, verifică cheia k-91
    A->>D: INSERT APPOINTMENT confirmed 10:00–10:30
    A->>D: INSERT NOTIFICATION confirmation pending
    A->>D: Salvează răspunsul pentru k-91, COMMIT
    D-->>A: Commit OK
    A-->>W: 201 Created
    W-->>P: „Programare confirmată”
    N->>D: Ia notificările pending (send_after ≤ now)
    N->>S: Trimite SMS (referință = notification_id)
    S-->>N: Acceptat, provider_message_id
    N->>D: NOTIFICATION = sent
```

**Punctul de succes:** commit-ul tranzacției care conține programarea și notificarea în
așteptare (outbox). SMS-ul are punctul lui de succes separat: `NOTIFICATION = sent`.

### 6.2. Doi Pacienți aleg aceeași oră

```mermaid
sequenceDiagram
    participant A1 as API (Pacient Ana)
    participant A2 as API (Pacient Ion)
    participant D as Clinic Database

    A1->>D: INSERT Dr. Rusu 10:00–10:30
    A2->>D: INSERT Dr. Rusu 10:00–10:30
    D-->>A1: OK, COMMIT
    D--xA2: Încălcarea constrângerii de excludere
    A2-->>A2: ROLLBACK, 409 slot_taken
    Note over A2: Web App reîncarcă orele libere și afișează „Ora nu mai este liberă”
```

### 6.3. Răspuns pierdut și dublu-click

Pacientul apasă „Rezervă”, conexiunea se pierde după commit, iar Web App repetă cererea cu
**aceeași** `Idempotency-Key`. API-ul găsește cheia salvată în aceeași tranzacție cu
programarea și întoarce **același** `201`, fără a crea o a doua programare. O cheie
refolosită cu alt corp → `409 idempotency_key_reused`. Cheile expiră după 24 h.

### 6.4. Furnizorul SMS nu răspunde

| Situație | Comportament | Ce vede Pacientul |
|----------|--------------|-------------------|
| Timeout 5 s sau `5xx` | `attempts + 1`; `send_after = now + backoff` (1, 2, 4, 8 … max. 30 min, cu jitter) | Programarea este deja confirmată pe ecran; SMS-ul vine mai târziu |
| Răspuns pierdut după ce furnizorul a acceptat | Reîncercarea folosește aceeași referință (`notification_id`); dacă furnizorul deduplică după referință, nu se trimite dublu **(întrebarea Q-2)** | Cel mult un SMS duplicat, rar |
| 24 h de eșecuri | `NOTIFICATION = failed`; apare în lista Recepției „de sunat” | Recepția îl sună |
| Memento după anulare | Worker-ul verifică starea programării înainte de trimitere; dacă e `cancelled`, notificarea se închide fără SMS | Nu primește memento greșit |
| Worker-ul cade | Notificările rămân `pending`; după repornire se reiau (preluare cu `FOR UPDATE SKIP LOCKED`) | SMS întârziat |

Mementoul este o `NOTIFICATION kind=reminder` creată în aceeași tranzacție cu programarea,
cu `send_after = start_at − 24 h`.

---

## 7. Soluții și decizii

### ADR-P1: Cum garantăm că un medic nu are programări suprapuse

| Soluție | Cum funcționează | Beneficiu | Cost / risc |
|---------|------------------|-----------|-------------|
| A. Intervale pre-generate | Un tabel `SLOT` cu un rând per medic și 30 min, generat pentru 60 de zile. Rezervarea face `UPDATE slot SET appointment_id=… WHERE status='free'` pentru 1 sau 2 rânduri. | Disponibilitatea este o simplă citire a rândurilor libere | Un serviciu de 60 min trebuie să ocupe 2 rânduri atomic; programul schimbat cere regenerarea rândurilor; un job în plus care poate eșua |
| B. Interval pe programare + constrângere de excludere | `APPOINTMENT` are `[start_at, end_at)`; baza de date respinge suprapunerea pentru același medic (`EXCLUDE USING gist (doctor_id WITH =, tstzrange(start_at, end_at) WITH &&) WHERE (status = 'confirmed')`) | Regula stă într-un singur loc și funcționează pentru orice durată; nu există date generate | Orele libere se calculează (program − blocări − programări); depinde de o funcție specifică PostgreSQL |

**Decizie: B.** Motivul decisiv: **invariantul Q-CONS-1 este garantat de baza de date pentru
orice durată a serviciului**, fără job de generare și fără actualizări pe mai multe rânduri.
**Consecință negativă:** calculul orelor libere este mai complex și trebuie testat atent
(granițe de program, blocări parțiale); proiectul se leagă de PostgreSQL.
Sursă: [PostgreSQL — Exclusion constraints](https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-EXCLUSION).

### ADR-P2: Cum se trimite SMS-ul de confirmare

| Soluție | Cum funcționează | Beneficiu | Cost / risc |
|---------|------------------|-----------|-------------|
| A. Apel sincron din Booking API | După commit, API-ul cheamă furnizorul și abia apoi răspunde | Simplu; fără worker | Timeout de 5 s la furnizor → încalcă Q-LAT-2; o cădere a API-ului după commit pierde SMS-ul |
| B. Outbox în aceeași tranzacție + Notification Worker | Programarea și `NOTIFICATION pending` se salvează împreună; worker-ul trimite și reîncearcă | Rezervarea nu depinde de furnizor; niciun SMS pierdut | Un proces în plus; SMS-ul întârzie câteva secunde; reîncercările pot duce la duplicate |

**Decizie: B.** Motivul decisiv: **Q-AV-1 și Q-LAT-2 nu trebuie să depindă de furnizorul SMS**,
iar outbox-ul garantează că fiecare programare confirmată are notificarea salvată.
**Consecință negativă:** încă un proces de monitorizat; confirmarea pe SMS nu mai este instantanee.

### Comparație la nivel de sistem

| Variantă | Descriere | De ce nu / de ce da |
|----------|-----------|---------------------|
| Monolit: Booking API + Worker + o bază de date (aleasă) | Containerele din secțiunea 3 | Volumul de 2 citiri/s nu justifică mai mult |
| Microservicii (Scheduling, Booking, Notifications) cu broker de mesaje | Fiecare cu baza lui | Invariantul anti-suprapunere ar traversa servicii → tranzacții distribuite; cost de operare mare pentru 70 de rezervări/zi |

---

## 8. Riscuri și întrebări deschise

| Risc | Efect | Răspuns | Responsabil |
|------|-------|---------|-------------|
| Calculul orelor libere greșește la granițe (ex. serviciu 60 min la 19:30) | Pacientul vede o oră care apoi dă 422 | Teste pe cazuri-limită; constrângerea rămâne ultima apărare | Inginerul backend |
| Furnizorul SMS cade o zi întreagă | Fără confirmări și mementouri → mai multe neprezentări | Lista „de sunat” pentru Recepție după 24 h de eșec | Administratorul clinicii |
| Pacienții rezervă și nu vin | Ore pierdute | Mementoul la 24 h; v2: limită de programări active per Pacient | Proprietarul produsului |
| Date personale (telefon) expuse | Încălcarea legii protecției datelor | Acces doar la propriile programări (404); jurnalizare fără numere complete | Inginerul backend |

| ID | Întrebare deschisă | Acțiune următoare | Responsabil | Când |
|----|--------------------|-------------------|-------------|------|
| Q-1 | Ce procent din programări vor fi online? (ipoteza 60%) | Întreabă administratorul; măsoară în prima lună | Proprietarul produsului | Înainte de lansare (nu schimbă arhitectura) |
| Q-2 | Furnizorul SMS deduplică după o referință a clientului? | Citește documentația furnizorului ales | Inginerul backend | **Înainte de implementarea worker-ului** |
| Q-3 | Autentificarea Pacientului prin cod SMS este acceptată de clinică? | Discuție cu administratorul | Proprietarul produsului | Înainte de acceptarea designului |
| Q-4 | Ce se întâmplă cu programările când un medic se îmbolnăvește? | Definește fluxul „anulare în masă + SMS” | Proprietarul produsului | Poate rămâne pentru v2 |

---

## Lab 6 — documente de proiectare

Metoda din Lecția 10 aplicată proiectului, în două documente legate între ele:

| Document | Nivel | Conținut |
|----------|-------|----------|
| [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md) | Înalt, întregul sistem | Problemă și domeniu, cerințe `MUST`/`SHOULD`/`MUST NOT`, ținte de calitate, System View + Container View, rezervarea la limita sistemului și căderile dependențelor, aplicație modulară vs. microservicii + ADR-P3, riscuri și întrebări |
| [FEATURE-DESIGN.md](FEATURE-DESIGN.md) | Mediu, o funcționalitate | Rezervarea unui interval fără suprapuneri, cu `Idempotency-Key` și confirmare SMS prin outbox: date și reguli, calea normală, răspuns pierdut + timeout SMS, constrângere de excludere vs. `SLOT` pre-generate, teste, riscuri |

- **ADR-P3 (sistem):** o aplicație modulară cu o singură bază PostgreSQL. Motiv decisiv:
  Q-CONS-1 se garantează cu o constrângere locală. Cost: baza de date este un punct comun de cădere.
- **Funcționalitate:** confirmă ADR-P1 și ADR-P2; cheia de idempotență se salvează în aceeași
  tranzacție cu programarea și cu notificările din outbox.
