# Piano di test

## Strategia
| Livello | Strumento | Cosa copre |
|---|---|---|
| Unitario | `tests/test_rules_unit.py` | regole temporali pure: scaglioni, limiti per sport, finestra, anno solare, blocchi interni |
| Integrazione su DB reale | `tests/test_bookings.py`, `test_membership.py`, `test_penalties.py` | servizi + PostgreSQL: vincoli, transazioni, stati |
| Concorrenza | `tests/test_concurrency.py` | thread paralleli sincronizzati con `Barrier`, connessioni distinte |
| API HTTP | `tests/test_api.py` | permessi, cookie, codici di errore, flussi completi |
| Manuale/UI | checklist §4 | interfaccia su desktop, tablet, 4K |

I test usano **PostgreSQL reale** (non mock né SQLite): i lock `FOR UPDATE` e il vincolo `EXCLUDE` vanno verificati sul motore vero. Lo schema viene ricreato prima di ogni test; l'orologio è fissato a **giovedì 03/12/2026 10:00** (`app.clock.set_now`) e spostato dove serve.

```bash
export TEST_DATABASE_URL=postgresql://pallegirate:pallegirate@localhost:5432/pallegirate_test
pytest                 # 53 test, ~45 s (la maggior parte è il costo voluto di Argon2)
pytest tests/test_concurrency.py -v
```

## Matrice requisiti → test

| Requisito | Test | Esito atteso |
|---|---|---|
| **Doppia prenotazione simultanea** (RF-PRE-08) | `test_same_slot_same_moment_only_one_wins` ×3 | 25 soci, stesso campo e orario, partenza simultanea → **1 sola** riuscita, 24 `SLOT_OCCUPATO`, 1 riga nel DB |
| Sovrapposizioni in concorrenza | `test_overlapping_starts_never_produce_overlaps` | 25 inizi diversi (09:00, 09:15, …) sul calcio in parallelo → nessuna coppia di righe sovrapposte |
| Socio vs admin in gara | `test_member_and_admin_block_race` | prenotazione socio 15:00 e blocco Pulcini 14–18 simultanei → uno solo passa |
| Limite 3 in parallelo | `test_same_member_parallel_requests_respect_limit_of_3` | 7 richieste parallele dello stesso socio su campi diversi → esattamente 3 riuscite |
| Ultima difesa nel DB | `test_database_exclusion_constraint_is_last_line_of_defence` | due INSERT dirette sovrapposte, senza lock applicativi → la seconda attende e fallisce con `exclusion_violation` |
| Righe invalide scritte in SQL | `test_database_rejects_invalid_rows_even_bypassing_the_app` | CHECK/trigger rifiutano 22:00 calcio, 21:45 calcio, durata errata, 10:07, 08:00 |
| **Orario limite 21:30 calcio vs 22:00** (RF-PRE-03) | `test_calcio_2130_limit_vs_others_2200`, `test_limits_per_sport`, `test_member_booking_via_api_and_errors` | calcio 21:30 ok (fine 23:00), 21:45/22:00 rifiutati; tennis/basket/bocce 22:00 ok; tennis 21:45 ok (fine 22:45); 22:15 e 23:00 rifiutati; 08:45 rifiutato |
| **Scaglioni 15'** (RF-PRE-02) | `test_15_minute_grid`, `test_off_grid_rejected` (10:07, 10:01, 10:14, 10:59), `test_candidate_starts_*` | solo :00/:15/:30/:45; 53 inizi per tennis, ultimo 21:30 per calcio |
| Durata fissa | `test_durations_are_fixed` | calcio 10:00→11:30, bocce 09:15→10:15 |
| **Finestra 14 giorni** (RF-PRE-04) | `test_14_day_window`, `test_window_14_days` | +14 gg ok, +15 rifiutato, passato rifiutato |
| **Tessera valida alla data** (RF-PRE-05) | `test_card_must_be_valid_on_booking_day`, `test_expired_card_cannot_book`, `test_notices_endpoint` | scadenza tra 7 gg: giorno +6 ok, +7 e +10 rifiutati; dopo il rinnovo +10 ok |
| **Limite 3 attive** (RF-PRE-06) | `test_max_three_active_future_bookings` | 4ª rifiutata; dopo una cancellazione ok; una prenotazione iniziata non conta più; due campi da tennis insieme ammessi |
| Sovrapposizioni parziali (RF-PRE-07) | `test_overlaps_full_and_partial`, `test_cancelled_slot_is_free_again` | 10:00 occupa 10:00–11:30: 10:00, 11:15, 09:00 rifiutati; 11:30 ok; altro campo ok; slot cancellato torna libero |
| **Ammonizione → cartellino rosso → future mantenute** (RF-PEN-05/07) | `test_full_penalty_flow` | 1° no-show: ammonizione, può prenotare; 2°: rosso, nuova prenotazione rifiutata `CARTELLINO_ROSSO`, le 2 future restano `da_pagare`; saldata 1 → ancora rosso; saldate 2 → sbloccato; 3° no-show → subito rosso |
| Eccezione giustificata (RF-PEN-08) | `test_justified_exception_removes_penalty` | rosso → giustifica una → ammonizione, può prenotare |
| No-show solo dopo l'inizio | `test_no_show_only_after_start` | `NO_SHOW_PREMATURO` |
| Pagata ≠ no-show; cancellazione senza penalità | `test_paid_and_invalid_transitions`, `test_cancel_on_phone_request_has_no_penalty` | transizione rifiutata; nessuna penalità |
| Blocco interno (RF-ADM-03) | `test_internal_block_by_admin`, `test_admin_internal_block_and_status` | 14–18 bloccato e visibile in bacheca; 15:00 e 13:00 (invade) rifiutati per i soci; 18:00 ok; 14:10 rifiutato; oltre 14 gg ammesso |
| Prenotazione per conto del socio | `test_admin_books_on_behalf_with_member_rules` | creata da admin, intestata al socio |
| Bacheca pubblica senza dati personali (RF-PUB-05) | `test_public_board_has_no_personal_data`, `test_admin_flow_…` | nessun nome/email, "Occupato" |
| Stati slot (RF-PUB-04) | `test_slots_states` | libero / sovrapposto / occupato / passato / oltre_finestra; nessun 21:45 per il calcio |
| Accesso pubblico e login solo per prenotare (RF-PUB-01/06) | `test_public_pages_without_login`, `test_booking_requires_login` | home, sport, bacheche 200; prenotazione 401 |
| Permessi | `test_member_booking_via_api_and_errors` | socio su `/api/admin/*` → 403 |
| Numerazione tessere (RF-SOC-01/08) | `test_card_numbers_are_progressive_and_never_reused` | 101, 102; la 102 scaduta → nuova 103; nuovo socio 104; 102 mai riusata |
| Rinnovo (RF-SOC-07) | `test_renewal_only_in_last_month_and_extends_from_expiry`, `test_still_valid_card_cannot_be_replaced` | troppo presto rifiutato; nell'ultimo mese +1 anno dalla scadenza, stesso numero |
| **Link monouso + Argon2** (RF-SOC-03/05) | `test_activation_link_is_single_use_and_password_is_argon2`, `test_same_password_different_hashes`, `test_new_link_revokes_previous_and_expires`, `test_admin_flow_create_member_link_activate_book` | DB contiene solo l'hash del token; password diverse → errore; hash `$argon2id$`; secondo uso → `LINK_GIA_USATO`; revoca e scadenza 7 gg |
| Avviso scadenza (RF-AVV-01) | `test_expiry_notice_frequency` | modale a 20 gg; chiusa → non riappare per 6 gg, riappare al 7°; negli ultimi 7 gg una volta al giorno |
| Prezzo congelato | `test_price_is_frozen_on_booking` | cambio tariffa non modifica le prenotazioni esistenti |
| Email duplicata, login con tessera, password errata | `test_duplicate_email`, `test_login_with_card_number`, `test_wrong_password` | |

## Checklist manuale dell'interfaccia (con i dati di seed)
1. Home senza login: 4 sport con durata, scaglioni, ultimo inizio, tariffa; bacheca di oggi con linea "adesso".
2. Bacheca → menu a tendina: "Tutti i campi" e i 5 campi; navigazione date limitata a oggi…+14.
3. Bacheca Calcio di domani: 14:00–17:45 occupati (Pulcini), 12:45–13:45 "sovrapposto", nessun orario dopo 21:30.
4. Click su un orario libero da anonimo → richiesta di login.
5. Login `anna.neri@example.it` → finestra "Tessera in scadenza"; i giorni oltre la scadenza non sono selezionabili; prenotazione con riepilogo e importo.
6. Login `luca.verdi@example.it` → finestra cartellino rosso; area socio con 2 prenotazioni future ancora "Da pagare"; i comandi di prenotazione spiegano il blocco.
7. Login `marco.bianchi@example.it` → finestra ammonizione; può ancora prenotare.
8. Admin: Giornata → "Pagata", "No-show" (attivo solo dopo l'inizio), "Cancella"; nuovo blocco interno 14–18; prenotazione per conto di un socio.
9. Admin: Soci → nuovo socio, link con "Copia"; Anna "Rinnova"; Ernesto "Nuova tessera" (numero nuovo); "Link reset".
10. Admin: Penalità → "Saldata"/"Giustifica"; Luca torna a poter prenotare dopo il saldo.
11. Aprire il link di Tony stampato dal seed → impostare la password due volte → secondo utilizzo rifiutato.
12. Prova di concorrenza manuale: due browser (o uno in incognito) con soci diversi sullo stesso slot, confermare quasi insieme → uno riceve "Slot appena preso".
13. Risoluzioni: 1024×768 (tablet), 1440×900, 1920×1080, 3840×2160.

## Criteri di accettazione
Tutti i test automatici verdi; checklist manuale senza errori in console; nessuna sovrapposizione rilevata in `SELECT` di controllo:
```sql
SELECT a.id, b.id FROM bookings a JOIN bookings b
  ON a.court_id = b.court_id AND a.id < b.id
 AND a.status <> 'cancellata' AND b.status <> 'cancellata'
 AND tsrange(a.starts_at, a.ends_at) && tsrange(b.starts_at, b.ends_at);   -- deve restituire 0 righe
```
