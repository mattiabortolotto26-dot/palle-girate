# ADR 0003 — Attivazione account con link monouso senza SMTP

**Stato:** accettato · **Data:** dicembre 2026

## Contesto
Il committente esclude l'invio automatico di email (nessun server SMTP). La tessera si fa solo di persona al banchetto, dopo il pagamento di 10 €. Serve comunque un modo sicuro perché il socio scelga la propria password senza che l'amministratore la conosca.

## Decisione
1. L'admin registra il socio; il sistema crea utente e tessera e genera un **token casuale di 256 bit** (`secrets.token_urlsafe(32)`).
2. Nel database si salva **solo l'hash SHA-256** del token (tabella `activation_tokens`), con scadenza (default 7 giorni, `ACTIVATION_TTL_HOURS`).
3. L'interfaccia mostra il link `…/#/attiva/<token>` con un pulsante "Copia": l'admin lo invia a mano (email personale, messaggio).
4. Il socio apre il link, vede il proprio nome, inserisce la password due volte. In un'unica transazione con lock sulla riga del token, il token viene marcato `used_at`: due click simultanei → uno solo va a buon fine.
5. Generare un nuovo link **revoca** quelli non usati. Lo stesso meccanismo (purpose `reset`) serve per le password dimenticate; al reset le sessioni aperte vengono chiuse.
6. Il token è nel frammento `#` dell'URL (non viene inviato nei log di accesso del server) e `Referrer-Policy: no-referrer` evita che esca verso altri siti.

## Alternative
- Password provvisoria comunicata dall'admin: l'admin la conoscerebbe, contro il requisito.
- Registrazione libera online: contraria al processo (la tessera si fa di persona).
- Invio email automatico: escluso dal committente.

## Conseguenze
- Un link intercettato prima dell'uso consente di attivare l'account: mitigato da scadenza, monouso e possibilità di revoca; il socio che trova il link già usato chiama l'admin.
- Quando in futuro si attivasse un servizio di invio email, basterà inviare lo stesso link: nessuna modifica al modello dati.
