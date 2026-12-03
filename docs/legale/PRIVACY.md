# Informativa privacy e cookie — bozza

> **Bozza tecnica** preparata a partire dai trattamenti effettivamente svolti dalla piattaforma. Va completata con i dati dell'associazione e verificata da un consulente privacy prima della pubblicazione.

## Titolare del trattamento
Palle Girate SSD, [indirizzo], [codice fiscale], email [privacy@…], telefono [ … ].

## Quali dati trattiamo
| Dato | Origine | Perché |
|---|---|---|
| Nome, cognome, email, telefono (facoltativo) | raccolti al banchetto al momento del tesseramento | gestione del rapporto associativo, accesso alla piattaforma, contatti per disdette e comunicazioni |
| Numero e date di validità della tessera | assegnati dall'associazione | verifica del diritto a prenotare |
| Password | scelta dal socio | autenticazione; conservata solo come hash Argon2id irreversibile, nessuno può leggerla |
| Prenotazioni, esito (pagata, no-show, cancellata), penalità | generati dall'uso del servizio | organizzazione dei campi, applicazione del regolamento |
| Registro delle operazioni degli amministratori | generato dal sistema | sicurezza e verificabilità |

Non trattiamo dati di pagamento: i pagamenti avvengono di persona.

## Base giuridica
Esecuzione del rapporto associativo e del regolamento di prenotazione (art. 6.1.b GDPR); legittimo interesse alla sicurezza e alla corretta gestione degli impianti (art. 6.1.f).

## Chi vede i dati
- **Il pubblico** vede nella bacheca solo che un campo è occupato, **mai chi lo ha prenotato**.
- Gli **amministratori** dell'associazione vedono anagrafica, tessera, prenotazioni e penalità dei soci.
- Il **fornitore dell'hosting** tratta i dati come responsabile (art. 28), vedi DPA.
I dati non sono trasferiti fuori dallo Spazio Economico Europeo [verificare la localizzazione dei server].

## Conservazione
Dati dei soci: per la durata del tesseramento e [10] anni successivi per obblighi di legge dell'associazione. Prenotazioni e penalità: [24 mesi]. Sessioni di accesso: 12 ore. Link di attivazione non usati: 7 giorni.

## Diritti
Accesso, rettifica, cancellazione, limitazione, opposizione, portabilità; reclamo al Garante per la protezione dei dati personali. Le richieste si presentano in segreteria o all'indirizzo email del titolare.

## Cookie
La piattaforma usa **un solo cookie tecnico** (`pg_session`), necessario per mantenere l'accesso del socio o dell'amministratore, valido 12 ore, `HttpOnly`. Nessun cookie di profilazione, nessuno strumento di analisi o pubblicità, nessuna risorsa caricata da terze parti (font, script). Per i cookie tecnici non è richiesto il consenso. Il browser memorizza inoltre per la sola sessione quali avvisi sono già stati mostrati (`sessionStorage`).
