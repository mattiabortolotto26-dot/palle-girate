# Specifica dei Requisiti Software (SRS) — Palle Girate

Versione 1.0 · dicembre 2026
Fonte: colloquio con il committente (presidente della SSD Palle Girate) e specifiche di progetto.

## 1. Scopo e contesto

La SSD Palle Girate gestisce 5 campi (1 calcio, 2 tennis, 1 basket/pallacanestro, 1 bocce). Oggi le prenotazioni arrivano a voce al banchetto (Beppi), al bar convenzionato e per telefono; i due punti di raccolta non sono sincronizzati e si sono verificate **doppie prenotazioni** dello stesso campo. Il sistema introduce **un'unica piattaforma centralizzata** in cui ogni prenotazione, da qualsiasi canale, viene registrata in tempo reale ed è impossibile prenotare due volte lo stesso campo nello stesso intervallo.

### 1.1 Fuori ambito (decisioni del committente)
- Pagamenti online (Stripe, PayPal, POS integrato): **esclusi**. Il sistema registra solo se una prenotazione risulta pagata o no.
- Invio di email (SMTP): **escluso**. I link di attivazione sono copiati e inviati a mano dall'amministratore.
- App mobile nativa e ottimizzazione per smartphone: **escluse**.
- Stampa della tessera, iscrizione online, ottimizzazione degli incastri, gestione danni alle attrezzature: esclusi (backlog commerciale, §8).

### 1.2 Glossario
| Termine | Significato |
|---|---|
| Socio | Persona con tessera dell'associazione; unica figura che può prenotare |
| Tessera | Iscrizione annuale (10 €), numero progressivo mai riassegnato |
| Amministratore | Presidente, Beppi o altri incaricati; opera dal banchetto/bar/telefono |
| Slot / scaglione | Gli orari di inizio ammessi: :00, :15, :30, :45 |
| Prenotazione futura attiva | Prenotazione non ancora iniziata in stato *da pagare* o *pagata* |
| Penalità | Generata da un no-show (= mancato pagamento) |
| Ammonizione | Prima penalità: avviso al socio |
| Cartellino rosso | Seconda penalità: nuove prenotazioni sospese finché non salda |
| Blocco interno | Occupazione del campo per attività della società (squadre, tornei) |

## 2. Attori
- **Visitatore** (non autenticato): consulta sport, tariffe, regole e bacheche.
- **Socio**: tutto ciò che fa il visitatore + prenota, vede le proprie prenotazioni e gli avvisi.
- **Amministratore** (uno o più): gestisce soci e tessere, prenota per conto dei soci, blocca campi, registra pagamenti/no-show, gestisce penalità.

## 3. Requisiti funzionali

### 3.1 Consultazione pubblica
| ID | Requisito |
|---|---|
| RF-PUB-01 | All'apertura il sito **non** mostra un login: la prima cosa visibile sono i 4 sport offerti con durata, scaglioni di 15', orario limite (21:30 calcio, 22:00 gli altri) e tariffa (60 €, 18 €, 25 €, 10 €). |
| RF-PUB-02 | Una **bacheca generale** mostra per una data l'occupazione di tutti i campi (libero / prenotato / attività interna). |
| RF-PUB-03 | Un **menu a tendina** seleziona la bacheca di un singolo campo (Calcio, Tennis 1, Tennis 2, Basket, Bocce). |
| RF-PUB-04 | La bacheca del singolo campo elenca **solo gli orari di inizio validi** (09:00 → ultimo inizio dello sport, ogni 15') con lo stato di ciascuno: libero, occupato, *sovrapposto* (inizio libero ma la durata invade una prenotazione successiva), passato, oltre la finestra. Orari non validi non sono selezionabili. |
| RF-PUB-05 | La bacheca pubblica non espone dati personali: mostra "Occupato" per le prenotazioni dei soci e l'etichetta per le attività interne. |
| RF-PUB-06 | Il login è richiesto **solo** quando l'utente sceglie di prenotare (o tramite il pulsante "Accedi per prenotare" / "Area Socio & Admin"). |

### 3.2 Prenotazione (socio)
| ID | Requisito |
|---|---|
| RF-PRE-01 | Il flusso guida: sport → campo → giorno → orario → conferma. La durata è determinata dallo sport (calcio 90', altri 60'). |
| RF-PRE-02 | Inizio solo a scaglioni di 15' (:00, :15, :30, :45). |
| RF-PRE-03 | Inizio ≥ 09:00 e fine ≤ 23:00: calcio fino alle **21:30**, tennis/basket/bocce fino alle **22:00**. |
| RF-PRE-04 | Data al massimo **14 giorni** dopo oggi (parametro `BOOKING_WINDOW_DAYS`); non si prenota il passato. |
| RF-PRE-05 | La tessera deve essere valida **nel giorno della prenotazione**, non solo oggi. Se scade prima, il sistema blocca e invita a rinnovare. |
| RF-PRE-06 | Massimo **3 prenotazioni future attive** per socio (parametro), in qualsiasi combinazione di campi (anche entrambi i campi da tennis). Una prenotazione iniziata non conta più. |
| RF-PRE-07 | L'intervallo deve essere interamente libero: nessuna sovrapposizione, neanche parziale. |
| RF-PRE-08 | **Concorrenza**: se due o più richieste competono per lo stesso campo in intervalli sovrapposti, ne riesce **una sola**; le altre ricevono "Lo slot è appena stato prenotato da un altro utente". Nessuna lista d'attesa. |
| RF-PRE-09 | Un socio con cartellino rosso non può creare nuove prenotazioni. |
| RF-PRE-10 | Prima della conferma il socio vede riepilogo e importo da pagare al campo; la prenotazione nasce in stato *da pagare* con la tariffa del momento (congelata). |
| RF-PRE-11 | Il socio **non** può cancellare dal sito: la disdetta avviene telefonando all'amministratore. |

### 3.3 Soci, tessere e account
| ID | Requisito |
|---|---|
| RF-SOC-01 | L'admin registra il socio (nome, cognome, email, telefono) dopo il pagamento della tessera al banchetto. Il sistema assegna il **numero di tessera progressivo** (da 00101). |
| RF-SOC-02 | Validità: un anno solare dalla data di rilascio (es. 14/06/2026 → valida fino al 13/06/2027 compreso, scade il 14/06/2027; il 29/02 rinnova al 01/03). |
| RF-SOC-03 | Alla registrazione il sistema **non invia email** ma genera un **link monouso** che l'admin copia e invia a mano. Il link scade dopo 7 giorni; generarne uno nuovo revoca i precedenti. |
| RF-SOC-04 | Aprendo il link il socio imposta la password inserendola due volte. Il link non è riutilizzabile. |
| RF-SOC-05 | Password salvate con **Argon2id** (salt casuale + pepper lato server). Nessuno, admin incluso, può leggerle. |
| RF-SOC-06 | Accesso con email o numero di tessera + password. |
| RF-SOC-07 | **Rinnovo**: consentito dall'admin solo nell'ultimo mese di validità; la nuova scadenza è la vecchia + 1 anno (nessun giorno perso); il numero resta lo stesso. |
| RF-SOC-08 | **Tessera scaduta**: non si rinnova; l'admin rilascia una **nuova tessera con nuovo numero**. Il vecchio numero resta nello storico e non viene mai riassegnato. |
| RF-SOC-09 | Password dimenticata: l'admin genera un link monouso di reimpostazione (stesso meccanismo). |
| RF-SOC-10 | Gli amministratori possono creare altri amministratori (link monouso). |

### 3.4 Avvisi in-app (nessuna email)
| ID | Requisito |
|---|---|
| RF-AVV-01 | **Scadenza tessera** (≤ 30 giorni): finestra modale al login con data e giorni mancanti. Frequenza: tra 30 e 8 giorni al massimo una volta a settimana (dopo che il socio l'ha chiusa); negli ultimi 7 giorni una volta al giorno. Banner discreto sempre visibile nell'area socio. |
| RF-AVV-02 | **Ammonizione**: finestra modale a ogni accesso finché la penalità è aperta + banner. |
| RF-AVV-03 | **Cartellino rosso**: finestra modale a ogni accesso + banner; i comandi di prenotazione spiegano il blocco. |
| RF-AVV-04 | Tessera scaduta: avviso che non è possibile prenotare. |

### 3.5 Esito prenotazioni e penalità
| ID | Requisito |
|---|---|
| RF-PEN-01 | Stati di una prenotazione socio: *da pagare* → *pagata* \| *no-show* \| *cancellata*. Blocchi interni: *interna* → *cancellata*. |
| RF-PEN-02 | **No-show e mancato pagamento coincidono**: chi si presenta paga prima di entrare; chi non si presenta non ha pagato. Chi paga e non si presenta non è un problema del sistema. Il no-show si registra solo dopo l'orario di inizio. |
| RF-PEN-03 | Non esistono pagamenti parziali: l'importo è pagato per intero o la prenotazione resta non pagata. |
| RF-PEN-04 | Ogni no-show genera una penalità (importo = tariffa della prenotazione). |
| RF-PEN-05 | Penalità **valide** = *aperte* + *saldate*; le *giustificate* non contano. 1ª valida → **ammonizione**; ≥ 2 valide con almeno una aperta → **cartellino rosso**. |
| RF-PEN-06 | Il cartellino rosso dura finché il socio non salda le penalità aperte (nessuna durata fissa). |
| RF-PEN-07 | Le **prenotazioni future già esistenti restano attive** con il cartellino rosso; l'admin può cancellarle manualmente se lo ritiene. |
| RF-PEN-08 | L'admin registra il **saldo** di una penalità o la **giustifica** (eccezione accettata, es. ricovero). |
| RF-PEN-09 | La cancellazione su richiesta telefonica non genera penalità. |

### 3.6 Amministrazione
| ID | Requisito |
|---|---|
| RF-ADM-01 | Vista giornata: occupazione dei campi e elenco prenotazioni con nome e tessera del socio, azioni Pagata / No-show / Cancella. |
| RF-ADM-02 | Prenotazione **per conto di un socio** (banchetto, bar, telefono): stesse regole del socio (tessera, limite 3, cartellino, finestra), così il canale non cambia le regole. |
| RF-ADM-03 | **Blocco interno** (squadre giovanili, tornei): durata libera a scaglioni di 15', dentro 09:00–23:00, anche oltre i 14 giorni, con etichetta visibile in bacheca. Non può sovrapporsi a prenotazioni esistenti. |
| RF-ADM-04 | Elenco soci con stato tessera, account, disciplina e prenotazioni attive; ricerca per nome, email, n. tessera. |
| RF-ADM-05 | Ogni operazione amministrativa viene tracciata nel registro `audit_log`. |

## 4. Requisiti non funzionali
| ID | Requisito |
|---|---|
| RNF-01 | Piattaforma web accessibile da browser recenti su Windows, macOS, Linux; layout per desktop, laptop e tablet (≥ 768 px) fino al 4K (tipografia scalata). Smartphone non richiesto. |
| RNF-02 | Integrità: garanzia di assenza di sovrapposizioni a livello di database (vincolo `EXCLUDE`), transazioni ACID con lock espliciti. |
| RNF-03 | Sicurezza: Argon2id, link monouso salvati solo come hash SHA-256, cookie di sessione `HttpOnly` + `SameSite=Strict` (+ `Secure` in HTTPS), header anti-clickjacking e `Referrer-Policy: no-referrer`. |
| RNF-04 | Privacy: la bacheca pubblica non mostra chi ha prenotato; dati minimi (nome, cognome, email, telefono facoltativo). |
| RNF-05 | Parametri modificabili senza toccare il codice: finestra giorni, massimo prenotazioni, giorni di avviso, finestra di rinnovo, quota tessera. |
| RNF-06 | Tempo di risposta < 300 ms per bacheca e prenotazione con il carico atteso (decine di utenti contemporanei). |
| RNF-07 | Lingua: italiano. Fuso orario unico Europe/Rome. |
| RNF-08 | Nessuna dipendenza da servizi esterni (CDN, font, email, pagamenti): funziona anche in rete locale. |

## 5. Regole di calcolo (riferimento rapido)
- Orari di inizio validi = { 09:00 + 15'·k } ∩ [09:00, ultimo_inizio_sport].
- Fine = inizio + durata sport; deve risultare ≤ 23:00 (garantito da ultimo_inizio).
- Sovrapposizione tra [a, b) e [c, d) ⇔ a < d ∧ c < b (intervalli semiaperti: 10:00–11:30 e 11:30–13:00 non si sovrappongono).
- Tessera valida il giorno g ⇔ rilascio ≤ g < scadenza.
- Prenotazioni future attive = stato ∈ {da pagare, pagata} ∧ inizio > adesso.

## 6. Casi limite discussi e decisione
| Caso | Decisione |
|---|---|
| Tessera scade il 01/01, il 25/12 si prova a prenotare per il 03/01 | Bloccato con invito a rinnovare (RF-PRE-05) |
| Calcio richiesto alle 22:00 | Non proponibile in interfaccia e rifiutato dal server (finirebbe alle 23:30) |
| Tennis alle 21:45 | Consentito (finisce alle 22:45) |
| Due campi da tennis allo stesso orario dallo stesso socio | Consentito, entro il limite di 3 |
| Prenotazione in corso + nuova prenotazione | Quella iniziata non conta più nel limite: compromesso accettato per una piccola società |
| Rinnovo con 15 giorni di anticipo | Nuova scadenza = vecchia + 1 anno |
| Rinnovo a 6 mesi dalla scadenza | Rifiutato: si rinnova nell'ultimo mese |
| Tessera scaduta da 15 giorni | Nuova tessera, nuovo numero |
| Cartellino rosso con prenotazioni future | Restano attive |
| Cambio di prezzo | Le prenotazioni esistenti mantengono la tariffa con cui sono state fatte |
| Admin che vuole bloccare 14–18 per i Pulcini | Blocco interno (RF-ADM-03) |

## 7. Domande aperte per il committente
1. Le penalità saldate devono "scadere" dopo un certo periodo (es. a ogni rinnovo tessera) o restano per sempre nel conteggio? Oggi restano: dopo 2 penalità ogni nuovo no-show riporta subito al cartellino rosso.
2. Il rinnovo nell'ultimo mese deve accettare anche qualche giorno di tolleranza dopo la scadenza? Oggi no (scelta: niente periodo di grazia).
3. Gli amministratori devono poter forzare una prenotazione per un socio fuori dalle regole (es. oltre 3)? Oggi no: possono usare un blocco interno.
4. Serve un recapito telefonico pubblico in piattaforma per le disdette?

## 8. Backlog proposto (fase 2)
Ottimizzatore degli incastri; registro danni/attrezzature; statistiche di utilizzo e incassi; esportazione CSV per la contabilità; notifiche email/SMS se in futuro si attiva un servizio di invio; versione ottimizzata per smartphone.
