# Note su DPA e aspetti fiscali — bozza

> Promemoria per il committente: non sostituisce la consulenza di un legale o di un commercialista.

## DPA (accordo sul trattamento dei dati, art. 28 GDPR)
Va firmato tra **Palle Girate SSD (titolare)** e chi ospita o gestisce tecnicamente la piattaforma (fornitore cloud/VPS, eventuale sviluppatore che fa manutenzione con accesso ai dati). Contenuti minimi:
- oggetto e durata: hosting e manutenzione della piattaforma di prenotazione;
- categorie di dati: anagrafica dei soci, email, telefono, tessera, prenotazioni, penalità; nessun dato di pagamento o particolare;
- obblighi del responsabile: trattare solo su istruzione, riservatezza del personale, misure di sicurezza (cifratura in transito HTTPS, password Argon2id, backup cifrati, accesso al DB non esposto su Internet), assistenza per i diritti degli interessati, notifica dei data breach entro 24–48 ore, cancellazione o restituzione dei dati a fine contratto;
- sub-responsabili: elenco (es. provider del datacenter) e localizzazione nell'UE;
- diritto di audit del titolare.
I principali provider cloud offrono un DPA standard da accettare online.

## Aspetti fiscali
- La piattaforma **non incassa** e **non emette** ricevute o fatture: registra solo se una prenotazione è stata pagata. Non è quindi un registratore di cassa né uno strumento contabile.
- Le quote associative (tessera) e i corrispettivi per l'uso dei campi seguono il regime fiscale dell'associazione (es. regime per enti sportivi dilettantistici, iscrizione al Registro nazionale delle attività sportive dilettantistiche): la distinzione tra attività istituzionale verso i soci e attività commerciale va verificata con il commercialista.
- Ricevute di pagamento e eventuali corrispettivi telematici restano gestiti al banchetto con gli strumenti attuali.
- Se in futuro si attivassero pagamenti elettronici (POS, link di pagamento), andranno valutati: contratto con il gestore del pagamento, riconciliazione degli incassi, emissione dei documenti fiscali, e un nuovo ADR tecnico.
