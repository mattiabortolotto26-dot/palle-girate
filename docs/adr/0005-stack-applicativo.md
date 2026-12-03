# ADR 0005 — Stack applicativo: FastAPI + SQL esplicito + frontend senza build

**Stato:** accettato · **Data:** dicembre 2026

## Decisione
- **Backend Python/FastAPI**: tipizzazione dei payload con Pydantic, documentazione OpenAPI generata automaticamente (`/docs`, `docs/openapi.json`).
- **SQL esplicito con psycopg 3** invece di un ORM: i punti critici (`FOR UPDATE`, intervalli `tsrange`, vincolo `EXCLUDE`) restano leggibili e revisionabili riga per riga.
- **Frontend HTML/CSS/JavaScript senza framework né build**: servito dallo stesso processo, nessun CDN o font esterno (funziona anche su una rete locale del circolo), facilmente modificabile.
- **Sessioni lato server** (tabella `sessions`, cookie `HttpOnly` `SameSite=Strict`) invece di JWT: revocabili immediatamente (es. al reset password).
- **Ora locale unica** Europe/Rome in colonne `timestamp` senza fuso: l'impianto è uno e le regole sono in ora "da orologio" (09:00, 23:00).
- Regole di business parametriche via variabili d'ambiente (14 giorni, 3 prenotazioni, 30 giorni di avviso).

## Alternative
Node/Express + Prisma (ORM che rende meno espliciti i lock), Django (più pesante per questo dominio), SPA React (richiede toolchain di build non necessaria).
