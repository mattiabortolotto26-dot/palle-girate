# Specifica API

Contratto completo in formato OpenAPI 3: [`openapi.json`](openapi.json) (generato con `python -m app.cli export-openapi docs/openapi.json`). Con l'applicazione avviata: Swagger UI su `/docs`, ReDoc su `/redoc`.

## Convenzioni
- JSON in UTF-8; date `YYYY-MM-DD`, orari `HH:MM`, date-ora `YYYY-MM-DDTHH:MM` in ora locale Europe/Rome.
- Importi in centesimi di euro (`price_cents: 6000` = 60 €).
- Autenticazione: cookie di sessione `pg_session` (`HttpOnly`, `SameSite=Strict`) ottenuto da `POST /api/auth/login`.
- Errori: sempre `{"code": "CODICE_STABILE", "message": "Testo per l'utente"}`.

| HTTP | Quando | Codici |
|---|---|---|
| 401 | non autenticato / credenziali errate | `LOGIN_RICHIESTO`, `CREDENZIALI_ERRATE` |
| 403 | permesso negato o socio bloccato | `SOLO_ADMIN`, `SOLO_SOCI`, `CARTELLINO_ROSSO`, `TESSERA_NON_VALIDA_ALLA_DATA`, `TESSERA_ASSENTE` |
| 404 | risorsa inesistente | `CAMPO_INESISTENTE`, `SOCIO_INESISTENTE`, `LINK_NON_VALIDO`, … |
| 409 | conflitto di stato / concorrenza | `SLOT_OCCUPATO`, `LIMITE_PRENOTAZIONI`, `LINK_GIA_USATO`, `LINK_SCADUTO`, `LINK_REVOCATO`, `RINNOVO_TROPPO_PRESTO`, `TESSERA_SCADUTA`, `TESSERA_ANCORA_VALIDA`, `TRANSIZIONE_NON_VALIDA`, `NO_SHOW_PREMATURO`, `EMAIL_GIA_REGISTRATA` |
| 422 | dati non validi o regola oraria violata | `SLOT_NON_VALIDO`, `FUORI_ORARIO`, `OLTRE_ORARIO_LIMITE`, `NEL_PASSATO`, `OLTRE_FINESTRA`, `PASSWORD_DIVERSE`, `PASSWORD_CORTA`, `DATI_NON_VALIDI` |

## Endpoint

### Pubblici (nessun login)
| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/config` | oggi, adesso, finestra (14), massimo attive (3), apertura/chiusura, quota tessera |
| GET | `/api/sports` | sport con durata, ultimo inizio, tariffa e campi |
| GET | `/api/board?date=` | bacheca generale: per ogni campo gli intervalli occupati (`label` = "Occupato" o nome dell'attività interna) |
| GET | `/api/courts/{slug}/slots?date=` | bacheca del singolo campo: tutti gli orari di inizio validi con `state` ∈ `libero`, `occupato`, `sovrapposto`, `passato`, `oltre_finestra` |
| GET | `/api/session` | utente corrente o `{"user": null}` |

### Autenticazione e attivazione
| Metodo | Percorso | Corpo | Note |
|---|---|---|---|
| POST | `/api/auth/login` | `{identifier, password}` | identifier = email o n. tessera |
| POST | `/api/auth/logout` | — | |
| GET | `/api/activation/{token}` | — | verifica il link senza consumarlo |
| POST | `/api/activation/{token}` | `{password, password_confirm}` | imposta la password; link consumato |

### Socio
| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/me` | profilo, tessera (`expires_on`, `days_left`, `renewable`…), `standing` (livello penalità), `active_bookings` |
| GET | `/api/me/notices` | avvisi con `modal: true/false` |
| POST | `/api/me/notices/tessera_in_scadenza/ack` | chiusura dell'avviso di scadenza |
| GET | `/api/me/bookings` | prenotazioni del socio |
| POST | `/api/bookings` | `{court_id, date, start}` → 201 con la prenotazione (`status: "da_pagare"`) |

### Amministratore
| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/admin/members?q=` | soci con stato tessera, account, disciplina, attive |
| POST | `/api/admin/members` | `{first_name, last_name, email, phone?}` → socio + tessera + `activation_url` |
| GET | `/api/admin/members/{id}` | scheda: tessere, penalità, prenotazioni |
| POST | `/api/admin/members/{id}/renew` | rinnovo (solo ultimo mese) |
| POST | `/api/admin/members/{id}/new-card` | nuova tessera con nuovo numero (solo se scaduta) |
| POST | `/api/admin/members/{id}/link` | nuovo link monouso (attivazione o reset) |
| POST | `/api/admin/admins` | nuovo amministratore + link |
| GET | `/api/admin/bookings?date=&status=` | prenotazioni del giorno con nomi |
| POST | `/api/admin/bookings` | `{type:"socio", user_id, court_id, date, start}` oppure `{type:"interna", court_id, date, start, end, label}` |
| POST | `/api/admin/bookings/{id}/status` | `{status: pagata \| no_show \| cancellata \| da_pagare, note?}`; per `no_show` la risposta include lo `standing` aggiornato |
| GET | `/api/admin/penalties?status=aperta\|tutte` | penalità |
| POST | `/api/admin/penalties/{id}/resolve` | `{action: saldata \| giustificata, note?}` |

## Esempi

```http
POST /api/bookings
{"court_id": 1, "date": "2026-12-04", "start": "21:30"}

201 Created
{"id": 42, "court_id": 1, "kind": "socio", "status": "da_pagare",
 "starts_at": "2026-12-04T21:30", "ends_at": "2026-12-04T23:00", "price_cents": 6000,
 "court_name": "Campo da Calcio", "court_slug": "calcio", "sport": "calcio", "label": null}
```

```http
POST /api/bookings
{"court_id": 1, "date": "2026-12-04", "start": "22:00"}

422 {"code": "OLTRE_ORARIO_LIMITE",
     "message": "Calcio: l'ultimo inizio prenotabile è alle 21:30 (durata 90 min, chiusura tassativa alle 23:00; iniziando alle 22:00 si finirebbe alle 23:30)."}
```

```http
409 {"code": "SLOT_OCCUPATO",
     "message": "Lo slot è appena stato prenotato da un altro utente. Scegli un altro orario."}
```

```http
GET /api/courts/calcio/slots?date=2026-12-04
{"court": {...}, "sport": {"duration_min": 90, "last_start": "21:30", ...},
 "slots": [{"start": "09:00", "end": "10:30", "state": "libero"},
           {"start": "12:45", "end": "14:15", "state": "sovrapposto"},
           {"start": "14:00", "end": "15:30", "state": "occupato"}, ...]}
```
