# Palle Girate — piattaforma di prenotazione campi

Webservice completo (backend API, database PostgreSQL, frontend web) per la società sportiva dilettantistica **Palle Girate**: 5 campi su 4 sport, bacheca pubblica senza login, prenotazione riservata ai soci con tessera valida, gestione da banchetto/bar per gli amministratori.

Pensata per **browser desktop, laptop e tablet** (da ~768 px fino al 4K). Lo smartphone non è un requisito.

| Sport  | Campi | Durata | Inizi | Ultimo inizio | Tariffa |
|--------|-------|--------|-------|---------------|---------|
| Calcio | 1 | 90 min | ogni 15' dalle 09:00 | 21:30 | 60 € |
| Tennis | 2 indipendenti | 60 min | ogni 15' dalle 09:00 | 22:00 | 18 €/ora per campo |
| Basket | 1 | 60 min | ogni 15' dalle 09:00 | 22:00 | 25 €/ora |
| Bocce  | 1 | 60 min | ogni 15' dalle 09:00 | 22:00 | 10 €/ora |

Chiusura tassativa alle 23:00. Prenotazione gratuita sulla piattaforma, pagamento di persona. Nessun pagamento online, nessuna email automatica.

---

## Avvio rapido con Docker

```bash
docker compose up --build
```

Apri <http://localhost:8000>. Al primo avvio (`SEED_DEMO=1`, default nel compose) vengono caricati i dati di prova. Per un'installazione reale vedi [docs/RUNBOOK.md](docs/RUNBOOK.md).

## Avvio in locale senza Docker

Requisiti: Python 3.11+ e PostgreSQL 13+ (testato su 16).

```bash
# 1. database
createuser -P pallegirate          # password: pallegirate
createdb -O pallegirate pallegirate
createdb -O pallegirate pallegirate_test   # solo per i test
#   (le estensioni btree_gist e citext vengono create dallo schema:
#    l'utente deve poterle creare, oppure crearle prima da superuser)

# 2. applicazione
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DATABASE_URL=postgresql://pallegirate:pallegirate@localhost:5432/pallegirate
python -m app.cli seed            # crea lo schema e carica i dati di prova (CANCELLA i dati esistenti)
uvicorn app.main:app --reload     # http://localhost:8000
```

Documentazione API interattiva: <http://localhost:8000/docs> (Swagger) — contratto statico in [docs/openapi.json](docs/openapi.json).

## Utenti di prova (seed)

Password di tutti i soci: **`PalleGirate2026`** — amministratori: **`Admin2026!`**. Si accede con email **oppure** numero di tessera. Le date sono relative al giorno in cui si esegue il seed.

| Utente | Email | Situazione da provare |
|---|---|---|
| Beppi Banchetto (admin) | `admin@pallegirate.it` | gestione giornata, soci, penalità |
| Presidente (admin) | `presidente@pallegirate.it` | secondo amministratore |
| Giulia Rossi — tessera 00101 | `giulia.rossi@example.it` | socia regolare, 2 prenotazioni future |
| Marco Bianchi — 00102 | `marco.bianchi@example.it` | **ammonito**: 1 no-show da saldare, avviso al login, può prenotare |
| Luca Verdi — 00103 | `luca.verdi@example.it` | **cartellino rosso** con 2 prenotazioni future **ancora attive**; non può prenotare |
| Anna Neri — 00104 | `anna.neri@example.it` | **tessera in scadenza tra 12 giorni**: finestra di avviso, giorni oltre la scadenza non prenotabili, rinnovabile dall'admin |
| Ernesto Pieri — 00105 | `ernesto.pieri@example.it` | tessera **scaduta**: non prenota; l'admin rilascia una nuova tessera con nuovo numero |
| Tony Melchiorre — 00106 | `tony.melchiorre@example.it` | **non ancora attivato**: il comando `seed` stampa il suo link monouso |

Le bacheche contengono già prenotazioni di oggi e dei prossimi giorni, più blocchi interni (es. *Allenamento Pulcini* 14:00–18:00 sul calcio, domani).

## Test

```bash
export TEST_DATABASE_URL=postgresql://pallegirate:pallegirate@localhost:5432/pallegirate_test
pytest
```

53 test su PostgreSQL reale, inclusi i test di concorrenza (25 prenotazioni simultanee sullo stesso slot → esattamente 1 riuscita). Dettagli in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

## Struttura

```
app/
  main.py            FastAPI: handler errori, header di sicurezza, statici
  config.py          parametri (14 giorni, max 3, ...) da variabili d'ambiente
  rules.py           regole temporali pure (scaglioni, limiti per sport, finestra, anno solare)
  security.py        Argon2id + pepper, token monouso, sessioni
  services/          bookings (transazioni e lock), members (tessere, link), penalties, notices, audit
  api/               endpoint pubblici, auth, socio, admin
  seed.py, cli.py    dati di prova e comandi di gestione
db/schema.sql        tabelle, vincoli CHECK, vincolo EXCLUDE anti-sovrapposizione, trigger
static/              frontend (HTML/CSS/JS senza build, illustrazioni SVG originali)
tests/               pytest
docs/                SRS, ADR, schema DB, API, piano di test, runbook, bozze legali
```

## Documentazione

- [Specifica dei requisiti (SRS)](docs/SRS.md)
- [Architecture Decision Records](docs/adr/)
- [Schema del database](docs/DATABASE.md)
- [Specifica API](docs/API.md) · [openapi.json](docs/openapi.json)
- [Piano di test](docs/TEST_PLAN.md) · [Runbook](docs/RUNBOOK.md)
- Bozze legali: [Privacy e cookie](docs/legale/PRIVACY.md) · [Regolamento / Termini](docs/legale/TERMINI.md) · [Note DPA e fiscali](docs/legale/NOTE_DPA_FISCALI.md)

## Schermate

| | |
|---|---|
| ![Home](docs/screenshots/01-home.png) | ![Bacheca campo](docs/screenshots/02-bacheca-campo.png) |
| ![Prenotazione](docs/screenshots/03-prenotazione.png) | ![Cartellino rosso](docs/screenshots/05-cartellino-rosso.png) |
| ![Admin giornata](docs/screenshots/06-admin-giornata.png) | ![Admin soci](docs/screenshots/07-admin-soci.png) |
