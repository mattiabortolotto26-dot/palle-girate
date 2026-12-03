# ADR 0004 — Nessun gateway di pagamento: il sistema registra, non incassa

**Stato:** accettato · **Data:** dicembre 2026

## Contesto
Il committente non vuole aprire account presso gateway di pagamento né gestire gli adempimenti fiscali connessi. Tessera (10 €) e campi si pagano di persona.

## Decisione
- Nessuna integrazione con Stripe, PayPal, POS o simili. La prenotazione sulla piattaforma è **gratuita**.
- Ogni prenotazione registra la **tariffa congelata** al momento della prenotazione (`bookings.price_cents`) e uno stato: *da pagare* → *pagata* | *no-show* | *cancellata*.
- **Niente pagamenti parziali**: non esiste un campo "importo versato"; l'importo è pagato per intero o no.
- **No-show = mancato pagamento** (chi si presenta paga prima di entrare): un solo stato `no_show` genera la penalità. Il saldo successivo si registra sulla penalità (`saldata`), lasciando la prenotazione come storico veritiero.
- La quota tessera viene solo annotata (`memberships.fee_cents`, `membership_renewals.fee_cents`).

## Conseguenze
- La piattaforma non è uno strumento fiscale: ricevute e contabilità restano fuori (vedi `docs/legale/NOTE_DPA_FISCALI.md`).
- Integrare un pagamento in futuro richiederebbe una tabella `payments`; gli stati attuali restano compatibili.
