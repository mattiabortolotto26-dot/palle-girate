# ADR 0001 — PostgreSQL e doppia difesa contro le doppie prenotazioni

**Stato:** accettato · **Data:** dicembre 2026

## Contesto
Il motivo per cui la piattaforma esiste è eliminare le doppie prenotazioni nate da più punti di raccolta (banchetto, bar, telefono). Con la piattaforma più richieste possono arrivare nello stesso istante (socio da casa, Beppi al banchetto, il bar). Un controllo "leggo se è libero, poi inserisco" senza protezione ha una finestra di race condition: due richieste leggono "libero" e inseriscono entrambe.

## Decisione
Database **PostgreSQL** (≥ 13) e due livelli di protezione:

1. **Transazione con lock espliciti** (`app/services/bookings.py`):
   - `SELECT … FROM users WHERE id = $socio FOR UPDATE` serializza le richieste dello stesso socio (necessario per il limite "massimo 3 attive": due richieste parallele non possono entrambe vedere 2 e inserire la 3ª e la 4ª);
   - `SELECT … FROM courts WHERE id = $campo FOR UPDATE` serializza le richieste sullo stesso campo; la seconda attende il commit della prima, poi vede la riga già inserita e risponde `409 SLOT_OCCUPATO`;
   - ordine dei lock fisso **utente → campo** in tutta l'applicazione, per escludere deadlock.
2. **Vincolo di esclusione** nel database, indipendente dal codice:
   ```sql
   EXCLUDE USING gist (court_id WITH =, tsrange(starts_at, ends_at, '[)') WITH &&)
   WHERE (status <> 'cancellata')
   ```
   Anche se un domani qualcuno scrivesse direttamente nel DB o introducesse un bug nei lock, due intervalli sovrapposti sullo stesso campo non possono coesistere. L'errore `exclusion_violation` viene tradotto nello stesso `409`.

Le altre regole (scaglioni, 09:00–23:00, durata per sport, orario limite) sono anch'esse ripetute in `CHECK` e in un trigger, così il database rifiuta righe incoerenti.

## Alternative considerate
- **SQLite**: semplice da distribuire, ma serializza tutto il DB in scrittura e non ha vincoli di esclusione su intervalli: la garanzia dipenderebbe solo dal codice.
- **MySQL/MariaDB**: `SELECT … FOR UPDATE` disponibile, ma nessun vincolo di esclusione su intervalli; servirebbe una tabella di "celle da 15 minuti" con chiave unica, più fragile da mantenere.
- **Isolamento SERIALIZABLE** senza lock espliciti: corretto, ma richiede logica di retry sui fallimenti di serializzazione; i lock espliciti danno errori deterministici e leggibili.
- **Coda/lista d'attesa**: non richiesta dal committente ("potevi essere più veloce").

## Conseguenze
- Requisito operativo: PostgreSQL con estensioni `btree_gist` e `citext` (incluse nella distribuzione standard).
- Le prenotazioni sullo stesso campo vengono servite una alla volta: con il carico di una piccola società l'attesa è di millisecondi.
- Verificato da `tests/test_concurrency.py` (25 richieste simultanee, gara socio/admin, limite 3 in parallelo, vincolo EXCLUDE senza lock applicativi).
