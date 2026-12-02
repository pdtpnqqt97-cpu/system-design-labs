# Laboratorul 6: Scrie documentele de proiectare ale Dashboard-ului

**Student:** Damian Cristian · **Grupa:** TI-241 · **Limba:** română

Laboratorul cere două documente de proiectare legate între ele, construite pe
Laboratoarele 1–5 și pe metoda din Lecția 10.

| Document | Nivel | Conținut |
|----------|-------|----------|
| [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md) | Înalt, întregul sistem | Problemă și domeniu, cerințe `MUST`/`SHOULD`/`MUST NOT`, ținte de calitate, System View + Container View, flux principal și defecțiuni, comparația A/B + ADR-1, riscuri și întrebări |
| [FEATURE-DESIGN.md](FEATURE-DESIGN.md) | Mediu, o funcționalitate | Colectarea prețurilor cu validare, progres salvat și recuperare după repornire: date și invariante, lease cu fencing token, calea normală și căderea la mijlocul ciclului, comparația A/B + ADR-2, teste, riscuri |

## Decizii pe scurt

- **ADR-1 (sistem):** datele de piață ajung la Utilizatori doar prin colectare în fundal.
  Motiv decisiv: încărcarea furnizorului nu depinde de numărul de Utilizatori.
  Cost: un ciclu de 60 s în plus și un container de operat.
- **ADR-2 (funcționalitate):** un singur Collector activ, cu lease și `lease_epoch` în
  `SYNC_PROGRESS`, o tranzacție per lot și preț monoton după `provider_time`.
  Motiv decisiv: limita furnizorului este o resursă comună, ușor de respectat de un singur proces.
  Cost: colectarea nu se scalează orizontal.

## De ce această funcționalitate

ADR-1 face ca prospețimea fiecărui preț afișat să depindă doar de Collector, cu o toleranță
de ~5 minute peste întârzierea furnizorului. Funcționalitatea leagă un sistem extern, două
containere și o regulă de corectitudine (un singur scriitor, preț monoton), are defecțiuni
reale (cădere la mijlocul ciclului, 429, timeout) și două soluții viabile.

## Listă de verificare

- [x] Document de sistem cu toate cele 7 secțiuni cerute
- [x] System View și Container View de ansamblu
- [x] Un parcurs al Utilizatorului, punctul de succes și efectul căderii dependențelor
- [x] Două soluții pentru întregul sistem, decizie, motiv decisiv și o consecință negativă
- [x] Riscuri și întrebări cu responsabil, acțiune următoare și termen
- [x] Document de funcționalitate: interacțiuni, date stocate, reguli de corectitudine, cale normală, defecțiune și recuperare, două soluții
