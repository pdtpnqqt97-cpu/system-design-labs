# Design de funcționalitate: Rezervarea unui interval fără suprapuneri, cu Idempotency-Key și confirmare SMS prin outbox

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

| Câmp | Valoare |
|------|---------|
| Tip document | RFC pentru o funcționalitate (nivel mediu) |
| Stare | Propus, pentru review |
| Cititori | Inginerii Booking API și Notification Worker |
| Document părinte | [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md), decizia ADR-P3 |
| Domeniu | `POST /v1/appointments` de la cerere până la commit, plus predarea SMS-ului de confirmare de către worker. Anularea, mutarea și mementoul folosesc aceleași reguli, dar nu sunt detaliate aici. |

---

## 1. Problema și de ce are nevoie de un design de nivel mediu

Rezervarea este singurul flux care poate încălca promisiunea „o oră confirmată nu este
niciodată dată altui pacient”: doi Pacienți pot alege aceeași oră simultan, același Pacient
poate trimite cererea de două ori, iar Furnizorul SMS poate să nu răspundă. Este nevoie de
un design de nivel mediu deoarece:

- leagă trei containere (Web App, Booking API, Clinic Database), Notification Worker și un sistem extern (Furnizor SMS);
- are reguli de corectitudine: fără suprapuneri, o singură programare per cheie, cel mult un SMS de confirmare per programare;
- are defecțiuni reale: cereri simultane, răspuns pierdut după commit, timeout la SMS, cădere a worker-ului;
- există două soluții viabile pentru regula anti-suprapunere, cu costuri diferite.

**Limita funcționalității:** de la click-ul pe „Rezervă” până la `NOTIFICATION = sent`.
Calculul orelor libere (CL-1) este în afara documentului și este folosit doar ca intrare.

---

## 2. Cerințe funcționale

### MUST

- **B-1.** Acceptă `POST /v1/appointments` cu `{doctorId, serviceId, startAt}` și antetul `Idempotency-Key` (UUID generat de Web App la deschiderea ecranului de confirmare).
- **B-2.** Calculează `end_at = start_at + SERVICE.duration_min` și verifică `WORKING_HOURS` și `SCHEDULE_BLOCK` → altfel `422 outside_working_hours`.
- **B-3.** Respinge suprapunerea cu o programare `confirmed` a aceluiași medic → `409 slot_taken`.
- **B-4.** Salvează în **aceeași tranzacție**: `APPOINTMENT`, `IDEMPOTENCY_KEY` cu răspunsul `201`, `NOTIFICATION confirmation` și `NOTIFICATION reminder`.
- **B-5.** La o cerere repetată cu aceeași cheie și același corp, întoarce răspunsul salvat, fără a crea nimic nou.
- **B-6.** Worker-ul trimite fiecare notificare `pending` cu `send_after ≤ now()` și reîncearcă cu backoff la timeout sau `5xx`.

### MUST NOT

- **B-7.** Confirmarea rezervării înainte de commit.
- **B-8.** Apelarea Furnizorului SMS din Booking API.
- **B-9.** Refolosirea unei chei cu alt corp sau de alt Pacient → `409 idempotency_key_reused`.
- **B-10.** Trimiterea unei confirmări pentru o programare care nu mai este `confirmed`.

---

## 3. Ținte de calitate

| ID | Măsură | Țintă | Condiție |
|----|--------|-------|----------|
| Q-LAT-2 | Latența `POST /v1/appointments`, în sistem | p95 ≤ 1 s | Baza de date funcționează |
| Q-CONS-1 | Programări `confirmed` suprapuse per medic | 0 | 50 de cereri simultane pentru aceeași oră |
| BK-1 | Programări create per `Idempotency-Key` | ≤ 1 | Orice număr de repetări în 24 h |
| Q-NOT-1 | Confirmare predată furnizorului | 95% în ≤ 5 min | Furnizorul funcționează |
| Q-NOT-2 | SMS de confirmare trimise de sistem per programare | ≤ 1 (cu excepția cazului din Q-2) | Inclusiv după repornire |

Calcul: o tranzacție de ~5 instrucțiuni durează ~20–50 ms la 0,01 scrieri/s (Q-LAT-2 cu marjă).
Worker-ul sondează la 2 s, deci normal SMS-ul pleacă în ≤ 10 s; backoff-ul de minute apare doar la căderi.

---

## 4. Arhitectură și contracte

### 4.1. Containere implicate

```mermaid
flowchart LR
    patient["Pacient<br/>[Person]"]
    sms["Furnizor SMS<br/>[External]"]

    subgraph sys["Sistem DentaVita: rezervarea"]
        web["Web App<br/>[SPA]<br/>Generează Idempotency-Key, repetă la eroare de rețea"]
        api["Booking API<br/>[2 instanțe]<br/>Validare, tranzacția de rezervare"]
        db[("Clinic Database<br/>[PostgreSQL]<br/>APPOINTMENT, IDEMPOTENCY_KEY, NOTIFICATION")]
        worker["Notification Worker<br/>[1 instanță]<br/>Sondare outbox la 2 s"]
    end

    patient -->|"Click Rezervă"| web
    web -->|"POST /v1/appointments + Idempotency-Key"| api
    api -->|"O tranzacție: cheie, programare, 2 notificări"| db
    worker -->|"FOR UPDATE SKIP LOCKED, apoi sent / reîncercare"| db
    worker -->|"POST mesaj, referință = notification_id, timeout 5 s"| sms
```

### 4.2. Date și reguli

Entitățile sunt cele din README, secțiunea 5.1. Regulile care contează aici:

1. **Fără suprapuneri (ADR-P1).** Constrângere de excludere pe `APPOINTMENT`:
   ```sql
   ALTER TABLE appointment ADD CONSTRAINT no_overlap
     EXCLUDE USING gist (doctor_id WITH =, tstzrange(start_at, end_at) WITH &&)
     WHERE (status = 'confirmed');
   ```
   La o suprapunere, PostgreSQL întoarce `23P01 exclusion_violation` → API-ul face
   `ROLLBACK` și răspunde `409 slot_taken`. Intervalul este `[start_at, end_at)`, deci
   10:00–10:30 și 10:30–11:00 nu se suprapun.
2. **O singură rezervare per cheie.** Prima instrucțiune din tranzacție:
   ```sql
   INSERT INTO idempotency_key (key, patient_id, request_hash, expires_at)
   VALUES (:key, :patient, :hash, now() + interval '24 h')
   ON CONFLICT (key) DO NOTHING;
   ```
   Dacă o altă tranzacție a inserat aceeași cheie și nu a terminat, PostgreSQL **așteaptă**
   commit-ul ei. Dacă 0 rânduri au fost inserate, API-ul citește rândul existent:
   alt `patient_id` sau alt `request_hash` → `409 idempotency_key_reused`; altfel întoarce
   `response_status` și `response_body` salvate.
3. **Răspunsul se salvează doar la succes.** `response_status = 201` și `response_body` se
   scriu în aceeași tranzacție. La `409 slot_taken` sau `422` tranzacția se anulează complet,
   inclusiv cheia; o repetare primește din nou același `409`, deoarece ora rămâne ocupată.
   O cheie ținută în cache, verificată înainte de tranzacție, ar lăsa o fereastră de cursă.
4. **Outbox.** `NOTIFICATION (appointment_id, kind)` este unică. Confirmarea are
   `send_after = now()`, mementoul `send_after = start_at − 24 h`.
5. **Proprietar.** `patient_id` vine din token (FR-14), niciodată din corp.

**Tranziții `NOTIFICATION.status`:**

```text
pending → sent      (furnizorul a acceptat; se salvează provider_message_id)
pending → pending   (timeout / 5xx; attempts + 1; send_after = now + backoff 1, 2, 4 … max. 30 min, jitter ±20%)
pending → failed    (24 h de eșecuri sau 4xx permanent, ex. număr invalid → lista „de sunat”)
pending → failed    (programarea nu mai este confirmed; motiv cancelled, fără SMS, B-10)
```

### 4.3. Contracte

Rezervarea folosește `POST /v1/appointments` din README, secțiunea 5.2 (`201` + `Location`;
`409 slot_taken`, `409 idempotency_key_reused`, `422 outside_working_hours`, `503`). Worker-ul
trimite `POST /messages {to, text, clientRef = notification_id}` **(I: forma depinde de
furnizor)**: `202` = acceptat, timeout 5 s sau `5xx` = reîncercare, `4xx` = eșec permanent.

---

## 5. Fluxuri

### 5.1. Calea normală

```mermaid
sequenceDiagram
    actor P as Pacient
    participant W as Web App
    participant A as Booking API
    participant D as Clinic Database
    participant N as Notification Worker
    participant S as Furnizor SMS

    P->>W: Rezervă Dr. Rusu, Detartraj, luni 10:00
    W->>A: POST /v1/appointments (Idempotency-Key k-91)
    A->>D: BEGIN, INSERT idempotency_key k-91
    A->>D: INSERT APPOINTMENT confirmed 10:00–10:30
    A->>D: INSERT NOTIFICATION confirmation și reminder
    A->>D: UPDATE k-91 cu răspunsul 201, COMMIT
    D-->>A: Commit OK
    A-->>W: 201 Created
    W-->>P: „Programare confirmată”
    N->>D: SELECT pending FOR UPDATE SKIP LOCKED
    N->>D: Verifică APPOINTMENT confirmed
    N->>S: POST mesaj (clientRef = notification_id)
    S-->>N: 202, messageId m-55
    N->>D: NOTIFICATION = sent, provider_message_id m-55
```

**Punctul de succes:** commit-ul tranzacției de rezervare. SMS-ul are punctul lui de
succes: `NOTIFICATION = sent`.

### 5.2. Defecțiune și recuperare: răspuns pierdut + Furnizorul SMS nu răspunde

```mermaid
sequenceDiagram
    participant W as Web App
    participant A1 as Booking API instanța 1
    participant A2 as Booking API instanța 2
    participant D as Clinic Database
    participant N as Notification Worker
    participant S as Furnizor SMS

    W->>A1: POST /v1/appointments (k-91)
    A1->>D: Tranzacția de rezervare, COMMIT
    A1--xW: Conexiunea se pierde înainte de răspuns
    Note over W: Eroare de rețea, Web App repetă cu aceeași cheie după 1 s
    W->>A2: POST /v1/appointments (k-91)
    A2->>D: INSERT k-91 ON CONFLICT DO NOTHING
    D-->>A2: 0 rânduri, cheia există cu același hash
    A2-->>W: 201 salvat (aceeași programare)
    N->>S: POST mesaj (clientRef = notification_id)
    S--xN: Timeout 5 s
    N->>D: attempts = 1, send_after = now + 1 min
    Note over N,S: După 1 min, furnizorul a revenit
    N->>S: POST mesaj (același clientRef)
    S-->>N: 202, messageId m-56
    N->>D: NOTIFICATION = sent
```

Rezultatul vizibil: Pacientul vede o singură programare și primește un singur SMS, cu
~1 min întârziere. Dacă la timeout furnizorul acceptase totuși primul mesaj, deduplicarea
după `clientRef` evită al doilea SMS — doar dacă furnizorul o oferă (întrebarea Q-2).

### 5.3. Alte defecțiuni

| Defecțiune | Comportament | Ce vede Pacientul |
|------------|--------------|-------------------|
| Doi Pacienți, aceeași oră | Constrângerea respinge al doilea `INSERT`; `ROLLBACK`; `409 slot_taken` | Al doilea: „Ora nu mai este liberă” și lista reîncărcată |
| Dublu-click, ambele cereri simultan | A doua așteaptă pe `INSERT idempotency_key`, apoi citește răspunsul salvat | Un singur `201`, o singură programare |
| Aceeași cheie, alt corp | `409 idempotency_key_reused` | Mesaj generic; Web App generează o cheie nouă la o nouă alegere |
| Worker-ul cade după `202`, înainte de `sent` | Rândul rămâne `pending`; după repornire se retrimite cu același `clientRef` | Cel mult un SMS duplicat, rar (Q-2) |
| Programarea anulată înainte de trimitere | Worker-ul verifică starea → `failed`, motiv `cancelled`, fără SMS | Nu primește confirmare greșită |

**Alertă:** notificări `confirmation` cu `status = pending` mai vechi de 15 min → alertă către
inginerul backend; pragul lasă timp de reacție față de Q-NOT-1 (5 min pentru 95%).

---

## 6. Soluții și decizie

Ambele soluții folosesc aceeași cheie de idempotență și același outbox (ADR-P2); diferă
modul în care se garantează B-3. Sunt comparate cu Q-LAT-2, Q-CONS-1, BK-1 și Q-NOT-2.

### A. Constrângere de excludere pe intervalul programării

Descrisă mai sus: un `INSERT` în `APPOINTMENT`; baza de date respinge suprapunerea.

### B. Intervale pre-generate (`SLOT`) cu actualizare condiționată

Un job generează zilnic rânduri `SLOT (doctor_id, start_at, appointment_id NULL)` din 30 în
30 min pentru 60 de zile. Rezervarea face, în aceeași tranzacție cu cheia și outbox-ul:
`UPDATE slot SET appointment_id = :id WHERE doctor_id = :d AND start_at IN (:t1, :t2) AND appointment_id IS NULL`
și continuă doar dacă numărul de rânduri = numărul cerut (1 pentru 30 min, 2 pentru 60 min).

| Criteriu | A. Constrângere de excludere | B. SLOT pre-generate |
|----------|------------------------------|----------------------|
| Q-CONS-1 | Garantat de baza de date pentru orice durată | Corect doar dacă toate rândurile se iau atomic; un serviciu de 45 min ar cere alt pas |
| Cereri simultane | A doua tranzacție primește `23P01` | A doua actualizează 0 rânduri (blocare pe rând) |
| BK-1, Q-NOT-2 | Identice (aceeași cheie, același outbox) | Identice |
| Schimbarea programului sau o blocare | Nimic de regenerat; orele libere se recalculează | Rândurile `SLOT` trebuie regenerate sau marcate; un job care poate eșua |
| Citirea orelor libere | Calcul: program − blocări − programări | `SELECT` simplu pe rândurile libere |
| Dependență | Funcție specifică PostgreSQL (`btree_gist`) | SQL portabil |

**Decizie: A** (confirmă ADR-P1). Motivul decisiv: **Q-CONS-1 este garantat de o singură
regulă în baza de date, pentru orice durată a serviciului**, fără job de generare și fără
actualizări pe mai multe rânduri care trebuie numărate corect.

**Consecință negativă:** calculul orelor libere este mai complex (granițe de program,
blocări parțiale) și poate arăta o oră care apoi dă `409` sau `422`; proiectul se leagă de
PostgreSQL și de extensia `btree_gist`.

---

## 7. Pregătirea implementării și verificări

1. Migrare: extensia `btree_gist`, constrângerea `no_overlap`, unicitatea `(appointment_id, kind)`.
2. Booking API: tranzacția de rezervare, `23P01 → 409 slot_taken`, logica cheii. Web App: o cheie per alegere de oră; repetare doar la erori de rețea și `503`.
3. Worker: sondare la 2 s, `FOR UPDATE SKIP LOCKED`, backoff, verificarea stării programării.
4. Metrici: `booking_requests_total{result}`, `idempotent_replays_total`, `notifications_pending_age_seconds`.

| Test | Pași | Rezultat așteptat |
|------|------|-------------------|
| Cursă pe aceeași oră | 50 de cereri paralele, chei diferite, Dr. Rusu 10:00 | Exact 1 × `201`, 49 × `409 slot_taken` (Q-CONS-1) |
| Granițe | 10:00–10:30 rezervată, apoi 10:30 (30 min) și 09:30 (60 min) | `201` pentru 10:30 (`[start, end)` doar se ating); `409` pentru 09:30, deoarece `[09:30, 10:30)` se suprapune |
| Dublu-click | 2 cereri paralele, aceeași cheie | O programare, două răspunsuri `201` identice (BK-1) |
| Cheie refolosită | Aceeași cheie, alt `startAt` | `409 idempotency_key_reused` |
| Răspuns pierdut | Proxy de test închide conexiunea după commit; Web App repetă | Aceeași programare, un singur SMS |
| SMS timeout | Furnizor simulat cu timeout la primele 2 încercări | `sent` după a 3-a; `attempts = 2` |
| Cădere worker | `kill -9` între `202` și `sent` | După repornire, retrimitere cu același `clientRef` |
| Anulare înainte de SMS | Worker oprit, rezervare, anulare, worker pornit | Confirmarea devine `failed` cu motiv `cancelled`, fără SMS |

---

## 8. Riscuri și întrebări deschise

| Risc | Efect | Răspuns | Responsabil |
|------|-------|---------|-------------|
| Web App generează o cheie nouă la fiecare click | Idempotența nu mai protejează dublu-click-ul | Cheia se creează la deschiderea ecranului de confirmare; test automat de UI | Inginerul frontend |
| Furnizorul nu deduplică după `clientRef` | SMS duplicat după o cădere a worker-ului între `202` și `sent` | Acceptat ca rar; alternativ, trimitere în 2 pași dacă furnizorul permite | Inginerul backend |
| Tabelul `idempotency_key` crește | Interogări mai lente în timp | Job zilnic `DELETE WHERE expires_at < now()` | Inginerul backend |

| ID | Întrebare deschisă | Acțiune următoare | Responsabil | Când este necesar răspunsul |
|----|--------------------|-------------------|-------------|-----------------------------|
| Q-2 | Furnizorul SMS deduplică după o referință a clientului? | Citește documentația furnizorului ales; test cu aceeași referință de 2 ori | Inginerul backend | **Înainte de implementarea worker-ului** |
| Q-5 | Cât timp așteaptă Web App înainte de repetare și de câte ori? | Propune 1 s, 2 s, 4 s, apoi mesaj „Verificați Programările mele” | Inginerul frontend | Înainte de implementarea ecranului de confirmare |
| Q-6 | Programările telefonice ale Recepției folosesc și ele `Idempotency-Key`? | Decide împreună cu Recepția (dublu-click la recepție) | Proprietarul produsului | Înainte de implementarea CL-4 |
